# Frozen contracts for all work packages

Every implementing agent reads **only** `CLAUDE.md` (auto-loaded), this file and its own package file in `docs/agents/packages/`. Everything a package needs from existing code is quoted in section 3, so agents do not open existing modules unless their package file lists them under "May read".
Changing a contract means editing this file first, in a separate commit, and naming the affected packages.

## 1 Shared Python module `backend/app/agents/contracts.py` (created verbatim by P0)

```python
"""Frozen contracts of the agentic analysis (docs/agents/CONTRACTS.md). Decimal money, no floats."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Literal, Protocol, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T", bound=BaseModel)


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


# ------------------------------------------------------------------ inputs (built by P9 adapters)
class ItemView(_Frozen):
    item_id: str
    oz: str
    title_id: str | None
    title_name: str
    short_text: str
    long_text: str
    unit: str | None
    quantity: Decimal | None
    in_total: bool                       # False for contingency/alternative items
    uploaded_ep: Decimal | None          # source unit price, never changed


class TitleView(_Frozen):
    title_id: str
    parent_id: str | None
    name: str
    remarks: tuple[str, ...] = ()        # preliminary remarks


class ProjectBrief(_Frozen):
    project_name: str
    client: str
    description: str
    country: Literal["DE"] = "DE"
    trades: tuple[str, ...]              # distinct domains after P3, empty before
    titles: tuple[str, ...]
    item_count: int
    priced_upload: bool                  # True if the upload carries unit prices


class Company(_Frozen):
    overhead: Decimal = Decimal("0")     # fraction of direct cost
    risk: Decimal = Decimal("0")         # fraction of cost incl. overhead
    margin: Decimal = Decimal("0")       # gross margin, 0 <= margin < 1


# ------------------------------------------------------------------ Skimmer (P3, P4)
class Domain(StrEnum):
    ERDARBEITEN = "Erdarbeiten"
    ABBRUCH = "Abbruch/Entsorgung"
    BETON = "Beton"
    BEWEHRUNG = "Bewehrung/Stahl"
    MAUERWERK = "Mauerwerk"
    ASPHALT = "Asphalt"
    PFLASTER = "Pflaster"
    ENTWAESSERUNG = "Entwässerung"
    LANDSCHAFT = "Landschaftsbau"
    BAUSTELLE = "Baustelleneinrichtung"
    AUSSTATTUNG = "Ausstattung"
    SONSTIGES = "Sonstiges"


class SortLabel(_Frozen):                # model output, one per item
    ref: str                             # short ref "i1", "i2" ... mapped to item_id in code
    domain: Domain
    material_family: str = Field(max_length=40)
    work_type: str = Field(max_length=40)


class SortAnswer(_Frozen):
    labels: list[SortLabel]


class Group(_Frozen):
    group_id: str                        # sha1 of the key, 12 hex chars
    domain: Domain
    material_family: str
    work_type: str
    unit: str                            # canonical unit, "" if none
    member_ids: tuple[str, ...]          # item_ids in BoQ order
    representative_id: str               # member with the largest quantity, then first in order


class Specificity(StrEnum):
    SPECIFIC = "specific"
    PARTIAL = "partial"
    VAGUE = "vague"


class ItemCard(_Frozen):
    item_id: str
    group_id: str
    specificity: Specificity
    deviation: bool                      # differs from its group (grade, thickness, quantity)
    deviation_reason: str | None = Field(default=None, max_length=200)
    quote: str | None = Field(default=None, max_length=400)   # literal, verified


CheckId = Literal["L01", "L02", "L03", "L04", "L05", "L06",
                  "N01", "N02", "N03", "N04", "N05", "N06", "N07", "N08"]


class SkimFinding(_Frozen):
    check_id: CheckId
    item_ids: tuple[str, ...]
    quote: str = Field(min_length=3, max_length=400)          # literal, verified
    reasoning: str = Field(min_length=10, max_length=600)     # German
    severity: Literal["high", "medium", "low"]
    category: Literal["error", "risk", "change_order"]
    change_order_class: Literal["quantity", "changed", "additional"] | None = None


# ------------------------------------------------------------------ evidence and inputs (P5)
class EvidenceKind(StrEnum):
    MATERIAL = "material"                # supplier material price, net EUR per unit
    HOURLY_RATE = "hourly_rate"          # earlier-project hourly rate (unit h)
    INSTALLED_RATE = "installed_rate"    # earlier-project selling rate; plausibility only
    INDEX = "index"                      # inflation bound per year


class EvidenceItem(_Frozen):
    evidence_id: str                     # catalogue observation_id or "input:<field>"
    kind: EvidenceKind
    label: str = Field(max_length=80)    # generic label, never catalogue source text
    unit: str
    value: Decimal
    price_date: date | None
    match_score: Decimal | None = None


class EvidencePack(_Frozen):
    group_id: str
    items: tuple[EvidenceItem, ...]
    missing: tuple[str, ...] = ()        # German reasons, e.g. "Keine Materialpreise"


class MaterialUse(_Frozen):
    material_family: str
    unit: str                            # unit of the material price
    consumption: Decimal                 # material units per BoQ unit
    evidence_ids: tuple[str, ...]        # allowed anchors (EvidenceKind.MATERIAL)


class GroupInputs(_Frozen):              # entered by the estimator once per group
    group_id: str
    materials: tuple[MaterialUse, ...] = ()
    hours_per_unit: Decimal | None = None
    hourly_rate_ids: tuple[str, ...] = ()          # EvidenceKind.HOURLY_RATE
    transport_per_unit: Decimal | None = None
    equipment_per_unit: Decimal | None = None
    band: Decimal = Decimal("0.25")                # ± band for estimator values
    inflation_min: Decimal = Decimal("0")          # per year, per component the same in v1
    inflation_max: Decimal = Decimal("0")


class TitleSchedule(_Frozen):
    title_id: str
    start: date
    duration_months: int = Field(ge=1, le=120)


# ------------------------------------------------------------------ negotiation (P1, P6)
class Side(StrEnum):
    SELLER = "seller"
    BUYER = "buyer"


class Component(StrEnum):
    MATERIAL = "material"
    MANPOWER = "manpower"
    LOGISTICS = "logistics"
    INFLATION = "inflation"


class LeverGrid(_Frozen):
    lever_id: str                        # e.g. "material:0:anchor", "material:0:waste",
                                         # "manpower:hours", "manpower:rate",
                                         # "logistics:transport", "logistics:equipment", "inflation:g"
    component: Component
    values: tuple[Decimal, ...]          # ascending; a higher index never lowers the price
    attest: tuple[str, ...]              # per value: evidence_id, "input", "index" or "" (unattested)


class PriceInputs(_Frozen):              # everything the price model needs for one group
    group_id: str
    grids: tuple[LeverGrid, ...]
    consumption: tuple[Decimal, ...]     # per material index, aligned with material:<i>:*
    years: Decimal                       # h, years from price date to execution midpoint
    company: Company


class Hold(_Frozen):
    lever_id: str
    evidence_ids: tuple[str, ...] = ()
    quote: str | None = None


class ConcessionAnswer(_Frozen):         # model output of the conceding side
    give_up: list[str]                   # lever_ids, most willing first
    holds: list[Hold]
    argument: str = Field(max_length=400)


class Challenge(_Frozen):
    lever_id: str                        # an opposing hold
    evidence_ids: tuple[str, ...] = ()
    quote: str | None = None


class ChallengeAnswer(_Frozen):          # model output, final challenge
    challenges: list[Challenge]


class Step(_Frozen):
    step: int
    conceder: Literal["seller", "buyer", "both"]
    r_seller: Decimal
    r_buyer: Decimal
    moved: tuple[str, ...]
    p_seller: Decimal
    p_buyer: Decimal


class Interval(_Frozen):
    group_id: str
    low_ep: Decimal                      # buyer's final EP
    high_ep: Decimal                     # seller's final EP
    fair_ep: Decimal                     # clamp((L+H)/2, low, high)
    L: Decimal
    H: Decimal
    outcome: Literal["agreement", "holds", "point", "cap"]
    positions: dict[Side, dict[str, int]]          # lever_id -> grid index
    holds: dict[Side, tuple[Hold, ...]]
    component_bounds: dict[Component, tuple[Decimal, Decimal]]
    steps: tuple[Step, ...]
    arguments: dict[Side, tuple[str, ...]]


class LedgerSummary(_Frozen):            # ≤ 150 tokens when rendered
    similar: tuple[tuple[str, Decimal, Decimal, str], ...]   # (group label, low, high, reason)
    total_low: Decimal
    total_high: Decimal
    anchors: dict[str, tuple[Decimal, Decimal]]              # lever_id -> settled band


# ------------------------------------------------------------------ results (P7, P8)
class ItemPrice(_Frozen):
    item_id: str
    status: Literal["priced", "partial", "no_evidence", "excluded"]
    low_ep: Decimal | None = None
    high_ep: Decimal | None = None
    fair_ep: Decimal | None = None
    low_gp: Decimal | None = None
    high_gp: Decimal | None = None
    fair_gp: Decimal | None = None
    missing: tuple[str, ...] = ()


class RiskScore(_Frozen):
    scope: Literal["item", "title", "boq"]
    ref_id: str                          # item_id, title_id or "boq"
    score: int | None = Field(default=None, ge=0, le=100)   # None = "nicht bewertbar"
    parts: dict[str, Decimal]            # gap, findings, specificity, quantity_outlier
    value_share: Decimal | None
    value_share_estimated: bool
    change_order_class: Literal["quantity", "changed", "additional"] | None = None


# ------------------------------------------------------------------ ports
class LlmPort(Protocol):
    def structured(self, role: str, schema: type[T], system: str, user: str) -> T | None:
        """One call, schema-validated; one retry on invalid answer; None = discarded and logged.
        Cached by (role, schema name, system, user, model). Records usage without content."""


class Blackboard(Protocol):
    def put(self, project_id: str, kind: str, key: str, value: BaseModel) -> None: ...
    def get(self, project_id: str, kind: str, key: str, schema: type[T]) -> T | None: ...
    def all(self, project_id: str, kind: str, schema: type[T]) -> list[T]: ...


class EvidenceSource(Protocol):
    def pack(self, group: Group, items: list[ItemView]) -> EvidencePack: ...


# ------------------------------------------------------------------ quote check (copy, no import)
def normalize(text: str) -> str:
    return " ".join(text.split())


def quote_found(quote: str, texts: list[str]) -> bool:
    """Literal check: the whitespace-normalised quote occurs in one of the texts."""
    needle = normalize(quote)
    return bool(needle) and any(needle in normalize(t) for t in texts)
```

