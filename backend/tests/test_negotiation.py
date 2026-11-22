"""Zeuthen engine and price model. SYNTHETIC grids and prices only; no model calls."""

from decimal import Decimal as D

from app.agents.contracts import (
    Challenge,
    ChallengeAnswer,
    Company,
    ConcessionAnswer,
    Hold,
    LeverGrid,
    PriceInputs,
    Side,
)
from app.agents.contracts import Component as C
from app.negotiation import price_model
from app.negotiation.zeuthen import deterministic_concession, negotiate

DET = {Side.SELLER: deterministic_concession, Side.BUYER: deterministic_concession}


def grid(lever, component, values, attest):
    return LeverGrid(lever_id=lever, component=component, values=tuple(D(v) for v in values), attest=tuple(attest))


def synthetic(material_attest=("e1", "e2", "e3"), years="2", **company):
    return PriceInputs(
        group_id="g1",
        grids=(
            grid("material:0:anchor", C.MATERIAL, ["100", "120", "150"], material_attest),
            grid("manpower:hours", C.MANPOWER, ["0.75", "0.80", "0.85", "0.90", "0.95", "1.00", "1.05", "1.10",
                                                 "1.15", "1.20", "1.25"], [""] * 5 + ["input"] + [""] * 5),
            grid("manpower:rate", C.MANPOWER, ["40", "50"], ["r1", "r2"]),
            grid("inflation:g", C.INFLATION, ["0", "0.01", "0.02", "0.03"], ["index", "", "", "index"]),
        ),
        consumption=(D("1"),),
        years=D(years),
        company=Company(**{k: D(v) for k, v in company.items()}),
    )


def test_price_model_components_and_company_inputs():
    inputs = synthetic(overhead="0", risk="0.05", margin="0.10")
    top = price_model.highest(inputs)
    parts = price_model.components(inputs, top)
    assert parts[C.MATERIAL] == D("150") and parts[C.MANPOWER] == D("62.50")
    # (150 + 62.5) * 1.03^2 * 1.05 / 0.9
    assert price_model.price(inputs, top) == D("263.01")


def test_deterministic_negotiation_holds_attested_values_and_converges_on_inputs():
    result = negotiate(synthetic(), DET, texts=[])
    assert result.outcome == "holds"
    # Seller holds 150 and rate 50 and g 3 %, hours moved to the estimator input 1.00.
    assert result.high_ep == D("212.18")      # (150 + 1.00*50) * 1.0609
    assert result.low_ep == D("140.00")       # 100 + 1.00*40, g 0 %
    assert result.L == D("130.00") and result.H == D("225.44")
    assert result.low_ep <= result.fair_ep <= result.high_ep
    assert result.positions[Side.SELLER]["manpower:hours"] == 5
    assert result.positions[Side.BUYER]["manpower:hours"] == 5


def test_offers_are_monotonic_and_first_step_is_a_tie():
    result = negotiate(synthetic(), DET, texts=[])
    assert result.steps[0].conceder == "both"
    sellers = [s.p_seller for s in result.steps]
    buyers = [s.p_buyer for s in result.steps]
    assert sellers == sorted(sellers, reverse=True)
    assert buyers == sorted(buyers)


def test_single_valued_grids_give_a_point_without_asking_anyone():
    inputs = PriceInputs(group_id="g", grids=(grid("material:0:anchor", C.MATERIAL, ["80"], ["e1"]),),
                         consumption=(D("2"),), years=D("0"), company=Company())
    calls = []
    result = negotiate(inputs, {s: (lambda v: calls.append(v)) for s in Side}, texts=[])
    assert result.outcome == "point" and result.low_ep == result.high_ep == D("160.00")
    assert calls == []


def test_unattested_levers_converge_to_agreement():
    result = negotiate(synthetic(material_attest=("", "", "")), DET, texts=[], max_steps=50)
    assert result.outcome in ("agreement", "holds")
    assert result.high_ep - result.low_ep < D("212.18") - D("140.00")


def test_invalid_hold_is_rejected_and_quote_hold_is_accepted():
    def seller_holds_hours(quote, evidence):
        def answer(view):
            if view.side is Side.SELLER:
                return ConcessionAnswer(give_up=[], holds=[Hold(lever_id="manpower:hours", evidence_ids=evidence,
                                                                quote=quote)], argument="Erschwernis")
            return deterministic_concession(view)
        return answer

    texts = ["Arbeiten unter laufendem Verkehr, nachts"]
    bad = negotiate(synthetic(), {s: seller_holds_hours(None, ("x",)) for s in Side}, texts=texts)
    assert bad.positions[Side.SELLER]["manpower:hours"] < 10
    good = negotiate(synthetic(), {s: seller_holds_hours("unter laufendem  Verkehr", ()) for s in Side}, texts=texts)
    assert good.positions[Side.SELLER]["manpower:hours"] == 10
    assert good.high_ep > bad.high_ep


def test_model_failure_falls_back_to_code_verifiable_holds():
    result = negotiate(synthetic(), {s: (lambda v: None) for s in Side}, texts=[])
    assert (result.low_ep, result.high_ep) == (D("140.00"), D("212.18"))


def test_sustained_challenge_releases_a_hold():
    def buyer_challenge(view):
        if view.side is Side.BUYER:
            return ChallengeAnswer(challenges=[Challenge(lever_id="material:0:anchor", evidence_ids=("e2",))])
        return None

    plain = negotiate(synthetic(), DET, texts=[])
    challenged = negotiate(synthetic(), DET, texts=[], challenge={s: buyer_challenge for s in Side})
    assert challenged.high_ep < plain.high_ep


def test_components_without_a_lever_are_unknown_not_zero():
    inputs = PriceInputs(group_id="g", grids=(grid("material:0:anchor", C.MATERIAL, ["80", "90"], ["e1", "e2"]),),
                         consumption=(D("1"),), years=D("0"), company=Company())
    result = negotiate(inputs, DET, texts=[])
    assert set(result.component_bounds) == {C.MATERIAL}


def test_last_step_ends_at_the_final_interval():
    result = negotiate(synthetic(), DET, texts=[])
    last = result.steps[-1]
    assert (last.p_buyer, last.p_seller) == (result.low_ep, result.high_ep)


def test_step_cap_is_respected():
    result = negotiate(synthetic(material_attest=("", "", "")), DET, texts=[], max_steps=1)
    # The cap limits concession steps; one recorded defensibility sweep may follow it.
    assert result.outcome == "cap" and len(result.steps) in (1, 2)
    assert len(result.steps) == 1 or result.steps[-1].conceder == "both"
