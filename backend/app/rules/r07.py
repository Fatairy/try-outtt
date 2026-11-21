"""R07: nearly identical text with a different unit or quantity (possible duplicate).

Only items with the same set of numbers in their text are compared (see similarity.py), so
positions that differ in a nominal size ("DN 100" / "DN 150") are never grouped. Items whose
texts are at least DUPLICATE_RATIO similar form a cluster (connected pairs, anywhere in the
BoQ). One finding is reported per cluster, not per pair: 20 repeats of one text would
otherwise give 190 findings for what is one question to the bidder.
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

# How many item numbers, units and quantities a reasoning names before it says "und k weitere".
MAX_NAMED_ITEMS = 10
MAX_NAMED_VALUES = 5


def _unit_key(item: Item) -> str:
    """Canonical unit, or the lower-cased raw spelling for units the unit table does not know."""
    return canonical_unit(item) or (item.unit or "").strip().casefold()


def _unit_label(item: Item) -> str:
    return (item.unit or "").strip() or "fehlt"


def _clusters(items: list[Item]) -> list[list[Item]]:
    """Groups (size >= 2, in the order of `items`) of items with nearly identical text."""
    texts = [normalize_text(f"{item.short_text} {item.long_text}") for item in items]
    parent = list(range(len(items)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for index, other_index in candidate_pairs(texts):
        if not texts[index] or not texts[other_index]:
            continue  # an item without any text has nothing to duplicate
        if text_ratio(texts[index], texts[other_index], DUPLICATE_RATIO):
            parent[find(other_index)] = find(index)
    members: dict[int, list[Item]] = {}
    for index, item in enumerate(items):
        members.setdefault(find(index), []).append(item)
    return [group for group in members.values() if len(group) >= 2]


def _distinct(values: list[str]) -> str:
    """Distinct values in order of appearance, at most MAX_NAMED_VALUES, joined with " / "."""
    distinct = list(dict.fromkeys(values))
    shown = " / ".join(distinct[:MAX_NAMED_VALUES])
    return f"{shown} / …" if len(distinct) > MAX_NAMED_VALUES else shown


def _item_numbers_text(group: list[Item]) -> str:
    named = ", ".join(item.oz for item in group[:MAX_NAMED_ITEMS])
    rest = len(group) - MAX_NAMED_ITEMS
    return f"{named} und {rest} weitere" if rest > 0 else named


@register_rule("R07", requires=frozenset({"short_text", "long_text"}))
def check_duplicates(document):
    position = {id(item): index for index, item in enumerate(document.items)}
    clusters: list[list[Item]] = []
    for bucket in similar_candidates(document.items).values():
        if len(bucket) >= 2:
            clusters.extend(_clusters(bucket))

    findings = []
    for group in sorted(clusters, key=lambda members: position[id(members[0])]):
        group = sorted(group, key=lambda item: position[id(item)])
        count = len(group)
        lead = f"{count} Positionen mit nahezu gleichem Text und abweichender"
        if len({_unit_key(item) for item in group}) > 1:
            severity = Severity.MEDIUM
            labels = _distinct([f"„{_unit_label(item)}“" for item in group])
            reason = f"{lead} Einheit ({labels}): OZ {_item_numbers_text(group)}."
        else:
            quantities = [item.quantity for item in group if item.quantity is not None]
            if len(set(quantities)) < 2:
                continue
            severity = Severity.LOW
            values = _distinct([decimal_de(quantity) for quantity in quantities])
            reason = (
                f"{lead} Menge ({values} {_unit_label(group[0])}): "
                f"OZ {_item_numbers_text(group)}."
            )
        findings.append(
            make_finding(
                document,
                check_id="R07",
                severity=severity,
                item_numbers=[item.oz for item in group],
                quote=item_quote(group[0]),
                reasoning=reason,
                items=group,
            )
        )
    return findings
