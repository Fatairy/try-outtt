"""Price catalogue (Person A): SQLite tables, imports and the frozen read interface for Person B.

Frozen interface for B (implemented by SqliteCatalogue / get_catalogue() at the end of this module,
returning B's contracts types; the module-level functions below are the storage layer):
    list_candidates(material_key, normalized_unit, region) -> list[PriceObservation]
    get_index(series_id, period) -> IndexPoint | None
    catalogue_version() -> str

This module only stores and returns observations. Eligibility gates, medians, conversions and
all other arithmetic belong to Person B. Money and rates are exact decimal TEXT, never REAL.
"""

import csv
import hashlib
import json
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.config import get_settings


class CostBasis(StrEnum):
    material_supply = "material_supply"
    direct_cost = "direct_cost"
    installed_selling_rate = "installed_selling_rate"
    planning_benchmark = "planning_benchmark"
    unknown = "unknown"


class ReviewStatus(StrEnum):
    accepted = "accepted"
    ready = "ready"
    needs_review = "needs_review"
    rejected = "rejected"


class TaxBasis(StrEnum):
    net = "net"
    gross = "gross"
    unknown = "unknown"


def _check_decimal_text(value: object) -> str | None:
    """Accept None or a finite decimal string. Floats are rejected (binary rounding)."""
    if value is None:
        return None
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError("decimal values must be strings, not floats")
    if isinstance(value, Decimal):
        value = str(value)
    if not isinstance(value, str):
        raise ValueError("decimal values must be strings")
    text = value.strip()
    try:
        number = Decimal(text)
    except InvalidOperation as error:
        raise ValueError("not a decimal string") from error
    if not number.is_finite():
        raise ValueError("decimal value must be finite")
    return text


_PERIOD = re.compile(r"\d{4}|\d{4}-Q[1-4]|\d{4}-(?:0[1-9]|1[0-2])")


