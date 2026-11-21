"""Reader for Excel bills of quantities (.xlsx, .xlsm) into the common data model.

BoQ content (headers, cell values) is never written to a log by this module.
"""

import logging
import math
import re
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter

from ..oz import oz_key, oz_parts
from ..schemas import (
    REQUIRED_EXCEL_FIELDS,
    BoQDocument,
    BoQNode,
    ExcelColumn,
    ExcelField,
    ExcelMapping,
    ExcelPreview,
    ImportIssue,
    Item,
    ItemType,
    NodeKind,
)
from .common import build_import_log, shorten, single_line, unique_id
from .errors import ImportError_
from .numbers import parse_decimal

logger = logging.getLogger("boq.excel")

# Rows read per sheet. Larger sheets are cut and the import log says so.
MAX_ROWS = 50_000
# Guard against a small file that expands to gigabytes (zip bomb); real LV workbooks are far below.
MAX_UNCOMPRESSED_BYTES = 400 * 1024 * 1024
SAMPLES_PER_COLUMN = 3
SAMPLE_LENGTH = 60

PROBLEM_INVALID = "ungültig"
PROBLEM_AMBIGUOUS = "mehrdeutig"

_CURRENCY_SUFFIXES = ("€", "EUR")
_THOUSANDS_ONLY = re.compile(r"^-?[1-9]\d{0,2}(?:\.\d{3})+$")
_THOUSANDS_AND_DECIMAL = re.compile(r"^-?[1-9]\d{0,2}(?:\.\d{3})+,\d+$")


def cell_text(value: object) -> str:
    """Text of a cell with its line breaks kept. An empty cell gives ''."""
    if value is None:
        return ""
    if isinstance(value, float) and math.isfinite(value) and value == int(value):
        return str(int(value))
    return str(value).replace("\r\n", "\n").replace("\r", "\n").strip()


def cell_line(value: object) -> str:
    """Text of a cell on a single line (short texts, item numbers, units)."""
    return single_line(cell_text(value))


def _clean_number_text(text: str) -> str:
    cleaned = text.replace(" ", "").replace(" ", "")
    for suffix in _CURRENCY_SUFFIXES:
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)]
    return cleaned


def cell_decimal(value: object) -> tuple[Decimal | None, str | None, str | None]:
    """Number of a cell as `(number, raw_text, problem)`.

    An empty cell is unknown: `(None, None, None)`, never zero. `problem` is `"ungültig"`
    (the cell is no number, no value is used) or `"mehrdeutig"` (a number was read but the
    notation could mean something else, see the thousands rule below).

    German notation: `1.234,56`. A single group like `1.234` without a comma is read as
    thousands (1234) and flagged as ambiguous.
    """
    if value is None:
        return None, None, None
    if isinstance(value, bool | date | datetime | time):
        return None, str(value), PROBLEM_INVALID
    if isinstance(value, int):
        return Decimal(value), str(value), None
    if isinstance(value, float):
        if not math.isfinite(value):
            return None, str(value), PROBLEM_INVALID
        return Decimal(str(value)), str(value), None
    if isinstance(value, Decimal):
        if not value.is_finite():
            return None, str(value), PROBLEM_INVALID
        return value, str(value), None
    if not isinstance(value, str):
        return None, str(value), PROBLEM_INVALID

    raw = value.strip()
    if not raw:
        return None, None, None
    cleaned = _clean_number_text(raw)
    ambiguous = False
    if "." in cleaned and "," in cleaned:
        if not _THOUSANDS_AND_DECIMAL.match(cleaned):
            return None, raw, PROBLEM_INVALID
        cleaned = cleaned.replace(".", "")
    elif "," in cleaned:
        pass
    elif "." in cleaned and _THOUSANDS_ONLY.match(cleaned):
        cleaned = cleaned.replace(".", "")
        ambiguous = True
    try:
        number = parse_decimal(cleaned)
    except ValueError:
        return None, raw, PROBLEM_INVALID
    return number, raw, PROBLEM_AMBIGUOUS if ambiguous else None


