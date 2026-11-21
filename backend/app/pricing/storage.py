"""Recipe and immutable estimate persistence (Person B).

Own tables in the existing SQLite file; project deletion cascades. Every estimate stores its
complete frozen inputs (request, recipes, item quantities, accepted observations, versions) and the
result, so it can be reloaded unchanged and replayed. Recalculation always inserts a new row.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Iterator

from ..config import get_settings
from .contracts import CostRecipe, Estimate

SCHEMA = """
CREATE TABLE IF NOT EXISTS item_cost_recipe (
    project_id TEXT NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    item_id TEXT NOT NULL,
    recipe_json TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (project_id, item_id)
);
CREATE TABLE IF NOT EXISTS price_estimate (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    input_hash TEXT NOT NULL,
    frozen_inputs_json TEXT NOT NULL,
    result_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS price_estimate_project ON price_estimate(project_id, created_at);
"""


def _path() -> Path:
    return get_settings().database_path


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    from ..service import get_store  # ensures the shared project table exists

    get_store()
    connection = sqlite3.connect(_path())
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(SCHEMA)
        yield connection
        connection.commit()
    finally:
        connection.close()


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def replace_recipes(project_id: str, recipes: list[CostRecipe]) -> None:
    stamp = now_iso()
    with connect() as connection:
        connection.execute("DELETE FROM item_cost_recipe WHERE project_id = ?", (project_id,))
        connection.executemany(
            "INSERT INTO item_cost_recipe (project_id, item_id, recipe_json, updated_at) VALUES (?, ?, ?, ?)",
            [(project_id, recipe.item_id, recipe.model_dump_json(), stamp) for recipe in recipes],
        )


def load_recipes(project_id: str) -> dict[str, CostRecipe]:
    with connect() as connection:
        rows = connection.execute(
            "SELECT recipe_json FROM item_cost_recipe WHERE project_id = ? ORDER BY item_id", (project_id,)
        ).fetchall()
    recipes = [CostRecipe.model_validate_json(row[0]) for row in rows]
    return {recipe.item_id: recipe for recipe in recipes}


def save_estimate(estimate: Estimate, input_hash: str, frozen_inputs: dict) -> None:
    with connect() as connection:
        connection.execute(
            "INSERT INTO price_estimate (id, project_id, created_at, input_hash, frozen_inputs_json, result_json)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                estimate.estimate_id,
                estimate.project_id,
                estimate.created_at,
                input_hash,
                json.dumps(frozen_inputs, sort_keys=True, default=str),
                estimate.model_dump_json(),
            ),
        )


def load_estimate(project_id: str, estimate_id: str) -> Estimate | None:
    with connect() as connection:
        row = connection.execute(
            "SELECT result_json FROM price_estimate WHERE id = ? AND project_id = ?", (estimate_id, project_id)
        ).fetchone()
    return Estimate.model_validate_json(row[0]) if row else None


def load_frozen_inputs(project_id: str, estimate_id: str) -> dict | None:
    with connect() as connection:
        row = connection.execute(
            "SELECT frozen_inputs_json FROM price_estimate WHERE id = ? AND project_id = ?", (estimate_id, project_id)
        ).fetchone()
    return json.loads(row[0]) if row else None
