"""Canonical pricing contracts (Person B). Frozen at the M0 bootstrap.

All money and rates are exact decimal strings in JSON (Pydantic `Decimal`). `None` means
"unavailable", never zero. Field names mirror frontend/src/pricing/contracts.ts.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Protocol

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictInt, field_validator, model_validator


def _bounded(value: Decimal) -> Decimal:
    """Finite, non-negative, at most 12 integer digits and 8 decimal places (after normalising)."""
    if not value.is_finite():
        raise ValueError("Bitte eine endliche Zahl angeben.")
    if value < 0:
        raise ValueError("Werte dürfen nicht negativ sein.")
    normal = value.normalize()
    exponent = normal.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -8:
        raise ValueError("Höchstens 8 Nachkommastellen.")
    if value >= Decimal("1e12"):
        raise ValueError("Der Wert ist zu groß.")
    return value


BoundedDecimal = Annotated[Decimal, AfterValidator(_bounded)]
CostComponent = Literal["labour", "equipment", "transport"]


class CostBasis(StrEnum):
    MATERIAL_SUPPLY = "material_supply"
    DIRECT_COST = "direct_cost"
    INSTALLED_SELLING_RATE = "installed_selling_rate"
    PLANNING_BENCHMARK = "planning_benchmark"
    UNKNOWN = "unknown"


class ItemStatus(StrEnum):
    ESTIMATED = "estimated"
    MANUAL_COST = "manual_cost"
    BENCHMARK_ONLY = "benchmark_only"
    NEEDS_REVIEW = "needs_review"
    NOT_PRICED = "not_priced"
    EXCLUDED = "excluded"


class ReviewStatus(StrEnum):
    ACCEPTED = "accepted"
    PENDING = "pending"
    REJECTED = "rejected"


# ---------------------------------------------------------------- catalogue (A -> B)


class PriceObservation(BaseModel):
    """One normalised supplier price. Catalogue owner: Person A."""

    model_config = ConfigDict(frozen=True)

    observation_id: str
    source_id: str
    supplier: str
    source_url: str | None = None
    locator: str | None = None
    material_key: str
    specification: str
    cost_basis: CostBasis
    price: Decimal = Field(description="Net EUR per canonical unit")
    unit: str
    currency: str = "EUR"
    tax_basis: Literal["net", "gross", "unknown"] = "unknown"
    effective_date: date | None = None
    retrieval_date: date | None = None
    region: str | None = None
    delivery_basis: str | None = None
    quantity_tier: str | None = None
    review_status: ReviewStatus = ReviewStatus.PENDING
    fingerprint: str


class IndexPoint(BaseModel):
    model_config = ConfigDict(frozen=True)

    series_id: str
    period: str
    value: Decimal
    tax_basis: Literal["net", "gross", "unknown"] = "unknown"
    source: str


class Catalogue(Protocol):
    """Frozen interface between Person A's catalogue and Person B's engine."""

    def list_candidates(self, material_key: str, normalized_unit: str, region: str | None) -> list[PriceObservation]: ...

    def get_index(self, series_id: str, period: str) -> IndexPoint | None: ...

    def catalogue_version(self) -> str: ...


# ---------------------------------------------------------------- recipes


class RecipeMaterial(BaseModel):
    model_config = ConfigDict(extra="forbid")

    material_key: str = Field(min_length=1, max_length=300)
    unit: str = Field(min_length=1, max_length=20)
    consumption: BoundedDecimal = Field(description="Material units per BoQ unit (not the BoQ quantity)")
    waste: BoundedDecimal = Field(default=Decimal("0"), le=1)
    #: A reviewer confirmed a single-supplier price as a fixed assumption (Einzelwert).
    confirm_point_price: bool = False
    #: A reviewer checked unknown/declared delivery basis and region of the observations.
    confirm_terms: bool = False


class CostRecipe(BaseModel):
    """Reviewed or manual cost recipe for one BoQ item. Costs are per BoQ unit at the target date."""

    model_config = ConfigDict(extra="forbid")

    item_id: str = Field(min_length=1, max_length=200)
    materials: list[RecipeMaterial] = Field(default_factory=list, max_length=20)
    labour: BoundedDecimal | None = None
    equipment: BoundedDecimal | None = None
    transport: BoundedDecimal | None = None
    other_direct_cost: BoundedDecimal | None = None
    #: Components the reviewer confirmed as already contained in the other figures (not as zero).
    included_elsewhere: list[CostComponent] = Field(default_factory=list, max_length=3)
    author: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _not_empty(self) -> "CostRecipe":
        direct = (self.labour, self.equipment, self.transport, self.other_direct_cost)
        if not self.materials and all(value is None for value in direct):
            raise ValueError("Ein Kostenansatz braucht mindestens ein Material oder eine direkte Kostenangabe.")
        keys = [material.material_key for material in self.materials]
        if len(keys) != len(set(keys)):
            raise ValueError("Jedes Material darf je Kostenansatz nur einmal vorkommen.")
        return self


class CostRecipeSet(BaseModel):
    recipes: list[CostRecipe] = Field(max_length=5000)


# ---------------------------------------------------------------- estimate request / response

_MAX_RATE = Decimal("10")


class EstimateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: Not supported until a reviewed index snapshot exists; must be null (see _ranges).
    base_period: str | None = Field(default=None, max_length=20)
    future_years: StrictInt = Field(ge=0, le=50)
    annual_escalation: Decimal = Field(default=Decimal("0"))
    company_margin: Decimal
    risk_allowance: Decimal
    overhead: Decimal = Field(default=Decimal("0"))
    region: str | None = Field(default=None, max_length=80)
    recipe_version: str | None = Field(default=None, max_length=80)
    #: Observations with different dates may only be combined when the user confirms a common date.
    confirm_common_date: bool = False

    @field_validator("annual_escalation", "company_margin", "risk_allowance", "overhead")
    @classmethod
    def _finite(cls, value: Decimal) -> Decimal:
        if not value.is_finite():
            raise ValueError("Bitte eine endliche Zahl angeben.")
        exponent = value.normalize().as_tuple().exponent
        if isinstance(exponent, int) and exponent < -8:
            raise ValueError("Höchstens 8 Nachkommastellen.")
        if abs(value) > Decimal("1000"):
            raise ValueError("Der Prozentwert ist zu groß.")
        return value

    @model_validator(mode="after")
    def _ranges(self) -> "EstimateRequest":
        if self.base_period is not None:
            raise ValueError(
                "Eine Basisperiode kann noch nicht gewählt werden: es ist kein geprüfter Preisindex hinterlegt."
            )
        if not (Decimal("0") <= self.company_margin < Decimal("1")):
            raise ValueError("Die Gewinnmarge muss mindestens 0 % und unter 100 % liegen.")
        if self.risk_allowance < 0 or self.risk_allowance > _MAX_RATE:
            raise ValueError("Der Risikozuschlag muss zwischen 0 % und 1.000 % liegen.")
        if self.overhead < 0 or self.overhead > _MAX_RATE:
            raise ValueError("Die Gemeinkosten müssen zwischen 0 % und 1.000 % liegen.")
        if self.annual_escalation <= Decimal("-1") or self.annual_escalation > Decimal("1"):
            raise ValueError("Die jährliche Preissteigerung muss über −100 % und höchstens 100 % liegen.")
        return self


class Scenario(BaseModel):
    lower: Decimal | None = None
    optimal: Decimal | None = None
    upper: Decimal | None = None


class Evidence(BaseModel):
    observation_id: str
    supplier: str | None
    source_url: str | None
    locator: str | None
    cost_basis: CostBasis
    specification: str | None
    price: Decimal | None
    unit: str | None
    effective_date: str | None
    retrieval_date: str | None
    region: str | None
    delivery_basis: str | None
    date_treatment: str | None


class EstimateItem(BaseModel):
    item_id: str
    oz: str
    short_text: str
    quantity: Decimal | None
    unit: str | None
    status: ItemStatus
    point_only: bool = False
    material_cost: Scenario | None = None
    installed_benchmark: Scenario | None = None
    bid_unit_price: Scenario | None = None
    bid_total: Scenario | None = None
    supplier_count: int = 0
    observation_count: int = 0
    #: Distinct earlier projects behind installed_benchmark (comparison prices, not the bid).
    benchmark_projects: int = 0
    evidence: list[Evidence] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)


class Coverage(BaseModel):
    active_items: int
    priced_items: int
    unresolved_items: int
    excluded_items: int
    fixed_assumption_items: int
    range_evidence_items: int


class TitleTotal(BaseModel):
    node_id: str
    oz: str | None
    name: str
    totals: Scenario
    priced_items: int
    unresolved_items: int


class MaterialGroup(BaseModel):
    key: str
    label: str
    unit: str | None
    cost_basis: CostBasis
    observation_count: int
    supplier_count: int
    prices: Scenario
    evidence_level: Literal["single", "small_sample", "range"]
    base_date: str | None
    date_treatment: str | None


class BenchmarkCoverage(BaseModel):
    """Comparison prices from earlier projects (installed selling rates), separate from the bid."""

    matched_items: int
    active_items: int
    source_projects: int
    pool_size: int
    total_kind: Literal["complete_total", "partial_subtotal"]


class ExcludedSource(BaseModel):
    source_id: str
    reason: str
    share: float


class EstimateAssumptions(EstimateRequest):
    model_config = ConfigDict(extra="forbid")

    base_date: str | None = None


class Estimate(BaseModel):
    estimate_id: str
    project_id: str
    created_at: str
    total_kind: Literal["complete_total", "partial_subtotal"]
    totals: Scenario
    coverage: Coverage
    assumptions: EstimateAssumptions
    versions: dict[str, str]
    items: list[EstimateItem]
    titles: list[TitleTotal] = Field(default_factory=list)
    material_groups: list[MaterialGroup] = Field(default_factory=list)
    #: Sum of quantity x comparison price over the matched items (no margin, not escalated).
    benchmark_totals: Scenario = Field(default_factory=Scenario)
    benchmark_coverage: BenchmarkCoverage | None = None
    excluded_sources: list[ExcludedSource] = Field(default_factory=list)
