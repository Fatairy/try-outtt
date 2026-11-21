import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from .schemas import (
    AnalysisResult,
    BoQNode,
    Finding,
    FindingReview,
    FindingReviewUpdate,
    Item,
    Project,
    ReviewStatus,
)

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS project (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    created_at TEXT NOT NULL,
    upload_path TEXT,
    data_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS boq_node (
    project_id TEXT NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    node_id TEXT NOT NULL,
    parent_id TEXT,
    position INTEGER NOT NULL,
    data_json TEXT NOT NULL,
    PRIMARY KEY (project_id, node_id)
);
CREATE TABLE IF NOT EXISTS item (
    project_id TEXT NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    item_id TEXT NOT NULL,
    node_id TEXT,
    oz TEXT NOT NULL,
    position INTEGER NOT NULL,
    data_json TEXT NOT NULL,
    PRIMARY KEY (project_id, item_id)
);
CREATE TABLE IF NOT EXISTS finding (
    project_id TEXT NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    finding_id TEXT NOT NULL,
    check_id TEXT NOT NULL,
    position INTEGER NOT NULL,
    data_json TEXT NOT NULL,
    PRIMARY KEY (project_id, finding_id)
);
CREATE TABLE IF NOT EXISTS finding_review (
    project_id TEXT NOT NULL,
    finding_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('open', 'confirmed', 'rejected')),
    comment TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (project_id, finding_id),
    FOREIGN KEY (project_id, finding_id)
        REFERENCES finding(project_id, finding_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS item_project_oz ON item(project_id, oz);
CREATE INDEX IF NOT EXISTS finding_project_check ON finding(project_id, check_id);
"""


class Store:
    def __init__(self, database_path: Path):
        self.database_path = database_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Commit on success, roll back on error and always close (releases the file on Windows)."""
        connection = sqlite3.connect(self.database_path)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(SCHEMA)

    def save(self, result: AnalysisResult, upload_path: Path | None = None) -> None:
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO project
                (id, filename, source_sha256, created_at, upload_path, data_json)
                VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    result.project.id,
                    result.project.filename,
                    result.project.source_sha256,
                    result.project.created_at.isoformat(),
                    str(upload_path) if upload_path else None,
                    result.project.model_dump_json(),
                ),
            )
            connection.executemany(
                """INSERT INTO boq_node
                (project_id, node_id, parent_id, position, data_json) VALUES (?, ?, ?, ?, ?)""",
                [
                    (
                        result.project.id,
                        node.id,
                        node.parent_id,
                        position,
                        node.model_dump_json(),
                    )
                    for position, node in enumerate(result.nodes)
                ],
            )
            connection.executemany(
                """INSERT INTO item
                (project_id, item_id, node_id, oz, position, data_json) VALUES (?, ?, ?, ?, ?, ?)""",
                [
                    (
                        result.project.id,
                        item.id,
                        item.node_id,
                        item.oz,
                        position,
                        item.model_dump_json(),
                    )
                    for position, item in enumerate(result.items)
                ],
            )
            connection.executemany(
                """INSERT INTO finding
                (project_id, finding_id, check_id, position, data_json) VALUES (?, ?, ?, ?, ?)""",
                [
                    (
                        result.project.id,
                        finding.id,
                        finding.check_id,
                        position,
                        finding.model_dump_json(),
                    )
                    for position, finding in enumerate(result.findings)
                ],
            )

    def get(self, project_id: str) -> AnalysisResult | None:
        with self._connect() as connection:
            project_row = connection.execute(
                "SELECT data_json FROM project WHERE id = ?", (project_id,)
            ).fetchone()
            if project_row is None:
                return None
            node_rows = connection.execute(
                "SELECT data_json FROM boq_node WHERE project_id = ? ORDER BY position",
                (project_id,),
            ).fetchall()
            item_rows = connection.execute(
                "SELECT data_json FROM item WHERE project_id = ? ORDER BY position",
                (project_id,),
            ).fetchall()
            finding_rows = connection.execute(
                "SELECT data_json FROM finding WHERE project_id = ? ORDER BY position",
                (project_id,),
            ).fetchall()
            review_rows = connection.execute(
                """SELECT finding_id, status, comment, updated_at FROM finding_review
                WHERE project_id = ?""",
                (project_id,),
            ).fetchall()
        return AnalysisResult(
            project=Project.model_validate_json(project_row["data_json"]),
            nodes=[BoQNode.model_validate_json(row["data_json"]) for row in node_rows],
            items=[Item.model_validate_json(row["data_json"]) for row in item_rows],
            findings=[Finding.model_validate_json(row["data_json"]) for row in finding_rows],
            reviews={
                row["finding_id"]: FindingReview(
                    status=ReviewStatus(row["status"]),
                    comment=row["comment"],
                    updated_at=datetime.fromisoformat(row["updated_at"]),
                )
                for row in review_rows
            },
        )

    def set_review(
        self, project_id: str, finding_id: str, update: FindingReviewUpdate
    ) -> FindingReview | None:
        """Store (insert or overwrite) the review of a finding. None if the finding is unknown."""
        updated_at = datetime.now(UTC)
        with self._connect() as connection:
            exists = connection.execute(
                "SELECT 1 FROM finding WHERE project_id = ? AND finding_id = ?",
                (project_id, finding_id),
            ).fetchone()
            if exists is None:
                return None
            connection.execute(
                """INSERT INTO finding_review (project_id, finding_id, status, comment, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(project_id, finding_id) DO UPDATE SET
                    status = excluded.status,
                    comment = excluded.comment,
                    updated_at = excluded.updated_at""",
                (
                    project_id,
                    finding_id,
                    update.status.value,
                    update.comment,
                    updated_at.isoformat(),
                ),
            )
        return FindingReview(status=update.status, comment=update.comment, updated_at=updated_at)

    def delete(self, project_id: str) -> tuple[bool, Path | None]:
        """Delete a project. Returns (found, stored upload path or None)."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT upload_path FROM project WHERE id = ?", (project_id,)
            ).fetchone()
            if row is None:
                return False, None
            connection.execute("DELETE FROM project WHERE id = ?", (project_id,))
        return True, Path(row["upload_path"]) if row["upload_path"] else None
