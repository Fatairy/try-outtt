from decimal import Decimal

from ..formatting import decimal_de
from ..schemas import Severity
from .common import item_quote, make_finding
from .registry import register_rule


@register_rule("R01", requires=frozenset({"quantity"}))
def check_quantity(document):
    findings = []
    for item in document.items:
        if item.quantity is not None and item.quantity > 0:
            continue
        if item.quantity is None:
            reason = "Die Menge fehlt. Ohne Menge ist die Position nicht belastbar kalkulierbar."
        else:
            reason = (
                f"Die Menge ist {decimal_de(item.quantity)} und damit nicht größer als null. "
                "Bitte die Menge klären."
            )
        findings.append(
            make_finding(
                document,
                check_id="R01",
                severity=Severity.HIGH,
                item_numbers=[item.oz],
                quote=item_quote(item),
                reasoning=reason,
                items=[item],
            )
        )
    return findings
