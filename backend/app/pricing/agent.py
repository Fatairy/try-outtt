"""RAG pricing agent (Claude Haiku 5.5). Plan: docs/claude/plans/rag-pricing-agent.md.

The model only JUDGES; it never delivers prices, totals or shares (CLAUDE.md):
  1. Retrieval (code): per BoQ item, top candidates from the price catalogue.
  2. Claude Haiku 5.5 (structured JSON, Pydantic): which candidate rows are the same work item
     (with literal quotes), optionally a cost-recipe PROPOSAL (material rows + consumption per unit,
     labour hours per unit + labour-rate row).
  3. Validation (code): ids must be among the item's candidates, quotes must occur literally,
     numbers must be plausible; otherwise the decision is dropped. Invalid JSON: one retry, then discard.
  4. Prices: always from the matched catalogue rows, computed in code (engine/benchmark).
Cost: accounted from response.usage, hard cap per run (default 1 EUR); results cached so a second
run of the same BoQ costs nothing. No BoQ content in logs.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Callable, Protocol

from pydantic import BaseModel, Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from ..config import PROJECT_ROOT
from ..rules.similarity import normalize_text
from ..schemas import Item
from . import catalogue
from .benchmark import BenchmarkRow, _unit, profile, similarity

logger = logging.getLogger("boq.pricing.agent")

PROMPT_VERSION = "agent-v1"
BATCH_SIZE = 20
MAX_EQUIVALENT_CANDIDATES = 8
MAX_MATERIAL_CANDIDATES = 6
MAX_LABOUR_CANDIDATES = 3
MIN_RETRIEVAL_SCORE = 0.25
# USD per 1M tokens for claude-haiku-5-5 (prompts <= 100K). EUR is booked 1:1 to USD, which
# over-states the EUR cost slightly (conservative for the cap).
PRICE_PER_MTOK = {"input": Decimal("0.10"), "output": Decimal("0.50"), "cache_write": Decimal("0.125"), "cache_read": Decimal("0.01")}


class AgentSettings(BaseSettings):
    anthropic_api_key: SecretStr | None = None
    pricing_agent_model: str = "claude-haiku-5-5"
    pricing_agent_max_eur: Decimal = Decimal("1.00")

    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")


# ---------------------------------------------------------------- model I/O schema


class RecipeMaterialOut(BaseModel):
    row_id: str = Field(description="ID of a MATERIAL candidate of this item")
    consumption: str = Field(description="Material units per ONE BoQ unit, decimal with point, e.g. '1.05'")


class RecipeProposalOut(BaseModel):
    materials: list[RecipeMaterialOut] = Field(default_factory=list)
    labour_hours_per_unit: str | None = Field(default=None, description="Hours per ONE BoQ unit, decimal with point")
    labour_row_id: str | None = Field(default=None, description="ID of a LABOUR candidate (hourly rate)")
    reason: str = Field(description="One short German sentence")


class ItemDecision(BaseModel):
    item_ref: str
    equivalent_row_ids: list[str] = Field(default_factory=list, description="Candidate rows that are the SAME work item")
    item_quote: str = Field(default="", description="Literal excerpt from the BoQ item text supporting the decision")
    row_quotes: list[str] = Field(default_factory=list, description="Literal excerpt from each equivalent row, same order")
    recipe: RecipeProposalOut | None = None


class BatchDecision(BaseModel):
    items: list[ItemDecision]


SYSTEM_PROMPT = """Du unterstützt einen Kalkulator bei der Preisermittlung für deutsche Leistungsverzeichnisse (LV).
Für jede LV-Position erhältst du Kandidaten aus einer Preisdatenbank:
- EQUIV: Einheitspreise vollständiger Leistungen (gleiche Einheit wie die Position).
- MATERIAL: Material-Einkaufspreise.
- LABOUR: Stundensätze.

Aufgaben je Position:
1. equivalent_row_ids: nur EQUIV-Kandidaten, die DIESELBE Leistung beschreiben (andere Formulierung erlaubt),
   mit gleichen Abmessungen/Klassen (DN, Dicke, Tiefe, Festigkeit). Im Zweifel leer lassen.
   Zu jeder gewählten Zeile ein wörtliches Zitat (row_quotes) und ein wörtliches Zitat aus der Position (item_quote).
