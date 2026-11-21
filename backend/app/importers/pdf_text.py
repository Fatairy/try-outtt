"""Text layer of a PDF as numbered lines, without page furniture.

Only the text layer is read (pdfplumber); a scan without one is refused with a German message.
Counts are logged, BoQ text never is.
"""

import io
import logging
import math
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

import pdfplumber
from pdfminer.pdfdocument import PDFEncryptionError
from pdfplumber.utils.exceptions import PdfminerException

from .errors import ImportError_

logger = logging.getLogger("boq.pdf")
# pdfminer logs the content streams (the BoQ text) at DEBUG level. Never let that through, not
# even when someone turns on debug logging for the whole application.
logging.getLogger("pdfminer").setLevel(logging.WARNING)

SIGNATURE = b"%PDF-"
SIGNATURE_WINDOW = 1024

NOT_A_PDF_MESSAGE = "Die Datei ist keine gültige PDF-Datei und kann nicht gelesen werden."
ENCRYPTED_MESSAGE = (
    "Die PDF-Datei ist verschlüsselt oder passwortgeschützt und kann nicht gelesen werden. "
    "Bitte eine ungeschützte Fassung hochladen."
)
DAMAGED_MESSAGE = "Die PDF-Datei ist beschädigt und kann nicht gelesen werden."
NO_TEXT_LAYER_MESSAGE = (
    "Die PDF-Datei enthält keine Textebene (vermutlich ein Scan). Eingescannte "
    "Leistungsverzeichnisse können nicht eingelesen werden; bitte eine PDF mit Textebene, "
    "eine GAEB- oder eine Excel-Datei hochladen."
)

# A running header or footer: the same digit-masked line at the same position (counted from the
# top within the first HEAD_LINES, or from the bottom within the last TAIL_LINES) of at least
# this share of the text pages, and of at least MIN_FURNITURE_PAGES pages.
HEAD_LINES = 6
TAIL_LINES = 3
FURNITURE_SHARE = 0.5
MIN_FURNITURE_PAGES = 3

_ALWAYS_FURNITURE = (
    re.compile(r"^Übertrag\b"),
    re.compile(r"Seite\s*\d+\s*von\s*\d+"),
    re.compile(r"^(?:Gesamtsumme|Zwischensumme|Summe)\b"),
    re.compile(r"^MWSt\b"),
    re.compile(r"Alle Einzelbeträge Netto"),
)

# Column headings of the supported printouts, including the kerned "M enge E inheitspreis":
# the long forms are searched with all spaces removed, the abbreviations as whole words.
_HEADING_GROUPS = (
    (("Menge",), ()),
    (("Einheit", "Einh"), ("ME",)),
    (("Einheitspreis", "Preis"), ("EP",)),
    (("Gesamt",), ("GP",)),
)
_HEADING_MAX_LENGTH = 90


@dataclass(frozen=True)
class PdfLine:
    page: int
    # 1-based number among the non-empty lines of the page, furniture included.
    line_no: int
    text: str


@dataclass
class ExtractedPdf:
    lines: list[PdfLine] = field(default_factory=list)
    page_count: int = 0
    unreadable_pages: list[int] = field(default_factory=list)
    textless_pages: list[int] = field(default_factory=list)


def _is_encryption_error(error: BaseException) -> bool:
    cause = error.args[0] if isinstance(error, PdfminerException) and error.args else error
    return isinstance(cause, PDFEncryptionError)


def _is_column_heading(text: str) -> bool:
    compact = text.replace(" ", "")
    if len(compact) > _HEADING_MAX_LENGTH or any(character.isdigit() for character in compact):
        return False
    if compact.endswith("."):
        return False
    hits = 0
    for long_forms, words in _HEADING_GROUPS:
        if any(form in compact for form in long_forms) or any(
            re.search(rf"\b{word}\b", text) for word in words
        ):
            hits += 1
    return hits >= 3


def is_page_furniture(text: str) -> bool:
    """Lines that are never BoQ content: carry-overs, sums, VAT, page numbers, column headings."""
    return any(pattern.search(text) for pattern in _ALWAYS_FURNITURE) or _is_column_heading(text)


def _mask(text: str) -> str:
    return re.sub(r"\d", "#", text)