# Header texts that name each target field. Derived from the wording of the supplied X83 files and
# the usual column names of German LV spreadsheets; there is no real Excel sample in the dataset.
HEADER_SYNONYMS: dict[ExcelField, tuple[str, ...]] = {
    ExcelField.OZ: (
        "oz",
        "ordnungszahl",
        "pos",
        "posnr",
        "position",
        "positionsnummer",
        "positionsnr",
        "nr",
        "lfd nr",
    ),
    ExcelField.SHORT_TEXT: (
        "kurztext",
        "bezeichnung",
        "leistung",
        "leistungsbeschreibung",
        "text",
        "beschreibung",
    ),
    ExcelField.LONG_TEXT: ("langtext", "ausführliche beschreibung", "beschreibung lang"),
    ExcelField.QUANTITY: ("menge", "lv menge", "lvmenge", "masse", "anzahl", "qty"),
    ExcelField.UNIT: ("einheit", "me", "eh", "einh", "mengeneinheit"),
    ExcelField.UNIT_PRICE: ("ep", "einheitspreis", "epreis", "preis je einheit"),
    ExcelField.TOTAL_PRICE: ("gp", "gesamtpreis", "gesamtbetrag", "gpreis", "betrag"),
    ExcelField.ITEM_TYPE: ("art", "positionsart", "postyp", "positionstyp"),
}

HEADER_SCAN_ROWS = 30
MIN_HEADER_MATCHES = 2
MIN_PREFIX_LENGTH = 4


def _header_key(text: object) -> str:
    """Header text without case, punctuation, line breaks and spaces: one key per spelling."""
    key = cell_line(text).casefold()
    for character in ".:-_/":
        key = key.replace(character, "")
    return key.replace(" ", "")


_SYNONYM_KEYS: dict[ExcelField, tuple[str, ...]] = {
    field: tuple(_header_key(synonym) for synonym in synonyms)
    for field, synonyms in HEADER_SYNONYMS.items()
}


def _match_header_row(row: tuple) -> dict[ExcelField, int]:
    """Fields named by the cells of one row. Exact synonyms first, then synonym prefixes."""
    keys = [(_header_key(value), index) for index, value in enumerate(row)]
    keys = [(key, index) for key, index in keys if key]
    assigned: dict[ExcelField, int] = {}
    used: set[int] = set()

    for field in ExcelField:
        for key, index in keys:
            if index not in used and key in _SYNONYM_KEYS[field]:
                assigned[field] = index
                used.add(index)
                break

    # A prefix like "Menge (Soll)" still counts. The longest matching synonym is assigned first,
    # so "Mengeneinheit (ME)" becomes the unit and not the quantity.
    candidates = [
        (len(synonym), field, index)
        for field in ExcelField
        if field not in assigned
        for synonym in _SYNONYM_KEYS[field]
        if len(synonym) >= MIN_PREFIX_LENGTH
        for key, index in keys
        if index not in used and key.startswith(synonym)
    ]
    for _, field, index in sorted(candidates, key=lambda entry: -entry[0]):
        if field not in assigned and index not in used:
            assigned[field] = index
            used.add(index)
    return assigned


def _detect_header(rows: list[tuple]) -> tuple[int, dict[ExcelField, int]]:
    """1-based header row and its columns: the row with the most matches, the earliest on a tie."""
    best_row, best_columns = 1, {}
    for row_number, row in enumerate(rows[:HEADER_SCAN_ROWS], start=1):
        columns = _match_header_row(row)
        if len(columns) >= MIN_HEADER_MATCHES and len(columns) > len(best_columns):
            best_row, best_columns = row_number, columns
    return best_row, best_columns


def _missing_required(columns: dict[ExcelField, int]) -> list[ExcelField]:
    return [field for field in REQUIRED_EXCEL_FIELDS if field not in columns]


