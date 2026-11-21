"""Comparison prices from earlier projects (installed selling rates). Synthetic rows only."""

from decimal import Decimal

from builders import make_item
from pricing_fixtures import SYNTHETIC_REQUEST, SyntheticCatalogue

from app.pricing.benchmark import BenchmarkRow, match_items
from app.pricing.contracts import ItemStatus
from app.pricing.engine import calculate_estimate


def row(n, text, unit="m", price="10", source="SYN-A", status="ready"):
    return BenchmarkRow(f"syn-{n}", source, f"OZ {n}", text, unit, Decimal(price), status)


POOL = [
    row(1, "Kabelschutzrohr DN 100 verlegen", price="10"),
    row(2, "Kabelschutzrohr DN 100 verlegen inkl.", price="14", source="SYN-B"),
    row(3, "Kabelschutzrohr DN 150 verlegen", price="99"),
    row(4, "Kabelschutzrohr DN 100 verlegen", unit="St", price="77"),
]
TEXTS = {"SYN-A": {"kabelschutzrohr dn 100 verlegen"}, "SYN-B": {"kabelschutzrohr dn 100 verlegen inkl."}}


def estimate(items, benchmarks):
    return calculate_estimate(
        project_id="p", estimate_id="e", created_at="t", items=items, nodes=[], recipes={},
        catalogue=SyntheticCatalogue(), request=SYNTHETIC_REQUEST, benchmarks=benchmarks,
    )


def test_matching_requires_same_unit_numbers_and_similar_text():
    items = [
        make_item("1", item_id="a", unit="m", quantity="5", short_text="Kabelschutzrohr DN 100 verlegen, PE"),
        make_item("2", item_id="b", unit="m", short_text="Asphalt schneiden"),
    ]
    result = match_items(items, POOL, {})
    matched = result.matches["a"]
    assert {r.observation_id for r in matched.rows} == {"syn-1", "syn-2"}  # not DN 150, not St
    assert matched.projects == 2
    assert "b" not in result.matches


def test_same_project_sources_are_excluded():
    items = [make_item(str(n), item_id=f"i{n}", short_text="Kabelschutzrohr DN 100 verlegen") for n in range(3)]
    result = match_items(items, POOL, TEXTS)
    assert ("SYN-A" in {s for s, _, _ in result.excluded_sources})
    assert all(r.source_id != "SYN-A" for m in result.matches.values() for r in m.rows)


def test_benchmark_is_separate_from_the_bid_and_not_escalated():
    items = [make_item("1", item_id="a", unit="m", quantity="5", short_text="Kabelschutzrohr DN 100 verlegen, PE")]
    result = estimate(items, match_items(items, POOL, {}))
    item = result.items[0]
    assert item.status is ItemStatus.BENCHMARK_ONLY
    assert item.bid_total is None and result.totals.optimal is None  # never part of the bid
    assert (item.installed_benchmark.lower, item.installed_benchmark.optimal, item.installed_benchmark.upper) == (10, 12, 14)
    assert result.benchmark_totals.optimal == Decimal("60.00")  # 5 x median 12, no margin, no escalation
    assert result.benchmark_coverage.matched_items == 1 and result.benchmark_coverage.source_projects == 2
    assert any("nicht hochgerechnet" in e.date_treatment for e in item.evidence)
    assert any("Kostenbasis für Angebotskalkulation fehlt" in m for m in item.missing)


def test_unmatched_items_say_so_and_coverage_is_partial():
    items = [
        make_item("1", item_id="a", unit="m", short_text="Kabelschutzrohr DN 100 verlegen"),
        make_item("2", item_id="b", unit="m", short_text="Etwas völlig anderes"),
    ]
    result = estimate(items, match_items(items, POOL, {}))
    assert result.benchmark_coverage.total_kind == "partial_subtotal"
    other = next(i for i in result.items if i.item_id == "b")
    assert other.status is ItemStatus.NOT_PRICED
    assert "kein vergleichbarer Preis" in other.missing[0]
