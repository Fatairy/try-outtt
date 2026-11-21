"""Namespace-independent reader for GAEB DA XML (X81, X83, X84, X86).

Every element is matched by its local name only, so the DA83/3.2 namespace, the older
200407 namespace and files without a namespace are read by the same code.

Element names were verified against the four supplied X83 files:
GAEB > Award > {DP, AddText, BoQ > {BoQInfo > BoQBkdn*, BoQBody}} and
BoQCtgy[@RNoPart,@ID] > {LblTx, BoQBody > (BoQCtgy | Itemlist > (Item | Remark))}.
UP, IT and Totals/Total do not occur in the supplied files; they are covered by synthetic
fixtures only.

No BoQ content is ever written to a log by this module.
"""

import re
from decimal import Decimal, InvalidOperation
from functools import lru_cache

from lxml import etree

from ..schemas import (
    BoQDocument,
    BoQNode,
    ImportIssue,
    ImportLog,
    Item,
    ItemType,
    NodeKind,
)
from .errors import ImportError_

ACCEPTED_PHASES = ("81", "83", "84", "86")
# The GAEB hierarchy has a handful of levels; deeper nesting is treated as damaged input.
MAX_DEPTH = 24
# Files whose elements are spread over fewer lines have no meaningful line numbers.
MIN_LINES_FOR_LINE_REFERENCES = 10

_WHITESPACE = re.compile(r"\s+")
_PLAIN_NUMBER = re.compile(r"^[+-]?\d+(?:[.,]\d+)?$")
_BLOCK_ELEMENTS = frozenset({"p", "div", "tr", "td", "th", "li", "table"})
# Bedarfspositionen: WithoutTotal stays out of the BoQ total, WithTotal is included.
_CONTINGENCY_MARKERS = frozenset({"WithoutTotal", "WithTotal"})
_EXCLUDED_FROM_TOTAL = "WithoutTotal"


@lru_cache(maxsize=1024)
def _local_name(tag: str) -> str:
    return etree.QName(tag).localname


def _name(element: etree._Element) -> str:
    tag = element.tag
    # Comments, processing instructions and entity references carry a callable tag.
    return _local_name(tag) if isinstance(tag, str) else ""


def _child(element: etree._Element | None, name: str) -> etree._Element | None:
    if element is None:
        return None
    for candidate in element:
        if _name(candidate) == name:
            return candidate
    return None


def _children(element: etree._Element | None, name: str) -> list[etree._Element]:
    if element is None:
        return []
    return [candidate for candidate in element if _name(candidate) == name]


def _path(element: etree._Element | None, *names: str) -> etree._Element | None:
    for name in names:
        element = _child(element, name)
    return element


def _rich_text(element: etree._Element | None) -> str:
    """Plain text of a GAEB rich-text element with one line break per p/br."""
    if element is None:
        return ""
    parts: list[str] = []

    def line_break() -> None:
        if parts and parts[-1] != "\n":
            parts.append("\n")

    def walk(node: etree._Element) -> None:
        if node.text:
            parts.append(_WHITESPACE.sub(" ", node.text))
        for child in node:
            name = _name(child)
            if name == "br":
                parts.append("\n")
            elif name in _BLOCK_ELEMENTS:
                line_break()
                walk(child)
                line_break()
            elif name:
                walk(child)
            if child.tail:
                parts.append(_WHITESPACE.sub(" ", child.tail))

    walk(element)
    lines = [line.strip() for line in "".join(parts).split("\n")]
    cleaned: list[str] = []
    for line in lines:
        if line or (cleaned and cleaned[-1]):
            cleaned.append(line)
    return "\n".join(cleaned).strip()


def _single_line(text: str) -> str:
    return " ".join(text.split())


def _parse_decimal(raw: str) -> Decimal:
    """Plain decimal numbers only; exponents, NaN and Infinity are rejected."""
    candidate = raw.strip()
    if not _PLAIN_NUMBER.match(candidate):
        raise ValueError("not a plain decimal number")
    try:
        return Decimal(candidate.replace(",", "."))
    except InvalidOperation as error:  # pragma: no cover - guarded by the pattern
        raise ValueError("not a decimal number") from error