def detect_mapping(rows: list[tuple], sheet: str) -> tuple[ExcelMapping, list[ExcelField]]:
    """Header row and column mapping of one sheet, plus the required fields that are missing."""
    header_row, columns = _detect_header(rows)
    mapping = ExcelMapping(sheet=sheet, header_row=header_row, columns=columns)
    return mapping, _missing_required(columns)


def _unreadable(filename: str) -> ImportError_:
    return ImportError_(
        f"Die Datei „{filename}“ ist keine lesbare Excel-Datei (.xlsx). "
        "Bitte erneut als .xlsx speichern."
    )


@contextmanager
def _open_workbook(data: bytes, filename: str, data_only: bool = True) -> Iterator[Workbook]:
    """Read-only workbook, by default with the cached values of formulas. Every failure becomes
    an ImportError_.

    Only the exception type is logged: the message could contain cell content.
    """
    if not data:
        raise ImportError_(f"Die Datei „{filename}“ ist leer.")
    workbook = None
    try:
        try:
            with zipfile.ZipFile(BytesIO(data)) as archive:
                expanded = sum(entry.file_size for entry in archive.infolist())
        except (zipfile.BadZipFile, OSError) as error:
            raise _unreadable(filename) from error
        if expanded > MAX_UNCOMPRESSED_BYTES:
            raise ImportError_(
                f"Die Datei „{filename}“ ist entpackt zu groß und wurde nicht verarbeitet."
            )
        workbook = load_workbook(BytesIO(data), read_only=True, data_only=data_only)
        if not workbook.worksheets:
            raise ImportError_(f"Die Datei „{filename}“ enthält kein Tabellenblatt.")
        yield workbook
    except ImportError_:
        raise
    except Exception as error:  # noqa: BLE001 - any damaged workbook must give a German message
        logger.warning("excel_unreadable error=%s", type(error).__name__)
        raise _unreadable(filename) from error
    finally:
        if workbook is not None:
            workbook.close()


def _sheet_rows(worksheet, limit: int) -> list[tuple]:
    """Rows as tuples of cell values. The stored sheet dimension is ignored: some exporters
    write a wrong one and openpyxl would then drop columns. Rows can be of different length."""
    worksheet.reset_dimensions()
    return [tuple(row) for row in worksheet.iter_rows(max_row=limit, values_only=True)]


def _worksheet(workbook: Workbook, name: str):
    for worksheet in workbook.worksheets:
        if worksheet.title == name:
            return worksheet
    raise ImportError_(f"Das Tabellenblatt „{name}“ wurde nicht gefunden.")


def _sheet_score(columns: dict[ExcelField, int]) -> int:
    """More recognized headers is better; both required fields together weigh the most."""
    complete = all(field in columns for field in REQUIRED_EXCEL_FIELDS)
    return len(columns) + (len(ExcelField) if complete else 0)


def _best_sheet(workbook: Workbook) -> str:
    best_name, best_score = workbook.worksheets[0].title, 0
    for worksheet in workbook.worksheets:
        rows = _sheet_rows(worksheet, HEADER_SCAN_ROWS)
        score = _sheet_score(_detect_header(rows)[1])
        if score > best_score:
            best_name, best_score = worksheet.title, score
    return best_name


def _mapping_for(
    rows: list[tuple], sheet: str, header_row: int | None
) -> tuple[ExcelMapping, list[ExcelField]]:
    if header_row is None:
        return detect_mapping(rows, sheet)
    row = rows[header_row - 1] if header_row <= len(rows) else ()
    columns = _match_header_row(row)
    return (
        ExcelMapping(sheet=sheet, header_row=header_row, columns=columns),
        _missing_required(columns),
    )


def _cell(row: tuple, index: int) -> object:
    return row[index] if index < len(row) else None


