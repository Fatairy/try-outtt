"""Rule-based reader for PDF bills of quantities with a text layer (F1.3).

The structure is recognised from the line shapes of AVA printouts, not from a language model, and
the result is always marked uncertain ("unsicher"). Everything that cannot be assigned goes to the
import log with its page number. BoQ text is never written to a log by this module.

Supported line shapes (all verified against the supplied PDFs):

* A: the OZ line carries the Kurztext, Langtext lines follow, a closing quantity line ends the
  item: `35 m3 .... ....`, `1 psch .... ....`, glued `1psch GP ....`, or priced
  `1,000 St 26.000,000 26.000,00`; bare `1.140,000 m3` (exactly three decimals).
* B: one combined line `2.1.60 550,000 m³ 28,50 15.675,00`, the Kurztext on the next line.

Not supported: relative OZ (`.2`, `1.2 .. 18`) of the kerned AVA printouts. Their lines are
reported as unreadable.
"""

import logging
import re
from bisect import bisect_left
from collections.abc import Sequence
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from math import ceil
from typing import Literal, Protocol

from ..oz import oz_key, oz_parts
from ..schemas import BoQDocument, BoQNode, ImportIssue, Item, ItemType, NodeKind
from .common import build_import_log, single_line, unique_id
from .errors import ImportError_
from .numbers import parse_de_amount
from .pdf_text import ExtractedPdf, PdfLine, extract_lines

logger = logging.getLogger("boq.pdf")

# ---------------------------------------------------------------- line shapes

_Q = r"-?(?:\d{1,3}(?:\.\d{3})+(?:,\d{1,3})?|\d+(?:,\d{1,3})?)"
_U = r"[A-Za-zÄÖÜäöü][A-Za-zÄÖÜäöü0-9²³/.%-]{0,11}"
_AMOUNT = r"-?(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2,3}"
_PLACEHOLDER = r"(?:EP|GP)?\s*\.{3,}"
_OZ = r"\d{1,4}(?:\.\d{1,4}){0,5}"


def _spaced(word: str) -> str:
    """Pattern for `word` that tolerates blanks between the letters (kerned glyphs)."""
    return r"\s*".join(re.escape(character) for character in word)


# "Nur Einh.-Pr." / "Nur Einheitspreis": the unit price alone is wanted, no total (Bedarf).
_ONLY_UNIT_PRICE = re.compile(
    f"(?:{_spaced('NurEinh.-Pr')}\\s*\\.?|{_spaced('NurEinheitspreis')})"
)
_QUANTITY_HEAD = re.compile(rf"^(?P<q>{_Q})\s*(?P<u>{_U})(?:\s+(?P<tail>\S.*))?$")
_BARE_QUANTITY = re.compile(r"^-?(?:\d{1,3}(?:\.\d{3})+|\d+),\d{3}$")
_TAIL_TOKEN = re.compile(
    rf"\s*(?:(?P<amount>{_AMOUNT})(?![\d,.])|(?P<placeholder>(?:EP|GP)?\s*\.+))"
)
# The combined line needs a dotted OZ: "4 8,000 m2 ...." is a quantity with a kerned digit.
_COMBINED = re.compile(
    rf"^(?P<oz>\d{{1,4}}(?:\.\d{{1,4}}){{1,5}})\.?\s+(?P<q>{_Q})\s+(?P<u>{_U})"
    rf"\s+(?P<ep>{_AMOUNT}|{_PLACEHOLDER})\s+(?P<gp>{_AMOUNT}|{_PLACEHOLDER})$"
)
_OZ_START = re.compile(rf"^(?P<oz>{_OZ})\.?\s+(?P<rest>\S.*)$")
_LABELED_HEADING = re.compile(
    rf"^(?:Titel|Untertitel|Bereich|Abschnitt)\s+(?P<oz>{_OZ})\.?\s+(?P<rest>\S.*)$"
)
# A lone dot in front of a dotted placeholder: ". ........" (kerned printouts).
_LONE_DOT = re.compile(r"(?:^|\s)\.(?=\s+\.{3,})")
# A single digit split from the rest of the number by kerning: "7 0,000 m", "4 8,000 m2".
_KERNED_DIGIT = re.compile(r"^(\d) (?=\d)")
_RELATIVE_OZ = re.compile(r"^(?:\.\d+\s|\d+(?:\.\d+)*\s*\.\.\s*\d+\s)")
_ALTERNATIVE_MARKER = re.compile(r"^(?:\*{3}\s*)?(?:Wahlposition|Alternativposition)\b", re.I)
_CONTINGENCY_MARKER = re.compile(r"^(?:\*{3}\s*)?(?:Bedarfsposition|Eventualposition)\b", re.I)


