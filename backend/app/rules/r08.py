"""R08: quantity outlier against similar items (factor 10 or more).

Similar means: same set of numbers in the text, same canonical unit, Kurztext at least 90 %
similar (see similarity.py). The reference value is the median of the quantities of the
similar group including the item itself; including the item keeps one large outlier from
making its normal neighbours look like outliers. The statistics are computed in code only.
"""

from decimal import ROUND_HALF_UP, Decimal

from ..formatting import decimal_de
from ..schemas import Severity
from .common import item_quote, make_finding
from .registry import register_rule
from .similarity import comparison_text, find_outliers

R08_FACTOR = Decimal(10)
# At least this many other similar items are needed before a quantity is judged.
R08_MIN_COMPARISON = 2


@register_rule("R08", requires=frozenset({"quantity", "short_text"}))
def check_quantity_outliers(document):
    findings = []
    for outlier in find_outliers(
        document.items,
        lambda item: item.quantity,
        factor=R08_FACTOR,
        min_comparison=R08_MIN_COMPARISON,
    ):
        item = outlier.item
        unit = (item.unit or "").strip()
        factor = outlier.factor.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        findings.append(
            make_finding(
                document,
                check_id="R08",
                severity=Severity.MEDIUM,
                item_numbers=[item.oz],
                quote=item_quote(item),
                reasoning=(
                    f"Die Menge {decimal_de(outlier.value)} {unit} weicht mit Faktor "
                    f"{decimal_de(factor)} vom Median {decimal_de(outlier.reference)} {unit} "
                    f"ähnlicher Positionen ab (Vergleich mit OZ "
                    f"{comparison_text(outlier.neighbours)}). Bitte den Mengenansatz prüfen."
                ),
                items=[item],
            )
        )
    return findings