def _is_blank(value: object) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _preview_columns(rows: list[tuple], header_row: int) -> list[ExcelColumn]:
    header = rows[header_row - 1] if header_row <= len(rows) else ()
    below = rows[header_row:]
    width = max([len(header), *(len(row) for row in below)])
    columns: list[ExcelColumn] = []
    for index in range(width):
        samples: list[str] = []
        used = not _is_blank(_cell(header, index))
        for row in below:
            value = _cell(row, index)
            if _is_blank(value):
                continue
            used = True
            if len(samples) < SAMPLES_PER_COLUMN:
                samples.append(cell_line(value)[:SAMPLE_LENGTH])
            else:
                break
        if used:
            columns.append(
                ExcelColumn(
                    index=index,
                    letter=get_column_letter(index + 1),
                    header=cell_line(_cell(header, index)),
                    samples=samples,
                )
            )
    return columns


def preview_excel(
    data: bytes, filename: str, sheet: str | None = None, header_row: int | None = None
) -> ExcelPreview:
    """Sheets, detected header row, columns with samples and a proposed mapping. Stores nothing."""
    with _open_workbook(data, filename) as workbook:
        sheets = [worksheet.title for worksheet in workbook.worksheets]
        name = sheet if sheet is not None else _best_sheet(workbook)
        rows = _sheet_rows(_worksheet(workbook, name), MAX_ROWS)
    mapping, missing = _mapping_for(rows, name, header_row)
    return ExcelPreview(
        filename=filename,
        sheets=sheets,
        mapping=mapping,
        columns=_preview_columns(rows, mapping.header_row),
        missing_required=missing,
        detected=not missing,
    )


# --- parse ------------------------------------------------------------------------------------

_FIELD_LABELS = {
    ExcelField.QUANTITY: "Menge",
    ExcelField.UNIT_PRICE: "Einheitspreis (EP)",
    ExcelField.TOTAL_PRICE: "Gesamtpreis (GP)",
}
_NUMBER_LABELS = {
    ExcelField.QUANTITY: "Die Menge",
    ExcelField.UNIT_PRICE: "Der Einheitspreis",
    ExcelField.TOTAL_PRICE: "Der Gesamtpreis",
}
_CONTINGENCY_WORDS = ("bedarf", "eventual")
_ALTERNATIVE_WORDS = ("wahl", "alternativ")


@dataclass(frozen=True)
class _SheetRow:
    number: int  # Excel row number, 1-based
    cells: tuple
    oz: str
    segments: tuple[str, ...]  # as written, used for ids and display
    key: tuple[str, ...]  # without leading zeros, only for comparing numbers with each other


def _sheet_row(number: int, cells: tuple, oz: str) -> _SheetRow:
    segments = oz_parts(oz)
    return _SheetRow(number, cells, oz, segments, oz_key(segments))


def _mapping_error() -> ImportError_:
    return ImportError_(
        "Die Spaltenzuordnung ist unvollständig: Ordnungszahl (OZ) und Kurztext müssen "
        "zugeordnet sein."
    )


def _validate_mapping(mapping: ExcelMapping, rows: list[tuple]) -> None:
    if any(field not in mapping.columns for field in REQUIRED_EXCEL_FIELDS):
        raise _mapping_error()
    width = max((len(row) for row in rows), default=0)
    for index in mapping.columns.values():
        if index >= width:
            raise ImportError_(
                f"Die Spalte {get_column_letter(index + 1)} existiert im Tabellenblatt "
                f"„{mapping.sheet}“ nicht. Bitte die Spaltenzuordnung prüfen."
            )


def _title_flags(rows: list[_SheetRow]) -> dict[int, bool]:
    """A row is a title when its item number is the beginning of a later item number.

    Numbers are compared by key, so "1" is the title of "01.0010".
    """
    later_prefixes: set[tuple[str, ...]] = set()
    flags: dict[int, bool] = {}
    for row in reversed(rows):
        flags[row.number] = row.key in later_prefixes
        later_prefixes.update(row.key[:length] for length in range(1, len(row.key)))
    return flags


