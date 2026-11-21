"""Shared builders for rule tests. Everything built here is synthetic test data."""

from decimal import Decimal

from app.rules import run_rules
from app.schemas import BoQDocument, BoQNode, Finding, ImportLog, Item, ItemType, NodeKind


def make_item(
    oz: str,
    *,
    node_id: str | None = "01",
    quantity: str | None = "1",
    unit: str | None = "m",
    unit_price: str | None = None,
    total_price: str | None = None,
    in_total: bool = True,
    item_type: ItemType = ItemType.NORMAL,
    item_id: str | None = None,
    short_text: str | None = None,
    long_text: str = "",
    lump_sum: bool = False,
) -> Item:
    return Item(
        id=item_id or f"{node_id}:{oz}:{quantity}:{unit}",
        node_id=node_id,
        oz=oz,
        short_text=short_text if short_text is not None else f"Kurztext {oz}",
        long_text=long_text,
        quantity=Decimal(quantity) if quantity is not None else None,
        unit=unit,
        unit_price=Decimal(unit_price) if unit_price is not None else None,
        total_price=Decimal(total_price) if total_price is not None else None,
        in_total=in_total,
        item_type=item_type,
        lump_sum=lump_sum,
    )


def make_document(
    items: list[Item], nodes: list[BoQNode] | None = None, **log: object
) -> BoQDocument:
    nodes = (
        nodes
        if nodes is not None
        else [BoQNode(id="01", kind=NodeKind.TITLE, name="Titel", source_quote="Titel")]
    )
    return BoQDocument(
        nodes=nodes,
        items=items,
        import_log=ImportLog(item_count=len(items), title_count=len(nodes), **log),
    )


def numbered_items(numbers: list[int], *, width: int = 4, node_id: str = "01") -> list[Item]:
    return [make_item(f"{node_id}.{number:0{width}d}", node_id=node_id) for number in numbers]


def run(document: BoQDocument, check_id: str) -> list[Finding]:
    return run_rules(document, {check_id})
