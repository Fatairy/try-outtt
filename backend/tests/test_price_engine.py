"""Pricing engine tests (Person B). Synthetic fixtures only; see pricing_fixtures.py."""

from datetime import date
from decimal import Decimal

import pytest
from builders import make_item
from pricing_fixtures import (
    EXPECTED_EP,
    EXPECTED_GP,
    SYNTHETIC_KEY,
    SYNTHETIC_REQUEST,
    SyntheticCatalogue,
    synthetic_observation,
    synthetic_recipe,
)
from pydantic import ValidationError

from app.pricing.contracts import EstimateRequest, ItemStatus, RecipeMaterial
from app.pricing.engine import (
    bid_unit_price,
    calculate_estimate,
    future_factor,
    price_statistics,
    total_price,
)
from app.schemas import BoQNode, NodeKind


def run(items, recipes, catalogue=None, request=SYNTHETIC_REQUEST, nodes=None):
    return calculate_estimate(
        project_id="p",
        estimate_id="e",
        created_at="2026-11-21T22:00:00Z",
        items=items,
        nodes=nodes or [],
        recipes={r.item_id: r for r in recipes},
        catalogue=catalogue or SyntheticCatalogue(),
        request=request,
    )


def ten_units(**kw):
    return make_item("01.0010", item_id="i1", quantity="10", unit="m3", **kw)


# -- acceptance 1: the plan's arithmetic example, exactly
def test_plan_arithmetic_example_reproduces_all_three_ep_and_gp():
    estimate = run([ten_units()], [synthetic_recipe("i1")])
    item = estimate.items[0]
    assert item.status is ItemStatus.ESTIMATED
    assert (item.bid_unit_price.lower, item.bid_unit_price.optimal, item.bid_unit_price.upper) == EXPECTED_EP
    assert (item.bid_total.lower, item.bid_total.optimal, item.bid_total.upper) == EXPECTED_GP
    assert (estimate.totals.lower, estimate.totals.optimal, estimate.totals.upper) == EXPECTED_GP
    assert item.material_cost.optimal == Decimal("127.308")
    assert estimate.total_kind == "complete_total"
    assert estimate.coverage.range_evidence_items == 1 and estimate.coverage.fixed_assumption_items == 0


# -- acceptance 2 and 3
def test_future_factor_zero_years_and_compounding():
    assert future_factor(Decimal("0.03"), 0) == 1
    assert future_factor(Decimal("0.03"), 2) == Decimal("1.0609")


def test_zero_overhead_risk_margin_returns_direct_cost():
    assert bid_unit_price(Decimal("146.09"), Decimal("0"), Decimal("0"), Decimal("0")) == Decimal("146.09")


# -- acceptance 4
@pytest.mark.parametrize(
    "changes",
    [
        {"company_margin": "1"},
        {"company_margin": "1.5"},
        {"future_years": -1},
        {"future_years": 51},
        {"annual_escalation": "-1"},
        {"risk_allowance": "-0.1"},
        {"overhead": "NaN"},
        {"risk_allowance": "Infinity"},
    ],
)
def test_invalid_requests_are_rejected(changes):
    data = SYNTHETIC_REQUEST.model_dump(mode="json") | changes
    with pytest.raises(ValidationError):
        EstimateRequest.model_validate(data)


# -- acceptance 5
def test_statistics_order_and_even_median():
    assert price_statistics([Decimal("150"), Decimal("100"), Decimal("120")]) == (100, 120, 150)
    assert price_statistics([Decimal("1"), Decimal("4"), Decimal("2"), Decimal("3")])[1] == Decimal("2.5")
    assert total_price(Decimal("3"), Decimal("1.005")) == Decimal("3.02")


# -- acceptance 6: different specification / unit / tax / basis never enter one median
def test_incompatible_observations_are_excluded_with_reasons():
    catalogue = SyntheticCatalogue(
        [
            synthetic_observation(1, "100"),
            synthetic_observation(2, "120"),
            synthetic_observation(3, "999", unit="t"),
            synthetic_observation(4, "999", tax_basis="gross"),
            synthetic_observation(5, "999", cost_basis="installed_selling_rate"),
            synthetic_observation(6, "999", review_status="pending"),
        ]
    )
    estimate = run([ten_units()], [synthetic_recipe("i1")], catalogue)
    item = estimate.items[0]
    assert item.observation_count == 2
    assert item.material_cost.upper == Decimal("127.308")  # max(100,120) * 1.0609
    reasons = " ".join(item.assumptions)
    for reason in ("Einheit", "Steuerbasis", "Kostenbasis", "Nicht freigegeben"):
        assert reason in reasons


