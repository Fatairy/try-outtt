"""Analysis pipeline through the API without any model (deterministic fallbacks). SYNTHETIC data."""

from datetime import date
from decimal import Decimal as D

import pytest

from app.agents import pipeline
from app.agents.contracts import (
    Domain,
    EvidenceItem,
    EvidenceKind,
    EvidencePack,
    GroupInputs,
    ItemView,
    MaterialUse,
    SortAnswer,
    SortLabel,
)
from app.agents.skimmer import deep_skim, group_items, sort_items
from test_api import synthetic_large_x83, upload


@pytest.fixture(autouse=True)
def no_model(monkeypatch):
    monkeypatch.setenv("BOQ_LLM_AGENTS", "off")


class FakeEvidence:
    """Two material suppliers and two hourly rates for every group (SYNTHETIC values)."""

    def pack(self, group, items):
        return EvidencePack(group_id=group.group_id, items=(
            EvidenceItem(evidence_id="m1", kind=EvidenceKind.MATERIAL, label="Lieferpreis A", unit=group.unit,
                         value=D("10"), price_date=date(2026, 4, 1)),
            EvidenceItem(evidence_id="m2", kind=EvidenceKind.MATERIAL, label="Lieferpreis B", unit=group.unit,
                         value=D("14"), price_date=date(2026, 4, 1)),
            EvidenceItem(evidence_id="h1", kind=EvidenceKind.HOURLY_RATE, label="Stundensatz", unit="h",
                         value=D("45"), price_date=None),
            EvidenceItem(evidence_id="h2", kind=EvidenceKind.HOURLY_RATE, label="Stundensatz", unit="h",
                         value=D("55"), price_date=None),
        ))


def project(client, titles=2, per_title=4):
    return upload(client, "synthetisch.x83", synthetic_large_x83(titles, per_title)).json()["project"]["id"]


def test_full_run_without_model_and_without_catalogue_reports_missing_evidence(client):
    project_id = project(client)
    status = client.post(f"/api/projects/{project_id}/analysis?wait=true").json()
    assert status["phase"] == "done" and status["error"] is None
    assert status["model"] is False and status["calls"] == 0
    groups = client.get(f"/api/projects/{project_id}/analysis/groups").json()
    assert groups and all(g["interval"] is None for g in groups)
    prices = client.get(f"/api/projects/{project_id}/analysis/prices").json()
    assert {p["status"] for p in prices["items"]} <= {"no_evidence", "excluded"}
    assert prices["boq"]["complete"] is False
    risk = client.get(f"/api/projects/{project_id}/analysis/risk").json()
    assert any(r["scope"] == "boq" for r in risk)


def test_run_with_evidence_and_estimator_inputs_gives_two_prices(client, monkeypatch):
    project_id = project(client)
    monkeypatch.setattr(pipeline, "CatalogueEvidence", FakeEvidence)
    client.post(f"/api/projects/{project_id}/analysis?wait=true")
    group = client.get(f"/api/projects/{project_id}/analysis/groups").json()[0]
    gid = group["group"]["group_id"]
    inputs = GroupInputs(group_id=gid, materials=(MaterialUse(material_family="x", unit=group["group"]["unit"],
                         consumption=D("1"), evidence_ids=("m1", "m2")),), hours_per_unit=D("0.5"),
                         hourly_rate_ids=("h1", "h2"), transport_per_unit=D("2"))
    assert client.put(f"/api/projects/{project_id}/analysis/groups/{gid}/inputs",
                      json=inputs.model_dump(mode="json")).status_code == 200
    client.post(f"/api/projects/{project_id}/analysis?wait=true")
    groups = {g["group"]["group_id"]: g for g in client.get(f"/api/projects/{project_id}/analysis/groups").json()}
    interval = groups[gid]["interval"]
    # Buyer: 10 + 0.5*45 + 2 = 34.50; seller: 14 + 0.5*55 + 2 = 43.50 (hours and transport at input).
    assert (interval["low_ep"], interval["high_ep"]) == ("34.50", "43.50")
    prices = client.get(f"/api/projects/{project_id}/analysis/prices").json()
    priced = [p for p in prices["items"] if p["low_ep"] == "34.50"]
    assert priced and all(D(p["low_gp"]) <= D(p["fair_gp"]) <= D(p["high_gp"]) for p in priced)
    assert client.get(f"/api/projects/{project_id}/analysis/report.xlsx").status_code == 200


def test_inputs_for_unknown_group_and_unknown_project_are_rejected(client):
    project_id = project(client, 1, 2)
    body = GroupInputs(group_id="nope").model_dump(mode="json")
    assert client.put(f"/api/projects/{project_id}/analysis/groups/nope/inputs", json=body).status_code == 404
    assert client.post("/api/projects/unbekannt/analysis").status_code == 404