def _check_iso_date(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        date.fromisoformat(value)
    except ValueError as error:
        raise ValueError("dates must be ISO (YYYY-MM-DD)") from error
    return value


# Internal storage records (A). B-facing types come from contracts.py via SqliteCatalogue below.
# Field names align with Person C's provisional frontend Evidence contract.
class PriceSource(BaseModel):
    source_id: str
    supplier: str
    url: str | None = None
    locator: str | None = None
    retrieval_date: str | None = None
    effective_date: str | None = None
    content_sha256: str | None = None
    region: str | None = None
    terms: str | None = None
    kind: str | None = None
    last_checked_at: str | None = None


# Internal storage record; SqliteCatalogue converts it to contracts.PriceObservation for B.
class PriceObservation(BaseModel):
    observation_id: str
    source_id: str
    supplier: str | None = None
    source_url: str | None = None
    source_sha256: str | None = None
    locator: str | None = None
    cost_basis: CostBasis
    specification: str | None = None
    price: str | None = None
    unit: str | None = None
    effective_date: str | None = None
    retrieval_date: str | None = None
    region: str | None = None
    delivery_basis: str | None = None
    material_family: str | None = None
    material_key: str | None = None
    spec_attributes: dict[str, str] = Field(default_factory=dict)
    product_code: str | None = None
    raw_price: str | None = None
    raw_unit: str | None = None
    currency: str = "EUR"
    tax_basis: TaxBasis = TaxBasis.unknown
    quantity_tier: str | None = None
    review_status: ReviewStatus = ReviewStatus.needs_review
    source_review_status: str | None = None
    review_reasons: list[str] = Field(default_factory=list)
    fingerprint: str | None = None

    @field_validator("price", mode="before")
    @classmethod
    def _price_is_decimal_text(cls, value: object) -> str | None:
        return _check_decimal_text(value)

    @field_validator("effective_date", "retrieval_date")
    @classmethod
    def _dates_are_iso(cls, value: str | None) -> str | None:
        return _check_iso_date(value)


# Internal storage record; SqliteCatalogue converts it to contracts.IndexPoint for B.
class IndexPoint(BaseModel):
    series_id: str = Field(min_length=1)
    period: str
    value: str
    base: str | None = None
    tax_basis: TaxBasis | None = None
    source_url: str | None = None
    retrieval_date: str | None = None

    @field_validator("value", mode="before")
    @classmethod
    def _value_is_decimal_text(cls, value: object) -> str:
        text = _check_decimal_text(value)
        if text is None:
            raise ValueError("index value is required")
        return text

    @field_validator("period")
    @classmethod
    def _period_format(cls, value: str) -> str:
        if not _PERIOD.fullmatch(value):
            raise ValueError("period must be YYYY, YYYY-Qn or YYYY-MM")
        return value

    @field_validator("retrieval_date")
    @classmethod
    def _retrieval_is_iso(cls, value: str | None) -> str | None:
        return _check_iso_date(value)


SCHEMA = """
CREATE TABLE IF NOT EXISTS price_source (
    source_id TEXT PRIMARY KEY,
    supplier TEXT NOT NULL,
    url TEXT,
    locator TEXT,
    retrieval_date TEXT,
    effective_date TEXT,
    content_sha256 TEXT,
    region TEXT,
    terms TEXT,
    kind TEXT,
    last_checked_at TEXT
);
CREATE TABLE IF NOT EXISTS price_observation (
    observation_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES price_source(source_id) ON DELETE RESTRICT,
    supplier TEXT,
    source_url TEXT,
    source_sha256 TEXT,
    locator TEXT,
    cost_basis TEXT NOT NULL CHECK (cost_basis IN
        ('material_supply','direct_cost','installed_selling_rate','planning_benchmark','unknown')),
    specification TEXT,
    price TEXT,
    unit TEXT,
    effective_date TEXT,
    retrieval_date TEXT,
    region TEXT,
    delivery_basis TEXT,
    material_family TEXT,
    material_key TEXT,
    spec_attributes_json TEXT NOT NULL DEFAULT '{}',
    product_code TEXT,
    raw_price TEXT,
    raw_unit TEXT,
    currency TEXT NOT NULL DEFAULT 'EUR',
    tax_basis TEXT NOT NULL CHECK (tax_basis IN ('net','gross','unknown')),
    quantity_tier TEXT,
    review_status TEXT NOT NULL CHECK (review_status IN
        ('accepted','ready','needs_review','rejected')),
    source_review_status TEXT,
    review_reasons_json TEXT NOT NULL DEFAULT '[]',
    fingerprint TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS price_index (
    series_id TEXT NOT NULL,
    period TEXT NOT NULL,
    value TEXT NOT NULL,
    base TEXT,
    tax_basis TEXT,
    source_url TEXT,
    retrieval_date TEXT,
    PRIMARY KEY (series_id, period)
);
CREATE INDEX IF NOT EXISTS idx_price_obs_lookup
    ON price_observation(material_key, unit, cost_basis, review_status);
"""


def _resolve(database_path: Path | None) -> Path:
    return Path(database_path) if database_path is not None else get_settings().database_path


@contextmanager
def connect(database_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Short transaction: commit on success, roll back on error, always close (Windows)."""
    path = _resolve(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        with connection:
            yield connection
    finally:
        connection.close()


def init_catalogue(database_path: Path | None = None) -> None:
    """Create the catalogue tables if missing. Safe to call repeatedly."""
    with connect(database_path) as connection:
        connection.executescript(SCHEMA)


# ---------------------------------------------------------------------------- normalisation

# PROVISIONAL cross-supplier alias table. Only one alias is defined; it is a construction
# judgement that has not been reviewed yet and needs confirmation by a construction reviewer.
FAMILY_ALIASES: dict[str, str] = {"frost-protection gravel": "frostschutzkies"}

_CONCRETE_KEY_ORDER = ("strength_class", "exposure_class", "consistency", "maximum_aggregate_mm")
_TRANSLITERATION = str.maketrans(
    {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}
)


def normalize_unit(raw: str | None) -> str | None:
    """Cubic/square metre variants -> 'm3'/'m2'; blank -> None; others kept verbatim."""
    if raw is None:
        return None
    text = raw.strip()
    if not text:
        return None
    if text in ("m³", "m3"):
        return "m3"
    if text in ("m²", "m2"):
        return "m2"
    return text


def canonical_decimal(text: str) -> str:
    """Exponent-free decimal text with at least two decimals; trailing zeros beyond that go."""
    number = Decimal(text.strip())
    if not number.is_finite():
        raise ValueError("decimal value must be finite")
    plain = format(number.normalize(), "f")
    whole, _, fraction = plain.partition(".")
    return f"{whole}.{fraction.ljust(2, '0')}"


def family_slug(name: str) -> str:
    key = " ".join(name.lower().split())
    if key in FAMILY_ALIASES:
        return FAMILY_ALIASES[key]
    text = key.translate(_TRANSLITERATION)
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def normalize_grading(text: str) -> str:
    cleaned = text.lower().replace("–", "-").replace("—", "-").replace("mm", "")
    return "".join(cleaned.split())


def build_material_key(family: str, attributes: dict[str, str]) -> str:
    """Family slug plus the normalised variant attributes in a fixed order."""
    if "strength_class" in attributes:
        parts = [attributes.get(name) or "?" for name in _CONCRETE_KEY_ORDER]
        return "|".join([family, *parts])
    if "grading" in attributes:
        parts = [normalize_grading(attributes["grading"])]
        if attributes.get("qualifier"):
            parts.append(attributes["qualifier"].strip().lower())
        return "|".join([family, *parts])
    return family


def fingerprint(observation: PriceObservation) -> str:
    """Stable dedup key: source, SKU-or-specification, date, tier, price, unit, cost basis."""
    if observation.product_code:
        identity = observation.product_code
    else:
        spec = " ".join((observation.specification or "").lower().split())
        identity = f"{spec}@{observation.locator or ''}"
    price = canonical_decimal(observation.price) if observation.price else ""
    parts = [
        observation.source_id,
        identity,
        observation.effective_date or "",
        observation.quantity_tier or "",
        price,
        observation.unit or "",
        observation.cost_basis.value,
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------- write side

_OBSERVATION_COLUMNS = (
    "observation_id, source_id, supplier, source_url, source_sha256, locator, cost_basis, "
    "specification, price, unit, effective_date, retrieval_date, region, delivery_basis, "
    "material_family, material_key, spec_attributes_json, product_code, raw_price, raw_unit, "
    "currency, tax_basis, quantity_tier, review_status, source_review_status, "
    "review_reasons_json, fingerprint"
)


def _upsert_source(connection: sqlite3.Connection, source: PriceSource) -> None:
    connection.execute(
        """INSERT INTO price_source
        (source_id, supplier, url, locator, retrieval_date, effective_date, content_sha256,
         region, terms, kind, last_checked_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(source_id) DO UPDATE SET
            supplier = excluded.supplier,
            url = excluded.url,
            locator = excluded.locator,
            retrieval_date = COALESCE(price_source.retrieval_date, excluded.retrieval_date),
            effective_date = excluded.effective_date,
            content_sha256 = COALESCE(excluded.content_sha256, price_source.content_sha256),
            region = excluded.region,
            terms = excluded.terms,
            kind = excluded.kind,
            last_checked_at = COALESCE(excluded.last_checked_at, price_source.last_checked_at)""",
        (
            source.source_id,
            source.supplier,
            source.url,
            source.locator,
            source.retrieval_date,
            source.effective_date,
            source.content_sha256,
            source.region,
            source.terms,
            source.kind,
            source.last_checked_at,
        ),
    )


def upsert_observations(
    observations: list[PriceObservation],
    source: PriceSource,
    *,
    checked_at: str | None = None,
    database_path: Path | None = None,
) -> tuple[int, int]:
    """Insert new quotes in one short transaction; return (inserted, skipped).

    A quote whose fingerprint already exists is skipped, so it keeps its original retrieval
    date and a refresh never duplicates rows. A changed price is a new quote (new fingerprint).
    """
    for observation in observations:
        if observation.source_id != source.source_id:
            raise ValueError(f"observation {observation.observation_id} does not match source")
    prepared = [(observation, fingerprint(observation)) for observation in observations]
    to_store = source.model_copy(update={"last_checked_at": checked_at or source.last_checked_at})
    inserted = skipped = 0
    with connect(database_path) as connection:
        _upsert_source(connection, to_store)
        for observation, digest in prepared:
            if connection.execute(
                "SELECT 1 FROM price_observation WHERE fingerprint = ?", (digest,)
            ).fetchone():
                skipped += 1
                continue
            observation_id = observation.observation_id
            if connection.execute(
                "SELECT 1 FROM price_observation WHERE observation_id = ?", (observation_id,)
            ).fetchone():
                observation_id = f"{observation_id}#{digest[:8]}"
            connection.execute(
                f"INSERT INTO price_observation ({_OBSERVATION_COLUMNS}) "
                f"VALUES ({', '.join('?' * 27)})",
                (
                    observation_id,
                    observation.source_id,
                    observation.supplier,
                    observation.source_url,
                    observation.source_sha256,
                    observation.locator,
                    observation.cost_basis.value,
                    observation.specification,
                    observation.price,
                    observation.unit,
                    observation.effective_date,
                    observation.retrieval_date,
                    observation.region,
                    observation.delivery_basis,
                    observation.material_family,
                    observation.material_key,
                    json.dumps(observation.spec_attributes, ensure_ascii=False, sort_keys=True),
                    observation.product_code,
                    observation.raw_price,
                    observation.raw_unit,
                    observation.currency,
                    observation.tax_basis.value,
                    observation.quantity_tier,
                    observation.review_status.value,
                    observation.source_review_status,
                    json.dumps(observation.review_reasons, ensure_ascii=False),
                    digest,
                ),
            )
            inserted += 1
    return inserted, skipped


def set_review_status(
    observation_id: str, status: ReviewStatus, database_path: Path | None = None
) -> None:
    """Record a reviewer decision (accepted/rejected/...) for one observation."""
    with connect(database_path) as connection:
        connection.execute(
            "UPDATE price_observation SET review_status = ? WHERE observation_id = ?",
            (ReviewStatus(status).value, observation_id),
        )


# ---------------------------------------------------------------------------- read side


def _read(fn, database_path: Path | None = None):
    """Run a read; create the tables on first use when the database has none yet."""
    try:
        with connect(database_path) as connection:
            return fn(connection)
    except sqlite3.OperationalError as error:
        if "no such table" not in str(error):
            raise
    init_catalogue(database_path)
    with connect(database_path) as connection:
        return fn(connection)


def _row_to_observation(row: sqlite3.Row) -> PriceObservation:
    data = dict(row)
    data["spec_attributes"] = json.loads(data.pop("spec_attributes_json"))
    data["review_reasons"] = json.loads(data.pop("review_reasons_json"))
    return PriceObservation(**data)


def list_candidates(
    material_key: str,
    normalized_unit: str | None,
    region: str | None = None,
    database_path: Path | None = None,
) -> list[PriceObservation]:
    """All non-rejected observations for an exact material key and unit (and region if given).

    No eligibility gates and no arithmetic here: B decides which candidates are usable.
    """
    unit = normalize_unit(normalized_unit)
    if unit is None:
        return []

    def query(connection: sqlite3.Connection) -> list[sqlite3.Row]:
        sql = (
            f"SELECT {_OBSERVATION_COLUMNS} FROM price_observation "
            "WHERE material_key = ? AND unit = ? AND review_status != 'rejected'"
        )
        parameters: list[str] = [material_key, unit]
        if region is not None:
            sql += " AND region = ?"
            parameters.append(region)
        return connection.execute(sql + " ORDER BY observation_id", parameters).fetchall()

    return [_row_to_observation(row) for row in _read(query, database_path)]


def catalogue_version(database_path: Path | None = None) -> str:
    """Hash of the accepted/ready observations and all index points; unchanged by other rows."""

    def query(connection: sqlite3.Connection) -> list:
        observations = connection.execute(
            "SELECT fingerprint, review_status, price, effective_date FROM price_observation "
            "WHERE review_status IN ('accepted', 'ready')"
        ).fetchall()
        points = connection.execute(
            "SELECT series_id, period, value, base, tax_basis FROM price_index"
        ).fetchall()
        return [
            sorted(list(row) for row in observations),
            sorted(list(row) for row in points),
        ]

    payload = json.dumps(_read(query, database_path), ensure_ascii=False, sort_keys=True)
    return "cat-" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------------------- importers
# Both importers only read their input files and are idempotent: the fingerprint dedup means a
# second run inserts nothing.

_KIND_TO_BASIS = {
    "supplier_material_supply": CostBasis.material_supply,
    "official_planning_benchmark": CostBasis.planning_benchmark,
}
_SPEC_FIELDS = {
    "strength_class": "strength_class",
    "exposure_class": "exposure_class",
    "consistency": "consistency",
    "maximum_aggregate_mm": "maximum_aggregate_mm",
    "grading_mm": "grading",
}


def _tax_basis(raw: str | None) -> TaxBasis:
    return TaxBasis(raw) if raw in ("net", "gross") else TaxBasis.unknown


def import_unit_prices(dir_path: Path, database_path: Path | None = None) -> dict[str, int]:
    """Import reviewed material and planning references (sources.json + references JSON)."""
    directory = Path(dir_path)
    sources = json.loads((directory / "sources.json").read_text(encoding="utf-8"))
    records = json.loads((directory / "unit_price_references.json").read_text(encoding="utf-8"))[
        "records"
    ]
    by_id = {entry["source_id"]: entry for entry in sources}
    for record in records:
        if record["source_id"] not in by_id:
            raise ValueError(f"unknown source_id {record['source_id']}")
    grouped: dict[str, list[PriceObservation]] = {}
    ignored = 0
    for record in records:
        basis = _KIND_TO_BASIS.get(record["reference_kind"])
        if basis is None:
            ignored += 1
            continue
        source = by_id[record["source_id"]]
        attributes = {
            target: str(record[field]) for field, target in _SPEC_FIELDS.items() if record.get(field)
        }
        family = family_slug(record["description"])
        reasons = ["tax_basis_unstated"] if record.get("tax_basis") == "unstated" else []
        status = (
            ReviewStatus.accepted
            if record["review_status"] == "source_verified_selected_fact"
            else ReviewStatus.needs_review
        )
        grouped.setdefault(record["source_id"], []).append(
            PriceObservation(
                observation_id=record["reference_id"],
                source_id=record["source_id"],
                supplier=source["publisher"],
                source_url=source.get("url"),
                source_sha256=source.get("sha256"),
                locator=f"PDF S. {record['pdf_page']}",
                cost_basis=basis,
                specification=record["description"],
                price=record["price_eur"],
                unit=normalize_unit(record.get("unit")),
                effective_date=record.get("effective_from"),
                retrieval_date=source.get("accessed_on"),
                region=source.get("region"),
                delivery_basis=None,
                material_family=family,
                material_key=build_material_key(family, attributes),
                spec_attributes=attributes,
                product_code=record.get("source_item_code"),
                raw_price=record["price_eur"],
                raw_unit=record.get("unit"),
                tax_basis=_tax_basis(record.get("tax_basis")),
                review_status=status,
                source_review_status=record["review_status"],
                review_reasons=reasons,
            )
        )
    inserted = skipped = 0
    for source_id, observations in grouped.items():
        entry = by_id[source_id]
        source_row = PriceSource(
            source_id=source_id,
            supplier=entry["publisher"],
            url=entry.get("url"),
            retrieval_date=entry.get("accessed_on"),
            effective_date=entry.get("effective_from"),
            content_sha256=entry.get("sha256"),
            region=entry.get("region"),
            terms=entry.get("scope"),
            kind=entry.get("kind"),
        )
        added, kept = upsert_observations(observations, source_row, database_path=database_path)
        inserted += added
        skipped += kept
    return {"inserted": inserted, "skipped": skipped, "ignored": ignored}


def import_price_catalogue(json_path: Path, database_path: Path | None = None) -> dict[str, int]:
    """Import the private project price catalogue as installed_selling_rate (never direct cost).

    Prices are the contractors' selling rates from priced bids. The valuation date stays null
    when the catalogue has none; nothing is inferred from file names. Each row gets its own
    material key so unreviewed work items are never grouped.
    """
    rows = json.loads(Path(json_path).read_text(encoding="utf-8"))["rows"]
    grouped: dict[str, list[PriceObservation]] = {}
    for row in rows:
        project = row["source_project_key"]
        file_sources = row.get("sources") or []
        status = (
            ReviewStatus.ready if row["review_status"] == "ready" else ReviewStatus.needs_review
        )
        grouped.setdefault(project, []).append(
            PriceObservation(
                observation_id=row["catalogue_id"],
                source_id=project,
                supplier=project,
                source_sha256=file_sources[0].get("sha256") if file_sources else None,
                locator=f"OZ {row['oz']}",
                cost_basis=CostBasis.installed_selling_rate,
                specification=row.get("short_description"),
                price=row["unit_price"],
                unit=normalize_unit(row.get("unit")),
                effective_date=row.get("price_date"),
                material_family="installed_work",
                material_key=f"installed_work|{row['catalogue_id']}",
                raw_price=row["unit_price"],
                raw_unit=row.get("unit"),
                currency=row.get("currency") or "EUR",
                tax_basis=TaxBasis.unknown,
                review_status=status,
                source_review_status=row["review_status"],
                review_reasons=list(row.get("review_reasons") or []),
            )
        )
    inserted = skipped = 0
    for project, observations in grouped.items():
        source_row = PriceSource(
            source_id=project, supplier=project, kind="project_price_observation"
        )
        added, kept = upsert_observations(observations, source_row, database_path=database_path)
        inserted += added
        skipped += kept
    return {"inserted": inserted, "skipped": skipped, "ignored": 0}


# ---------------------------------------------------------------------------- index and dates

INDEX_COLUMNS = [
    "series_id",
    "period",
    "value",
    "base",
    "tax_basis",
    "source_url",
    "retrieval_date",
]


def import_index_csv(path: Path, database_path: Path | None = None) -> dict[str, int]:
    """Import a REVIEWED index CSV. No index values are ever invented by this module.

    One transaction. An identical re-import is a no-op; a different value for an existing
    (series_id, period) raises ValueError (naming only series_id/period) and writes nothing.
    """
    with Path(path).open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != INDEX_COLUMNS:
            raise ValueError("index CSV header must be: " + ", ".join(INDEX_COLUMNS))
        rows = list(reader)
    points: dict[tuple[str, str], IndexPoint] = {}
    for number, row in enumerate(rows, start=2):
        try:
            point = IndexPoint(**{key: (row[key] or None) for key in INDEX_COLUMNS})
        except ValidationError as error:
            fields = sorted({str(item["loc"][0]) for item in error.errors()})
            raise ValueError(f"index CSV line {number}: invalid {', '.join(fields)}") from None
        key = (point.series_id, point.period)
        known = points.get(key)
        if known is not None and Decimal(known.value) != Decimal(point.value):
            raise ValueError(f"conflicting values for index {key[0]} {key[1]}")
        points.setdefault(key, point)
    inserted = unchanged = 0
    with connect(database_path) as connection:
        for (series_id, period), point in points.items():
            existing = connection.execute(
                "SELECT value FROM price_index WHERE series_id = ? AND period = ?",
                (series_id, period),
            ).fetchone()
            if existing is not None:
                if Decimal(existing["value"]) != Decimal(point.value):
                    raise ValueError(f"conflicting values for index {series_id} {period}")
                unchanged += 1
                continue
            connection.execute(
                "INSERT INTO price_index "
                "(series_id, period, value, base, tax_basis, source_url, retrieval_date) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    series_id,
                    period,
                    point.value,
                    point.base,
                    point.tax_basis.value if point.tax_basis else None,
                    point.source_url,
                    point.retrieval_date,
                ),
            )
            inserted += 1
    return {"inserted": inserted, "unchanged": unchanged}


def get_index(
    series_id: str, period: str, database_path: Path | None = None
) -> IndexPoint | None:
    """The reviewed index point for (series_id, period), or None when none was imported."""

    def query(connection: sqlite3.Connection) -> sqlite3.Row | None:
        return connection.execute(
            "SELECT series_id, period, value, base, tax_basis, source_url, retrieval_date "
            "FROM price_index WHERE series_id = ? AND period = ?",
            (series_id, period),
        ).fetchone()

    row = _read(query, database_path)
    return IndexPoint(**dict(row)) if row is not None else None


def observation_period(effective_date: str | None) -> str | None:
    """ISO date -> calendar quarter 'YYYY-Qn'; None stays None."""
    if effective_date is None:
        return None
    parsed = date.fromisoformat(effective_date)
    return f"{parsed.year}-Q{(parsed.month - 1) // 3 + 1}"


def date_basis_summary(database_path: Path | None = None) -> dict[str, dict[str, dict]]:
    """Per cost basis and material family: count, rows without date, distinct quarters.

    This exposes the same-period subset that the catalogue actually offers (the periods of the
    observation dates). It is NOT an official price index and does not adjust any price.
    """

    def query(connection: sqlite3.Connection) -> list[sqlite3.Row]:
        return connection.execute(
            "SELECT cost_basis, material_family, effective_date FROM price_observation "
            "WHERE review_status != 'rejected'"
        ).fetchall()

    summary: dict[str, dict[str, dict]] = {}
    for row in _read(query, database_path):
        family = row["material_family"] or "(ohne Familie)"
        entry = summary.setdefault(row["cost_basis"], {}).setdefault(
            family, {"count": 0, "null_effective_date": 0, "periods": set()}
        )
        entry["count"] += 1
        period = observation_period(row["effective_date"])
        if period is None:
            entry["null_effective_date"] += 1
        else:
            entry["periods"].add(period)
    for families in summary.values():
        for entry in families.values():
            entry["periods"] = sorted(entry["periods"])
    return summary


# ---------------------------------------------------------------------------- counts-only report


def catalogue_counts(database_path: Path | None = None) -> dict:
    """Counts only (no specification, description, OZ text or price) for the CLI report."""

    def query(connection: sqlite3.Connection) -> dict:
        def pairs(sql: str) -> list[tuple]:
            return [tuple(row) for row in connection.execute(sql).fetchall()]

        non_installed = (
            "cost_basis IN ('material_supply', 'planning_benchmark', 'direct_cost', 'unknown') "
            "AND review_status != 'rejected'"
        )
        missing = {}
        for row in connection.execute(
            "SELECT cost_basis, "
            "SUM(effective_date IS NULL), SUM(unit IS NULL), SUM(tax_basis = 'unknown'), "
            "SUM(region IS NULL), SUM(delivery_basis IS NULL) "
            "FROM price_observation GROUP BY cost_basis"
        ):
            missing[row[0]] = {
                "effective_date": row[1],
                "unit": row[2],
                "tax_basis_unknown": row[3],
                "region": row[4],
                "delivery_basis": row[5],
            }
        return {
            "sources": connection.execute("SELECT COUNT(*) FROM price_source").fetchone()[0],
            "by_basis_status": pairs(
                "SELECT cost_basis, review_status, COUNT(*) FROM price_observation "
                "GROUP BY cost_basis, review_status ORDER BY cost_basis, review_status"
            ),
            "families": pairs(
                "SELECT cost_basis, material_family, COUNT(*) FROM price_observation "
                f"WHERE {non_installed} GROUP BY cost_basis, material_family "
                "ORDER BY cost_basis, material_family"
            ),
            "keys": pairs(
                "SELECT cost_basis, material_key, COUNT(*) FROM price_observation "
                f"WHERE {non_installed} GROUP BY cost_basis, material_key "
                "ORDER BY cost_basis, material_key"
            ),
            "suppliers_per_family": pairs(
                "SELECT cost_basis, material_family, COUNT(DISTINCT COALESCE(supplier, source_id)) "
                f"FROM price_observation WHERE {non_installed} "
                "GROUP BY cost_basis, material_family ORDER BY cost_basis, material_family"
            ),
            "suppliers_per_key": pairs(
                "SELECT cost_basis, material_key, COUNT(DISTINCT COALESCE(supplier, source_id)) "
                f"FROM price_observation WHERE {non_installed} "
                "GROUP BY cost_basis, material_key ORDER BY cost_basis, material_key"
            ),
            "missing": missing,
            "index_points": connection.execute("SELECT COUNT(*) FROM price_index").fetchone()[0],
        }

    counts = _read(query, database_path)
    counts["date_basis"] = date_basis_summary(database_path)
    counts["catalogue_version"] = catalogue_version(database_path)
    return counts


# ---------------------------------------------------------------------------- adapter for Person B
#
# B's frozen contract (backend/app/pricing/contracts.py) expects an object with list_candidates,
# get_index and catalogue_version that returns B's own PriceObservation/IndexPoint types, plus the
# materials() list B's router uses for the material picker. The module-level functions above stay
# the storage layer; this adapter only converts rows. Rows whose price or unit is unknown are not
# offered as candidates (unknown stays unknown, never zero). No arithmetic, no network.

_CONTRACT_REVIEW = {"accepted": "accepted", "rejected": "rejected"}  # ready / needs_review -> pending


def _to_contract_observation(observation: "PriceObservation"):
    from . import contracts

    if observation.price is None or observation.unit is None:
        return None
    return contracts.PriceObservation(
        observation_id=observation.observation_id,
        source_id=observation.source_id,
        supplier=observation.supplier or observation.source_id,
        source_url=observation.source_url,
        locator=observation.locator,
        material_key=observation.material_key or "",
        specification=observation.specification or observation.material_key or "",
        cost_basis=contracts.CostBasis(observation.cost_basis.value),
        price=Decimal(observation.price),
        unit=observation.unit,
        currency=observation.currency,
        tax_basis=observation.tax_basis.value,
        effective_date=date.fromisoformat(observation.effective_date) if observation.effective_date else None,
        retrieval_date=date.fromisoformat(observation.retrieval_date) if observation.retrieval_date else None,
        region=observation.region,
        delivery_basis=observation.delivery_basis,
        quantity_tier=observation.quantity_tier,
        review_status=contracts.ReviewStatus(_CONTRACT_REVIEW.get(observation.review_status.value, "pending")),
        fingerprint=observation.fingerprint or observation.observation_id,
    )


class SqliteCatalogue:
    """Person A's SQLite catalogue behind B's frozen `contracts.Catalogue` protocol."""

    def __init__(self, database_path: Path | None = None):
        self.database_path = database_path
        init_catalogue(database_path)

    def list_candidates(self, material_key: str, normalized_unit: str, region: str | None):
        converted = (
            _to_contract_observation(o)
            for o in list_candidates(material_key, normalized_unit, region, self.database_path)
        )
        return [o for o in converted if o is not None]

    def get_index(self, series_id: str, period: str):
        from . import contracts

        point = get_index(series_id, period, self.database_path)
        if point is None:
            return None
        return contracts.IndexPoint(
            series_id=point.series_id,
            period=point.period,
            value=Decimal(point.value),
            tax_basis=point.tax_basis.value if point.tax_basis else "unknown",
            source=point.source_url or point.series_id,
        )

    def catalogue_version(self) -> str:
        return catalogue_version(self.database_path)

    def materials(self):
        """Non-rejected material-supply observations with a known price and unit, sorted by ID."""

        def query(connection: sqlite3.Connection) -> list[sqlite3.Row]:
            return connection.execute(
                f"SELECT {_OBSERVATION_COLUMNS} FROM price_observation "
                "WHERE cost_basis = 'material_supply' AND review_status != 'rejected' "
                "ORDER BY observation_id"
            ).fetchall()

        converted = (_to_contract_observation(_row_to_observation(r)) for r in _read(query, self.database_path))
        return [o for o in converted if o is not None]

    def reviewed_materials(self):
        """Only accepted material-supply observations (B's material picker)."""
        from . import contracts

        return [o for o in self.materials() if o.review_status is contracts.ReviewStatus.ACCEPTED]


def get_catalogue() -> SqliteCatalogue:
    """Drop-in replacement for interim_catalogue.get_catalogue (B switches the import in router.py)."""
    return SqliteCatalogue()
