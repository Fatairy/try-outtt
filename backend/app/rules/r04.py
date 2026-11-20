from decimal import Decimal, ROUND_HALF_UP

from ..formatting import money_de
from ..schemas import Severity
from .common import descendants, item_quote, make_finding
from .registry import register_rule

CENT = Decimal("0.01")


def rounded(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


@register_rule("R04")
def check_totals(document):
    findings = []
    for item in document.items:
        if item.quantity is None or item.unit_price is None or item.total_price is None:
            continue
        expected = rounded(item.quantity * item.unit_price)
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
        items = [item for item in document.items if item.node_id in included_nodes]
        if not items or any(item.total_price is None for item in items):
            continue
        expected = rounded(sum((item.total_price for item in items), Decimal("0")))
        if node.total_price == expected:
            continue
        first = items[0]
        findings.append(
            make_finding(
                document,
                check_id="R04",
                severity=Severity.HIGH,
                item_numbers=[item.oz for item in items],
                quote=node.source_quote or node.name or item_quote(first),
                reasoning=(
                    f"Der ausgewiesene Titel-GP {money_de(node.total_price)} weicht von der "
                    f"Summe der Positions-GP ({money_de(expected)}) ab."
                ),
                items=items,
            )
        )
    return findings
