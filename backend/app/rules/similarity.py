"""Shared helpers for the comparison rules R07 (duplicates), R08 and R09 (outliers).

Plain text similarity alone is too coarse for a BoQ: positions that differ only in a nominal
size ("DN 65" against "DN 100") are 90 % identical as text but are different services. The
items are therefore bucketed by the set of numbers in their text first (`number_signature`);
only items inside the same bucket are compared by text. On the four supplied X83 files this
removed 92 false pairs (8209.003) and cut the comparison from 2.6 s to about 0.05 s.

No BoQ content is logged here.
"""

import re
from collections import defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from decimal import Decimal
from difflib import SequenceMatcher
from statistics import median

from ..schemas import Item
from .r02 import UNIT_ALIASES

# Same service text: R07 compares the complete text (Kurztext and Langtext).
DUPLICATE_RATIO = 0.95
# Comparable service for the outlier rules R08 and R09: the Kurztext must be this similar.
SIMILAR_SHORT_TEXT_RATIO = 0.9

# Buckets up to this size are compared pair by pair (exact). Larger buckets would cost
# quadratic time, so only neighbours in sorted order are compared (see `candidate_pairs`).
FULL_COMPARISON_LIMIT = 300
NEIGHBOURHOOD_WINDOW = 10

_WHITESPACE = re.compile(r"\s+")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def normalize_text(text: str) -> str:
    """Case-folded text with all whitespace runs collapsed to one blank."""
    return _WHITESPACE.sub(" ", text.casefold()).strip()


def canonical_unit(item: Item) -> str | None:
    """Canonical unit of the item (Std and h are both "h"); None if missing or unknown."""
    raw = (item.unit or "").strip().casefold()
    return UNIT_ALIASES.get(raw) if raw else None


def number_signature(text: str) -> tuple[str, ...]:
    """Sorted numbers occurring in the text, for example ("100", "16") for "Rohr DN 100 PN 16"."""
    return tuple(sorted(_NUMBER.findall(normalize_text(text))))


def text_ratio(first: str, second: str, threshold: float) -> bool:
    """True if the two (already normalised) texts are at least `threshold` similar.

    The cheap upper bounds (length, then character counts) run first, so most unrelated pairs
    never reach the expensive `ratio()`.
    """
    if first == second:
        return True
    total = len(first) + len(second)
    # Upper bound of the ratio from the lengths alone, without building a SequenceMatcher.
    if total == 0 or 2 * min(len(first), len(second)) < threshold * total:
        return False
    matcher = SequenceMatcher(None, first, second, autojunk=False)
    if matcher.quick_ratio() < threshold:
        return False
    return matcher.ratio() >= threshold


def similar_candidates(items: list[Item]) -> dict[tuple[str, ...], list[Item]]:
    """Items bucketed by the number signature of Kurztext and Langtext, in document order."""
    buckets: dict[tuple[str, ...], list[Item]] = defaultdict(list)
    for item in items:
        buckets[number_signature(f"{item.short_text} {item.long_text}")].append(item)
    return dict(buckets)


def candidate_pairs(texts: list[str]) -> Iterator[tuple[int, int]]:
    """Index pairs (first < second) worth comparing, in deterministic order.

    Up to FULL_COMPARISON_LIMIT texts every pair is returned. For larger groups the texts are
    sorted (once by the text, once by the reversed text) and each is paired with its next
    NEIGHBOURHOOD_WINDOW neighbours: near-duplicates differing at the end or at the start
    stay adjacent, and the cost stays linear instead of quadratic.
    """
    count = len(texts)
    if count <= FULL_COMPARISON_LIMIT:
        for first in range(count):
            for second in range(first + 1, count):
                yield first, second
        return
    pairs: set[tuple[int, int]] = set()
    for key in (lambda index: texts[index], lambda index: texts[index][::-1]):
        order = sorted(range(count), key=key)
        for position, first in enumerate(order):
            for second in order[position + 1 : position + 1 + NEIGHBOURHOOD_WINDOW]:
                pairs.add((first, second) if first < second else (second, first))
    yield from sorted(pairs)


def similar_neighbours(items: list[Item]) -> list[list[Item]]:
    """For each item the other items whose Kurztext is at least SIMILAR_SHORT_TEXT_RATIO similar.

    The result is parallel to `items`; neighbours are in the order of `items`. Items without
    a Kurztext have no neighbours. Callers pass items that already share a number bucket and
    a unit, so that only comparable positions are linked.
    """
    texts = [normalize_text(item.short_text) for item in items]
    neighbours: list[list[Item]] = [[] for _ in items]
    for first, second in candidate_pairs(texts):
        if not texts[first] or not texts[second]:
            continue
        if text_ratio(texts[first], texts[second], SIMILAR_SHORT_TEXT_RATIO):
            neighbours[first].append(items[second])
            neighbours[second].append(items[first])
    return neighbours


MAX_NAMED_COMPARISON_ITEMS = 5


@dataclass(frozen=True)
class Outlier:
    item: Item
    value: Decimal
    reference: Decimal  # median of the similar group including the item itself
    factor: Decimal  # how many times larger or smaller than the reference, at least 1
    neighbours: list[Item]  # the other similar items, in document order


def find_outliers(
    items: list[Item],
    value_of: Callable[[Item], Decimal | None],
    *,
    factor: Decimal,
    min_comparison: int,
) -> Iterator[Outlier]:
    """Items whose value is `factor` times larger or smaller than that of similar items.

    Similar items share the number bucket, the canonical unit and a Kurztext that is at least
    SIMILAR_SHORT_TEXT_RATIO alike. Items whose value is missing or not greater than zero, and
    items with a missing or unknown unit, neither get judged nor serve as comparison. An item
    is judged only with at least `min_comparison` other similar items. The reference is the
    median of the similar group including the item itself, so that one large outlier cannot
    make its normal neighbours look like outliers. All numbers are computed in code.
    """
    for bucket in similar_candidates(items).values():
        by_unit: dict[str, list[Item]] = defaultdict(list)
        for item in bucket:
            unit = canonical_unit(item)
            value = value_of(item)
            if unit is not None and value is not None and value > 0:
                by_unit[unit].append(item)
        for group in by_unit.values():
            if len(group) <= min_comparison:
                continue
            for item, neighbours in zip(group, similar_neighbours(group)):
                if len(neighbours) < min_comparison:
                    continue
                value = value_of(item)
                reference = median([value, *(value_of(other) for other in neighbours)])
                deviation = max(value / reference, reference / value)
                if deviation >= factor:
                    yield Outlier(item, value, reference, deviation, neighbours)


def comparison_text(neighbours: list[Item]) -> str:
    """OZs of the comparison items for a reasoning text, at most five named."""
    named = ", ".join(item.oz for item in neighbours[:MAX_NAMED_COMPARISON_ITEMS])
    rest = len(neighbours) - MAX_NAMED_COMPARISON_ITEMS
    return f"{named} und {rest} weitere" if rest > 0 else named