@dataclass(frozen=True, kw_only=True)
class QuantityLine:
    quantity: Decimal
    quantity_text: str
    unit: str
    unit_price: Decimal | None = None
    unit_price_text: str | None = None
    total_price: Decimal | None = None
    total_price_text: str | None = None
    only_unit_price: bool = False


@dataclass(frozen=True, kw_only=True)
class CombinedLine(QuantityLine):
    oz: str


@dataclass(frozen=True)
class OzStart:
    oz: str
    rest: str


def _amount_or_none(text: str) -> tuple[Decimal | None, str | None]:
    """A printed price column: the amount and its text, or (None, None) for a blank column."""
    value = parse_de_amount(text)
    return (value, text.strip()) if value is not None else (None, None)


def _parse_tail(tail: str) -> tuple[list[str | None], bool] | None:
    """Price columns of a quantity line as (amount texts, only_unit_price), None if no price tail.

    Each column is the amount text, or None for a blank (placeholder) column.
    """
    only_unit_price = False
    tail = _LONE_DOT.sub(" ", tail)
    found = _ONLY_UNIT_PRICE.search(tail)
    if found is not None:
        only_unit_price = True
        tail = f"{tail[: found.start()]} {tail[found.end() :]}"
    columns: list[str | None] = []
    position = 0
    while tail[position:].strip():
        token = _TAIL_TOKEN.match(tail, position)
        if token is None:
            return None
        if token.group("amount") is not None:
            columns.append(token.group("amount"))
        elif only_unit_price or token.group("placeholder").count(".") >= 3:
            columns.append(None)
        else:
            return None
        position = token.end()
    if only_unit_price:
        # The dots next to the marker are the blank price columns; only a printed amount counts.
        amounts = [column for column in columns if column is not None]
        return (amounts[:1] or [None]), True
    if not 1 <= len(columns) <= 2:
        return None
    if len(columns) == 1 and columns[0] is not None:
        # A lone amount could be the unit price or the total: not a safe quantity line.
        return None
    return columns, False


def classify_quantity_line(text: str) -> QuantityLine | None:
    """The line that closes an item in layout A (quantity, unit, blank or printed price columns).

    A digit split off by kerning ("7 0,000 m") is joined again, but only if the line is no
    quantity line as printed.
    """
    stripped = text.strip()
    line = _classify_quantity(stripped)
    if line is None and _KERNED_DIGIT.match(stripped):
        line = _classify_quantity(stripped[0] + stripped[2:])
    return line


