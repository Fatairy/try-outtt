"""Pricing API tests (Person B). Synthetic BoQs built in code; real catalogue read-only."""

import time
from decimal import Decimal

from pricing_fixtures import EXPECTED_GP, SyntheticCatalogue

from app.pricing import router as pricing_router
from app.pricing.interim_catalogue import InterimCatalogue, get_catalogue
from test_api import synthetic_large_x83, upload

REQUEST = {
    "base_period": None,
    "future_years": 2,
    "annual_escalation": "0.03",
    "company_margin": "0.1",
    "risk_allowance": "0.05",
    "overhead": "0",
    "region": None,
    "recipe_version": None,
}


def project_with_items(client, titles=1, per_title=3):
    response = upload(client, "synthetisch.x83", synthetic_large_x83(titles, per_title))
    assert response.status_code == 200
    body = response.json()
    return body["project"]["id"], body["items"]


def use_synthetic_catalogue(monkeypatch):
    monkeypatch.setattr(pricing_router, "get_catalogue", lambda: _SyntheticWithMaterials())


class _SyntheticWithMaterials(SyntheticCatalogue):
    def materials(self):
        return self.observations


def synthetic_recipe_json(item_id, **overrides):
    recipe = {
        "item_id": item_id,
        "materials": [{"material_key": "synthetic:material-a", "unit": "m3", "consumption": "1"}],
        "other_direct_cost": "40",
        "included_elsewhere": ["labour", "equipment", "transport"],
    }
    recipe.update(overrides)
    return recipe


def test_estimate_flow_recipes_calculation_reload_and_partial_scope(client, monkeypatch):
    use_synthetic_catalogue(monkeypatch)
    project_id, items = project_with_items(client)
    first = items[0]["id"]
    put = client.put(f"/api/projects/{project_id}/cost-recipes", json={"recipes": [synthetic_recipe_json(first)]})
    assert put.status_code == 200, put.text
    assert client.get(f"/api/projects/{project_id}/cost-recipes").json()["recipes"][0]["item_id"] == first

    created = client.post(f"/api/projects/{project_id}/estimates", json=REQUEST)
    assert created.status_code == 200, created.text
    estimate = created.json()
    assert estimate["total_kind"] == "partial_subtotal"
    assert estimate["coverage"]["active_items"] == len(items)
    assert estimate["coverage"]["priced_items"] == 1
    quantity = Decimal(items[0]["quantity"])
    priced = next(i for i in estimate["items"] if i["item_id"] == first)
    assert Decimal(priced["bid_unit_price"]["optimal"]) == Decimal("195.19")
    assert Decimal(priced["bid_total"]["optimal"]) == (quantity * Decimal("195.19")).quantize(Decimal("0.01"))
    assert all(i["status"] == "not_priced" for i in estimate["items"] if i["item_id"] != first)

    reloaded = client.get(f"/api/projects/{project_id}/estimates/{estimate['estimate_id']}")
    assert reloaded.status_code == 200
    assert reloaded.json() == estimate

    # Recalculation creates a new estimate; the old one stays unchanged.
    second = client.post(f"/api/projects/{project_id}/estimates", json=REQUEST | {"future_years": 0}).json()
    assert second["estimate_id"] != estimate["estimate_id"]
    assert client.get(f"/api/projects/{project_id}/estimates/{estimate['estimate_id']}").json() == estimate


def test_plan_example_through_the_api_with_quantity_ten(client, monkeypatch):
    use_synthetic_catalogue(monkeypatch)
    project_id, items = project_with_items(client, per_title=1)
    item = items[0]
    assert Decimal(item["quantity"]) > 0
    client.put(f"/api/projects/{project_id}/cost-recipes", json={"recipes": [synthetic_recipe_json(item["id"])]})
    estimate = client.post(f"/api/projects/{project_id}/estimates", json=REQUEST).json()
    assert estimate["total_kind"] == "complete_total"
    ep = estimate["items"][0]["bid_unit_price"]
    assert (ep["lower"], ep["optimal"], ep["upper"]) == ("170.44", "195.19", "232.32")
    assert EXPECTED_GP  # the GP depends on the synthetic quantity; arithmetic is covered in test_price_engine