Blackboard `kind` values: `brief`, `card`, `group`, `finding`, `evidence`, `inputs`, `schedule`, `interval`, `ledger`, `item_price`, `risk`.

## 2 API contract (P9 serves, P10 consumes)

All money and rates are decimal strings; `null` = unknown. Prefix `/api/projects/{id}/analysis`.

| Method, path | Body / response |
|---|---|
| `POST ""` (`?wait=true` runs synchronously) | starts a run → `RunStatus {phase, done, total, calls, tokens_in, tokens_out, cache_hits, model, error}` |
| `GET ""` | `RunStatus`; `idle` = no run in this server session (saved results may exist), then `queued, load, sort, group, skim, evidence, negotiate, prices, risk, done`; `model` is a boolean |
| `GET "/groups"` | `[{group: Group, label, members: [{item_id, oz, short_text, quantity, unit, deviation}], inputs: GroupInputs \| null, suggested_inputs: GroupInputs \| null, evidence: EvidencePack \| null, interval: Interval \| null, missing: [str]}]` |
| `PUT "/groups/{group_id}/inputs"` | `GroupInputs` → saved `GroupInputs` |
| `PUT "/schedule"` | `[TitleSchedule]` → saved list |
| `GET "/company"` | saved `Company` (zeros if none) |
| `PUT "/company"` | `Company` → saved `Company` |
| `GET "/prices"` | `{items: [ItemPrice], titles: [{title_id, name, low, high, fair, priced, unresolved}], boq: {low, high, fair, complete, priced, unresolved} \| null}` |
| `GET "/risk"` | `[RiskScore]` |
| `GET "/findings"` | `[SkimFinding]` (Skimmer findings; rule findings stay in the existing findings API) |
| `GET "/report.xlsx"` | file download (PDF export not yet implemented) |
| `GET /api/dev/usage` | `[{phase, role, calls, tokens_in, tokens_out, cache_hits, ms}]` |

