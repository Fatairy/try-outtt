"""R09: unit price (EP) zero, negative or an outlier against similar items.

An absent price is unknown, never zero: items without EP are skipped completely, so the
unpriced X83 files give no R09 findings. Outliers use the same definition of "similar" as R08,
restricted to items with an EP greater than zero.
"""

from decimal import ROUND_HALF_UP, Decimal

from ..formatting import decimal_de, money_de
from ..schemas import Severity
from .common import item_quote, make_finding
from .registry import register_rule
from .similarity import comparison_text, find_outliers

R09_FACTOR = Decimal(10)
# At least this many other similar items are needed before a unit price is judged.
R09_MIN_COMPARISON = 2


@register_rule("R09", requires=frozenset({"short_text"}))
def check_unit_prices(document):
    findings = []
    for item in document.items:
        if item.unit_price is None or item.unit_price > 0:
            continue
        findings.append(
            make_finding(
                document,
                check_id="R09",
                severity=Severity.HIGH,
                item_numbers=[item.oz],
                quote=item_quote(item),
                reasoning=(
                    f"Der Einheitspreis ist {money_de(item.unit_price)} und damit nicht größer "
                    "als null."
                ),
                items=[item],
            )
        )
    for outlier in find_outliers(
        document.items,
        lambda item: item.unit_price,
        factor=R09_FACTOR,
        min_comparison=R09_MIN_COMPARISON,
    ):
        item = outlier.item
        factor = outlier.factor.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        findings.append(
            make_finding(
                document,
                check_id="R09",
                severity=Severity.MEDIUM,
                item_numbers=[item.oz],
                quote=item_quote(item),
                reasoning=(
                    f"Der Einheitspreis {money_de(outlier.value)} weicht mit Faktor "
                    f"{decimal_de(factor)} vom Median {money_de(outlier.reference)} ähnlicher "
                    f"Positionen ab (Vergleich mit OZ {comparison_text(outlier.neighbours)}). "
                    "Bitte den Preisansatz prüfen."
                ),
                items=[item],
            )
        )
    return findings