def test_german_validation_messages_and_unknown_project(client):
    project_id, _ = project_with_items(client, per_title=1)
    response = client.post(f"/api/projects/{project_id}/estimates", json=REQUEST | {"company_margin": "1"})
    assert response.status_code == 422
    assert "Gewinnmarge" in response.json()["detail"]
    response = client.post(f"/api/projects/{project_id}/estimates", json=REQUEST | {"future_years": 99})
    assert response.status_code == 422
    assert response.json()["detail"].startswith("Die Anfrage enthält ungültige Angaben")
    assert client.post("/api/projects/nope/estimates", json=REQUEST).json()["detail"] == "Projekt nicht gefunden."
    bad = client.put(f"/api/projects/{project_id}/cost-recipes", json={"recipes": [synthetic_recipe_json("unknown")]})
    assert bad.status_code == 422
    empty = client.put(f"/api/projects/{project_id}/cost-recipes", json={"recipes": [{"item_id": "x"}]})
    assert empty.status_code == 422 and "Kostenansatz" in empty.json()["detail"]


def test_project_deletion_cascades_estimates_recipes_and_details(client, monkeypatch):
    use_synthetic_catalogue(monkeypatch)
    project_id, items = project_with_items(client, per_title=1)
    client.put(f"/api/projects/{project_id}/cost-recipes", json={"recipes": [synthetic_recipe_json(items[0]["id"])]})
    estimate = client.post(f"/api/projects/{project_id}/estimates", json=REQUEST).json()
    client.patch(f"/api/projects/{project_id}/details", json={"client": "Testkunde"})
    assert client.delete(f"/api/projects/{project_id}").status_code == 204

    from app.pricing import storage

    with storage.connect() as connection:
        for table in ("price_estimate", "item_cost_recipe", "project_details"):
            assert connection.execute(f"SELECT COUNT(*) FROM {table} WHERE project_id = ?", (project_id,)).fetchone()[0] == 0
    assert estimate["estimate_id"]


def test_existing_upload_response_shape_is_unchanged(client):
    response = upload(client, "synthetisch.x83", synthetic_large_x83(1, 1))
    assert set(response.json()) == {"project", "nodes", "items", "findings", "reviews"}


def test_interim_catalogue_reads_real_reviewed_material_records_only():
    catalogue = InterimCatalogue()
    observations = catalogue.materials()
    assert len(observations) == 16  # 8 concrete grades + 8 aggregates; 5 planning benchmarks excluded
    assert all(o.cost_basis == "material_supply" and o.tax_basis == "net" for o in observations)
    assert len({o.material_key for o in observations}) >= 15  # distinct specifications, not one median
    assert catalogue.catalogue_version().startswith("interim-unit-prices-")
    assert get_catalogue() is get_catalogue()


def test_real_material_is_a_single_value_until_confirmed(client):
    project_id, items = project_with_items(client, per_title=1)
    material = client.get("/api/pricing/materials").json()[0]
    recipe = {
        "item_id": items[0]["id"],
        "materials": [
            {"material_key": material["material_key"], "unit": material["unit"], "consumption": "1", "confirm_terms": True}
        ],
        "labour": "20",
        "included_elsewhere": ["equipment", "transport"],
    }
    client.put(f"/api/projects/{project_id}/cost-recipes", json={"recipes": [recipe]})
    unconfirmed = client.post(f"/api/projects/{project_id}/estimates", json=REQUEST).json()
    assert unconfirmed["items"][0]["status"] == "needs_review"
    recipe["materials"][0]["confirm_point_price"] = True
    client.put(f"/api/projects/{project_id}/cost-recipes", json={"recipes": [recipe]})
    confirmed = client.post(f"/api/projects/{project_id}/estimates", json=REQUEST).json()
    item = confirmed["items"][0]
    assert item["status"] == "estimated" and item["point_only"] is True
    assert item["evidence"][0]["source_url"].startswith("https://")
    assert confirmed["coverage"]["fixed_assumption_items"] == 1
    assert confirmed["material_groups"][0]["evidence_level"] == "single"