German error messages in `detail`. 404 `"Projekt nicht gefunden."`.

## 3 Facts about existing code (do not open these files to learn them)

- `backend/app/schemas.py`
  - `Item`: `id, node_id, oz, short_text, long_text, quantity: Decimal|None, unit, unit_price, total_price, item_type, in_total, lump_sum`.
  - `BoQNode`: `id, parent_id, kind, name, preliminary_remarks: list[str]`.
  - `Finding`: `id, check_id, source: "rule"|"model", category, severity, item_numbers: list[str] (OZ), item_ids, quote, reasoning, value_share, action, confidence`.
  - `AnalysisResult`: `project, nodes, items, findings, reviews`.
- `backend/app/service.py`: `get_result(project_id) -> AnalysisResult | None`; `get_store() -> Store`.
- `backend/app/database.py`, `Store`: `add_findings(project_id, findings: list[Finding]) -> int`; `get_cached_answer(key) -> str | None`; `put_cached_answer(key, answer_json, created_at)` (the last two are in the uncommitted content-check work; P2 adds its own table if absent).
- `backend/app/config.py`: `get_settings()`; fields `data_dir`, `database_path`, and with the content-check work `llm_api_key: SecretStr|None`, `llm_base_url`, `llm_model`, `llm_max_parallel`, `llm_timeout_seconds`, `llm_json_mode`, env prefix `BOQ_`.
- `backend/app/pricing/engine.py`: `future_factor(g: Decimal, years: int) -> Decimal`, `bid_unit_price(direct, overhead, risk, margin) -> Decimal` (rounded to cents, half-up), `round_money(Decimal) -> Decimal`, `price_statistics(iter) -> (min, median, max)`. For fractional years use `(1 + g) ** years` with Decimal directly.
- `backend/app/pricing/catalogue.py`: `get_catalogue() -> SqliteCatalogue` with `materials() -> list[PriceObservation]`, `reviewed_materials()`, `list_candidates(material_key, unit, region)`, `get_index(series_id, period)`, `catalogue_version()`. `PriceObservation`: `observation_id, supplier, material_key, specification, cost_basis (material_supply | installed_selling_rate | ...), price: Decimal, unit, tax_basis, effective_date, review_status, fingerprint`.
- `backend/app/project_details.py`: `get_details(project_id)` → fields `name, description, client`, each with `value` and `provenance`.
- Evaluation project to exclude from evidence: catalogue `source_project_key == "LV24069"` (D86 of the reviewed subset, `docs/ground_truth_plan.md`).
- Check meanings for the Skimmer: L01 undefined scope ("nach Erfordernis"), L02 contradiction (short vs long text, item vs remark, related items), L03 typo in decisive data (standards, grades, dimensions), L04 missing pricing info (soil zone, haul distance, layer thickness, exposure class, disposal route), L05 missing item in a work chain, L06 quantities inconsistent across items, N01 risk shifted to the contractor ("ohne besondere Vergütung"), N02 VOB/C special service without own item, N03 ground/disposal risk, N04 high-value item with estimated quantity, N05 schedule risk in remarks, N06 interface to other trades not delimited, N07 brand without "oder gleichwertig", N08 high share of contingency/alternative items.
