"""Comparison prices from earlier projects: installed selling-rate benchmarks (Person B).

Plan section 5.5: comparable completed-work selling rates give a separate market reference.
They are used directly (no extra margin, no cost recipe) and never enter the calculated bid.

Matching gates for one BoQ item against the catalogue's installed_selling_rate rows:
  - row has a text, a price and a unit, and passed extraction checks (source status "ready");
  - same canonical unit (R02 aliases);
  - same set of numbers in the text (DN 63 never matches DN 110, as in R07);
  - text similarity >= MIN_SIMILARITY, tolerant of different namings for the same item:
    umlauts folded, filler words dropped, common abbreviations expanded (Ltg -> leitung),
    light stemming, compound-aware word matching (Asphalt ~ Asphaltbelag,
    Baustelleneinrichtung ~ Baustelle einrichten) blended with letter-trigram overlap.
    Calibrated so that different head nouns stay apart (Sanitaercontainer != Buerocontainer,
    Kabelschutzrohr != Kanalrohr, Asphalt schneiden != Beton schneiden).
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
from ..rules.similarity import normalize_text
from ..schemas import Item
from . import catalogue

MIN_SIMILARITY = 0.65
SAME_PROJECT_SHARE = 0.2
MAX_EVIDENCE = 5
_WORD = re.compile(r"[a-z]+")
_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
ABBREVIATIONS = {
    "ltg": "leitung", "ltgn": "leitungen", "anschl": "anschluss", "einr": "einrichtung",
    "entsorgungseinr": "entsorgungseinrichtung", "vorh": "vorhanden", "verl": "verlegen",
    "herst": "herstellen", "abbr": "abbrechen", "stk": "stueck", "bauw": "bauwasser", "bet": "beton",
    "kanalr": "kanalrohr", "sw": "schmutzwasser", "rw": "regenwasser", "mw": "mischwasser", "tw": "trinkwasser",
}
STOPWORDS = {
    "und", "oder", "inkl", "inklusive", "einschl", "einschliesslich", "mit", "ohne", "fuer", "von", "bis",
    "der", "die", "das", "des", "dem", "den", "ein", "eine", "einer", "gem", "gemaess", "nach", "als", "auf",
    "aus", "zum", "zur", "im", "in", "an", "am", "ca", "sowie", "je", "pro", "alle", "aller", "liefern", "lieferung",
}
_SUFFIXES = ("ungen", "ung", "en", "er", "es", "e", "n", "s")
#: Cautious synonyms for different namings of the same material (applied after umlaut folding).
SYNONYMS = {"bituminoes": "asphalt", "bituminoesen": "asphalt", "bitumin": "asphalt"}
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
#: Anonymisation markers of the dataset, e.g. "[PERSON_172]", "[FIRMA_005]": not item text.
_PLACEHOLDER = re.compile(r"\[[A-ZÄÖÜ]+(?:_[A-ZÄÖÜ]+)*_\d+\]")


def strip_placeholders(text: str) -> str:
    return _PLACEHOLDER.sub(" ", text)


def number_signature(text: str) -> tuple[str, ...]:
    """Sorted numbers with decimal comma/point unified and trailing zeros removed (15,0 == 15)."""
    values = []
    for raw in _NUMBER.findall(strip_placeholders(text)):
        value = raw.replace(",", ".")
        if "." in value:
            value = value.rstrip("0").rstrip(".")
        values.append(value.lstrip("0") or "0")
    return tuple(sorted(values))


def _unit(raw: str | None) -> str | None:
    value = (raw or "").strip().casefold()
    return UNIT_ALIASES.get(value) if value else None


def _words(text: str) -> list[str]:
    folded = re.sub(r"[-/]", " ", strip_placeholders(text).casefold().translate(_UMLAUTS))
    words = [SYNONYMS.get(word, ABBREVIATIONS.get(word, word)) for word in _WORD.findall(folded)]
    return [word for word in words if word not in STOPWORDS and len(word) >= 3]


def _stem(word: str) -> str:
    for suffix in _SUFFIXES:
        if len(word) > 5 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


@dataclass(frozen=True)
class TextProfile:
    stems: frozenset[str]
    trigrams: frozenset[str]


def profile(text: str) -> TextProfile:
    words = _words(text)
    joined = " " + " ".join(words) + " "
    return TextProfile(
        stems=frozenset(_stem(word) for word in words),
        trigrams=frozenset(joined[i : i + 3] for i in range(len(joined) - 2)),
    )


def _word_matches(word: str, others: frozenset[str]) -> bool:
    for other in others:
        if word == other:
            return True
        if len(word) >= 5 and len(other) >= 5 and (word in other or other in word):
            return True
    return False


def similarity(first: TextProfile, second: TextProfile) -> float:
    """0..1: 0.6 x compound-aware word overlap + 0.4 x letter-trigram Dice."""
    if not first.stems or not second.stems:
        return 0.0
    soft = (
        sum(_word_matches(word, second.stems) for word in first.stems)
        + sum(_word_matches(word, first.stems) for word in second.stems)
    ) / (len(first.stems) + len(second.stems))
    dice = 2 * len(first.trigrams & second.trigrams) / max(1, len(first.trigrams) + len(second.trigrams))
    return 0.6 * soft + 0.4 * dice


@dataclass(frozen=True)
class BenchmarkRow:
    observation_id: str
    source_id: str
    locator: str | None
    text: str
    unit: str
    price: Decimal
    status: str
    supplier: str | None = None
    effective_date: str | None = None
    region: str | None = None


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
            "SELECT observation_id, source_id, supplier, locator, specification, unit, price, review_status, "
            "source_review_status, effective_date, region FROM price_observation "
            "WHERE cost_basis = 'installed_selling_rate'"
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
        pool.append(
            BenchmarkRow(
                row["observation_id"], row["source_id"], row["locator"], text, unit, price, status,
                supplier=row["supplier"], effective_date=row["effective_date"], region=row["region"],
            )
        )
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

    buckets: dict[tuple[str, tuple[str, ...]], list[tuple[BenchmarkRow, TextProfile]]] = defaultdict(list)
    for row in pool:
        if row.source_id not in excluded:
            buckets[(row.unit, number_signature(row.text))].append((row, profile(row.text)))

    for item in items:
        if not item.in_total or not item.short_text.strip():
            continue
        unit = _unit(item.unit)
        if unit is None:
            continue
        candidates = buckets.get((unit, number_signature(item.short_text)))
        if not candidates:
            continue
        mine = profile(item.short_text)
        scored = []
        for row, theirs in candidates:
            score = similarity(mine, theirs)
            if score >= MIN_SIMILARITY:
                scored.append((score, row))
        if scored:
            scored.sort(key=lambda pair: (-pair[0], pair[1].observation_id))
            result.matches[item.id] = BenchmarkMatch(
                rows=[row for _, row in scored], similarities=[round(s, 3) for s, _ in scored]
            )
    return result
