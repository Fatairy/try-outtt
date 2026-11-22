"""Pricing endpoints (Person B). Local catalogue only; no network call in any endpoint."""

from __future__ import annotations

import hashlib
import logging
import time
import uuid

from fastapi import APIRouter, FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from .. import service
from . import storage
from decimal import Decimal

from ..rules.similarity import normalize_text
from ..schemas import BoQNode, Item
from .contracts import CostRecipe, CostRecipeSet, Estimate, EstimateRequest, PriceObservation, RecipeMaterial
from .engine import calculate_estimate, input_hash
from .benchmark import BenchmarkMatch, BenchmarkResult, load_pool, match_items
from .bootstrap import ensure_catalogue
from .catalogue import get_catalogue as _sqlite_catalogue

logger = logging.getLogger("boq.pricing")
router = APIRouter(prefix="/api")

PROJECT_NOT_FOUND = "Projekt nicht gefunden."
_FILLED: set[str] = set()


def _merge_agent_matches(project_id: str, benchmarks: BenchmarkResult, pool: list) -> None:
    """Adds rows the agent judged equivalent (quotes verified) for items without a rule-based match."""
    from . import agent

    by_id = {row.observation_id: row for row in pool}
    excluded = {source for source, _, _ in benchmarks.excluded_sources}
    for item_id, decision in agent.load_results(project_id).items():
        if item_id in benchmarks.matches or not decision.get("equivalent_ids"):
            continue
        rows = [by_id[i] for i in decision["equivalent_ids"] if i in by_id and by_id[i].source_id not in excluded]
        if rows:
            benchmarks.matches[item_id] = BenchmarkMatch(rows=rows, similarities=[0.0] * len(rows))


def get_catalogue():
    """Person A's SQLite catalogue, filled from the tracked inputs once per database file."""
    from ..config import get_settings

    path = str(get_settings().database_path)
    if path not in _FILLED:
        ensure_catalogue()
        _FILLED.add(path)
    return _sqlite_catalogue()


def _project(project_id: str):
    result = service.get_result(project_id)
    if result is None:
        raise HTTPException(status_code=404, detail=PROJECT_NOT_FOUND)
    return result


class MaterialOption(BaseModel):
    material_key: str
    label: str
    unit: str
    price: str
    supplier: str
    effective_date: str | None
    source_url: str | None
    locator: str | None


@router.get("/pricing/materials", response_model=list[MaterialOption])
def list_materials() -> list[MaterialOption]:
    """Reviewed material observations available for cost recipes."""
    return [
        MaterialOption(
            material_key=o.material_key,
            label=o.specification,
            unit=o.unit,
            price=str(o.price),
            supplier=o.supplier,
            effective_date=o.effective_date.isoformat() if o.effective_date else None,
            source_url=o.source_url,
            locator=o.locator,
        )
        for o in get_catalogue().reviewed_materials()
    ]


@router.get("/projects/{project_id}/cost-recipes", response_model=CostRecipeSet)
def get_recipes(project_id: str) -> CostRecipeSet:
    _project(project_id)
    return CostRecipeSet(recipes=list(storage.load_recipes(project_id).values()))


@router.put("/projects/{project_id}/cost-recipes", response_model=CostRecipeSet)
def put_recipes(project_id: str, body: CostRecipeSet) -> CostRecipeSet:
    result = _project(project_id)
    item_ids = {item.id for item in result.items}
    unknown = [recipe.item_id for recipe in body.recipes if recipe.item_id not in item_ids]
    if unknown:
        raise HTTPException(status_code=422, detail="Kostenansatz für eine unbekannte Position.")
    if len({recipe.item_id for recipe in body.recipes}) != len(body.recipes):
        raise HTTPException(status_code=422, detail="Je Position ist nur ein Kostenansatz erlaubt.")
    storage.replace_recipes(project_id, body.recipes)
    return CostRecipeSet(recipes=list(storage.load_recipes(project_id).values()))