2. recipe (optional, nur wenn kein EQUIV passt und die Leistung sinnvoll aus MATERIAL/LABOUR aufgebaut werden kann):
   Materialien mit Verbrauch je EINER LV-Einheit und Lohnstunden je EINER LV-Einheit mit einem LABOUR-Kandidaten.
   Nur realistische, vorsichtige Werte; sonst recipe weglassen.
Regeln: Nenne NIEMALS Preise oder Summen. Verwende nur IDs aus den Kandidaten der jeweiligen Position.
Zitate müssen wörtlich (zeichengenau) im jeweiligen Text vorkommen. Antworte ausschließlich im vorgegebenen JSON-Schema."""


# ---------------------------------------------------------------- candidates


@dataclass(frozen=True)
class Candidate:
    row_id: str
    kind: str  # EQUIV | MATERIAL | LABOUR
    text: str
    unit: str
    source: str


@dataclass
class ItemCandidates:
    item: Item
    equivalents: list[Candidate]
    materials: list[Candidate]
    labour: list[Candidate]

    def all_ids(self) -> dict[str, Candidate]:
        return {c.row_id: c for c in [*self.equivalents, *self.materials, *self.labour]}


def _material_rows() -> list[Candidate]:
    catalogue.init_catalogue()
    with catalogue.connect() as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            "SELECT observation_id, specification, unit, supplier, region, effective_date FROM price_observation "
            "WHERE cost_basis = 'material_supply' AND review_status != 'rejected' AND price IS NOT NULL "
            "AND coalesce(specification, '') <> ''"
        ).fetchall()
    result = []
    for row in rows:
        unit = (row["unit"] or "").strip()
        kind = "LABOUR" if _unit(unit) == "h" else "MATERIAL"
        label = ", ".join(x for x in (row["supplier"], row["region"], (row["effective_date"] or "")[:4]) if x)
        result.append(Candidate(row["observation_id"], kind, row["specification"], unit, label))
    return result


def build_candidates(items: list[Item], pool: list[BenchmarkRow], already_matched: set[str]) -> list[ItemCandidates]:
    materials = _material_rows()
    material_profiles = [(c, profile(c.text)) for c in materials if c.kind == "MATERIAL"]
    labour = [c for c in materials if c.kind == "LABOUR"]
    labour_profiles = [(c, profile(c.text)) for c in labour]
    pool_profiles = [(row, profile(row.text)) for row in pool]
    result = []
    for item in items:
        if not item.in_total or not item.short_text.strip() or item.id in already_matched or _unit(item.unit) is None:
            continue
        mine = profile(f"{item.short_text} {item.long_text[:300]}")
        unit = _unit(item.unit)
        equivalents = sorted(
            ((similarity(mine, p), r) for r, p in pool_profiles if r.unit == unit), key=lambda x: -x[0]
        )
        equivalents = [
            Candidate(r.observation_id, "EQUIV", r.text, r.unit, r.supplier or r.source_id)
            for score, r in equivalents[:MAX_EQUIVALENT_CANDIDATES]
            if score >= MIN_RETRIEVAL_SCORE
        ]
        mats = sorted(((similarity(mine, p), c) for c, p in material_profiles), key=lambda x: -x[0])
        mats = [c for score, c in mats[:MAX_MATERIAL_CANDIDATES] if score >= MIN_RETRIEVAL_SCORE]
        labs = sorted(((similarity(mine, p), c) for c, p in labour_profiles), key=lambda x: -x[0])
        labs = [c for _, c in labs[:MAX_LABOUR_CANDIDATES]] if mats else []
        if equivalents or mats:
            result.append(ItemCandidates(item, equivalents, mats, labs))
    return result


def _render_batch(batch: list[ItemCandidates]) -> str:
    lines = []
    for index, entry in enumerate(batch):
        item = entry.item
        lines.append(f"### Position P{index} | Einheit: {item.unit} | Kurztext: {item.short_text}")
        if item.long_text.strip():
            lines.append(f"Langtext: {' '.join(item.long_text.split())[:400]}")
        for c in [*entry.equivalents, *entry.materials, *entry.labour]:
            lines.append(f"- {c.kind} {c.row_id} [{c.unit}] ({c.source}): {c.text}")
    return "\n".join(lines)


# ---------------------------------------------------------------- validation


def _contains(text: str, quote: str) -> bool:
    return bool(quote.strip()) and normalize_text(quote) in normalize_text(text)


def _decimal(value: str | None, low: Decimal, high: Decimal) -> Decimal | None:
    if value is None:
        return None
    try:
        number = Decimal(str(value).replace(",", "."))
    except InvalidOperation:
        return None
    return number if number.is_finite() and low < number < high else None


@dataclass
class ValidatedDecision:
    item_id: str
    equivalent_ids: list[str] = field(default_factory=list)
    quotes: list[str] = field(default_factory=list)
    recipe: dict | None = None
    dropped: list[str] = field(default_factory=list)


def validate(decision: ItemDecision, entry: ItemCandidates) -> ValidatedDecision:
    result = ValidatedDecision(item_id=entry.item.id)
    candidates = entry.all_ids()
    item_text = f"{entry.item.short_text} {entry.item.long_text}"
    if decision.equivalent_row_ids:
        if not _contains(item_text, decision.item_quote):
            result.dropped.append("Zitat aus der Position nicht gefunden")
        else:
            for position, row_id in enumerate(decision.equivalent_row_ids):
                candidate = candidates.get(row_id)
                quote = decision.row_quotes[position] if position < len(decision.row_quotes) else ""
                if candidate is None or candidate.kind != "EQUIV":
                    result.dropped.append("Unbekannte oder unpassende Zeile")
                elif not _contains(candidate.text, quote):
                    result.dropped.append("Zitat aus der Preiszeile nicht gefunden")
                else:
                    result.equivalent_ids.append(row_id)
                    result.quotes.append(quote)
    recipe = decision.recipe
    if recipe and not result.equivalent_ids:
        materials = []
        for material in recipe.materials:
            candidate = candidates.get(material.row_id)
            consumption = _decimal(material.consumption, Decimal("0"), Decimal("10000"))
            if candidate is None or candidate.kind != "MATERIAL" or consumption is None:
                result.dropped.append("Ungültiges Material im Rezeptvorschlag")
                continue
            entry_note = None
            if _unit(candidate.unit) != _unit(entry.item.unit):
                entry_note = (
                    f"Einheit Material {candidate.unit} ≠ LV-Einheit {entry.item.unit}: Verbrauch muss die Umrechnung "
                    "(z. B. Dichte, Schichtdicke) enthalten – bitte prüfen"
                )
            materials.append({"row_id": material.row_id, "consumption": str(consumption), "unit": candidate.unit,
                              "text": candidate.text, "unit_note": entry_note})
        hours = _decimal(recipe.labour_hours_per_unit, Decimal("0"), Decimal("100"))
        labour = candidates.get(recipe.labour_row_id or "")
        if hours is not None and (labour is None or labour.kind != "LABOUR"):
            result.dropped.append("Ungültiger Stundensatz im Rezeptvorschlag")
            hours = None
        if materials or hours is not None:
            result.recipe = {
                "materials": materials,
                "labour_hours_per_unit": str(hours) if hours is not None else None,
                "labour_row_id": labour.row_id if hours is not None and labour else None,
                "labour_text": labour.text if hours is not None and labour else None,
                "reason": recipe.reason[:300],
            }
    return result


# ---------------------------------------------------------------- model calls, cost, cache


class ModelClient(Protocol):
    def __call__(self, system: str, user: str, model: str) -> tuple[BatchDecision, dict]: ...


def anthropic_client(settings: AgentSettings) -> ModelClient:
    import anthropic

    if settings.anthropic_api_key is None:
        raise RuntimeError("ANTHROPIC_API_KEY fehlt in .env")
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key.get_secret_value(), max_retries=2, timeout=90.0)

    def call(system: str, user: str, model: str) -> tuple[BatchDecision, dict]:
        response = client.messages.parse(
            model=model,
            max_tokens=8000,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": user}],
            output_format=BatchDecision,
        )
        usage = response.usage
        return response.parsed_output, {
            "input": usage.input_tokens or 0,
            "output": usage.output_tokens or 0,
            "cache_write": getattr(usage, "cache_creation_input_tokens", 0) or 0,
            "cache_read": getattr(usage, "cache_read_input_tokens", 0) or 0,
        }

    return call


def cost_eur(usage: dict) -> Decimal:
    return sum((Decimal(usage.get(k, 0)) * PRICE_PER_MTOK[k] / Decimal(1_000_000) for k in PRICE_PER_MTOK), Decimal("0"))


CACHE_SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_cache (key TEXT PRIMARY KEY, payload_json TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS agent_result (
    project_id TEXT NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    item_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (project_id, item_id)
);
"""