# -- acceptance 7: duplicates do not increase comparison counts
def test_duplicate_fingerprints_count_once():
    catalogue = SyntheticCatalogue(
        [synthetic_observation(1, "100"), synthetic_observation(2, "100", fingerprint="syn-fp-1"), synthetic_observation(3, "150")]
    )
    item = run([ten_units()], [synthetic_recipe("i1")], catalogue).items[0]
    assert item.observation_count == 2


# -- acceptance 8: unknown date / different dates stay visible and block
def test_different_dates_need_confirmation_or_index():
    catalogue = SyntheticCatalogue(
        [synthetic_observation(1, "100"), synthetic_observation(2, "120", effective_date=date(2025, 1, 1))]
    )
    blocked = run([ten_units()], [synthetic_recipe("i1")], catalogue).items[0]
    assert blocked.status is ItemStatus.NEEDS_REVIEW
    assert any("Preisstände" in m for m in blocked.missing)
    confirmed_request = SYNTHETIC_REQUEST.model_copy(update={"confirm_common_date": True})
    confirmed = run([ten_units()], [synthetic_recipe("i1")], catalogue, confirmed_request).items[0]
    assert confirmed.status is ItemStatus.ESTIMATED
    assert "bestätigt" in confirmed.evidence[0].date_treatment


def test_unknown_date_is_excluded():
    catalogue = SyntheticCatalogue([synthetic_observation(1, "100", effective_date=None)])
    item = run([ten_units()], [synthetic_recipe("i1")], catalogue).items[0]
    assert item.status is ItemStatus.NEEDS_REVIEW
    assert "Preisstand unbekannt" in " ".join(item.assumptions)


# -- Einzelwert rules
def test_single_observation_needs_confirmation_and_then_is_a_fixed_point():
    catalogue = SyntheticCatalogue([synthetic_observation(1, "100")])
    unconfirmed = run([ten_units()], [synthetic_recipe("i1")], catalogue)
    assert unconfirmed.items[0].status is ItemStatus.NEEDS_REVIEW
    recipe = synthetic_recipe(
        "i1", materials=[RecipeMaterial(material_key=SYNTHETIC_KEY, unit="m3", consumption=Decimal("1"), confirm_point_price=True)]
    )
    confirmed = run([ten_units()], [recipe], catalogue)
    item = confirmed.items[0]
    assert item.point_only is True
    assert item.bid_unit_price.lower == item.bid_unit_price.optimal == item.bid_unit_price.upper
    assert confirmed.coverage.fixed_assumption_items == 1 and confirmed.coverage.range_evidence_items == 0
    assert confirmed.material_groups[0].evidence_level == "single"


# -- acceptance 11 and same item set
def test_missing_items_give_partial_subtotal_over_the_same_item_set():
    items = [ten_units(), make_item("01.0020", item_id="i2", quantity="5"), make_item("01.0030", item_id="i3", quantity=None)]
    estimate = run(items, [synthetic_recipe("i1"), synthetic_recipe("i3")])
    assert estimate.total_kind == "partial_subtotal"
    assert estimate.coverage.active_items == 3
    assert estimate.coverage.priced_items == 1
    assert estimate.coverage.unresolved_items == 2
    assert (estimate.totals.lower, estimate.totals.optimal, estimate.totals.upper) == EXPECTED_GP
    statuses = {i.item_id: i.status for i in estimate.items}
    assert statuses == {"i1": ItemStatus.ESTIMATED, "i2": ItemStatus.NOT_PRICED, "i3": ItemStatus.NEEDS_REVIEW}


def test_material_only_recipe_is_not_a_complete_installed_price():
    recipe = synthetic_recipe("i1", other_direct_cost=None, included_elsewhere=[])
    item = run([ten_units()], [recipe]).items[0]
    assert item.status is ItemStatus.NEEDS_REVIEW
    assert any("Lohn, Gerät, Transport" in m for m in item.missing)


