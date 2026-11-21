"""R07: nearly identical text with a different unit or quantity (possible duplicate).

Only items with the same set of numbers in their text are compared (see similarity.py), so
positions that differ in a nominal size ("DN 100" / "DN 150") are never pairs. One finding is
reported per pair, anywhere in the BoQ.
"""

from ..formatting import decimal_de
from ..schemas import Item, Severity
from .common import item_quote, make_finding
from .registry import register_rule
from .similarity import (
    DUPLICATE_RATIO,
    candidate_pairs,
    canonical_unit,
    normalize_text,
    similar_candidates,
    text_ratio,
)


def _unit_key(item: Item) -> str:
    """Canonical unit, or the lower-cased raw spelling for units the unit table does not know."""
    return canonical_unit(item) or (item.unit or "").strip().casefold()


def _unit_label(item: Item) -> str:
    return (item.unit or "").strip() or "fehlt"


@register_rule("R07")
def check_duplicates(document):
    findings = []
    for group in similar_candidates(document.items).values():
        if len(group) < 2:
            continue
        texts = [normalize_text(f"{item.short_text} {item.long_text}") for item in group]
        for index, other_index in candidate_pairs(texts):
            first, second = group[index], group[other_index]
            if not texts[index] or not texts[other_index]:
                continue  # an item without any text has nothing to duplicate
            if not text_ratio(texts[index], texts[other_index], DUPLICATE_RATIO):
                continue
            if _unit_key(first) != _unit_key(second):
                severity = Severity.MEDIUM
                reason = (
                    f"Nahezu gleicher Text wie OZ {second.oz} mit abweichender Einheit "
                    f"(„{_unit_label(first)}“ / „{_unit_label(second)}“)."
                )
            elif (
                first.quantity is not None
                and second.quantity is not None
                and first.quantity != second.quantity
            ):
                severity = Severity.LOW
                reason = (
                    f"Nahezu gleicher Text wie OZ {second.oz} mit abweichender Menge "
                    f"({decimal_de(first.quantity)} / {decimal_de(second.quantity)} "
                    f"{_unit_label(first)})."
                )
            else:
                continue
            findings.append(
                make_finding(
                    document,
                    check_id="R07",
                    severity=severity,
                    item_numbers=[first.oz, second.oz],
                    quote=item_quote(first),
                    reasoning=reason,
                    items=[first, second],
                )
            )
    return findings
