"""Comparison prices from earlier projects: installed selling-rate benchmarks (Person B).

Plan section 5.5: comparable completed-work selling rates give a separate market reference.
They are used directly (no extra margin, no cost recipe) and never enter the calculated bid.

Matching gates for one BoQ item against the catalogue's installed_selling_rate rows:
  - row has a text, a price and a unit, and passed extraction checks (source status "ready");
  - same canonical unit (R02 aliases);
  - same set of numbers in the text (DN 63 never matches DN 110, as in R07);
  - token Jaccard similarity >= MIN_SIMILARITY with at least MIN_SHARED tokens in common.
Same-project protection: a source project whose texts reappear verbatim in a large share of the
uploaded BoQ is treated as the same project and excluded (no copying its own bid back in).
Price dates of these rows are unknown, so nothing is escalated.
"""

from __future__ import annotations

import re
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from ..rules.r02 import UNIT_ALIASES
from ..rules.similarity import normalize_text, number_signature
from ..schemas import Item
from . import catalogue

MIN_SIMILARITY = 0.6
MIN_SHARED = 2
SAME_PROJECT_SHARE = 0.2
MAX_EVIDENCE = 5
_TOKEN = re.compile(r"[a-zäöüß]{3,}")


def _unit(raw: str | None) -> str | None:
    value = (raw or "").strip().casefold()
    return UNIT_ALIASES.get(value) if value else None


def _tokens(text: str) -> frozenset[str]:
    return frozenset(_TOKEN.findall(normalize_text(text)))


@dataclass(frozen=True)
class BenchmarkRow:
    observation_id: str
    source_id: str
    locator: str | None
    text: str
    unit: str
    price: Decimal
    status: str


@dataclass
class BenchmarkMatch:
    """Matched comparison rows for one item, ordered by similarity (best first)."""

    rows: list[BenchmarkRow]
    similarities: list[float]

    @property
    def projects(self) -> int:
        return len({row.source_id for row in self.rows})

    def to_json(self) -> dict:
        return {
            "rows": [
                {**row.__dict__, "price": str(row.price)} for row in self.rows
            ],
            "similarities": self.similarities,
        }

    @classmethod
    def from_json(cls, data: dict) -> "BenchmarkMatch":
        rows = [BenchmarkRow(**{**row, "price": Decimal(row["price"])}) for row in data["rows"]]
        return cls(rows=rows, similarities=list(data["similarities"]))


@dataclass
class BenchmarkResult:
    matches: dict[str, BenchmarkMatch] = field(default_factory=dict)
    #: (source_id, German reason, share of uploaded items with verbatim text from that source)
    excluded_sources: list[tuple[str, str, float]] = field(default_factory=list)
    pool_size: int = 0


def load_pool() -> tuple[list[BenchmarkRow], dict[str, set[str]]]:
    """Usable rows and, for the same-project check, all row texts per source (any status)."""
    catalogue.init_catalogue()
    pool: list[BenchmarkRow] = []
    texts: dict[str, set[str]] = defaultdict(set)
    with catalogue.connect() as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            "SELECT observation_id, source_id, locator, specification, unit, price, review_status, "
            "source_review_status FROM price_observation WHERE cost_basis = 'installed_selling_rate'"
        ).fetchall()
    for row in rows:
        text = (row["specification"] or "").strip()
        if text:
            texts[row["source_id"]].add(normalize_text(text))
        status = (row["source_review_status"] or row["review_status"] or "").strip()
        unit = _unit(row["unit"])
        if not text or row["price"] in (None, "") or unit is None or status != "ready":
            continue
        try:
            price = Decimal(str(row["price"]))
        except ArithmeticError:
            continue
        if not price.is_finite() or price < 0:
            continue
        pool.append(BenchmarkRow(row["observation_id"], row["source_id"], row["locator"], text, unit, price, status))
    return pool, texts


def match_items(items: list[Item], pool: list[BenchmarkRow], texts: dict[str, set[str]]) -> BenchmarkResult:
    result = BenchmarkResult(pool_size=len(pool))
    upload_texts = [normalize_text(item.short_text) for item in items if item.short_text.strip()]
    excluded: set[str] = set()
    if upload_texts:
        for source_id, source_texts in texts.items():
            share = sum(1 for text in upload_texts if text in source_texts) / len(upload_texts)
            if share >= SAME_PROJECT_SHARE:
                excluded.add(source_id)
                result.excluded_sources.append(
                    (source_id, "Gleiches Projekt (Texte stimmen überwiegend wörtlich überein)", round(share, 3))
                )

    buckets: dict[tuple[str, tuple[str, ...]], list[tuple[BenchmarkRow, frozenset[str]]]] = defaultdict(list)
    for row in pool:
        if row.source_id not in excluded:
            buckets[(row.unit, number_signature(row.text))].append((row, _tokens(row.text)))

    for item in items:
        if not item.in_total or not item.short_text.strip():
            continue
        unit = _unit(item.unit)
        if unit is None:
            continue
        candidates = buckets.get((unit, number_signature(item.short_text)))
        if not candidates:
            continue
        mine = _tokens(item.short_text)
        scored = []
        for row, tokens in candidates:
            shared = len(mine & tokens)
            if shared < MIN_SHARED:
                continue
            similarity = shared / len(mine | tokens)
            if similarity >= MIN_SIMILARITY:
                scored.append((similarity, row))
        if scored:
            scored.sort(key=lambda pair: (-pair[0], pair[1].observation_id))
            result.matches[item.id] = BenchmarkMatch(
                rows=[row for _, row in scored], similarities=[round(s, 3) for s, _ in scored]
            )
    return result
