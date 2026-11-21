"""R10: lump sum (Pauschale) with a high share of the BoQ total (risk).

A lump sum is an item flagged <LumpSumItem>Yes</LumpSumItem>, or an item with quantity 1 and
the unit psch/pauschal. Quantity 1 with another unit (for example St) is no lump sum. The
share needs a trustworthy total, so the rule only runs when every counted item is priced.
The share is computed in code from the item total and the BoQ total.
"""

from decimal import ROUND_HALF_UP, Decimal

from ..formatting import decimal_de
from ..schemas import Category, Severity
from .common import item_quote, make_finding
from .registry import register_rule
from .similarity import canonical_unit

R10_SHARE_THRESHOLD_PERCENT = Decimal(5)
R10_HIGH_SHARE_PERCENT = Decimal(20)


@register_rule("R10", requires=frozenset({"quantity", "unit"}))
def check_lump_sums(document):
    log = document.import_log
    total = log.total_amount
    if log.total_status != "priced" or total is None or total <= 0:
        return []
    findings = []
    for item in document.items:
        # Items outside the total (Bedarfspositionen ohne Gesamtbetrag) have no share of it.
        if item.total_price is None or not item.in_total:
            continue
        is_lump_sum = item.lump_sum or (
            item.quantity == 1 and canonical_unit(item) == "pauschal"
        )
        if not is_lump_sum:
            continue
        share = item.total_price / total * 100
        if share < R10_SHARE_THRESHOLD_PERCENT:
            continue
        shown = decimal_de(share.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        findings.append(
            make_finding(
                document,
                check_id="R10",
                severity=Severity.HIGH if share >= R10_HIGH_SHARE_PERCENT else Severity.MEDIUM,
                item_numbers=[item.oz],
                quote=item_quote(item),
                reasoning=(
                    f"Pauschalposition mit {shown} % Wertanteil am LV-Gesamtbetrag. "
                    "Bitte Aufgliederung bzw. Mengenansatz anfragen."
                ),
                items=[item],
                category=Category.RISK,
            )
        )
    return findings
