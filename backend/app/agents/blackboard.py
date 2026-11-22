"""Shared store of the agents: small typed records per project, deleted with the project."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Iterator, TypeVar

from pydantic import BaseModel

from ..config import get_settings

T = TypeVar("T", bound=BaseModel)

SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_blackboard (
    project_id TEXT NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    key TEXT NOT NULL,
    value_json TEXT NOT NULL,
    PRIMARY KEY (project_id, kind, key)
);
"""

#: Results of a run; user inputs (inputs, schedule, company) survive a new run.
COMPUTED_KINDS = ("brief", "card", "group", "finding", "evidence", "suggested", "interval", "group_status", "item_price", "risk", "totals")


class SqliteBlackboard:
    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        path = get_settings().database_path
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path)
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.executescript(SCHEMA)
            with connection:
                yield connection
        finally:
            connection.close()

    def put(self, project_id: str, kind: str, key: str, value: BaseModel) -> None:
        with self._connect() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO agent_blackboard (project_id, kind, key, value_json) VALUES (?, ?, ?, ?)",
                (project_id, kind, key, value.model_dump_json()),
            )

    def get(self, project_id: str, kind: str, key: str, schema: type[T]) -> T | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT value_json FROM agent_blackboard WHERE project_id = ? AND kind = ? AND key = ?",
                (project_id, kind, key),
            ).fetchone()
        return schema.model_validate_json(row[0]) if row else None

    def all(self, project_id: str, kind: str, schema: type[T]) -> list[T]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT value_json FROM agent_blackboard WHERE project_id = ? AND kind = ? ORDER BY key",
                (project_id, kind),
            ).fetchall()
        return [schema.model_validate_json(row[0]) for row in rows]

    def clear_computed(self, project_id: str) -> None:
        with self._connect() as connection:
            connection.execute(
                f"DELETE FROM agent_blackboard WHERE project_id = ? AND kind IN ({','.join('?' * len(COMPUTED_KINDS))})",
                (project_id, *COMPUTED_KINDS),
            )


class MemoryBlackboard:
    """In-memory store for tests."""

    def __init__(self) -> None:
        self.data: dict[tuple[str, str, str], str] = {}

    def put(self, project_id: str, kind: str, key: str, value: BaseModel) -> None:
        self.data[(project_id, kind, key)] = value.model_dump_json()

    def get(self, project_id: str, kind: str, key: str, schema: type[T]) -> T | None:
        raw = self.data.get((project_id, kind, key))
        return schema.model_validate_json(raw) if raw else None

    def all(self, project_id: str, kind: str, schema: type[T]) -> list[T]:
        return [schema.model_validate_json(v) for (p, k, _), v in sorted(self.data.items()) if p == project_id and k == kind]

    def clear_computed(self, project_id: str) -> None:
        for key in [k for k in self.data if k[0] == project_id and k[1] in COMPUTED_KINDS]:
            del self.data[key]
