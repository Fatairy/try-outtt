"""Helpers shared by all importers. Nothing here logs or stores BoQ content."""

from decimal import Decimal

from ..schemas import BoQNode, ImportIssue, ImportLog, Item


def single_line(text: str) -> str:
    return " ".join(text.split())


def shorten(raw: str, limit: int = 40) -> str:
    raw = single_line(raw)
    return raw if len(raw) <= limit else raw[: limit - 1] + "…"


def unique_id(base: str, used: set[str]) -> str:
    """`base`, or `base#2`, `base#3` ... if it is already taken. The result is added to `used`."""
    candidate = base
    counter = 1
    while candidate in used:
        counter += 1
        candidate = f"{base}#{counter}"
    used.add(candidate)
    return candidate


def build_import_log(
    nodes: list[BoQNode],
    items: list[Item],
    unreadable: list[ImportIssue],
    warnings: list[ImportIssue],
) -> ImportLog:
    """Counts and BoQ total. Absent prices stay unknown: no price at all means "unpriced"."""
    counted = [item for item in items if item.in_total]
    priced = [item.total_price for item in counted if item.total_price is not None]
    if not priced:
        status = "unpriced"
        total_amount = None
    else:
        status = "priced" if len(priced) == len(counted) else "partial"
        total_amount = sum(priced, Decimal("0"))
    return ImportLog(
        title_count=len(nodes),
        item_count=len(items),
        total_amount=total_amount,
        total_status=status,
        unreadable=unreadable,
        warnings=warnings,
    )