def test_project_deletion_removes_blackboard_rows(client):
    project_id = project(client, 1, 2)
    client.post(f"/api/projects/{project_id}/analysis?wait=true")
    assert client.delete(f"/api/projects/{project_id}").status_code in (200, 204)
    from app.agents.blackboard import SqliteBlackboard
    from app.agents.contracts import Group
    assert SqliteBlackboard().all(project_id, "group", Group) == []


# ------------------------------------------------------------------ skimmer units (no model)

def item(item_id, text, unit="m3", quantity="10", long_text=""):
    return ItemView(item_id=item_id, oz=item_id, title_id="t", title_name="Titel", short_text=text,
                    long_text=long_text, unit=unit, quantity=D(quantity), in_total=True, uploaded_ep=None)


class NoModel:
    available = False


class FakeLlm:
    available = True

    def __init__(self, answers):
        self.answers = answers
        self.calls = []

    def structured(self, role, schema, system, user):
        self.calls.append(role)
        answer = self.answers.get(role)
        return answer(user) if callable(answer) else answer


def test_heuristic_sort_groups_similar_items_and_flags_vague_scope():
    items = [item("1", "Beton C25/30 liefern und einbauen"), item("2", "Beton C25/30 liefern und einbauen", quantity="900"),
             item("3", "Beton C25/30 liefern und einbauen", quantity="12"),
             item("4", "Boden ausheben nach Erfordernis", unit="m3")]
    labels = sort_items(items, NoModel())
    groups = group_items(items, labels)
    concrete = next(g for g in groups if g.domain is Domain.BETON)
    assert set(concrete.member_ids) == {"1", "2", "3"} and concrete.representative_id == "2"
    findings, cards = deep_skim(next(g for g in groups if g.domain is Domain.ERDARBEITEN), [items[3]],
                                _brief(), [], NoModel(), set())
    assert findings[0].check_id == "L01" and findings[0].quote == "nach Erfordernis"
    assert cards[0].specificity.value == "vague"


def test_model_sort_labels_are_used_and_model_quotes_are_verified():
    items = [item("1", "Kies 0/32 liefern"), item("2", "Kies 0/32 liefern")]
    llm = FakeLlm({"skimmer_sort": SortAnswer(labels=[
        SortLabel(ref="i1", domain=Domain.ERDARBEITEN, material_family="Kies 0/32", work_type="liefern"),
        SortLabel(ref="i2", domain=Domain.ERDARBEITEN, material_family="Kies 0/32", work_type="liefern")])})
    groups = group_items(items, sort_items(items, llm))
    assert len(groups) == 1 and groups[0].material_family == "kies 0/32"

    from app.agents.skimmer import DeepAnswer, DeepFinding
    fake_quote = DeepFinding(refs=["p1"], check_id="L04", quote="nicht im Text", reasoning="Schichtdicke fehlt hier.",
                             severity="medium", category="risk")
    real_quote = DeepFinding(refs=["p1"], check_id="L04", quote="Kies 0/32", reasoning="Schichtdicke fehlt hier.",
                             severity="medium", category="risk")
    llm = FakeLlm({"skimmer_deep": DeepAnswer(findings=[fake_quote, real_quote])})
    findings, _ = deep_skim(groups[0], items, _brief(), [], llm, set())
    assert [f.quote for f in findings] == ["Kies 0/32"]


def test_catalogue_evidence_matches_german_terms_and_gates_concrete_grade():
    from app.agents.contracts import Group
    from app.agents.evidence import CatalogueEvidence

    rows = [("o1", "ready_mix_concrete|C25/30|XC4/XF1|F3|22", "194.00"),   # SYNTHETIC rows
            ("o2", "ready_mix_concrete|C20/25|XC3|F3|22", "191.00")]
    evidence = CatalogueEvidence()
    evidence._rows = lambda sql, args: [
        {"observation_id": r[0], "material_family": "ready_mix_concrete", "material_key": r[1], "unit": "m3",
         "price": r[2], "effective_date": "2026-04-01"} for r in rows] if "material_supply" in sql else []
    group = Group(group_id="g", domain=Domain.BETON, material_family="beton", work_type="liefern", unit="m3",
                  member_ids=("1",), representative_id="1")
    pack = evidence.pack(group, [item("1", "Beton C25/30 für Fundamente liefern und einbauen")])
    assert [e.evidence_id for e in pack.items if e.kind is EvidenceKind.MATERIAL] == ["o1"]
    no_grade = evidence.pack(group, [item("1", "Beton liefern und einbauen")])
    assert not [e for e in no_grade.items if e.kind is EvidenceKind.MATERIAL]


def _brief():
    from app.agents.contracts import ProjectBrief
    return ProjectBrief(project_name="Synthetisch", client="", description="", trades=(), titles=(), item_count=1,
                        priced_upload=False)
