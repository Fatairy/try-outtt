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
from decimal import Decimal
from functools import lru_cache

from lxml import etree

from ..schemas import (
    BoQDocument,
    BoQNode,
    ImportIssue,
    Item,
    ItemType,
    NodeKind,
)
from .common import build_import_log, shorten, single_line, unique_id
from .errors import ImportError_
from .numbers import parse_decimal

ACCEPTED_PHASES = ("81", "83", "84", "86")
# The GAEB hierarchy has a handful of levels; deeper nesting is treated as damaged input.
MAX_DEPTH = 24
# Files whose elements are spread over fewer lines have no meaningful line numbers.
MIN_LINES_FOR_LINE_REFERENCES = 10

_WHITESPACE = re.compile(r"\s+")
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
        return unique_id(base, self._node_ids)

    def unique_item_id(self, base: str) -> str:
        return unique_id(base, self._item_ids)

    def unreadable_issue(self, element: etree._Element, oz: str | None, message: str) -> None:
        self.unreadable.append(
            ImportIssue(line=self.line_of(element), item_number=oz, message=message)
        )

    def warning(self, element: etree._Element | None, message: str) -> None:
        line = self.line_of(element) if element is not None else None
        self.warnings.append(ImportIssue(line=line, message=message))


# Safe parser options for untrusted uploads: no entity expansion, no network, no huge trees.
_PARSER_OPTIONS = {
    "resolve_entities": False,
    "no_network": True,
    "huge_tree": False,
    "remove_comments": True,
}


def _is_importable(root: etree._Element | None) -> bool:
    """A recovered tree is worth importing if it has GAEB > Award > BoQ and at least one Item."""
    if root is None or _name(root) != "GAEB":
        return False
    if _child(_child(root, "Award"), "BoQ") is None:
        return False
    return any(_name(element) == "Item" for element in root.iter())


def _read_root(data: bytes, label: str) -> tuple[etree._Element | None, int | None]:
    """Root element and, if the XML is damaged but still usable, the line of the first error.

    A syntax error (typically a truncated file) is fatal only if nothing usable remains: lxml's
    recover mode then keeps everything before the damage, so the partial result stays visible.
    """
    try:
        return etree.fromstring(data, etree.XMLParser(**_PARSER_OPTIONS)), None
    except etree.LxmlError as error:
        line = getattr(error, "lineno", None) or 1
        fatal = ImportError_(
            f"{label} ist keine lesbare XML-Datei oder wurde abgeschnitten "
            f"(XML-Fehler in Zeile {line}). Bitte die GAEB-Datei erneut exportieren."
        )
        try:
            recovered = etree.fromstring(data, etree.XMLParser(recover=True, **_PARSER_OPTIONS))
        except etree.LxmlError:
            raise fatal from error
        if not _is_importable(recovered):
            raise fatal from error
        return recovered, line


def _damage_issue(context: _Context, error_line: int) -> ImportIssue:
    """Unreadable entry for a damaged or truncated file; marks the items that may be cut off.

    Truncation is only claimed when the error lies at or after the last item that was read
    (then that item is named); damage before the last item is mid-file damage, and without
    line references nothing is known about where the damage is.
    """
    items = context.items
    count = len(items)
    noun = "Position" if count == 1 else "Positionen"
    advice = "Bitte die GAEB-Datei erneut exportieren."
    if not context.line_references:
        if items:
            items[-1].possibly_incomplete = True
        return ImportIssue(
            message=(
                f"Die Datei ist beschädigt. Importiert wurden die lesbaren Teile ({count} {noun}); "
                f"Teile ab der Schadensstelle können fehlen oder unvollständig sein. {advice}"
            ),
        )
    last_line = items[-1].source_line if items else None
    if not items or (last_line is not None and error_line >= last_line):
        last = ""
        if items:
            items[-1].possibly_incomplete = True
            last = f"; die letzte Position (OZ {items[-1].oz}) kann unvollständig sein"
        return ImportIssue(
            line=error_line,
            message=(
                f"Die Datei ist ab Zeile {error_line} beschädigt oder abgeschnitten. "
                f"Importiert wurden nur die bis dahin lesbaren Teile ({count} {noun}){last}. "
                f"{advice}"
            ),
        )
    at_error = [
        item for item in items if item.source_line is not None and item.source_line <= error_line
    ]
    if at_error:
        max(at_error, key=lambda item: item.source_line or 0).possibly_incomplete = True
    return ImportIssue(
        line=error_line,
        message=(
            f"Die Datei ist ab Zeile {error_line} beschädigt. Importiert wurden die lesbaren "
            f"Teile ({count} {noun}); Teile ab dieser Stelle können fehlen oder unvollständig "
            f"sein. {advice}"
        ),
    )


def parse_gaeb_xml(data: bytes, filename: str) -> BoQDocument:
    """Read a GAEB DA XML file into the common data model.

    Raises ImportError_ (German message) only for fatal problems: not XML, root element
    other than GAEB, no BoQ, or a damaged file without any readable item. A damaged or
    truncated file with readable items is imported partially and the damage is added to
    the unreadable passages of the import log. Everything else is recorded in the import log.
    """
    label = f"Die Datei „{filename}“" if filename else "Die Datei"
    if not data or not data.strip():
        raise ImportError_(f"{label} ist leer.")
    root, error_line = _read_root(data, label)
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
    if error_line is not None:
        context.unreadable.append(_damage_issue(context, error_line))

    return BoQDocument(
        nodes=context.nodes,
        items=context.items,
        import_log=build_import_log(
            context.nodes, context.items, context.unreadable, context.warnings
        ),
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
            f"Die Austauschphase {shorten(phase)} gehört nicht zu X81, X83, X84, X86. "
            "Der Import wird trotzdem fortgesetzt.",
        )
    return phase


def _add_text(add_text: etree._Element) -> str:
    title = single_line(_rich_text(_child(add_text, "OutlineAddText")))
    detail = _rich_text(_child(add_text, "DetailAddText"))
    if title and detail and not detail.startswith(title):
        return f"{title}\n{detail}"
    return detail or title


def _remark_text(remark: etree._Element) -> str:
    complete = _path(remark, "Description", "CompleteText")
    detail = _detail_text(complete)
    if detail:
        return detail
    return single_line(_outline_text(complete))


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
    name = single_line(_rich_text(_child(category, "LblTx")))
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
        return parse_decimal(total.text or "")
    except ValueError:
        context.unreadable_issue(
            category, None, f"Die Titelsumme „{shorten(total.text or '')}“ ist keine gültige Zahl."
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
    short_text = single_line(_outline_text(complete))
    if not short_text and long_text:
        short_text = single_line(long_text.split("\n", 1)[0])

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
        return parse_decimal(raw), raw
    except ValueError:
        context.unreadable_issue(
            element, oz, f"{label} „{shorten(raw)}“ ist keine gültige Zahl und wird nicht verwendet."
        )
        return None, raw
