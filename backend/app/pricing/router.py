"""Pricing endpoints (Person B). Local catalogue only; no network call in any endpoint."""

from __future__ import annotations

import logging
import time
import uuid

from fastapi import APIRouter, FastAPI, HTTPException
from pydantic import BaseModel

from .. import service
from . import storage
from ..schemas import BoQNode, Item
from .contracts import CostRecipe, CostRecipeSet, Estimate, EstimateRequest, PriceObservation
from .engine import calculate_estimate, input_hash
from .benchmark import BenchmarkMatch, BenchmarkResult, load_pool, match_items
from .bootstrap import ensure_catalogue
from .catalogue import get_catalogue as _sqlite_catalogue

logger = logging.getLogger("boq.pricing")
router = APIRouter(prefix="/api")

PROJECT_NOT_FOUND = "Projekt nicht gefunden."
_FILLED: set[str] = set()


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