class _ImportState:
    """Everything collected while the rows of one sheet are turned into nodes and items."""

    def __init__(self, mapping: ExcelMapping):
        self.mapping = mapping
        self.columns = mapping.columns
        self.nodes: list[BoQNode] = []
        self.items: list[Item] = []
        self.unreadable: list[ImportIssue] = []
        self.warnings: list[ImportIssue] = []
        self.document_remarks: list[str] = []
        # (row number, field) of empty numeric cells: a formula without stored value looks empty.
        self.blank_numbers: list[tuple[int, ExcelField]] = []
        self._node_ids: set[str] = set()
        self._item_ids: set[str] = set()
        self._titles: dict[tuple[str, ...], BoQNode] = {}
        self._current_title: BoQNode | None = None

    def value(self, row: _SheetRow, field: ExcelField) -> object:
        index = self.columns.get(field)
        return None if index is None else _cell(row.cells, index)

    def _source_id(self, row: _SheetRow) -> str:
        return f"{self.mapping.sheet}!{row.number}"

    def number(
        self, row: _SheetRow, field: ExcelField, oz: str | None
    ) -> tuple[Decimal | None, str | None]:
        value = self.value(row, field)
        if value is None and field in self.columns:
            self.blank_numbers.append((row.number, field))
        number, raw, problem = cell_decimal(value)
        if problem == PROBLEM_INVALID:
            self.unreadable.append(
                ImportIssue(
                    line=row.number,
                    item_number=oz,
                    message=(
                        f"{_NUMBER_LABELS[field]} „{shorten(raw or '')}“ ist keine gültige Zahl "
                        "und wird nicht verwendet."
                    ),
                )
            )
        elif problem == PROBLEM_AMBIGUOUS and number is not None:
            self.warnings.append(
                ImportIssue(
                    line=row.number,
                    item_number=oz,
                    message=(
                        f"{_NUMBER_LABELS[field]} „{shorten(raw or '')}“ ist mehrdeutig und wurde "
                        f"mit Tausenderpunkt als {number:f} gelesen. Bitte prüfen."
                    ),
                )
            )
        return number, raw

    def _parent_title(self, key: tuple[str, ...]) -> BoQNode | None:
        for length in range(len(key) - 1, 0, -1):
            title = self._titles.get(key[:length])
            if title is not None:
                return title
        return None

    def add_title(self, row: _SheetRow) -> None:
        name = cell_line(self.value(row, ExcelField.SHORT_TEXT))
        if not name:
            name = single_line(cell_text(self.value(row, ExcelField.LONG_TEXT)).split("\n", 1)[0])
        total_price, _ = self.number(row, ExcelField.TOTAL_PRICE, row.oz)
        parent = self._parent_title(row.key)
        node = BoQNode(
            id=unique_id(".".join(row.segments), self._node_ids),
            parent_id=parent.id if parent is not None else None,
            kind=NodeKind.TITLE if parent is None else NodeKind.SUBTITLE,
            name=name,
            total_price=total_price,
            source_id=self._source_id(row),
            source_line=row.number,
            source_quote=name,
        )
        self.nodes.append(node)
        self._titles[row.key] = node
        self._current_title = node

    def add_item(self, row: _SheetRow) -> None:
        quantity, quantity_text = self.number(row, ExcelField.QUANTITY, row.oz)
        unit_price, unit_price_text = self.number(row, ExcelField.UNIT_PRICE, row.oz)
        total_price, total_price_text = self.number(row, ExcelField.TOTAL_PRICE, row.oz)
        unit = cell_line(self.value(row, ExcelField.UNIT))
        long_text = cell_text(self.value(row, ExcelField.LONG_TEXT))
        short_text = cell_line(self.value(row, ExcelField.SHORT_TEXT))
        if not short_text and long_text:
            short_text = single_line(long_text.split("\n", 1)[0])
        kind = cell_line(self.value(row, ExcelField.ITEM_TYPE)).casefold()
        item_type, in_total = ItemType.NORMAL, True
        if any(word in kind for word in _CONTINGENCY_WORDS):
            item_type, in_total = ItemType.CONTINGENCY, False
        elif any(word in kind for word in _ALTERNATIVE_WORDS):
            item_type = ItemType.ALTERNATIVE
        parent = self._parent_title(row.key)
        self.items.append(
            Item(
                id=unique_id(row.oz, self._item_ids),
                node_id=parent.id if parent is not None else None,
                oz=row.oz,
                short_text=short_text,
                long_text=long_text,
                quantity=quantity,
                unit=unit or None,
                unit_price=unit_price,
                total_price=total_price,
                item_type=item_type,
                in_total=in_total,
                source_id=self._source_id(row),
                source_line=row.number,
                source_quote=short_text,
                quantity_text=quantity_text,
                unit_text=unit or None,
                unit_price_text=unit_price_text,
                total_price_text=total_price_text,
            )
        )

    def add_note_or_skip(self, row: _SheetRow) -> None:
        """A row without item number: a note if it only has text, otherwise skipped."""
        if any(
            not _is_blank(self.value(row, field))
            for field in (ExcelField.QUANTITY, ExcelField.UNIT_PRICE, ExcelField.TOTAL_PRICE)
        ):
            self.warnings.append(
                ImportIssue(
                    line=row.number,
                    message=(
                        f"Zeile {row.number} ohne Ordnungszahl, aber mit Zahlen (z. B. eine "
                        "Summenzeile), wurde übersprungen."
                    ),
                )
            )
            return
        texts = [
            text
            for field in (ExcelField.SHORT_TEXT, ExcelField.LONG_TEXT)
            if (text := cell_text(self.value(row, field)))
        ]
        if not texts:
            return
        remark = "\n".join(texts)
        if self._current_title is None:
            self.document_remarks.append(remark)
        else:
            self._current_title.preliminary_remarks.append(remark)