@router.post("/projects/{project_id}/estimates", response_model=Estimate)
def create_estimate(project_id: str, request: EstimateRequest) -> Estimate:
    result = _project(project_id)
    catalogue = get_catalogue()
    recipes = storage.load_recipes(project_id)
    started = time.perf_counter()
    get_catalogue()  # make sure the catalogue is filled before matching benchmarks
    pool, source_texts = load_pool()
    benchmarks = match_items(result.items, pool, source_texts)
    _merge_agent_matches(project_id, benchmarks, pool)
    estimate = calculate_estimate(
        project_id=project_id,
        estimate_id=str(uuid.uuid4()),
        created_at=storage.now_iso(),
        items=result.items,
        nodes=result.nodes,
        recipes=recipes,
        catalogue=catalogue,
        request=request,
        benchmarks=benchmarks,
    )
    used_keys = {m.material_key for recipe in recipes.values() for m in recipe.materials}
    frozen = {
        "request": request.model_dump(mode="json"),
        "recipes": [recipe.model_dump(mode="json") for recipe in recipes.values()],
        "project_id": project_id,
        "estimate_id": estimate.estimate_id,
        "created_at": estimate.created_at,
        "items": [item.model_dump(mode="json") for item in result.items],
        "nodes": [node.model_dump(mode="json") for node in result.nodes],
        "observations": [
            o.model_dump(mode="json") for o in catalogue.materials() if o.material_key in used_keys
        ],
        "versions": estimate.versions,
        "benchmarks": {
            "matches": {item_id: match.to_json() for item_id, match in benchmarks.matches.items()},
            "excluded_sources": [list(entry) for entry in benchmarks.excluded_sources],
            "pool_size": benchmarks.pool_size,
        },
    }
    storage.save_estimate(estimate, input_hash(frozen), frozen)
    logger.info(
        "estimate_created project=%s items=%d priced=%d ms=%d",
        project_id,
        estimate.coverage.active_items,
        estimate.coverage.priced_items,
        int((time.perf_counter() - started) * 1000),
    )
    return estimate


@router.get("/projects/{project_id}/estimates/{estimate_id}", response_model=Estimate)
def get_estimate(project_id: str, estimate_id: str) -> Estimate:
    _project(project_id)
    estimate = storage.load_estimate(project_id, estimate_id)
    if estimate is None:
        raise HTTPException(status_code=404, detail="Kalkulation nicht gefunden.")
    return estimate


class FrozenCatalogue:
    """Catalogue rebuilt from an estimate's frozen observations (replay without the live catalogue)."""

    def __init__(self, observations: list[PriceObservation], version: str):
        self.observations = observations
        self.version = version

    def list_candidates(self, material_key: str, normalized_unit: str, region: str | None) -> list[PriceObservation]:
        return [o for o in self.observations if o.material_key == material_key]

    def get_index(self, series_id: str, period: str):
        return None

    def catalogue_version(self) -> str:
        return self.version


def replay(frozen: dict) -> Estimate:
    """Recalculates an estimate exclusively from its frozen inputs."""
    return calculate_estimate(
        project_id=frozen["project_id"],
        estimate_id=frozen["estimate_id"],
        created_at=frozen["created_at"],
        items=[Item.model_validate(item) for item in frozen["items"]],
        nodes=[BoQNode.model_validate(node) for node in frozen["nodes"]],
        recipes={r["item_id"]: CostRecipe.model_validate(r) for r in frozen["recipes"]},
        catalogue=FrozenCatalogue(
            [PriceObservation.model_validate(o) for o in frozen["observations"]], frozen["versions"]["catalogue"]
        ),
        request=EstimateRequest.model_validate(frozen["request"]),
        benchmarks=_frozen_benchmarks(frozen.get("benchmarks")),
    )


def _frozen_benchmarks(data: dict | None) -> BenchmarkResult | None:
    if data is None:
        return None
    return BenchmarkResult(
        matches={item_id: BenchmarkMatch.from_json(match) for item_id, match in data["matches"].items()},
        excluded_sources=[(entry[0], entry[1], entry[2]) for entry in data["excluded_sources"]],
        pool_size=data["pool_size"],
    )