def _classify_quantity(text: str) -> QuantityLine | None:
    head = _QUANTITY_HEAD.match(text)
    if head is None:
        return None
    quantity_text, unit, tail = head.group("q"), head.group("u"), head.group("tail")
    quantity = parse_de_amount(quantity_text)
    if quantity is None:
        return None
    if tail is None:
        # Bare form: exactly three decimals, so "Die Gesamtlänge beträgt 121 m." is no quantity.
        if _BARE_QUANTITY.match(quantity_text) is None:
            return None
        return QuantityLine(quantity=quantity, quantity_text=quantity_text, unit=unit)
    parsed = _parse_tail(tail)
    if parsed is None:
        return None
    columns, only_unit_price = parsed
    unit_price, unit_price_text = _amount_or_none(columns[0] or "")
    total_price, total_price_text = (None, None)
    if not only_unit_price and len(columns) == 2:
        total_price, total_price_text = _amount_or_none(columns[1] or "")
    return QuantityLine(
        quantity=quantity,
        quantity_text=quantity_text,
        unit=unit,
        unit_price=unit_price,
        unit_price_text=unit_price_text,
        total_price=total_price,
        total_price_text=total_price_text,
        only_unit_price=only_unit_price,
    )


def classify_combined_line(text: str) -> CombinedLine | None:
    """Layout B: OZ, quantity, unit, unit price and total price on one line."""
    match = _COMBINED.match(text.strip())
    if match is None:
        return None
    quantity_text = match.group("q")
    quantity = parse_de_amount(quantity_text)
    if quantity is None:
        return None
    unit_price, unit_price_text = _amount_or_none(match.group("ep"))
    total_price, total_price_text = _amount_or_none(match.group("gp"))
    return CombinedLine(
        oz=match.group("oz"),
        quantity=quantity,
        quantity_text=quantity_text,
        unit=match.group("u"),
        unit_price=unit_price,
        unit_price_text=unit_price_text,
        total_price=total_price,
        total_price_text=total_price_text,
    )


def classify_oz_start(text: str) -> OzStart | None:
    """A line that starts with an item number: `02.0011 Bodenaustausch`, `5.2.30. Schachtdeckel`.

    The OZ is shown as printed, without the trailing dot. Callers try the quantity and combined
    shapes first, so `1 psch .... ....` is never taken for an OZ.
    """
    match = _OZ_START.match(text.strip())
    if match is None:
        return None
    return OzStart(oz=match.group("oz"), rest=match.group("rest"))


def classify_labeled_heading(text: str) -> OzStart | None:
    """A heading with a label before the number: `Abschnitt 2.1. Rohrgraben` (layout B)."""
    match = _LABELED_HEADING.match(text.strip())
    if match is None:
        return None
    return OzStart(oz=match.group("oz"), rest=match.group("rest"))


def is_relative_oz(text: str) -> bool:
    """Layout C (kerned AVA printouts): `.2 ...` and the split OZ `1.2 .. 18 ...`."""
    return _RELATIVE_OZ.match(text.strip()) is not None


def item_type_marker(text: str) -> ItemType | None:
    """`*** Wahlposition` / `Bedarfsposition` ... at the start of a line, never inside text."""
    stripped = text.strip()
    if _ALTERNATIVE_MARKER.match(stripped):
        return ItemType.ALTERNATIVE
    if _CONTINGENCY_MARKER.match(stripped):
        return ItemType.CONTINGENCY
    return None


def looks_like_boq_line(text: str) -> bool:
    """Lines the page-furniture detection must never remove: OZ lines and quantity lines."""
    return (
        classify_quantity_line(text) is not None
        or classify_combined_line(text) is not None
        or classify_oz_start(text) is not None
        or classify_labeled_heading(text) is not None
    )


# ---------------------------------------------------------------- assembling the document

# A heading line repeated within the first lines of a page is a running header, not a new block.
PAGE_TOP_LINES = 10
LUMP_SUM_UNITS = frozenset({"psch", "pausch", "pauschal"})
# A depth counts as an item depth if at least this share of the dominant depth's lines has it.
ITEM_DEPTH_SHARE = 0.25
# Cost (in items) of a break in the ascending OZ order: a numbering that restarts for a whole
# section is worth keeping, a single stray number inside a text is not.
RESTART_PENALTY = 3
MAX_CHAIN_CANDIDATES = 4000
_COMBINED_WEIGHT = 1_000_000