PositionKey = tuple[str, int, str]


def _positional_keys(texts: list[str]) -> list[list[PositionKey]]:
    """Header and footer keys per line of one page (a line on a short page can have both)."""
    last = len(texts) - 1
    keys: list[list[PositionKey]] = []
    for index, text in enumerate(texts):
        masked = _mask(text)
        line_keys: list[PositionKey] = []
        if index < HEAD_LINES:
            line_keys.append(("head", index, masked))
        if last - index < TAIL_LINES:
            line_keys.append(("tail", last - index, masked))
        keys.append(line_keys)
    return keys


def _running_furniture(
    pages: list[list[str]], protect: Callable[[str], bool] | None
) -> set[PositionKey]:
    text_pages = [texts for texts in pages if texts]
    threshold = max(MIN_FURNITURE_PAGES, math.ceil(FURNITURE_SHARE * len(text_pages)))
    counts: Counter[PositionKey] = Counter()
    for texts in text_pages:
        # A page counts once per key, also when a header wraps to an identical second line.
        page_keys: set[PositionKey] = set()
        for text, line_keys in zip(texts, _positional_keys(texts), strict=True):
            if protect is None or not protect(text):
                page_keys.update(line_keys)
        counts.update(page_keys)
    return {key for key, count in counts.items() if count >= threshold}


def _open(data: bytes):
    try:
        return pdfplumber.open(io.BytesIO(data))
    except Exception as error:
        if _is_encryption_error(error):
            raise ImportError_(ENCRYPTED_MESSAGE) from error
        raise ImportError_(DAMAGED_MESSAGE) from error


def extract_lines(
    data: bytes, protect: Callable[[str], bool] | None = None
) -> ExtractedPdf:
    """The non-empty text lines of every page, with page furniture removed.

    `protect(text)` marks lines that are BoQ content (item numbers, quantities): they are never
    taken for a running header or footer, however regularly they repeat.

    Raises ImportError_ (German message) for data that is no PDF, an encrypted or damaged PDF
    and a PDF without any text layer. A single page that cannot be read is listed in
    `unreadable_pages` and the other pages stay.
    """
    if SIGNATURE not in data[:SIGNATURE_WINDOW]:
        raise ImportError_(NOT_A_PDF_MESSAGE)

    unreadable: list[int] = []
    textless: list[int] = []
    page_texts: list[list[str]] = []
    pdf = _open(data)
    try:
        try:
            pages = pdf.pages
        except Exception as error:
            if _is_encryption_error(error):
                raise ImportError_(ENCRYPTED_MESSAGE) from error
            raise ImportError_(DAMAGED_MESSAGE) from error
        for number, page in enumerate(pages, start=1):
            try:
                raw = page.extract_text() or ""
            except Exception:
                # The exception text could quote the page; only the page number is kept.
                unreadable.append(number)
                page_texts.append([])
                continue
            finally:
                try:
                    page.close()
                except Exception:  # pragma: no cover - cache cleanup only
                    pass
            lines = [" ".join(line.split()) for line in raw.splitlines()]
            lines = [line for line in lines if line]
            if not lines:
                textless.append(number)
            page_texts.append(lines)
    finally:
        pdf.close()

    page_count = len(page_texts)
    if page_count == 0 or (unreadable and len(unreadable) == page_count):
        raise ImportError_(DAMAGED_MESSAGE)
    if not any(page_texts):
        raise ImportError_(NO_TEXT_LAYER_MESSAGE)

    running = _running_furniture(page_texts, protect)
    extracted = ExtractedPdf(
        page_count=page_count, unreadable_pages=unreadable, textless_pages=textless
    )
    for number, texts in enumerate(page_texts, start=1):
        keys = _positional_keys(texts)
        for line_no, (text, line_keys) in enumerate(zip(texts, keys, strict=True), start=1):
            if is_page_furniture(text):
                continue
            if any(key in running for key in line_keys) and not (protect and protect(text)):
                continue
            extracted.lines.append(PdfLine(page=number, line_no=line_no, text=text))
    logger.info(
        "pdf_text_extracted pages=%d lines=%d unreadable_pages=%d textless_pages=%d",
        page_count,
        len(extracted.lines),
        len(unreadable),
        len(textless),
    )
    return extracted
