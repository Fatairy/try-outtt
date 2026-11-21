"""Projektinformationen (Name, Beschreibung, Auftraggeber) je Projekt.

Rangfolge je Feld: gespeicherte Nutzereingabe, verifiziertes Quellfeld (nur GAEB DA XML),
stabiler Demo-Wert. Verifiziert an den mitgelieferten X83-Dateien:
GAEB/PrjInfo/LblPrj (Projektbezeichnung, oft anonymisierter Platzhalter), NamePrj (Projektnummer),
GAEB/Award/BoQ/BoQInfo/LblBoQ (LV-Bezeichnung; BoQInfo/Name ist nur eine kurze LV-Nummer wie "01")
und GAEB/Award/OWN/Address/Name1 (Auftraggeber, kommt in einer Datei vor).
Es werden keine LV-Inhalte protokolliert.
"""

import json
import re
import sqlite3
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, FastAPI, HTTPException
from lxml import etree
from pydantic import BaseModel, ConfigDict, field_validator

from .config import get_settings

FIELDS = ("name", "description", "client")
MAX_LENGTH = {"name": 200, "description": 2000, "client": 200}
FIELD_LABEL = {"name": "Projektname", "description": "Beschreibung", "client": "Auftraggeber"}

Provenance = Literal["user", "source", "mock"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS project_details (
    project_id TEXT PRIMARY KEY REFERENCES project(id) ON DELETE CASCADE,
    name TEXT,
    description TEXT,
    client TEXT,
    provenance_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL
);
"""

# (Feldname, Pfad ab Wurzel, Kandidaten in Prioritaet) -- Pfade ohne Namespace.
SOURCE_PATHS: dict[str, tuple[tuple[str, ...], ...]] = {
    "name": (("GAEB", "PrjInfo", "LblPrj"), ("GAEB", "PrjInfo", "NamePrj")),
    "description": (("GAEB", "Award", "BoQ", "BoQInfo", "LblBoQ"),),
    "client": (("GAEB", "Award", "OWN", "Address", "Name1"),),
}


class FieldValue(BaseModel):
    value: str
    provenance: Provenance
    locator: str | None = None
    source_value: str | None = None


class ProjectDetailsFields(BaseModel):
    name: FieldValue
    description: FieldValue
    client: FieldValue


class ProjectDetails(BaseModel):
    project_id: str
    fields: ProjectDetailsFields
    updated_at: str | None = None


class ProjectDetailsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None
    client: str | None = None

    @field_validator("name", "description", "client", mode="before")
    @classmethod
    def _text_only(cls, value):
        if value is not None and not isinstance(value, str):
            raise ValueError("Der Wert muss ein Text sein.")
        return value


# ---------------------------------------------------------------- pure functions


def mock_number(project_id: str) -> str:
    """Stable number 001-999 derived from the project id."""
    return f"{zlib.crc32(project_id.encode('utf-8')) % 999 + 1:03d}"


def mock_values(project_id: str) -> dict[str, str]:
    number = mock_number(project_id)
    return {
        "name": f"Demo-Bauvorhaben {number}",
        "client": f"Musterauftraggeber {number}",
        "description": "Demobeschreibung — Projektumfang vom Nutzer zu ergänzen.",
    }


def normalize_edit(field: str, value: str | None) -> str | None:
    """Trim; empty or None clears the edit. Raises ValueError (German) when too long."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if len(text) > MAX_LENGTH[field]:
        raise ValueError(
            f"{FIELD_LABEL[field]} darf höchstens {MAX_LENGTH[field]} Zeichen lang sein."
        )
    return text


def _local(element: etree._Element) -> str:
    return etree.QName(element.tag).localname if isinstance(element.tag, str) else ""


def _find_path(root: etree._Element, path: tuple[str, ...]) -> str | None:
    if _local(root) != path[0]:
        return None
    nodes = [root]
    for name in path[1:]:
        nodes = [c for n in nodes for c in n if _local(c) == name]
        if not nodes:
            return None
    for node in nodes:
        text = " ".join("".join(node.itertext()).split())
        if text:
            return text
    return None


def extract_source_fields(data: bytes) -> dict[str, tuple[str, str]]:
    """Return {field: (value, locator)} from GAEB DA XML bytes; {} if unreadable."""
    try:
        parser = etree.XMLParser(
            resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False
        )
        root = etree.fromstring(data, parser)
    except Exception:  # noqa: BLE001 - jede defekte Datei faellt auf Demo-Werte zurueck
        return {}
    if root is None:
        return {}
    found: dict[str, tuple[str, str]] = {}
    for field, candidates in SOURCE_PATHS.items():
        for path in candidates:
            text = _find_path(root, path)
            if text:
                found[field] = (text, "/".join(path))
                break
    return found


def find_upload(project_id: str) -> Path | None:
    upload_dir = get_settings().upload_dir
    if not upload_dir.is_dir() or not re.fullmatch(r"[A-Za-z0-9_-]+", project_id):
        return None
    for path in sorted(upload_dir.glob(f"{project_id}.*")):
        if path.is_file():
            return path
    return None


def load_source_fields(project_id: str) -> dict[str, tuple[str, str]]:
    path = find_upload(project_id)
    if path is None or path.suffix.lower() not in (".x81", ".x82", ".x83", ".x84", ".x85",
                                                   ".x86", ".x87", ".x88", ".x89", ".xml"):
        return {}
    try:
        return extract_source_fields(path.read_bytes())
    except OSError:
        return {}


def resolve_fields(
    project_id: str,
    user: dict[str, str | None],
    source: dict[str, tuple[str, str]],
) -> ProjectDetailsFields:
    mocks = mock_values(project_id)
    result: dict[str, FieldValue] = {}
    for field in FIELDS:
        src = source.get(field)
        src_value = src[0] if src else None
        locator = src[1] if src else None
        edit = user.get(field)
        if edit:
            result[field] = FieldValue(
                value=edit, provenance="user", locator=locator, source_value=src_value
            )
        elif src:
            result[field] = FieldValue(
                value=src_value, provenance="source", locator=locator, source_value=src_value
            )
        else:
            result[field] = FieldValue(value=mocks[field], provenance="mock")
    return ProjectDetailsFields(**result)


# --------------------------------------------------------------------- storage


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    path = get_settings().database_path
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        with connection:
            yield connection
    finally:
        connection.close()


def _ensure_schema() -> None:
    # Instantiating the Store creates the project table (idempotent, no data is changed).
    from .service import get_store

    get_store()
    with _connect() as connection:
        connection.executescript(SCHEMA)


def _project_exists(project_id: str) -> bool:
    with _connect() as connection:
        return (
            connection.execute("SELECT 1 FROM project WHERE id = ?", (project_id,)).fetchone()
            is not None
        )


def _read_user(project_id: str) -> tuple[dict[str, str | None], str | None]:
    with _connect() as connection:
        row = connection.execute(
            "SELECT name, description, client, updated_at FROM project_details"
            " WHERE project_id = ?",
            (project_id,),
        ).fetchone()
    if row is None:
        return {}, None
    return {f: row[f] for f in FIELDS}, row["updated_at"]


def get_details(project_id: str) -> ProjectDetails | None:
    _ensure_schema()
    if not _project_exists(project_id):
        return None
    user, updated_at = _read_user(project_id)
    fields = resolve_fields(project_id, user, load_source_fields(project_id))
    return ProjectDetails(project_id=project_id, fields=fields, updated_at=updated_at)


def save_edits(project_id: str, edits: dict[str, str | None]) -> ProjectDetails | None:
    """Apply the given (already normalised) edits; None clears. Unlisted fields stay."""
    _ensure_schema()
    if not _project_exists(project_id):
        return None
    now = datetime.now(UTC).isoformat()
    with _connect() as connection:
        row = connection.execute(
            "SELECT name, description, client FROM project_details WHERE project_id = ?",
            (project_id,),
        ).fetchone()
        current = {f: row[f] for f in FIELDS} if row else dict.fromkeys(FIELDS)
        current.update(edits)
        provenance = {f: ("user" if current[f] else None) for f in FIELDS}
        connection.execute(
            """INSERT INTO project_details
            (project_id, name, description, client, provenance_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(project_id) DO UPDATE SET
              name = excluded.name, description = excluded.description,
              client = excluded.client, provenance_json = excluded.provenance_json,
              updated_at = excluded.updated_at""",
            (
                project_id,
                current["name"],
                current["description"],
                current["client"],
                json.dumps(provenance),
                now,
            ),
        )
    return get_details(project_id)


# ---------------------------------------------------------------------- routes

router = APIRouter()
NOT_FOUND = "Projekt nicht gefunden."


@router.get("/api/projects/{project_id}/details", response_model=ProjectDetails)
def read_project_details(project_id: str) -> ProjectDetails:
    details = get_details(project_id)
    if details is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return details


@router.patch("/api/projects/{project_id}/details", response_model=ProjectDetails)
def update_project_details(project_id: str, update: ProjectDetailsUpdate) -> ProjectDetails:
    edits: dict[str, str | None] = {}
    for field in update.model_fields_set:
        try:
            edits[field] = normalize_edit(field, getattr(update, field))
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
    details = save_edits(project_id, edits)
    if details is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return details


def setup(app: FastAPI) -> None:
    """Mount the routes and make sure the table exists."""
    _ensure_schema()
    app.include_router(router)