def _shorten(raw: str, limit: int = 40) -> str:
    raw = _single_line(raw)
    return raw if len(raw) <= limit else raw[: limit - 1] + "…"


class _Context:
    def __init__(self, has_lot: bool, line_references: bool):
        self.has_lot = has_lot
        self.line_references = line_references
        self.nodes: list[BoQNode] = []
        self.items: list[Item] = []
        self.unreadable: list[ImportIssue] = []
        self.warnings: list[ImportIssue] = []
        self.document_remarks: list[str] = []
        self._node_ids: set[str] = set()
        self._item_ids: set[str] = set()

    def line_of(self, element: etree._Element) -> int | None:
        return element.sourceline if self.line_references else None

    def unique_node_id(self, base: str) -> str:
        return _unique(base, self._node_ids)

    def unique_item_id(self, base: str) -> str:
        return _unique(base, self._item_ids)

    def unreadable_issue(self, element: etree._Element, oz: str | None, message: str) -> None:
        self.unreadable.append(
            ImportIssue(line=self.line_of(element), item_number=oz, message=message)
        )

    def warning(self, element: etree._Element | None, message: str) -> None:
        line = self.line_of(element) if element is not None else None
        self.warnings.append(ImportIssue(line=line, message=message))


def _unique(base: str, used: set[str]) -> str:
    candidate = base
    counter = 1
    while candidate in used:
        counter += 1
        candidate = f"{base}#{counter}"
    used.add(candidate)
    return candidate


def parse_gaeb_xml(data: bytes, filename: str) -> BoQDocument:
    """Read a GAEB DA XML file into the common data model.

    Raises ImportError_ (German message) only for fatal problems: not XML, root element
    other than GAEB, or no BoQ. Everything else is recorded in the import log.
    """
    label = f"Die Datei „{filename}“" if filename else "Die Datei"
    if not data or not data.strip():
        raise ImportError_(f"{label} ist leer.")
    parser = etree.XMLParser(
        resolve_entities=False, no_network=True, huge_tree=False, remove_comments=True
    )
    try:
        root = etree.fromstring(data, parser)
    except etree.LxmlError as error:
        line = getattr(error, "lineno", None) or 1
        raise ImportError_(
            f"{label} ist keine lesbare XML-Datei oder wurde abgeschnitten "
            f"(XML-Fehler in Zeile {line}). Bitte die GAEB-Datei erneut exportieren."
        ) from error
    if root is None or _name(root) != "GAEB":
        raise ImportError_(
            f"{label} ist keine GAEB-DA-XML-Datei (Wurzelelement GAEB fehlt)."
        )
    award = _child(root, "Award")
    boq = _child(award, "BoQ")
    if boq is None:
        raise ImportError_(
            f"{label} enthält kein Leistungsverzeichnis (Element BoQ fehlt). "
            "Unterstützt werden die Austauschphasen X81, X83, X84 und X86."
        )

    boq_types = [
        (bkdn_type.text or "").strip()
        for bkdn in _children(_child(boq, "BoQInfo"), "BoQBkdn")
        if (bkdn_type := _child(bkdn, "Type")) is not None
    ]
    line_references = data.count(b"\n") >= MIN_LINES_FOR_LINE_REFERENCES
    context = _Context(has_lot="Lot" in boq_types, line_references=line_references)

    exchange_phase = _read_exchange_phase(award, context)
    document_remarks: list[str] = []
    for add_text in _children(award, "AddText"):
        text = _add_text(add_text)
        if text:
            document_remarks.append(text)

    body = _child(boq, "BoQBody")
    if body is None:
        context.warning(boq, "Das Leistungsverzeichnis enthält keinen Positionsteil (BoQBody).")
    else:
        _walk_body(body, None, [], 0, context)
    document_remarks.extend(context.document_remarks)

    return BoQDocument(
        nodes=context.nodes,
        items=context.items,
        import_log=_import_log(context),
        exchange_phase=exchange_phase,
        preliminary_remarks=document_remarks,
    )


