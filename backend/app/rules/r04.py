from decimal import ROUND_HALF_UP, Decimal, localcontext

from ..formatting import money_de
from ..schemas import Severity
from .common import descendants, item_quote, make_finding
from .registry import register_rule

CENT = Decimal("0.01")


def _to_cents(compute) -> Decimal:
    # Extra precision so that very large imported numbers cannot raise InvalidOperation.
    with localcontext() as context:
        context.prec = 80
        return compute().quantize(CENT, rounding=ROUND_HALF_UP)


def rounded_product(quantity: Decimal, unit_price: Decimal) -> Decimal:
    return _to_cents(lambda: quantity * unit_price)


def rounded_sum(values: list[Decimal]) -> Decimal:
    return _to_cents(lambda: sum(values, Decimal("0")))


@register_rule("R04")
def check_totals(document):
    findings = []
    for item in document.items:
        if item.quantity is None or item.unit_price is None or item.total_price is None:
            continue
        expected = rounded_product(item.quantity, item.unit_price)
        if item.total_price == expected:
            continue
        findings.append(
            make_finding(
                document,
                check_id="R04",
                severity=Severity.HIGH,
                item_numbers=[item.oz],
                quote=item_quote(item),
                reasoning=(
                    f"Positions-GP {money_de(item.total_price)} weicht von Menge × EP "
                    f"({money_de(expected)} nach kaufmännischer Rundung) ab."
                ),
                items=[item],
            )
        )

    for node in document.nodes:
        if node.total_price is None:
            continue
        included_nodes = descendants(document, node.id)
        in_node = [item for item in document.items if item.node_id in included_nodes]
        # Bedarfspositionen ohne Gesamtbetrag (Provis=WithoutTotal) are not part of the sum;
        # those with Gesamtbetrag (Provis=WithTotal) are.
        items = [item for item in in_node if item.in_total]
        excluded = len(in_node) - len(items)
        if not items or any(item.total_price is None for item in items):
            continue
        expected = rounded_sum([item.total_price for item in items])
        if node.total_price == expected:
            continue
        note = (
            f" Bedarfspositionen ohne Gesamtbetrag ({excluded}) sind dabei nicht enthalten."
            if excluded
            else ""
        )
        findings.append(
            make_finding(
                document,
                check_id="R04",
                severity=Severity.HIGH,
                item_numbers=[item.oz for item in items],
                quote=node.source_quote or node.name or item_quote(items[0]),
                reasoning=(
                    f"Der ausgewiesene Titel-GP {money_de(node.total_price)} weicht von der "
                    f"Summe der Positions-GP ({money_de(expected)}) ab.{note}"
                ),
                items=items,
            )
        )
    return findings