UNCERTAIN_WARNING = (
    "PDF-Import: Die Struktur wurde regelbasiert aus der Textebene erkannt und ist unsicher. "
    "Bitte Positionen, Mengen und Preise mit dem Original abgleichen."
)
NO_ITEMS_MESSAGE = (
    "Im PDF wurden keine LV-Positionen erkannt; das Layout wird nicht unterstützt. "
    "Bitte eine GAEB- oder Excel-Datei verwenden."
)
RELATIVE_LAYOUT_MESSAGE = (
    "Das PDF verwendet überwiegend relative Ordnungszahlen (z. B. „.2“), dieses Layout wird "
    "nicht unterstützt. Bitte eine GAEB- oder Excel-Datei verwenden."
)
UNREADABLE_PAGE_MESSAGE = "Seite konnte nicht gelesen werden."
TEXTLESS_PAGE_MESSAGE = "Seite enthält keine Textebene (vermutlich eingescannt)."
RELATIVE_OZ_MESSAGE = (
    "Zeile mit relativer Ordnungszahl: Dieses Layout wird nicht unterstützt, "
    "die Position wurde nicht übernommen."
)
ORPHAN_QUANTITY_MESSAGE = "Mengenzeile ohne zugehörige Position, nicht übernommen."
NOT_AN_ITEM_MESSAGE = "Abschnitt ohne Menge/Einheit, nicht als Position übernommen."
DUPLICATE_OZ_MESSAGE = "Die Ordnungszahl kommt im PDF mehrfach vor."
FALLBACK_MESSAGE = (
    "Die Strukturierung durch ein Sprachmodell ist für Meilenstein 4 vorgesehen "
    "und noch nicht umgesetzt."
)


class PdfStructuringFallback(Protocol):
    """Extension point for milestone 4, NOT implemented and not called yet.

    Planned: a language model structures the text blocks the rules above cannot assign (the
    `unreadable` lines of unsupported layouts). Every model result must carry a literal quote
    that is found in the PDF text, otherwise it is discarded (CLAUDE.md, fixed rules).
    """

    def structure_blocks(self, blocks: Sequence[Sequence[PdfLine]]) -> Sequence[Item]: ...


@dataclass
class _Block:
    """An OZ line (or combined line) with the lines that follow it up to the next block."""

    seq: int
    kind: str  # "oz" (layout A, closed by a quantity line) or "combined" (layout B)
    oz: str
    first: PdfLine
    rest: str
    quantity: QuantityLine | None = None
    body: list[PdfLine] = field(default_factory=list)


@dataclass
class _FreeText:
    seq: int
    lines: list[PdfLine]


Kind = Literal["combined", "quantity", "relative", "oz", "labeled", "text"]
Role = Literal["item", "heading"]


@dataclass(frozen=True)
class _Parsed:
    kind: Kind
    payload: CombinedLine | QuantityLine | OzStart | None = None


def _classify(text: str) -> _Parsed:
    """The line shape, tried in a fixed order: combined, quantity, relative OZ, OZ, heading."""
    combined = classify_combined_line(text)
    if combined is not None:
        return _Parsed("combined", combined)
    quantity = classify_quantity_line(text)
    if quantity is not None:
        return _Parsed("quantity", quantity)
    if is_relative_oz(text):
        return _Parsed("relative")
    start = classify_oz_start(text)
    if start is not None:
        return _Parsed("oz", start)
    heading = classify_labeled_heading(text)
    if heading is not None:
        return _Parsed("labeled", heading)
    return _Parsed("text")


def _numeric_key(oz: str) -> tuple[int, ...]:
    return tuple(int(part) for part in oz.split("."))