def _is_formula(value: object) -> bool:
    return isinstance(value, str) and value.startswith("=")


# `<f>` (also with a namespace prefix) is the formula element of a worksheet cell.
_FORMULA_ELEMENT = re.compile(rb"<(?:\w+:)?f[\s>/]")
_WORKSHEET_MEMBER = re.compile(r"^xl/worksheets/[^/]+\.xml$")
_SCAN_CHUNK = 1 << 20
_SCAN_OVERLAP = 32


def _has_formulas(data: bytes) -> bool:
    """True if any worksheet of the workbook contains a formula element.

    A plain scan of the worksheet XML: much cheaper than a second full read through openpyxl.
    The total expanded size is already bounded by MAX_UNCOMPRESSED_BYTES in _open_workbook;
    members are scanned in chunks, so no member is held in memory as a whole.
    """
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            for entry in archive.infolist():
                if not _WORKSHEET_MEMBER.match(entry.filename):
                    continue
                tail = b""
                with archive.open(entry) as stream:
                    while chunk := stream.read(_SCAN_CHUNK):
                        window = tail + chunk
                        if _FORMULA_ELEMENT.search(window):
                            return True
                        tail = window[-_SCAN_OVERLAP:]
    except (zipfile.BadZipFile, OSError):
        return True  # cannot tell: let the full check decide
    return False