def setup(app: FastAPI) -> None:
    app.include_router(router)


__all__ = ["router", "setup", "CostRecipe"]


# ---------------------------------------------------------------- F4.1 own price references


class PriceReferenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=2, max_length=80)
    year: StrictInt = Field(ge=1990, le=2100)


class PriceReferenceResult(BaseModel):
    source_id: str
    added: int
    unchanged: int
    skipped_without_price_or_text: int


@router.post("/projects/{project_id}/price-reference", response_model=PriceReferenceResult)
def add_price_reference(project_id: str, body: PriceReferenceRequest) -> PriceReferenceResult:
    """F4.1: stores the priced items of an uploaded BoQ as comparison prices (text, unit, EP, project, year)."""
    from . import catalogue as store

    result = _project(project_id)
    get_catalogue()
    label = " ".join(body.label.split())
    source_id = "REF:" + hashlib.sha256(f"{label}|{body.year}".encode()).hexdigest()[:12]
    source = store.PriceSource(
        source_id=source_id,
        supplier=f"{label} ({body.year})",
        locator=result.project.filename,
        effective_date=None,
        kind="user_price_reference",
        terms="Vom Nutzer übernommenes, bepreistes LV (eigene Daten)",
    )
    observations, skipped, duplicates = [], 0, 0
    with store.connect() as connection:
        existing = {
            (normalize_text(text or ""), (unit or "").strip().casefold(), str(Decimal(str(price))))
            for text, unit, price, source in connection.execute(
                "SELECT specification, unit, price, source_id FROM price_observation "
                "WHERE cost_basis = 'installed_selling_rate' AND price IS NOT NULL"
            ).fetchall()
            if source != source_id
        }
    for item in result.items:
        text = item.short_text.strip()
        if item.unit_price is None or item.unit_price < 0 or not text or not (item.unit or "").strip() or not item.in_total:
            skipped += 1
            continue
        key = (normalize_text(text), item.unit.strip().casefold(), str(Decimal(str(item.unit_price))))
        if key in existing:
            duplicates += 1  # already in the catalogue from another source: do not count it twice
            continue
        observations.append(
            store.PriceObservation(
                observation_id=f"{source_id}:{item.oz}",
                source_id=source_id,
                supplier=f"{label} ({body.year})",
                locator=f"OZ {item.oz}",
                cost_basis=store.CostBasis.installed_selling_rate,
                specification=text,
                price=str(item.unit_price),
                unit=item.unit,
                material_family="user_reference",
                material_key=f"{source_id}|{item.oz}",
                tax_basis=store.TaxBasis.net,
                review_status=store.ReviewStatus.ready,
                source_review_status="ready",
                review_reasons=[f"user_reference_year_{body.year}"],
            )
        )
    if not observations and not duplicates:
        raise HTTPException(status_code=422, detail="Dieses LV enthält keine bepreisten Positionen mit Text und Einheit.")
    added, unchanged = store.upsert_observations(observations, source) if observations else (0, 0)
    unchanged += duplicates
    logger.info("price_reference_added project=%s rows=%d skipped=%d", project_id, added, skipped)
    return PriceReferenceResult(source_id=source_id, added=added, unchanged=unchanged, skipped_without_price_or_text=skipped)


# ---------------------------------------------------------------- RAG pricing agent (Haiku 5.5)


class AgentRunResult(BaseModel):
    considered_items: int
    matched_items: int
    proposals: int
    calls: int
    cached_items: int
    cost_eur: str
    max_eur: str
    stopped_by_cap: bool
    discarded_batches: int
    model: str