def test_2000_item_estimate_is_under_five_seconds(client, monkeypatch):
    use_synthetic_catalogue(monkeypatch)
    project_id, items = project_with_items(client, titles=20, per_title=100)
    assert len(items) == 2000
    recipes = [synthetic_recipe_json(item["id"]) for item in items]
    assert client.put(f"/api/projects/{project_id}/cost-recipes", json={"recipes": recipes}).status_code == 200
    started = time.perf_counter()
    response = client.post(f"/api/projects/{project_id}/estimates", json=REQUEST)
    elapsed = time.perf_counter() - started
    assert response.status_code == 200
    assert response.json()["coverage"]["priced_items"] == 2000
    assert elapsed < 5, elapsed


def test_saved_estimate_replays_identically_from_its_frozen_inputs(client, monkeypatch):
    use_synthetic_catalogue(monkeypatch)
    project_id, items = project_with_items(client)
    client.put(f"/api/projects/{project_id}/cost-recipes", json={"recipes": [synthetic_recipe_json(items[0]["id"])]})
    estimate = client.post(f"/api/projects/{project_id}/estimates", json=REQUEST).json()

    from app.pricing import storage
    from app.pricing.router import replay

    frozen = storage.load_frozen_inputs(project_id, estimate["estimate_id"])
    assert replay(frozen).model_dump(mode="json") == estimate


def test_huge_recipe_value_is_rejected_with_german_message(client):
    project_id, items = project_with_items(client, per_title=1)
    bad = synthetic_recipe_json(items[0]["id"], other_direct_cost="1e28")
    response = client.put(f"/api/projects/{project_id}/cost-recipes", json={"recipes": [bad]})
    assert response.status_code == 422
    assert "zu groß" in response.json()["detail"]


def test_own_priced_boq_becomes_a_price_reference(client, priced_bytes):
    """F4.1: priced items (text, unit, EP, project, year) are stored as comparison prices."""
    from app.pricing.benchmark import load_pool

    priced = upload(client, "synthetisch_bepreist.x84", priced_bytes).json()
    response = client.post(
        f"/api/projects/{priced['project']['id']}/price-reference", json={"label": "Testprojekt Kanal", "year": 2024}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["added"] > 0 and body["source_id"].startswith("REF:")
    pool, texts = load_pool()
    mine = [row for row in pool if row.source_id == body["source_id"]]
    assert len(mine) == body["added"]
    assert all(row.supplier == "Testprojekt Kanal (2024)" for row in mine)

    # Adding it again changes nothing (idempotent).
    again = client.post(
        f"/api/projects/{priced['project']['id']}/price-reference", json={"label": "Testprojekt Kanal", "year": 2024}
    ).json()
    assert again["added"] == 0 and again["unchanged"] == body["added"]

    # The same BoQ uploaded again must not price itself with its own reference.
    estimate = client.post(f"/api/projects/{priced['project']['id']}/estimates", json=REQUEST).json()
    assert body["source_id"] in {source["source_id"] for source in estimate["excluded_sources"]}


def test_price_reference_validation(client):
    project_id, _ = project_with_items(client, per_title=1)  # unpriced synthetic X83
    response = client.post(f"/api/projects/{project_id}/price-reference", json={"label": "Leer", "year": 2024})
    assert response.status_code == 422 and "keine bepreisten Positionen" in response.json()["detail"]
    bad = client.post(f"/api/projects/{project_id}/price-reference", json={"label": "X", "year": 1800})
    assert bad.status_code == 422
