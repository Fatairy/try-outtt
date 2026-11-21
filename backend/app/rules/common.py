import hashlib
from decimal import Decimal, ROUND_HALF_UP

from ..schemas import Action, BoQDocument, Category, Finding, Item, Severity


def item_quote(item: Item) -> str:
    return item.short_text or item.long_text or item.oz


def make_finding(
    document: BoQDocument,
    *,
    check_id: str,
    severity: Severity,
    item_numbers: list[str],
    quote: str,
    reasoning: str,
    items: list[Item] | None = None,
    action: Action = Action.BIDDER_QUESTION,
    category: Category = Category.ERROR,
) -> Finding:
    items = items or []
    identity = "|".join([check_id, *item_numbers, quote, reasoning, *[item.id for item in items]])
    finding_id = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]
    total = document.import_log.total_amount
    value_share = None
    # A share of a partial or unknown total would be misleading, so it is only set when priced.
    if document.import_log.total_status == "priced" and total is not None and total > 0 and items:
        item_total = sum(
            (item.total_price for item in items if item.total_price is not None),
            Decimal("0"),
        )
        value_share = (item_total / total * 100).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    return Finding(
        id=finding_id,
        check_id=check_id,
        category=category,
        severity=severity,
        item_numbers=item_numbers,
        item_ids=[item.id for item in items],
        quote=quote or item_numbers[0],
        reasoning=reasoning,
        value_share=value_share,
        action=action,
        confidence=None,
    )


def descendants(document: BoQDocument, node_id: str) -> set[str]:
    children: dict[str | None, list[str]] = {}
    for node in document.nodes:
        children.setdefault(node.parent_id, []).append(node.id)
    result: set[str] = set()
    pending = [node_id]
    while pending:
        current = pending.pop()
        result.add(current)
        pending.extend(children.get(current, []))
    return result