def _best_chain(candidates: list[tuple[tuple[int, ...], int]]) -> list[int]:
    """Indexes of the OZ that form the document's ascending numbering.

    Maximises the number of kept lines (combined lines weigh more than any number of plain
    ones) minus RESTART_PENALTY for every place where the order breaks. A stray "28 Wochen"
    inside a text would need two breaks and is dropped; a section whose numbering restarts keeps
    its lines because it pays only one.
    """
    size = len(candidates)
    if size > MAX_CHAIN_CANDIDATES:
        return list(range(size))
    score = [0] * size
    previous = [-1] * size
    for index, (key, weight) in enumerate(candidates):
        score[index] = weight
        for earlier in range(index):
            gain = score[earlier] + weight
            if candidates[earlier][0] > key:
                gain -= RESTART_PENALTY
            if gain > score[index]:
                score[index], previous[index] = gain, earlier
    # On a tie the later line wins: contract clauses come before the bill of quantities.
    last = max(range(size), key=lambda index: (score[index], index), default=-1)
    chain: list[int] = []
    while last != -1:
        chain.append(last)
        last = previous[last]
    return chain[::-1]


def _plan_roles(parsed: list[_Parsed]) -> dict[int, Role]:
    """Which OZ-shaped lines start an item and which start a heading, from the document's
    own numbering instead of the shape of a single line.

    * The item depth is learned from the lines that really end in a quantity line (the deepest
      plain OZ line since the previous quantity line: headings are shallower, numbers inside a
      text are too) and from the combined lines.
    * Plain OZ lines of an item depth form the item chain (see `_best_chain`); all others,
      like "28 Wochen" or "1.4301 mit ...", stay text.
    * A heading counts only if its number leads to the next item: the headings between two
      items must form a chain of prefixes ending at that item's number. Contract clauses and
      table-of-contents entries therefore stay text.
    """
    depth_counts: Counter[int] = Counter()
    span_depth = 0  # deepest plain OZ line since the previous quantity line
    for line in parsed:
        if line.kind == "combined":
            assert isinstance(line.payload, CombinedLine)
            depth_counts[len(line.payload.oz.split("."))] += 1
            span_depth = 0
        elif line.kind == "oz":
            assert isinstance(line.payload, OzStart)
            span_depth = max(span_depth, len(line.payload.oz.split(".")))
        elif line.kind == "quantity":
            if span_depth:
                depth_counts[span_depth] += 1
            span_depth = 0
        elif line.kind == "relative":
            span_depth = 0
    if not depth_counts:
        return {}
    dominant = max(depth_counts.values())
    needed = max(2 if dominant >= 4 else 1, ceil(ITEM_DEPTH_SHARE * dominant))
    item_depths = {depth for depth, count in depth_counts.items() if count >= needed}

    candidates: list[tuple[int, tuple[int, ...], int]] = []
    for index, line in enumerate(parsed):
        if line.kind == "combined":
            assert isinstance(line.payload, CombinedLine)
            candidates.append((index, _numeric_key(line.payload.oz), _COMBINED_WEIGHT))
        elif line.kind == "oz":
            assert isinstance(line.payload, OzStart)
            if len(line.payload.oz.split(".")) in item_depths:
                candidates.append((index, _numeric_key(line.payload.oz), 1))
    chain = _best_chain([(key, weight) for _index, key, weight in candidates])
    roles: dict[int, Role] = {candidates[position][0]: "item" for position in chain}

    # Headings can only stand between a closed item and the next item. What lies between an
    # item's OZ line and its quantity line is the item's text, even if a number in it would be a
    # prefix of the next OZ ("2 m³ inkl. ..." before 2.1.230).
    item_keys = {index: key for index, key, _weight in candidates}
    heading_candidates: list[tuple[int, tuple[int, ...]]] = []
    region_open = True
    for index, line in enumerate(parsed):
        if index in roles:
            expected = item_keys[index]
            for head_index, head_key in reversed(heading_candidates):
                if len(head_key) < len(expected) and expected[: len(head_key)] == head_key:
                    roles[head_index] = "heading"
                    expected = head_key
                else:
                    break
            heading_candidates = []
            region_open = line.kind == "combined"
        elif line.kind == "quantity":
            region_open = True
            heading_candidates = []
        elif region_open and line.kind in ("oz", "labeled"):
            assert isinstance(line.payload, OzStart)
            heading_candidates.append((index, _numeric_key(line.payload.oz)))
    return roles