def _connect():
    return catalogue.connect()


def _cache_key(entry: ItemCandidates, model: str) -> str:
    payload = json.dumps(
        [PROMPT_VERSION, model, entry.item.short_text, entry.item.long_text[:400], entry.item.unit,
         sorted(entry.all_ids())],
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


@dataclass
class AgentRun:
    decisions: dict[str, ValidatedDecision] = field(default_factory=dict)
    cost_eur: Decimal = Decimal("0")
    calls: int = 0
    cached_items: int = 0
    considered_items: int = 0
    stopped_by_cap: bool = False
    discarded_batches: int = 0


def run_agent(
    project_id: str,
    entries: list[ItemCandidates],
    *,
    client: ModelClient,
    model: str,
    max_eur: Decimal,
    now: Callable[[], str],
) -> AgentRun:
    run = AgentRun(considered_items=len(entries))
    with _connect() as connection:
        connection.executescript(CACHE_SCHEMA)
        pending: list[tuple[ItemCandidates, str]] = []
        for entry in entries:
            key = _cache_key(entry, model)
            row = connection.execute("SELECT payload_json FROM agent_cache WHERE key = ?", (key,)).fetchone()
            if row:
                run.cached_items += 1
                run.decisions[entry.item.id] = validate(ItemDecision.model_validate_json(row[0]), entry)
            else:
                pending.append((entry, key))

    for start in range(0, len(pending), BATCH_SIZE):
        if run.cost_eur >= max_eur:
            run.stopped_by_cap = True
            break
        batch = pending[start : start + BATCH_SIZE]
        refs = {f"P{i}": pair for i, pair in enumerate(batch)}
        user = _render_batch([entry for entry, _ in batch])
        parsed = None
        for _attempt in range(2):  # one retry on invalid output (CLAUDE.md)
            try:
                parsed, usage = client(SYSTEM_PROMPT, user, model)
                run.calls += 1
                run.cost_eur += cost_eur(usage)
                if parsed is not None:
                    break
            except (ValidationError, ValueError) as error:
                logger.warning("agent_invalid_output type=%s", type(error).__name__)
            if run.cost_eur >= max_eur:
                break
        if parsed is None:
            run.discarded_batches += 1
            continue
        with _connect() as connection:
            connection.executescript(CACHE_SCHEMA)
            for decision in parsed.items:
                pair = refs.get(decision.item_ref)
                if pair is None:
                    continue
                entry, key = pair
                connection.execute(
                    "INSERT OR REPLACE INTO agent_cache (key, payload_json, created_at) VALUES (?, ?, ?)",
                    (key, decision.model_dump_json(), now()),
                )
                run.decisions[entry.item.id] = validate(decision, entry)

    with _connect() as connection:
        connection.executescript(CACHE_SCHEMA)
        connection.execute("DELETE FROM agent_result WHERE project_id = ?", (project_id,))
        connection.executemany(
            "INSERT INTO agent_result (project_id, item_id, payload_json, created_at) VALUES (?, ?, ?, ?)",
            [
                (project_id, d.item_id, json.dumps(d.__dict__, ensure_ascii=False), now())
                for d in run.decisions.values()
                if d.equivalent_ids or d.recipe
            ],
        )
    logger.info(
        "agent_run project=%s items=%d calls=%d cached=%d cost_eur=%s capped=%s",
        project_id, run.considered_items, run.calls, run.cached_items, run.cost_eur.quantize(Decimal("0.0001")), run.stopped_by_cap,
    )
    return run


def load_results(project_id: str) -> dict[str, dict]:
    with _connect() as connection:
        connection.executescript(CACHE_SCHEMA)
        rows = connection.execute(
            "SELECT item_id, payload_json FROM agent_result WHERE project_id = ?", (project_id,)
        ).fetchall()
    return {item_id: json.loads(payload) for item_id, payload in rows}
