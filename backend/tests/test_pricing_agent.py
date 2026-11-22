"""RAG pricing agent with a FAKE model client (no network, no cost). Synthetic data only."""

from decimal import Decimal

import pytest
from builders import make_item
from pydantic import ValidationError

from app.pricing import agent
from app.pricing.agent import (
    BatchDecision,
    Candidate,
    ItemCandidates,
    ItemDecision,
    RecipeMaterialOut,
    RecipeProposalOut,
    run_agent,
    validate,
)


def entry(item_id="a", text="Druckrohr PE100 DA 110 verlegen"):
    item = make_item("1", item_id=item_id, unit="m", short_text=text)
    return ItemCandidates(
        item=item,
        equivalents=[Candidate("eq1", "EQUIV", "PE-HD-Rohr d 110 mm liefern und verlegen", "m", "syn")],
        materials=[Candidate("mat1", "MATERIAL", "PE-HD-Rohr d 110", "m", "syn")],
        labour=[Candidate("lab1", "LABOUR", "Facharbeiter", "h", "syn")],
    )


def test_valid_equivalence_with_literal_quotes_is_kept():
    decision = ItemDecision(item_ref="P0", equivalent_row_ids=["eq1"], item_quote="PE100 DA 110", row_quotes=["d 110 mm liefern und verlegen"])
    result = validate(decision, entry())
    assert result.equivalent_ids == ["eq1"] and not result.dropped


@pytest.mark.parametrize(
    "decision, reason",
    [
        (ItemDecision(item_ref="P0", equivalent_row_ids=["eq1"], item_quote="erfundenes Zitat", row_quotes=["d 110"]), "Position"),
        (ItemDecision(item_ref="P0", equivalent_row_ids=["eq1"], item_quote="DA 110", row_quotes=["d 160"]), "Preiszeile"),
        (ItemDecision(item_ref="P0", equivalent_row_ids=["unknown"], item_quote="DA 110", row_quotes=["x"]), "Unbekannte"),
        (ItemDecision(item_ref="P0", equivalent_row_ids=["mat1"], item_quote="DA 110", row_quotes=["d 110"]), "Unbekannte"),
    ],
)
def test_hallucinated_quotes_or_ids_are_dropped(decision, reason):
    result = validate(decision, entry())
    assert result.equivalent_ids == []
    assert any(reason in d for d in result.dropped)


def test_recipe_proposal_is_validated_and_never_carries_prices():
    recipe = RecipeProposalOut(
        materials=[RecipeMaterialOut(row_id="mat1", consumption="1.02"), RecipeMaterialOut(row_id="eq1", consumption="1")],
        labour_hours_per_unit="0.15", labour_row_id="lab1", reason="PE-Rohr verlegen",
    )
    result = validate(ItemDecision(item_ref="P0", recipe=recipe), entry())
    assert [m["row_id"] for m in result.recipe["materials"]] == ["mat1"]  # EQUIV row is not a material
    assert result.recipe["labour_hours_per_unit"] == "0.15"
    assert "price" not in str(result.recipe).lower()
    bad = validate(ItemDecision(item_ref="P0", recipe=RecipeProposalOut(labour_hours_per_unit="500", labour_row_id="lab1", reason="x")), entry())
    assert bad.recipe is None


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def __call__(self, system, user, model):
        self.calls += 1
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def good_answer(refs=("P0",)):
    return (
        BatchDecision(items=[ItemDecision(item_ref=r, equivalent_row_ids=["eq1"], item_quote="DA 110", row_quotes=["d 110 mm"]) for r in refs]),
        {"input": 10_000, "output": 1_000, "cache_write": 0, "cache_read": 0},
    )


def test_run_caches_results_so_a_second_run_costs_nothing(client):
    project_id = client.post(
        "/api/projects", files={"file": ("s.x83", __import__("test_api").synthetic_large_x83(1, 1))}
    ).json()["project"]["id"]
    fake = FakeClient([good_answer()])
    first = run_agent(project_id, [entry()], client=fake, model="m", max_eur=Decimal("1"), now=lambda: "t")
    assert first.calls == 1 and first.decisions["a"].equivalent_ids == ["eq1"]
    assert first.cost_eur == Decimal("0.0015")  # 10k x 0.10 + 1k x 0.50 per 1M
    second = run_agent(project_id, [entry()], client=FakeClient([]), model="m", max_eur=Decimal("1"), now=lambda: "t")
    assert second.calls == 0 and second.cached_items == 1 and second.cost_eur == 0
    assert agent.load_results(project_id)["a"]["equivalent_ids"] == ["eq1"]


def test_invalid_output_is_retried_once_then_discarded(client):
    project_id = client.post(
        "/api/projects", files={"file": ("s.x83", __import__("test_api").synthetic_large_x83(1, 1))}
    ).json()["project"]["id"]
    invalid = ValidationError.from_exception_data("BatchDecision", [])
    retried = run_agent(project_id, [entry("r")], client=FakeClient([invalid, good_answer()]), model="m",
                        max_eur=Decimal("1"), now=lambda: "t")
    assert retried.decisions["r"].equivalent_ids == ["eq1"]
    gone = run_agent(project_id, [entry("g", "anderer Text DA 110")], client=FakeClient([invalid, invalid]), model="m",
                     max_eur=Decimal("1"), now=lambda: "t")
    assert gone.discarded_batches == 1 and "g" not in gone.decisions


def test_cost_cap_stops_further_batches(client, monkeypatch):
    project_id = client.post(
        "/api/projects", files={"file": ("s.x83", __import__("test_api").synthetic_large_x83(1, 1))}
    ).json()["project"]["id"]
    monkeypatch.setattr(agent, "BATCH_SIZE", 1)
    expensive = (BatchDecision(items=[]), {"input": 20_000_000, "output": 0, "cache_write": 0, "cache_read": 0})  # 2 EUR
    entries = [entry(f"x{n}", f"Text {n} DA 110") for n in range(3)]
    run = run_agent(project_id, entries, client=FakeClient([expensive, expensive, expensive]), model="m",
                    max_eur=Decimal("1"), now=lambda: "t")
    assert run.calls == 1 and run.stopped_by_cap


def test_agent_endpoint_without_key_gives_german_503(client, monkeypatch):
    monkeypatch.setattr(agent.AgentSettings, "model_config", {**agent.AgentSettings.model_config, "env_file": None})
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    project_id = client.post(
        "/api/projects", files={"file": ("s.x83", __import__("test_api").synthetic_large_x83(1, 1))}
    ).json()["project"]["id"]
    response = client.post(f"/api/projects/{project_id}/agent-run")
    assert response.status_code == 503 and "ANTHROPIC_API_KEY" in response.json()["detail"]


def test_unit_mismatch_in_a_recipe_proposal_is_flagged():
    e = entry()
    e.materials[0] = Candidate("mat1", "MATERIAL", "Kies 0/16", "t", "syn")
    result = validate(ItemDecision(item_ref="P0", recipe=RecipeProposalOut(
        materials=[RecipeMaterialOut(row_id="mat1", consumption="1.0")], reason="x")), e)
    assert "Umrechnung" in result.recipe["materials"][0]["unit_note"]