class _Assembler:
    """Walks the lines once and cuts them into blocks and free text."""

    def __init__(self) -> None:
        self._counter = 0
        self.blocks: list[_Block] = []
        self.free_texts: list[_FreeText] = []
        self.unreadable: list[ImportIssue] = []
        self._current: _Block | None = None
        self._pending: list[PdfLine] = []
        self._swallowing = False
        self._seen_headings: set[str] = set()

    def _next_seq(self) -> int:
        self._counter += 1
        return self._counter

    def _close(self) -> None:
        block, self._current = self._current, None
        if block is None:
            return
        self.blocks.append(block)
        if block.quantity is None:
            self._seen_headings.add(block.first.text)

    def _flush_pending(self) -> None:
        if self._pending:
            self.free_texts.append(_FreeText(self._next_seq(), self._pending))
            self._pending = []

    def _open(self, block: _Block) -> None:
        self._close()
        self._flush_pending()
        self._swallowing = False
        block.seq = self._next_seq()
        self._current = block

    def _is_running_heading(self, line: PdfLine) -> bool:
        if line.line_no > PAGE_TOP_LINES:
            return False
        if line.text in self._seen_headings:
            return True
        current = self._current
        return (
            current is not None
            and current.kind == "oz"
            and current.quantity is None
            and not current.body
            and current.first.text == line.text
        )

    def _issue(self, line: PdfLine, message: str) -> None:
        self.unreadable.append(ImportIssue(page=line.page, line=line.line_no, message=message))

    def feed(self, line: PdfLine, parsed: _Parsed, role: Role | None) -> None:
        if parsed.kind == "combined":
            assert isinstance(parsed.payload, CombinedLine)
            self._open(_Block(0, "combined", parsed.payload.oz, line, "", quantity=parsed.payload))
            return
        if parsed.kind == "quantity":
            assert isinstance(parsed.payload, QuantityLine)
            if self._swallowing:
                return
            current = self._current
            if current is not None and current.kind == "oz" and current.quantity is None:
                current.quantity = parsed.payload
                self._close()
            else:
                self._issue(line, ORPHAN_QUANTITY_MESSAGE)
            return
        if parsed.kind == "relative":
            self._close()
            self._flush_pending()
            self._issue(line, RELATIVE_OZ_MESSAGE)
            self._swallowing = True
            return
        if isinstance(parsed.payload, OzStart):
            # A heading repeated at the top of a page is a running header, also inside the text of
            # an item that continues from the previous page.
            if role != "item" and self._is_running_heading(line):
                return
            if role is not None:
                self._open(_Block(0, "oz", parsed.payload.oz, line, parsed.payload.rest))
                return
        if self._swallowing:
            return
        if self._current is not None:
            self._current.body.append(line)
        else:
            self._pending.append(line)

    def finish(self) -> None:
        self._close()
        self._flush_pending()


def _key(oz: str) -> tuple[str, ...]:
    return oz_key(oz_parts(oz))


def _lines_text(lines: Sequence[PdfLine]) -> str:
    return "\n".join(line.text for line in lines)


def _item_marker(block: _Block) -> ItemType | None:
    for text in (block.rest, *(line.text for line in block.body)):
        marker = item_type_marker(text)
        if marker is not None:
            return marker
    return None