@router.post("/projects/{project_id}/agent-run", response_model=AgentRunResult)
def run_pricing_agent(project_id: str) -> AgentRunResult:
    from . import agent

    result = _project(project_id)
    settings = agent.AgentSettings()
    if settings.anthropic_api_key is None:
        raise HTTPException(status_code=503, detail="KI-Abgleich nicht verfügbar: ANTHROPIC_API_KEY fehlt in .env.")
    get_catalogue()
    pool, source_texts = load_pool()
    deterministic = match_items(result.items, pool, source_texts)
    excluded = {source for source, _, _ in deterministic.excluded_sources}
    usable_pool = [row for row in pool if row.source_id not in excluded]
    entries = agent.build_candidates(result.items, usable_pool, set(deterministic.matches))
    try:
        run = agent.run_agent(
            project_id, entries, client=agent.anthropic_client(settings), model=settings.pricing_agent_model,
            max_eur=settings.pricing_agent_max_eur, now=storage.now_iso,
        )
    except Exception as error:  # noqa: BLE001 - network/auth problems must not crash the app
        logger.warning("agent_failed type=%s", type(error).__name__)
        raise HTTPException(status_code=502, detail="Der KI-Abgleich ist fehlgeschlagen. Bitte später erneut versuchen.") from None
    return AgentRunResult(
        considered_items=run.considered_items,
        matched_items=sum(1 for d in run.decisions.values() if d.equivalent_ids),
        proposals=sum(1 for d in run.decisions.values() if d.recipe),
        calls=run.calls,
        cached_items=run.cached_items,
        cost_eur=str(run.cost_eur.quantize(Decimal("0.0001"))),
        max_eur=str(settings.pricing_agent_max_eur),
        stopped_by_cap=run.stopped_by_cap,
        discarded_batches=run.discarded_batches,
        model=settings.pricing_agent_model,
    )


@router.get("/projects/{project_id}/agent-results")
def get_agent_results(project_id: str) -> dict:
    from . import agent

    _project(project_id)
    return agent.load_results(project_id)


@router.post("/projects/{project_id}/agent-proposals/{item_id}/accept", response_model=CostRecipe)
def accept_agent_proposal(project_id: str, item_id: str) -> CostRecipe:
    """User confirmation of a model recipe proposal: becomes a normal cost recipe (prices from the DB, maths in code)."""
    from . import agent
    from . import catalogue as store

    result = _project(project_id)
    proposal = agent.load_results(project_id).get(item_id, {}).get("recipe")
    if not proposal or item_id not in {item.id for item in result.items}:
        raise HTTPException(status_code=404, detail="Kein KI-Vorschlag für diese Position.")
    with store.connect() as connection:
        def row(observation_id: str):
            return connection.execute(
                "SELECT observation_id, material_key, unit, price FROM price_observation WHERE observation_id = ?",
                (observation_id,),
            ).fetchone()

        materials = []
        for material in proposal["materials"]:
            found = row(material["row_id"])
            if found is None or not found[1]:
                raise HTTPException(status_code=409, detail="Ein vorgeschlagenes Material ist nicht mehr im Katalog.")
            materials.append(
                RecipeMaterial(material_key=found[1], unit=found[2], consumption=Decimal(material["consumption"]),
                               confirm_point_price=True, confirm_terms=True)
            )
        labour = None
        if proposal.get("labour_row_id") and proposal.get("labour_hours_per_unit"):
            rate = row(proposal["labour_row_id"])
            if rate is None or rate[3] is None:
                raise HTTPException(status_code=409, detail="Der vorgeschlagene Stundensatz ist nicht mehr im Katalog.")
            labour = (Decimal(proposal["labour_hours_per_unit"]) * Decimal(str(rate[3]))).quantize(Decimal("0.0001"))
    # Confirming the proposal reviews the rows it uses (the user saw them in the item details).
    for material in proposal["materials"]:
        store.set_review_status(material["row_id"], store.ReviewStatus.accepted)
    if proposal.get("labour_row_id") and labour is not None:
        store.set_review_status(proposal["labour_row_id"], store.ReviewStatus.accepted)
    recipe = CostRecipe(
        item_id=item_id,
        materials=materials,
        labour=labour,
        included_elsewhere=[c for c in ("equipment", "transport")] + ([] if labour is not None else ["labour"]),
        author="KI-Vorschlag (bestätigt)",
        note=(proposal.get("reason") or "")[:500],
    )
    recipes = storage.load_recipes(project_id)
    recipes[item_id] = recipe
    storage.replace_recipes(project_id, list(recipes.values()))
    return recipe