def _formula_warnings(
    data: bytes,
    filename: str,
    sheet: str,
    columns: dict[ExcelField, int],
    blanks: list[tuple[int, ExcelField]],
) -> list[ImportIssue]:
    """Warn about empty-looking numeric cells that hold a formula without a stored value.

    Reads only the rows up to the last empty cell and only the columns between the first and the
    last mapped numeric column that has an empty cell.
    """
    first_column = min(columns[field] for _, field in blanks)
    last_column = max(columns[field] for _, field in blanks)
    last_row = max(row_number for row_number, _ in blanks)
    with _open_workbook(data, filename, data_only=False) as workbook:
        worksheet = _worksheet(workbook, sheet)
        worksheet.reset_dimensions()
        rows = list(
            worksheet.iter_rows(
                min_row=1,
                max_row=last_row,
                min_col=first_column + 1,
                max_col=last_column + 1,
                values_only=True,
            )
        )
    wanted: dict[ExcelField, list[int]] = {}
    for row_number, field in blanks:
        row = rows[row_number - 1] if row_number <= len(rows) else ()
        if _is_formula(_cell(row, columns[field] - first_column)):
            wanted.setdefault(field, []).append(row_number)
    return [
        ImportIssue(
            line=row_numbers[0],
            message=(
                f"In Spalte „{_FIELD_LABELS[field]}“ "
                + (
                    "enthält 1 Zelle"
                    if len(row_numbers) == 1
                    else f"enthalten {len(row_numbers)} Zellen"
                )
                + f" eine Formel ohne gespeicherten Wert (zuerst in Zeile {row_numbers[0]}). "
                "Die Werte gelten als unbekannt. Bitte die Datei in Excel öffnen, speichern und "
                "erneut importieren."
            ),
        )
        for field, row_numbers in wanted.items()
    ]


def _is_fractional_number(value: object) -> bool:
    """A number cell like 1.1 whose text form can have lost trailing zeros ("1.10").

    Whole numbers (1, 2.0) are no problem: their text is the same either way.
    """
    if isinstance(value, bool):
        return False
    if isinstance(value, float):
        return math.isfinite(value) and value != int(value)
    if isinstance(value, Decimal):
        return value.is_finite() and value != value.to_integral_value()
    return False


def _empty_title_candidates(
    state: _ImportState, rows: list[_SheetRow], is_title: dict[int, bool]
) -> set[int]:
    """Numbered rows that look like a title without items, e.g. a trailing "02 Außenanlagen".

    Titles are normally found because a later item number starts with theirs. A title at the end
    of the sheet, or one followed only by notes, has no such item. Such a row is recognised by
    its shape: no Menge, Einheit, EP or GP, and fewer number segments than the deepest row that
    has a Menge or Einheit. A row at item depth stays an item (R01 can then flag it). Without any
    row that has a Menge or Einheit nothing is guessed.
    """
    numeric_fields = (ExcelField.QUANTITY, ExcelField.UNIT)
    price_fields = (ExcelField.UNIT_PRICE, ExcelField.TOTAL_PRICE)

    def has_value(row: _SheetRow, fields: tuple[ExcelField, ...]) -> bool:
        return any(not _is_blank(state.value(row, field)) for field in fields)

    item_depth = max(
        (len(row.segments) for row in rows if row.segments and has_value(row, numeric_fields)),
        default=0,
    )
    if item_depth == 0:
        return set()
    return {
        row.number
        for row in rows
        if row.segments
        and not is_title[row.number]
        and len(row.segments) < item_depth
        and not has_value(row, (*numeric_fields, *price_fields))
    }