def _read_exchange_phase(award: etree._Element | None, context: _Context) -> str | None:
    phase_element = _child(award, "DP")
    phase = (phase_element.text or "").strip() if phase_element is not None else ""
    if not phase:
        context.warning(None, "Die Austauschphase (DP) ist in der Datei nicht angegeben.")
        return None
    if phase not in ACCEPTED_PHASES:
        context.warning(
            phase_element,
            f"Die Austauschphase {_shorten(phase)} gehört nicht zu X81, X83, X84, X86. "
            "Der Import wird trotzdem fortgesetzt.",
        )
    return phase


def _add_text(add_text: etree._Element) -> str:
    title = _single_line(_rich_text(_child(add_text, "OutlineAddText")))
    detail = _rich_text(_child(add_text, "DetailAddText"))
    if title and detail and not detail.startswith(title):
        return f"{title}\n{detail}"
    return detail or title


def _remark_text(remark: etree._Element) -> str:
    complete = _path(remark, "Description", "CompleteText")
    detail = _detail_text(complete)
    if detail:
        return detail
    return _single_line(_outline_text(complete))


def _detail_text(complete: etree._Element | None) -> str:
    texts = [
        text
        for element in _children(_child(complete, "DetailTxt"), "Text")
        if (text := _rich_text(element))
    ]
    return "\n\n".join(texts)


def _outline_text(complete: etree._Element | None) -> str:
    outline = _path(complete, "OutlineText", "OutlTxt")
    texts = [
        text for element in _children(outline, "TextOutlTxt") if (text := _rich_text(element))
    ]
    return "\n".join(texts)


def _walk_body(
    body: etree._Element,
    parent: BoQNode | None,
    parts: list[str],
    depth: int,
    context: _Context,
) -> None:
    for element in body:
        name = _name(element)
        if name == "BoQCtgy":
            _walk_category(element, parent, parts, depth, context)
        elif name == "Itemlist":
            _walk_itemlist(element, parent, parts, context)
        elif name == "Remark":
            _add_remark(element, parent, context)


def _walk_category(
    category: etree._Element,
    parent: BoQNode | None,
    parts: list[str],
    depth: int,
    context: _Context,
) -> None:
    if depth >= MAX_DEPTH:
        context.warning(category, "Die Gliederung ist zu tief verschachtelt und wird gekürzt.")
        return
    number = (category.get("RNoPart") or "").strip()
    if not number:
        number = f"?{len(context.nodes) + 1}"
        context.warning(category, "Ein Titel hat keine Ordnungszahl (RNoPart).")
    path_parts = [*parts, number]
    if context.has_lot and depth == 0:
        kind = NodeKind.LOT
    elif depth == (1 if context.has_lot else 0):
        kind = NodeKind.TITLE
    else:
        kind = NodeKind.SUBTITLE
    name = _single_line(_rich_text(_child(category, "LblTx")))
    body = _child(category, "BoQBody")
    node = BoQNode(
        id=context.unique_node_id(".".join(path_parts)),
        parent_id=parent.id if parent is not None else None,
        kind=kind,
        name=name,
        total_price=_node_total(body, category, context),
        source_id=category.get("ID"),
        source_line=context.line_of(category),
        source_quote=name,
    )
    context.nodes.append(node)
    if body is not None:
        _walk_body(body, node, path_parts, depth + 1, context)


def _node_total(
    body: etree._Element | None, category: etree._Element, context: _Context
) -> Decimal | None:
    total = _path(body, "Totals", "Total")
    if total is None or not (total.text or "").strip():
        return None
    try:
        return _parse_decimal(total.text or "")
    except ValueError:
        context.unreadable_issue(
            category, None, f"Die Titelsumme „{_shorten(total.text or '')}“ ist keine gültige Zahl."
        )
        return None


