"""Reader for GAEB 90 (fixed-width D83, D84, D86) files.

Layout verified against the five supplied Dxx files and the record table of "Das Freie GAEB
Buch" V3.9.1 (pp. 14-16): 80-character records, CRLF line endings, record kind in columns 1-2
and the record number (SATZNR) in columns 75-80, which equals the physical line number.
Line indices below are 0-based.

    00 header: phase [10:12], OZ mask "1122PPPPI" [62:71], edition "90" [71:73]
    08 currency [2:8]            10 Los: number [2:4], name [4:74] (not in the dataset)
    11 begin group: raw OZ [2:11], fallback name [16:74]   12 group name [2:74]
    20 begin note text           21 item: raw OZ [2:11], POSART1 [11], POSART2 [12],
                                 quantity [23:34] (3 decimals), unit [34:38]
    23 price: EP sign [11], cents [12:22], tenth-cent [22], GP sign [23], cents [24:36],
                                 quantity [37:48]
    24 sub-description           25 Kurztext [2:72]          26 Langtext [5:60]
    28 text complement           31 end group      32 group sum: sign [11], cents [12:24]
    33 end Los                   T0/T1/T9 contract text      99 total [2:14], count [69:74]
    01-04, 06, 07, 30, 41, 42 are ignored (no BoQ data we model).

The T block of the StBALV files comes before the header, so the header (00) is searched, not
assumed to be the first record. Encoding is cp850 or cp1252 (see `detect_encoding`).

This module is the single fixed-width reader of the repository; scripts import its primitives
instead of keeping a second copy. No BoQ content is ever written to a log by this module.
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import PurePosixPath

from ..formatting import money_de
from ..schemas import (
    BoQDocument,
    BoQNode,
    ImportIssue,
    Item,
    ItemType,
    MissingField,
    NodeKind,
)
from .common import build_import_log, shorten, single_line, unique_id
from .errors import ImportError_

RECORD_LENGTH = 80
# More damaged lines than this are summarised in one entry instead of one entry per line.
MAX_LINE_ISSUES = 100
CANDIDATE_ENCODINGS = ("cp850", "cp1252")
_GERMAN_LETTERS = frozenset("äöüÄÖÜß")
# Hierarchy levels are runs of digits, P is the item position, an optional I the item index.
_OZ_MASK = re.compile(r"^[1-9]*P+I?$")


def fixed_number(raw: str, scale: int) -> Decimal:
    """Signed integer field scaled by 10**-scale. Blank or malformed raises ValueError."""
    value = raw.strip()
    if not value or not re.fullmatch(r"[+-]?\d+", value):
        raise ValueError("Missing or malformed numeric fixed-width field")
    return Decimal(value).scaleb(-scale)


def unit_price(line: str) -> Decimal:
    """EP of a record 23: sign line[11], ten cent digits line[12:22], tenth-cent digit line[22]."""
    # A blank optional digit means zero; dropping it would change the scale.
    cents = line[12:22]
    tenth_cent = line[22:23]
    sign = line[11:12]
    if not cents.isdigit() or (tenth_cent != " " and not tenth_cent.isdigit()):
        raise ValueError("Malformed unit-price field")
    if sign not in (" ", "+", "-"):
        raise ValueError("Malformed unit-price sign")
    value = Decimal(cents).scaleb(-2) + Decimal(tenth_cent.strip() or "0").scaleb(-3)
    return -value if sign == "-" else value


def total_price(line: str) -> Decimal:
    """GP of a record 23: sign line[23], twelve cent digits line[24:36]."""
    sign = line[23:24]
    if sign not in (" ", "+", "-"):
        raise ValueError("Malformed total-price sign")
    value = fixed_number(line[24:36], 2)
    return -value if sign == "-" else value


def oz_parts(raw: str, mask: str) -> list[str]:
    """Segments of a raw OZ according to the header mask, e.g. "1122PPPPI".

    Only the first len(mask) characters of `raw` are used. Numeric segments lose leading zeros
    and blanks (" 8 1   1 " gives ["8", "1", "1"]), empty segments are dropped.
    """
    if not _OZ_MASK.match(mask):
        raise ValueError("Unsupported OZ mask")
    if len(raw) < len(mask):
        raise ValueError("Unsupported OZ width")
    result: list[str] = []
    offset = 0
    for match in re.finditer(r"(.)\1*", mask):
        width = len(match.group())
        token = raw[offset : offset + width].strip()
        offset += width
        if not token:
            continue
        result.append(str(int(token)) if token.isascii() and token.isdigit() else token)
    return result


def detect_encoding(data: bytes) -> str:
    """cp850 or cp1252, whichever decodes to more German letters (a tie goes to cp850).

    The five supplied files score 1585/11, 0/346, 165/0, 2633/1 and 1611/12 (cp850/cp1252);
    only the bid D84 is cp1252.
    """
    scores = {
        encoding: sum(1 for char in data.decode(encoding, errors="replace") if char in _GERMAN_LETTERS)
        for encoding in CANDIDATE_ENCODINGS
    }
    return "cp1252" if scores["cp1252"] > scores["cp850"] else "cp850"


# ---------------------------------------------------------------- reader

_KNOWN_KINDS = frozenset(
    "00 01 02 03 04 06 07 08 10 11 12 20 21 23 24 25 26 28 30 31 32 33 41 42 99 T0 T1 T9".split()
)
_EURO = frozenset({"EUR", "EURO"})
_POSART_NORMAL = frozenset({"N", "G", " "})


@dataclass(frozen=True)
class _Record:
    physical: int
    number: int | None  # SATZNR, None for a damaged line
    line: str


@dataclass
class _Sink:
    short: list[str] = field(default_factory=list)
    long: list[str] = field(default_factory=list)


@dataclass
class _Draft:
    item: Item
    raw_oz: str
    parts: list[str]
    group: BoQNode | None  # innermost open group when the record was read
    lot_id: str | None
    sum_key: str | None = None  # OZ of the first 32 record after the item
    main: _Sink = field(default_factory=_Sink)
    subs: list[_Sink] = field(default_factory=list)
    has_price: bool = False


def _split_records(text: str) -> tuple[list[_Record], int | None]:
    """Records of the file and the physical line of the first record-number gap, if any."""
    raw_lines = text.split("\n")
    while raw_lines and not raw_lines[-1].strip("\r\x1a "):
        raw_lines.pop()
    records: list[_Record] = []
    gap: int | None = None
    for physical, raw in enumerate(raw_lines, start=1):
        line = raw[:-1] if raw.endswith("\r") else raw
        number_field = line[74:80]
        if len(line) != RECORD_LENGTH or not (number_field.isascii() and number_field.isdigit()):
            records.append(_Record(physical, None, line))
            continue
        number = int(number_field)
        if gap is None and number != physical:
            gap = physical
        records.append(_Record(physical, number, line))
    return records, gap


def _noun(count: int) -> str:
    return "Position" if count == 1 else "Positionen"


class _Reader:
    def __init__(self, mask: str):
        self.mask = mask
        self.unreadable: list[ImportIssue] = []
        self.warnings: list[ImportIssue] = []
        self.damaged_lines = 0
        self.nodes: list[BoQNode] = []
        self.drafts: list[_Draft] = []
        self.document_remarks: list[str] = []
        self.sums: dict[str, tuple[list[str], Decimal, int]] = {}
        self.unknown_kinds: Counter[str] = Counter()
        self.has_item_record = False
        self.end_record: _Record | None = None
        self.currency_warning_done = False
        self._node_ids: set[str] = set()
        self._item_ids: set[str] = set()
        self._node_by_key: dict[str, BoQNode] = {}
        self._latest_by_raw: dict[str, _Draft] = {}
        self._stack: list[tuple[str, BoQNode]] = []
        self._lot: BoQNode | None = None
        self._header_node: BoQNode | None = None
        self._header_name_lines: list[str] = []
        self._active: _Draft | None = None
        self._sink: _Sink | None = None
        self._note: list[str] | None = None
        self._note_owner: BoQNode | None = None
        self._contract: list[str] = []
        self._since_last_sum: list[_Draft] = []
        self._handlers = {
            "08": self._on_currency,
            "10": self._on_lot,
            "11": self._on_group_begin,
            "12": self._on_group_label,
            "20": self._on_note_begin,
            "21": self._on_item,
            "23": self._on_price,
            "24": self._on_sub_description,
            "25": self._on_short_text,
            "26": self._on_long_text,
            "31": self._on_group_end,
            "32": self._on_sum,
            "33": self._on_lot_end,
            "T1": self._on_contract_text,
            "99": self._on_end,
        }

    # -- issues

    def issue(self, record: _Record, message: str, oz: str | None = None) -> None:
        self.unreadable.append(ImportIssue(line=record.number, item_number=oz, message=message))

    def warn(self, record: _Record | None, message: str, oz: str | None = None) -> None:
        line = record.number if record is not None else None
        self.warnings.append(ImportIssue(line=line, item_number=oz, message=message))

    def incomplete(self, draft: _Draft) -> None:
        draft.item.possibly_incomplete = True

    # -- helpers

    def oz_of(self, raw: str) -> tuple[list[str], str]:
        try:
            parts = oz_parts(raw, self.mask)
        except ValueError:
            parts = []
        return parts, ".".join(parts)

    def parent_node(self, parts: list[str]) -> BoQNode | None:
        for length in range(len(parts) - 1, 0, -1):
            node = self._node_by_key.get(".".join(parts[:length]))
            if node is not None:
                return node
        return None

    def distinct_oz_count(self) -> int:
        """Number of different raw OZ in the 21/23 records, the unit of the 99 record's count.

        A raw OZ read twice is one number (the second item gets the id `oz#2`). An item without
        a readable OZ is counted on its own: blank numbers are no duplicates of each other.
        """
        return len(
            {
                draft.raw_oz if draft.parts else f"?{index}"
                for index, draft in enumerate(self.drafts)
            }
        )

    def end_text(self) -> None:
        """A structural record ends the active item text, note or contract text."""
        if self._note is not None:
            text = "\n".join(self._note).strip("\n")
            if text.strip():
                owner = self._note_owner
                (owner.preliminary_remarks if owner is not None else self.document_remarks).append(
                    text
                )
            self._note = None
            self._note_owner = None
        self._active = None
        self._sink = None

    def flush_contract(self) -> None:
        text = "\n".join(self._contract).strip("\n")
        self._contract = []
        if text.strip():
            self.document_remarks.append(text)

    def start_note(self) -> None:
        self.end_text()
        self._note = []
        self._note_owner = self._stack[-1][1] if self._stack else None

    def activate(self, draft: _Draft) -> None:
        self.end_text()
        self._active = draft
        self._sink = draft.main

    # -- dispatch

    def read(self, records: list[_Record]) -> None:
        for record in records:
            if record.number is None:
                self.on_damaged(record)
                continue
            kind = record.line[:2]
            if kind not in ("T0", "T1"):
                self.flush_contract()
            if kind not in ("11", "12"):
                self._header_node = None
            if kind not in _KNOWN_KINDS:
                self.unknown_kinds[kind] += 1
                continue
            if kind in ("T0", "T9"):
                self.end_text()
                continue
            handler = self._handlers.get(kind)
            if handler is not None:
                handler(record)
        self.end_text()
        self.flush_contract()

    def on_damaged(self, record: _Record) -> None:
        self.damaged_lines += 1
        if self._active is not None:
            # The lost line may have belonged to the item that is currently being read.
            self.incomplete(self._active)
        if self.damaged_lines <= MAX_LINE_ISSUES:
            self.unreadable.append(
                ImportIssue(
                    line=record.physical,
                    message=(
                        f"Zeile {record.physical} ist beschädigt (nicht 80 Zeichen bzw. "
                        "Satznummer unlesbar) und wurde übersprungen."
                    ),
                )
            )

    # -- records

    def _on_currency(self, record: _Record) -> None:
        code = record.line[2:8].strip()
        if code and code.upper() not in _EURO and not self.currency_warning_done:
            self.currency_warning_done = True
            self.warn(
                record,
                f"Die Währung „{shorten(code, 10)}“ ist nicht Euro; "
                "Beträge werden ohne Umrechnung angezeigt.",
            )

    def _on_lot(self, record: _Record) -> None:
        self.end_text()
        number = record.line[2:4].strip() or str(len(self.nodes) + 1)
        name = single_line(record.line[4:74])
        node = BoQNode(
            id=unique_id(f"Los {number}", self._node_ids),
            kind=NodeKind.LOT,
            name=name,
            source_line=record.number,
            source_quote=name,
        )
        self.nodes.append(node)
        self._lot = node

    def _on_lot_end(self, record: _Record) -> None:
        self.end_text()
        self._lot = None

    def _on_group_begin(self, record: _Record) -> None:
        self.end_text()
        raw = record.line[2:11]
        parts, oz = self.oz_of(raw)
        if not parts:
            oz = f"?{len(self.nodes) + 1}"
            self.issue(record, "Ein Titel hat keine gültige Ordnungszahl.")
        parent = self.parent_node(parts) or self._lot
        name = single_line(record.line[16:74])
        node = BoQNode(
            id=unique_id(oz, self._node_ids),
            parent_id=parent.id if parent is not None else None,
            kind=NodeKind.TITLE if len(parts) <= 1 else NodeKind.SUBTITLE,
            name=name,
            source_line=record.number,
            source_quote=name,
        )
        self.nodes.append(node)
        self._node_by_key.setdefault(oz, node)
        self._stack.append((raw, node))
        self._header_node = node
        self._header_name_lines = []

    def _on_group_label(self, record: _Record) -> None:
        self.end_text()
        node = self._header_node
        if node is None:
            return
        self._header_name_lines.append(record.line[2:74].strip())
        name = single_line(" ".join(self._header_name_lines))
        if name:
            node.name = name
            node.source_quote = name

    def _on_group_end(self, record: _Record) -> None:
        self.end_text()
        raw = record.line[2:11]
        for index in range(len(self._stack) - 1, -1, -1):
            if self._stack[index][0] == raw:
                del self._stack[index:]
                return
        if self._stack:
            self._stack.pop()

    def _on_sum(self, record: _Record) -> None:
        self.end_text()
        raw = record.line[2:11]
        parts, oz = self.oz_of(raw)
        field_text = record.line[12:24]
        sign = record.line[11:12]
        if parts:
            # Without 11 records the sums following an item tell which group it belongs to.
            for draft in self._since_last_sum:
                draft.sum_key = oz
            self._since_last_sum = []
        if not parts or not field_text.strip():
            return
        try:
            if sign not in (" ", "+", "-"):
                raise ValueError("sign")
            value = fixed_number(field_text, 2)
        except ValueError:
            self.issue(record, "Die Titelsumme ist keine gültige Zahl.", oz)
            return
        self.sums[oz] = (parts, -value if sign == "-" else value, record.number or 0)

    def _on_note_begin(self, record: _Record) -> None:
        self.start_note()

    def _on_contract_text(self, record: _Record) -> None:
        self.end_text()
        self._contract.append(record.line[2:74].rstrip())

    def _new_draft(self, record: _Record, raw: str) -> _Draft:
        parts, oz = self.oz_of(raw)
        if not parts:
            oz = f"?{len(self.drafts) + 1}"
            self.issue(record, "Die Position hat keine gültige Ordnungszahl.", oz)
        item = Item(
            id=unique_id(oz, self._item_ids),
            oz=oz,
            source_line=record.number,
        )
        draft = _Draft(
            item=item,
            raw_oz=raw,
            parts=parts,
            group=self._stack[-1][1] if self._stack else None,
            lot_id=self._lot.id if self._lot else None,
        )
        self.drafts.append(draft)
        self._since_last_sum.append(draft)
        self._latest_by_raw[raw] = draft
        return draft

    def _number(
        self, record: _Record, draft: _Draft, text: str, scale: int, label: str
    ) -> Decimal | None:
        """Numeric field; blank stays unknown, a malformed value is reported and not used."""
        if not text.strip():
            return None
        try:
            return fixed_number(text, scale)
        except ValueError:
            self.issue(record, f"{label} ist keine gültige Zahl und wird nicht verwendet.", draft.item.oz)
            self.incomplete(draft)
            return None

    def _on_item(self, record: _Record) -> None:
        line = record.line
        self.has_item_record = True
        draft = self._new_draft(record, line[2:11])
        item = draft.item
        posart1, posart2 = line[11:12], line[12:13]
        for posart in (posart1, posart2):
            if posart not in _POSART_NORMAL and posart not in ("A", "E", "M"):
                self.warn(
                    record,
                    f"Die Positionsart „{posart}“ ist unbekannt; die Position wird als normale "
                    "Position behandelt.",
                    item.oz,
                )
        if posart2 in ("E", "M"):
            item.item_type = ItemType.CONTINGENCY
            item.in_total = posart2 == "M"
        elif posart1 == "A":
            item.item_type = ItemType.ALTERNATIVE
        quantity_field = line[23:34]
        item.quantity = self._number(record, draft, quantity_field, 3, "Die Menge")
        item.quantity_text = quantity_field.strip() or None
        item.unit = line[34:38].strip() or None
        item.unit_text = item.unit
        self.activate(draft)

    def _on_price(self, record: _Record) -> None:
        line = record.line
        raw = line[2:11]
        draft = self._latest_by_raw.get(raw)
        if draft is None:
            draft = self._new_draft(record, raw)
        item = draft.item
        if draft.has_price:
            self.warn(
                record,
                "Zu dieser Ordnungszahl gibt es mehr als einen Preissatz (23); "
                "der erste wird verwendet.",
                item.oz,
            )
            self.activate(draft)
            return
        draft.has_price = True
        unit_price_field = line[11:23]
        if unit_price_field.strip():
            try:
                item.unit_price = unit_price(line)
                item.unit_price_text = unit_price_field.strip()
            except ValueError:
                self.issue(
                    record, "Der Einheitspreis ist keine gültige Zahl und wird nicht verwendet.", item.oz
                )
                self.incomplete(draft)
        total_price_field = line[23:36]
        if total_price_field.strip():
            try:
                item.total_price = total_price(line)
                item.total_price_text = line[24:36].strip()
            except ValueError:
                self.issue(
                    record, "Der Gesamtpreis ist keine gültige Zahl und wird nicht verwendet.", item.oz
                )
                self.incomplete(draft)
        quantity = self._number(record, draft, line[37:48], 3, "Die Menge")
        if quantity is not None:
            if item.quantity is None:
                item.quantity = quantity
                item.quantity_text = line[37:48].strip()
            elif item.quantity != quantity:
                self.warn(
                    record,
                    "Die Menge im Preissatz (23) weicht von der Menge im Positionssatz (21) ab; "
                    "die Menge des Positionssatzes wird verwendet.",
                    item.oz,
                )
        self.activate(draft)

    def _on_sub_description(self, record: _Record) -> None:
        if self._active is None:
            return
        sub = _Sink()
        self._active.subs.append(sub)
        self._sink = sub

    def _on_short_text(self, record: _Record) -> None:
        text = record.line[2:72].rstrip()
        if self._note is not None:
            self._note.append(text)
            return
        if self._sink is None:
            # Text outside an item (for example after the records 41/42): a note of the group.
            self.start_note()
            self._note.append(text)  # type: ignore[union-attr]
            return
        self._sink.short.append(text)

    def _on_long_text(self, record: _Record) -> None:
        text = record.line[5:60].rstrip()
        if self._note is not None:
            self._note.append(text)
            return
        if self._sink is None:
            self.start_note()
            self._note.append(text)  # type: ignore[union-attr]
            return
        self._sink.long.append(text)

    def _on_end(self, record: _Record) -> None:
        self.end_text()
        self.end_record = record

    # -- result

    def finish_nodes(self) -> None:
        if not self._node_by_key and self.sums:
            # Without 11 records (bid files) the titles are known from the 32 sums only.
            def order(entry: tuple[list[str], Decimal, int]) -> tuple:
                return tuple(
                    (0, int(part), "") if part.isdigit() else (1, 0, part) for part in entry[0]
                )

            for oz, (parts, _value, line) in sorted(self.sums.items(), key=lambda e: order(e[1])):
                parent = self.parent_node(parts)
                node = BoQNode(
                    id=unique_id(oz, self._node_ids),
                    parent_id=parent.id if parent is not None else None,
                    kind=NodeKind.TITLE if len(parts) <= 1 else NodeKind.SUBTITLE,
                    source_line=line,
                )
                self.nodes.append(node)
                self._node_by_key.setdefault(oz, node)
        for oz, (_parts, value, _line) in self.sums.items():
            node = self._node_by_key.get(oz)
            if node is not None:
                node.total_price = value

    def finish_items(self) -> list[Item]:
        items: list[Item] = []
        for draft in self.drafts:
            item = draft.item
            short = single_line(" ".join(draft.main.short))
            long_text = "\n".join(draft.main.long).strip("\n")
            for sub in draft.subs:
                block = [
                    part
                    for part in (
                        single_line(" ".join(sub.short)),
                        "\n".join(sub.long).strip("\n"),
                    )
                    if part
                ]
                if block:
                    text = "\n".join(block)
                    long_text = f"{long_text}\n\n{text}" if long_text else text
            if not short and long_text:
                short = single_line(long_text.split("\n", 1)[0])
            item.short_text = short
            item.long_text = long_text
            item.source_quote = short
            # By OZ prefix first, then by the group that was open when the item was read, then
            # by the first sum record after it (an item may carry a free-form OZ).
            owner = (
                self.parent_node(draft.parts)
                or draft.group
                or self._node_by_key.get(draft.sum_key or "")
            )
            if owner is not None:
                item.node_id = owner.id
            else:
                item.node_id = draft.lot_id
            items.append(item)
        return items


def _extension_phase(filename: str) -> str | None:
    suffix = PurePosixPath(filename.replace("\\", "/")).suffix.lower()
    return suffix[2:] if re.fullmatch(r"\.d\d\d", suffix) else None


def parse_gaeb90(data: bytes, filename: str) -> BoQDocument:
    """Read a GAEB 90 file (D83, D84, D86) into the common data model.

    Raises ImportError_ (German message) only for fatal problems: empty file, XML content,
    no header record 00, an invalid OZ mask or no readable item or price record at all.
    Damaged lines, truncation and unreadable numbers are recorded in the import log and the
    readable parts stay visible; an absent price stays unknown, never zero.
    """
    label = f"Die Datei „{filename}“" if filename else "Die Datei"
    if not data or not data.strip():
        raise ImportError_(f"{label} ist leer.")
    not_gaeb90 = f"{label} ist keine GAEB-90-Datei (Kopfsatz 00 fehlt)."
    if data.lstrip(b"\xef\xbb\xbf \t\r\n")[:1] == b"<":
        raise ImportError_(f"{not_gaeb90} Bitte als .x83/.x84/.x86 hochladen.")

    text = data.decode(detect_encoding(data), errors="replace")
    records, gap = _split_records(text)
    header = next((rec for rec in records if rec.number is not None and rec.line[:2] == "00"), None)
    if header is None:
        raise ImportError_(not_gaeb90)
    mask = header.line[62:71].rstrip()
    try:
        oz_parts(" " * len(mask), mask)
    except ValueError as error:
        raise ImportError_(
            f"{label} hat eine ungültige Ordnungszahl-Maske im Kopfsatz "
            f"(„{shorten(mask, 12)}“) und kann nicht gelesen werden."
        ) from error

    reader = _Reader(mask)
    reader.read(records)
    if not reader.drafts:
        raise ImportError_(f"{label} enthält keine lesbaren Positionen (Satzart 21 oder 23).")

    phase = header.line[10:12].strip()
    exchange_phase = phase if phase.isascii() and phase.isdigit() else None
    _check_header(reader, header, exchange_phase, filename)
    if gap is not None:
        reader.warn(
            None,
            f"Satznummern sind ab Zeile {gap} nicht fortlaufend; Zeilen können fehlen.",
        )
    if reader.damaged_lines > MAX_LINE_ISSUES:
        reader.unreadable.append(
            ImportIssue(
                message=(
                    f"Insgesamt {reader.damaged_lines} Zeilen sind beschädigt; "
                    f"nur die ersten {MAX_LINE_ISSUES} sind einzeln aufgeführt."
                )
            )
        )
    if reader.unknown_kinds:
        listing = ", ".join(f"{kind} ({count}×)" for kind, count in sorted(reader.unknown_kinds.items()))
        reader.warn(None, f"Unbekannte Satzarten wurden ignoriert: {listing}.")

    reader.finish_nodes()
    items = reader.finish_items()
    missing = _missing_fields(reader, exchange_phase)

    if reader.end_record is None:
        last = items[-1]
        last.possibly_incomplete = True
        count = len(items)
        reader.unreadable.append(
            ImportIssue(
                message=(
                    "Die Datei endet ohne Abschlusssatz (99) und ist vermutlich abgeschnitten. "
                    f"Importiert wurden die lesbaren Teile ({count} {_noun(count)}); "
                    f"die letzte Position (OZ {last.oz}) kann unvollständig sein. "
                    "Bitte die Datei erneut exportieren."
                )
            )
        )

    log = build_import_log(reader.nodes, items, reader.unreadable, reader.warnings)
    if reader.end_record is not None:
        _check_end_record(log, reader.end_record, reader.distinct_oz_count())
    return BoQDocument(
        nodes=reader.nodes,
        items=items,
        import_log=log,
        exchange_phase=exchange_phase,
        source_format="gaeb90",
        preliminary_remarks=reader.document_remarks,
        missing_fields=missing,
    )


def _check_header(
    reader: _Reader, header: _Record, exchange_phase: str | None, filename: str
) -> None:
    edition = header.line[71:73].strip()
    if edition != "90":
        shown = shorten(edition, 6) if edition else "unbekannt"
        reader.warn(
            header,
            f"Die Datei meldet die Ausgabe „{shown}“ statt GAEB 90; "
            "der Import wird trotzdem versucht.",
        )
    if exchange_phase is None:
        reader.warn(header, "Die Austauschphase ist im Kopfsatz nicht angegeben.")
        return
    from_name = _extension_phase(filename)
    if from_name is not None and from_name != exchange_phase:
        reader.warn(
            header,
            f"Die Austauschphase im Kopfsatz (D{exchange_phase}) passt nicht zur "
            f"Dateiendung (.d{from_name}).",
        )


def _missing_fields(reader: _Reader, exchange_phase: str | None) -> list[MissingField]:
    """Fields the file does not carry: bid files (D84) have no texts, price-only files no 21."""
    missing: set[str] = set()
    if exchange_phase == "84":
        missing |= {"short_text", "long_text"}
        reader.warn(
            None,
            "Angebotsabgabe (D84): Kurztext und Langtext werden in dieser Phase nicht "
            "übertragen und sind in der Datei nicht enthalten.",
        )
    if not reader.has_item_record:
        missing |= {"quantity", "unit"}
        reader.warn(
            None,
            "Die Datei enthält keine Positionssätze (21), nur Preissätze (23): "
            "Mengen und Einheiten sind nicht enthalten.",
        )
    order: tuple[MissingField, ...] = ("quantity", "unit", "short_text", "long_text")
    return [name for name in order if name in missing]


def _check_end_record(log, record: _Record, distinct_oz_count: int) -> None:
    line = record.line
    total_field, count_field = line[2:14], line[69:74]
    if total_field.isascii() and total_field.isdigit() and int(total_field) != 0:
        declared = Decimal(total_field).scaleb(-2)
        if log.total_status == "priced" and log.total_amount != declared:
            log.warnings.append(
                ImportIssue(
                    line=record.number,
                    message=(
                        f"Die Gesamtsumme im Abschlusssatz (99) beträgt {money_de(declared)}, "
                        f"die Summe der eingelesenen Positionen {money_de(log.total_amount)}."
                    ),
                )
            )
    if (
        count_field.isascii()
        and count_field.isdigit()
        and int(count_field) != distinct_oz_count
    ):
        log.warnings.append(
            ImportIssue(
                line=record.number,
                message=(
                    f"Der Abschlusssatz (99) nennt {int(count_field)} Positionen, "
                    f"eingelesen wurden {distinct_oz_count} verschiedene Nummern."
                ),
            )
        )