def _build_item(block: _Block, item_id: str, node_id: str | None) -> Item:
    quantity = block.quantity
    assert quantity is not None  # only blocks closed by a quantity are items
    if block.kind == "oz":
        short_text = single_line(block.rest)
        long_text = _lines_text(block.body)
    else:
        short_text = single_line(block.body[0].text) if block.body else ""
        long_text = _lines_text(block.body[1:])
    return Item(
        id=item_id,
        node_id=node_id,
        oz=block.oz,
        short_text=short_text,
        long_text=long_text,
        quantity=quantity.quantity,
        unit=quantity.unit,
        unit_price=quantity.unit_price,
        total_price=quantity.total_price,
        item_type=_item_marker(block) or ItemType.NORMAL,
        in_total=not quantity.only_unit_price,
        lump_sum=quantity.unit.casefold() in LUMP_SUM_UNITS,
        source_line=block.first.line_no,
        source_page=block.first.page,
        source_quote=single_line(block.first.text),
        quantity_text=quantity.quantity_text,
        unit_text=quantity.unit,
        unit_price_text=quantity.unit_price_text,
        total_price_text=quantity.total_price_text,
    )


def _representative(group: list[_Block]) -> _Block:
    """The heading that names a title: the last one with text under it, else the last one.

    A table-of-contents entry ("01 Titel Erdarbeiten 3") comes before the real heading and has
    no text under it, so it never wins; a running header repeats the real heading.
    """
    with_body = [block for block in group if block.body]
    return with_body[-1] if with_body else group[-1]