def _walk_itemlist(
    itemlist: etree._Element,
    node: BoQNode | None,
    parts: list[str],
    context: _Context,
) -> None:
    for element in itemlist:
        name = _name(element)
        if name == "Item":
            try:
                item = _parse_item(element, node, parts, context)
            except Exception:  # noqa: BLE001 - one damaged item must not stop the import
                context.unreadable_issue(
                    element,
                    None,
                    f"Eine Position (ID {element.get('ID') or 'unbekannt'}) "
                    "konnte nicht gelesen werden.",
                )
                continue
            context.items.append(item)
        elif name == "Remark":
            _add_remark(element, node, context)


def _add_remark(remark: etree._Element, node: BoQNode | None, context: _Context) -> None:
    text = _remark_text(remark)
    if not text:
        return
    if node is None:
        context.document_remarks.append(text)
    else:
        node.preliminary_remarks.append(text)


def _parse_item(
    element: etree._Element,
    node: BoQNode | None,
    parts: list[str],
    context: _Context,
) -> Item:
    number = (element.get("RNoPart") or "").strip()
    if number:
        oz = ".".join([*parts, number])
    else:
        oz = f"?{len(context.items) + 1}"
        context.unreadable_issue(element, oz, "Die Position hat keine Ordnungszahl (RNoPart).")

    quantity, quantity_text = _read_number(element, "Qty", "Die Menge", oz, context)
    unit_price, unit_price_text = _read_number(element, "UP", "Der Einheitspreis", oz, context)
    total_price, total_price_text = _read_number(element, "IT", "Der Gesamtpreis", oz, context)

    unit_element = _child(element, "QU")
    unit = (unit_element.text or "").strip() if unit_element is not None else ""

    complete = _path(element, "Description", "CompleteText")
    long_text = _detail_text(complete)
    short_text = _single_line(_outline_text(complete))
    if not short_text and long_text:
        short_text = _single_line(long_text.split("\n", 1)[0])

    provision_element = _child(element, "Provis")
    provision = (provision_element.text or "").strip() if provision_element is not None else ""
    if provision in _CONTINGENCY_MARKERS:
        item_type = ItemType.CONTINGENCY
    elif _child(element, "ALNGroupNo") is not None or _child(element, "ALNSerNo") is not None:
        item_type = ItemType.ALTERNATIVE
    else:
        item_type = ItemType.NORMAL

    lump_sum_element = _child(element, "LumpSumItem")
    lump_sum = (
        lump_sum_element is not None
        and (lump_sum_element.text or "").strip().casefold() == "yes"
    )

    return Item(
        id=context.unique_item_id(oz),
        node_id=node.id if node is not None else None,
        oz=oz,
        short_text=short_text,
        long_text=long_text,
        quantity=quantity,
        unit=unit or None,
        unit_price=unit_price,
        total_price=total_price,
        item_type=item_type,
        in_total=provision != _EXCLUDED_FROM_TOTAL,
        lump_sum=lump_sum,
        source_id=element.get("ID"),
        source_line=context.line_of(element),
        source_quote=short_text,
        quantity_text=quantity_text,
        unit_price_text=unit_price_text,
        total_price_text=total_price_text,
    )


def _read_number(
    element: etree._Element, name: str, label: str, oz: str, context: _Context
) -> tuple[Decimal | None, str | None]:
    """Value of a numeric child element. Absent or empty stays unknown (None), never zero."""
    child = _child(element, name)
    raw = (child.text or "").strip() if child is not None else ""
    if not raw:
        return None, None
    try:
        return _parse_decimal(raw), raw
    except ValueError:
        context.unreadable_issue(
            element, oz, f"{label} „{_shorten(raw)}“ ist keine gültige Zahl und wird nicht verwendet."
        )
        return None, raw


def _import_log(context: _Context) -> ImportLog:
    counted = [item for item in context.items if item.in_total]
    priced = [item.total_price for item in counted if item.total_price is not None]
    if not priced:
        status = "unpriced"
        total_amount = None
    else:
        status = "priced" if len(priced) == len(counted) else "partial"
        total_amount = sum(priced, Decimal("0"))
    return ImportLog(
        title_count=len(context.nodes),
        item_count=len(context.items),
        total_amount=total_amount,
        total_status=status,
        unreadable=context.unreadable,
        warnings=context.warnings,
    )