def test_manual_cost_and_excluded_items_and_zero_quantity():
    items = [
        make_item("01.0010", item_id="m", quantity="0"),
        make_item("01.0020", item_id="x", quantity="1", in_total=False),
    ]
    recipe = synthetic_recipe("m", materials=[], labour=Decimal("50"), other_direct_cost=None)
    estimate = run(items, [recipe, synthetic_recipe("x")])
    by_id = {i.item_id: i for i in estimate.items}
    assert by_id["m"].status is ItemStatus.MANUAL_COST
    assert by_id["m"].bid_total.optimal == Decimal("0.00")
    assert by_id["m"].bid_unit_price.optimal == Decimal("58.33")  # 50*1.05/0.9 = 58.333
    assert by_id["x"].status is ItemStatus.EXCLUDED
    assert estimate.coverage.excluded_items == 1 and estimate.total_kind == "complete_total"


def test_title_totals_use_the_priced_items_of_each_title():
    node = BoQNode(id="01", parent_id=None, kind=NodeKind.TITLE, name="Synthetischer Titel")
    estimate = run([ten_units(), make_item("01.0020", item_id="i2")], [synthetic_recipe("i1")], nodes=[node])
    [title] = estimate.titles
    assert title.totals.optimal == Decimal("1951.90")
    assert (title.priced_items, title.unresolved_items) == (1, 1)


# -- acceptance 12: determinism
def test_same_inputs_give_the_same_output():
    a = run([ten_units()], [synthetic_recipe("i1")]).model_dump()
    b = run([ten_units()], [synthetic_recipe("i1")]).model_dump()
    assert a == b


def test_uploaded_source_prices_are_never_changed():
    item = ten_units(unit_price="999.99", total_price="9999.90")
    run([item], [synthetic_recipe("i1")])
    assert item.unit_price == Decimal("999.99") and item.total_price == Decimal("9999.90")


# ---------------------------------------------------------------- review regressions


def test_one_zero_component_does_not_make_a_material_only_cost_complete():
    recipe = synthetic_recipe("i1", other_direct_cost=None, included_elsewhere=[], transport=Decimal("0"))
    estimate = run([ten_units()], [recipe])
    assert estimate.items[0].status is ItemStatus.NEEDS_REVIEW
    assert "Lohn, Gerät" in " ".join(estimate.items[0].missing)
    assert estimate.total_kind == "partial_subtotal"


@pytest.mark.parametrize("value", ["1e27", "1E+999999", "123456789012345678901234567890", "NaN", "-1", "0.123456789"])
def test_recipe_values_are_bounded(value):
    with pytest.raises(ValidationError):
        synthetic_recipe("i1", other_direct_cost=Decimal(value))
    with pytest.raises(ValidationError):
        RecipeMaterial(material_key=SYNTHETIC_KEY, unit="m3", consumption=Decimal(value))


def test_duplicate_material_in_one_recipe_is_rejected():
    material = RecipeMaterial(material_key=SYNTHETIC_KEY, unit="m3", consumption=Decimal("1"))
    with pytest.raises(ValidationError):
        synthetic_recipe("i1", materials=[material, material])


def test_region_and_delivery_terms_are_gates():
    catalogue = SyntheticCatalogue(
        [
            synthetic_observation(1, "100", region="Berlin"),
            synthetic_observation(2, "120", region="Bayern"),
            synthetic_observation(3, "150", region="Berlin"),
        ]
    )
    request = SYNTHETIC_REQUEST.model_copy(update={"region": "Berlin"})
    item = run([ten_units()], [synthetic_recipe("i1")], catalogue, request).items[0]
    assert item.observation_count == 2 and "Andere Region" in " ".join(item.assumptions)

    unknown = SyntheticCatalogue([synthetic_observation(1, "100", delivery_basis=None), synthetic_observation(2, "120", delivery_basis=None)])
    blocked = run([ten_units()], [synthetic_recipe("i1")], unknown).items[0]
    assert blocked.status is ItemStatus.NEEDS_REVIEW
    confirmed_recipe = synthetic_recipe(
        "i1", materials=[RecipeMaterial(material_key=SYNTHETIC_KEY, unit="m3", consumption=Decimal("1"), confirm_terms=True)]
    )
    confirmed = run([ten_units()], [confirmed_recipe], unknown).items[0]
    assert confirmed.status is ItemStatus.ESTIMATED
    assert any("Lieferbasis unbekannt" in a for a in confirmed.assumptions)

    mixed = SyntheticCatalogue([synthetic_observation(1, "100"), synthetic_observation(2, "120", delivery_basis="frei Baustelle")])
    assert run([ten_units()], [synthetic_recipe("i1")], mixed).items[0].status is ItemStatus.NEEDS_REVIEW