def _assemble(extracted: ExtractedPdf, assembler: _Assembler) -> BoQDocument:
    item_blocks = [block for block in assembler.blocks if block.quantity is not None]
    relative_lines = sum(
        1 for issue in assembler.unreadable if issue.message == RELATIVE_OZ_MESSAGE
    )
    if relative_lines > len(item_blocks):
        # Mostly unreadable: what was recognised are enumerations inside the text, not items.
        raise ImportError_(RELATIVE_LAYOUT_MESSAGE)
    if not item_blocks:
        raise ImportError_(NO_ITEMS_MESSAGE)
    candidates = [block for block in assembler.blocks if block.quantity is None]

    item_prefixes: set[tuple[str, ...]] = set()
    for block in item_blocks:
        key = _key(block.oz)
        item_prefixes.update(key[:length] for length in range(1, len(key)))

    groups: dict[tuple[str, ...], list[_Block]] = {}
    for block in candidates:
        groups.setdefault(_key(block.oz), []).append(block)
    title_groups = {key: group for key, group in groups.items() if key in item_prefixes}

    # Titles: one node per candidate OZ that is a strict prefix of at least one item OZ.
    node_ids: set[str] = set()
    ordered_titles = sorted(title_groups.items(), key=lambda entry: _representative(entry[1]).seq)
    node_by_key: dict[tuple[str, ...], BoQNode] = {}
    title_seqs: list[int] = []
    title_nodes: list[BoQNode] = []
    remarks: list[tuple[int, BoQNode | None, str]] = []
    for key, group in ordered_titles:
        rep = _representative(group)
        node = BoQNode(
            id=unique_id(f"pdf-t-{rep.oz}", node_ids),
            kind=NodeKind.TITLE,
            name=single_line(rep.rest),
            source_line=rep.first.line_no,
            source_page=rep.first.page,
            source_quote=single_line(rep.first.text),
        )
        node_by_key[key] = node
        title_nodes.append(node)
        title_seqs.append(rep.seq)
        if rep.body:
            remarks.append((rep.seq, node, _lines_text(rep.body)))
    for key, node in node_by_key.items():
        for length in range(len(key) - 1, 0, -1):
            parent = node_by_key.get(key[:length])
            if parent is not None:
                node.parent_id = parent.id
                node.kind = NodeKind.SUBTITLE
                break

    def innermost_title(seq: int) -> BoQNode | None:
        index = bisect_left(title_seqs, seq)
        return title_nodes[index - 1] if index > 0 else None

    first_item_seq = min(block.seq for block in item_blocks)
    warnings: list[ImportIssue] = []
    # Candidates that did not become a title: clauses, text blocks and items without a quantity.
    representatives = {id(_representative(group)) for group in title_groups.values()}
    for block in candidates:
        key = _key(block.oz)
        if id(block) in representatives:
            continue
        group = title_groups.get(key)
        if group is not None:
            rep = _representative(group)
            if not block.body and single_line(block.rest) == single_line(rep.rest):
                continue  # a repeated heading
        text = _lines_text([block.first, *block.body])
        remarks.append((block.seq, innermost_title(block.seq), text))
        if block.seq > first_item_seq:
            warnings.append(
                ImportIssue(
                    page=block.first.page,
                    line=block.first.line_no,
                    item_number=block.oz,
                    message=NOT_AN_ITEM_MESSAGE,
                )
            )
    for free in assembler.free_texts:
        remarks.append((free.seq, innermost_title(free.seq), _lines_text(free.lines)))

    document_remarks: list[str] = []
    for _seq, owner, text in sorted(remarks, key=lambda entry: entry[0]):
        (owner.preliminary_remarks if owner is not None else document_remarks).append(text)

    items: list[Item] = []
    item_ids: set[str] = set()
    untitled = 0
    for block in item_blocks:
        key = _key(block.oz)
        owner = next(
            (
                node_by_key[key[:length]]
                for length in range(len(key) - 1, 0, -1)
                if key[:length] in node_by_key
            ),
            None,
        )
        if owner is None:
            untitled += 1
        item_id = unique_id(f"pdf-{block.oz}", item_ids)
        if item_id != f"pdf-{block.oz}":
            warnings.append(
                ImportIssue(
                    page=block.first.page,
                    line=block.first.line_no,
                    item_number=block.oz,
                    message=DUPLICATE_OZ_MESSAGE,
                )
            )
        items.append(_build_item(block, item_id, owner.id if owner is not None else None))
    if untitled:
        noun = "Position" if untitled == 1 else "Positionen"
        warnings.append(ImportIssue(message=f"{untitled} {noun} ohne zugehörigen Titel."))

    unreadable = list(assembler.unreadable)
    unreadable.extend(
        ImportIssue(page=page, message=UNREADABLE_PAGE_MESSAGE)
        for page in extracted.unreadable_pages
    )
    unreadable.sort(key=lambda issue: (issue.page or 0, issue.line or 0))
    textless = [
        ImportIssue(page=page, message=TEXTLESS_PAGE_MESSAGE) for page in extracted.textless_pages
    ]
    warnings = [*textless, *warnings]

    log = build_import_log(title_nodes, items, unreadable, warnings)
    log.uncertain = True
    log.warnings.insert(0, ImportIssue(message=UNCERTAIN_WARNING))
    return BoQDocument(
        nodes=title_nodes,
        items=items,
        import_log=log,
        exchange_phase=None,
        source_format="pdf",
        preliminary_remarks=document_remarks,
        missing_fields=[],
    )


def parse_pdf(
    data: bytes, filename: str, fallback: PdfStructuringFallback | None = None
) -> BoQDocument:
    """A PDF with a text layer as a BoQDocument. The result is always marked uncertain.

    Raises ImportError_ (German message) for data that is no PDF, encrypted, damaged, a scan
    without text layer, or a PDF in which no item could be recognised. `fallback` is the
    reserved extension point for the language-model structuring of milestone 4.
    """
    if fallback is not None:
        raise NotImplementedError(FALLBACK_MESSAGE)
    extracted = extract_lines(data, protect=looks_like_boq_line)
    parsed = [_classify(line.text) for line in extracted.lines]
    roles = _plan_roles(parsed)
    assembler = _Assembler()
    for index, line in enumerate(extracted.lines):
        assembler.feed(line, parsed[index], roles.get(index))
    assembler.finish()
    document = _assemble(extracted, assembler)
    logger.info(
        "pdf_parsed pages=%d items=%d titles=%d unreadable=%d warnings=%d",
        extracted.page_count,
        len(document.items),
        len(document.nodes),
        len(document.import_log.unreadable),
        len(document.import_log.warnings),
    )
    return document