def parse_excel(data: bytes, filename: str, mapping: ExcelMapping | None = None) -> BoQDocument:
    """Read an Excel sheet into the common data model.

    Without `mapping` the header row and columns are detected. Titles and subtitles come from the
    item numbers: a row whose number is the beginning of a later number is a title. Rows without
    a number but with text are notes (Vorbemerkungen) of the current title.
    Raises ImportError_ (German message) only for fatal problems; bad cells and rows are recorded
    in the import log and the rest stays.
    """
    with _open_workbook(data, filename) as workbook:
        name = mapping.sheet if mapping is not None else _best_sheet(workbook)
        rows = _sheet_rows(_worksheet(workbook, name), MAX_ROWS + 1)
    truncated = len(rows) > MAX_ROWS
    rows = rows[:MAX_ROWS]

    if mapping is None:
        mapping, missing = detect_mapping(rows, name)
        if missing:
            raise ImportError_(
                "Die Spalten für Ordnungszahl (OZ) und Kurztext wurden nicht erkannt. "
                "Bitte die Spaltenzuordnung manuell festlegen."
            )
    else:
        _validate_mapping(mapping, rows)

    state = _ImportState(mapping)
    oz_column = mapping.columns[ExcelField.OZ]
    sheet_rows: list[_SheetRow] = []
    numeric_oz_count, first_numeric_oz_row = 0, 0
    for number, cells in enumerate(rows, start=1):
        if number <= mapping.header_row or all(_is_blank(cell) for cell in cells):
            continue
        raw_oz = _cell(cells, oz_column)
        if _is_fractional_number(raw_oz):
            numeric_oz_count += 1
            first_numeric_oz_row = first_numeric_oz_row or number
        sheet_rows.append(_sheet_row(number, cells, cell_line(raw_oz)))
    numbered_rows = [row for row in sheet_rows if row.segments]
    is_title = _title_flags(numbered_rows)
    empty_titles = _empty_title_candidates(state, numbered_rows, is_title)

    for row in sheet_rows:
        try:
            if not row.segments:
                state.add_note_or_skip(row)
            elif is_title[row.number]:
                state.add_title(row)
            elif row.number in empty_titles:
                state.add_title(row)
                state.warnings.append(
                    ImportIssue(
                        line=row.number, message=f"Titel {row.oz} enthält keine Positionen."
                    )
                )
            else:
                state.add_item(row)
        except Exception:  # noqa: BLE001 - one damaged row must not stop the import
            state.unreadable.append(
                ImportIssue(
                    line=row.number,
                    item_number=row.oz or None,
                    message=f"Zeile {row.number} konnte nicht gelesen werden.",
                )
            )

    if numeric_oz_count:
        state.warnings.append(
            ImportIssue(
                line=first_numeric_oz_row,
                message=(
                    f"{numeric_oz_count} Ordnungszahl(en) sind in Excel als Zahl gespeichert "
                    f"(zuerst Zeile {first_numeric_oz_row}). Nachkommanullen können dabei "
                    "verloren gehen (z. B. 1.10 → 1.1). Bitte die OZ-Spalte als Text "
                    "formatieren und erneut importieren."
                ),
            )
        )
    orphans = [item for item in state.items if item.node_id is None]
    if state.nodes and orphans:
        first = orphans[0]
        state.warnings.append(
            ImportIssue(
                line=first.source_line,
                message=(
                    f"Positionen ohne zugehörigen Titel: {len(orphans)} "
                    f"(zuerst OZ {first.oz}, Zeile {first.source_line}). "
                    "Bitte die Ordnungszahlen prüfen."
                ),
            )
        )
    if state.blank_numbers and _has_formulas(data):
        try:
            state.warnings.extend(
                _formula_warnings(data, filename, name, mapping.columns, state.blank_numbers)
            )
        except ImportError_:
            # Only a hint is lost; the import itself already worked.
            logger.warning("excel_formula_check_failed")
    if truncated:
        limit = f"{MAX_ROWS:,}".replace(",", ".")
        state.warnings.append(
            ImportIssue(
                message=(
                    f"Das Tabellenblatt „{name}“ hat mehr als {limit} Zeilen. "
                    f"Nur die ersten {limit} Zeilen wurden gelesen."
                )
            )
        )
    if not state.items:
        state.warnings.append(
            ImportIssue(
                message=(
                    f"Im Tabellenblatt „{name}“ wurden keine Positionen gefunden. "
                    "Bitte Kopfzeile und Spaltenzuordnung prüfen."
                )
            )
        )

    return BoQDocument(
        nodes=state.nodes,
        items=state.items,
        import_log=build_import_log(state.nodes, state.items, state.unreadable, state.warnings),
        exchange_phase=None,
        source_format="excel",
        excel_mapping=mapping,
        preliminary_remarks=state.document_remarks,
    )