def test_dates_are_checked_across_the_materials_of_an_item():
    other_key = "synthetic:material-b"
    catalogue = SyntheticCatalogue(
        [
            *[synthetic_observation(n, p) for n, p in ((1, "100"), (2, "120"))],
            synthetic_observation(3, "10", material_key=other_key, effective_date=date(2019, 1, 1)),
            synthetic_observation(4, "12", material_key=other_key, effective_date=date(2019, 1, 1)),
        ]
    )
    recipe = synthetic_recipe(
        "i1",
        materials=[
            RecipeMaterial(material_key=SYNTHETIC_KEY, unit="m3", consumption=Decimal("1")),
            RecipeMaterial(material_key=other_key, unit="m3", consumption=Decimal("1")),
        ],
    )
    item = run([ten_units()], [recipe], catalogue).items[0]
    assert item.status is ItemStatus.NEEDS_REVIEW
    assert any("unterschiedlichem Preisstand" in m for m in item.missing)


def test_several_rows_from_one_supplier_are_not_a_range():
    catalogue = SyntheticCatalogue(
        [synthetic_observation(1, "100", supplier="Ein Lieferant"), synthetic_observation(2, "150", supplier="Ein Lieferant")]
    )
    assert run([ten_units()], [synthetic_recipe("i1")], catalogue).items[0].status is ItemStatus.NEEDS_REVIEW
    recipe = synthetic_recipe(
        "i1", materials=[RecipeMaterial(material_key=SYNTHETIC_KEY, unit="m3", consumption=Decimal("1"), confirm_point_price=True)]
    )
    estimate = run([ten_units()], [recipe], catalogue)
    assert estimate.items[0].point_only and estimate.coverage.fixed_assumption_items == 1
    assert estimate.items[0].supplier_count == 1


def test_mixed_range_and_fixed_inputs_count_as_fixed_assumption():
    other_key = "synthetic:material-b"
    catalogue = SyntheticCatalogue([*SyntheticCatalogue().observations, synthetic_observation(9, "5", material_key=other_key)])
    recipe = synthetic_recipe(
        "i1",
        materials=[
            RecipeMaterial(material_key=SYNTHETIC_KEY, unit="m3", consumption=Decimal("1")),
            RecipeMaterial(material_key=other_key, unit="m3", consumption=Decimal("1"), confirm_point_price=True),
        ],
    )
    estimate = run([ten_units()], [recipe], catalogue)
    assert estimate.coverage.fixed_assumption_items == 1 and estimate.coverage.range_evidence_items == 0
    assert estimate.items[0].point_only is False


def test_title_totals_roll_up_through_parent_nodes():
    lot = BoQNode(id="L", parent_id=None, kind=NodeKind.LOT, name="Los 1")
    title = BoQNode(id="01", parent_id="L", kind=NodeKind.TITLE, name="Titel 1")
    estimate = run([ten_units()], [synthetic_recipe("i1")], nodes=[lot, title])
    assert [t.name for t in estimate.titles] == ["Los 1", "Titel 1"]
    assert all(t.totals.optimal == Decimal("1951.90") for t in estimate.titles)


@pytest.mark.parametrize(
    "changes, ok",
    [({"base_period": "1999-Q9"}, False), ({"future_years": True}, False), ({"company_margin": "0.10000000000"}, True)],
)
def test_request_edge_cases(changes, ok):
    data = SYNTHETIC_REQUEST.model_dump(mode="json") | changes
    if ok:
        EstimateRequest.model_validate(data)
    else:
        with pytest.raises(ValidationError):
            EstimateRequest.model_validate(data)
