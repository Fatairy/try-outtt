"""Risk score 0-100 per item, aggregated per title and BoQ (F3.1, F3.2). Code only.

Parts (each 0..1), weighted; parts that cannot be computed are left out and the weights
renormalised. No part at all -> score None ("nicht bewertbar").
"""

from __future__ import annotations

from decimal import Decimal

from ..agents.contracts import ItemCard, ItemPrice, ItemView, RiskScore, SkimFinding, Specificity

WEIGHTS = {"gap": Decimal("0.4"), "findings": Decimal("0.3"), "specificity": Decimal("0.2"),
           "quantity_outlier": Decimal("0.1")}
GAP_FULL = Decimal("0.5")          # a gap of 50 % of the fair price counts as maximal
SEVERITY = {"high": Decimal("1"), "medium": Decimal("0.6"), "low": Decimal("0.3")}
SPECIFICITY = {Specificity.VAGUE: Decimal("1"), Specificity.PARTIAL: Decimal("0.5"), Specificity.SPECIFIC: Decimal("0")}
Q = Decimal("0.0001")


def _score(parts: dict[str, Decimal]) -> int | None:
    if not parts:
        return None
    total = sum(WEIGHTS[k] for k in parts)
    return int((Decimal(100) * sum(WEIGHTS[k] * v for k, v in parts.items()) / total).to_integral_value())


def score_items(
    items: list[ItemView],
    prices: dict[str, ItemPrice],
    cards: dict[str, ItemCard],
    findings: list[SkimFinding],
    rule_severity: dict[str, str],
) -> list[RiskScore]:
    active = [i for i in items if i.in_total]
    uploaded = all(i.uploaded_ep is not None and i.quantity is not None for i in active) and bool(active)
    values: dict[str, Decimal | None] = {}
    for item in active:
        if uploaded:
            values[item.item_id] = item.uploaded_ep * item.quantity  # type: ignore[operator]
        else:
            price = prices.get(item.item_id)
            values[item.item_id] = price.fair_gp if price else None
    total = sum((v for v in values.values() if v is not None), Decimal("0"))

    severity: dict[str, Decimal] = {k: SEVERITY.get(v, Decimal("0")) for k, v in rule_severity.items()}
    classes: dict[str, str] = {}
    for finding in findings:
        for item_id in finding.item_ids:
            severity[item_id] = max(severity.get(item_id, Decimal("0")), SEVERITY[finding.severity])
            if finding.change_order_class and item_id not in classes:
                classes[item_id] = finding.change_order_class

    scores = []
    for item in active:
        parts: dict[str, Decimal] = {"findings": severity.get(item.item_id, Decimal("0"))}
        price = prices.get(item.item_id)
        if price and price.fair_ep and price.low_ep is not None and price.high_ep is not None and price.fair_ep > 0:
            parts["gap"] = min(Decimal("1"), (price.high_ep - price.low_ep) / price.fair_ep / GAP_FULL).quantize(Q)
        card = cards.get(item.item_id)
        if card:
            parts["specificity"] = SPECIFICITY[card.specificity]
            parts["quantity_outlier"] = Decimal("1") if card.deviation else Decimal("0")
        value = values.get(item.item_id)
        scores.append(RiskScore(
            scope="item", ref_id=item.item_id, score=_score(parts), parts=parts,
            value_share=(value / total).quantize(Q) if value is not None and total > 0 else None,
            value_share_estimated=not uploaded, change_order_class=classes.get(item.item_id),
        ))
    return scores


def aggregate(scope: str, ref_id: str, members: list[RiskScore]) -> RiskScore:
    scored = [m for m in members if m.score is not None]
    if not scored:
        return RiskScore(scope=scope, ref_id=ref_id, score=None, parts={"items": Decimal(len(members))},
                         value_share=None, value_share_estimated=True)
    weights = [m.value_share for m in scored]
    if all(w is not None and w > 0 for w in weights):
        weighted = sum(Decimal(m.score) * m.value_share for m in scored) / sum(weights)  # type: ignore[misc]
    else:
        weighted = Decimal(sum(m.score for m in scored)) / len(scored)
    share = sum((m.value_share for m in members if m.value_share is not None), Decimal("0"))
    return RiskScore(
        scope=scope, ref_id=ref_id, score=int(weighted.to_integral_value()),
        parts={"items": Decimal(len(members)), "scored": Decimal(len(scored))},
        value_share=share.quantize(Q) if share else None,
        value_share_estimated=any(m.value_share_estimated for m in members),
    )
