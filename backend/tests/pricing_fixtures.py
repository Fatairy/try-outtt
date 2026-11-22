"""SYNTHETIC pricing fixtures shared by A, B and C (M0 bootstrap). Invented values only.

The arithmetic example from the former pricing build plan, section 5 (in Git history, commit 2f9f37d): one work item,
quantity 10, material observations 100/120/150 EUR per work unit, other direct cost 40 EUR/unit,
2 years at 3 %, overhead 0 %, risk 5 %, gross margin 10 %
-> EP 170.44 / 195.19 / 232.32, GP 1704.40 / 1951.90 / 2323.20.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.pricing.contracts import (
    CostBasis,
    CostRecipe,
    EstimateRequest,
    IndexPoint,
    PriceObservation,
    RecipeMaterial,
    ReviewStatus,
)

SYNTHETIC_KEY = "synthetic:material-a"


def synthetic_observation(n: int, price: str, *, supplier: str | None = None, **overrides) -> PriceObservation:
    values = dict(
        observation_id=f"syn-obs-{n}",
        source_id=f"syn-src-{n}",
        supplier=supplier or f"Synthetischer Lieferant {n}",
        source_url=None,
        locator=f"synthetisch, Zeile {n}",
        material_key=SYNTHETIC_KEY,
        specification="Synthetische Spezifikation A",
        cost_basis=CostBasis.MATERIAL_SUPPLY,
        price=Decimal(price),
        unit="m3",
        tax_basis="net",
        effective_date=date(2026, 4, 1),
        retrieval_date=date(2026, 11, 21),
        delivery_basis="ab Werk",
        review_status=ReviewStatus.ACCEPTED,
        fingerprint=f"syn-fp-{n}",
    )
    values.update(overrides)
    return PriceObservation(**values)


SYNTHETIC_OBSERVATIONS = [
    synthetic_observation(1, "100"),
    synthetic_observation(2, "120"),
    synthetic_observation(3, "150"),
]


class SyntheticCatalogue:
    """In-memory implementation of the frozen Catalogue protocol."""

    def __init__(self, observations: list[PriceObservation] | None = None, version: str = "synthetic-1"):
        self.observations = list(SYNTHETIC_OBSERVATIONS if observations is None else observations)
        self.version = version

    def list_candidates(self, material_key: str, normalized_unit: str, region: str | None) -> list[PriceObservation]:
        return [o for o in self.observations if o.material_key == material_key]

    def get_index(self, series_id: str, period: str) -> IndexPoint | None:
        return None

    def catalogue_version(self) -> str:
        return self.version


def synthetic_recipe(item_id: str, **overrides) -> CostRecipe:
    values = dict(
        item_id=item_id,
        materials=[RecipeMaterial(material_key=SYNTHETIC_KEY, unit="m3", consumption=Decimal("1"))],
        other_direct_cost=Decimal("40"),
        included_elsewhere=["labour", "equipment", "transport"],
        author="synthetisch",
    )
    values.update(overrides)
    return CostRecipe(**values)


SYNTHETIC_REQUEST = EstimateRequest(
    base_period=None,
    future_years=2,
    annual_escalation=Decimal("0.03"),
    company_margin=Decimal("0.10"),
    risk_allowance=Decimal("0.05"),
    overhead=Decimal("0"),
)

EXPECTED_EP = (Decimal("170.44"), Decimal("195.19"), Decimal("232.32"))
EXPECTED_GP = (Decimal("1704.40"), Decimal("1951.90"), Decimal("2323.20"))
