"""Interim catalogue until Person A's catalogue.py lands (ADR 0012).

Reads the tracked, user-authorised `data/external/unit_prices/unit_price_references.json`
read-only and exposes the frozen Catalogue protocol. Only supplier material-supply records become
observations; planning benchmarks are kept out of item rates. No network access.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from ..config import PROJECT_ROOT
from .contracts import CostBasis, IndexPoint, PriceObservation, ReviewStatus

DEFAULT_PATH = PROJECT_ROOT / "data" / "external" / "unit_prices" / "unit_price_references.json"
SPEC_FIELDS = ("strength_class", "consistency", "maximum_aggregate_mm", "exposure_class", "grading_mm")
GERMAN = {
    "Ready-mix concrete": "Transportbeton",
    "Graded mineral mix": "Mineralgemisch",
    "Crushed stone": "Edelsplitt",
    "Crushed sand": "Brechsand",
    "Concrete aggregate": "Betonzuschlag",
    "Frost-protection gravel": "Frostschutzkies",
    "Plastering sand": "Putzsand",
    "Washed sand": "Waschsand",
}
FIELD_LABELS = {
    "strength_class": "",
    "consistency": "Konsistenz ",
    "maximum_aggregate_mm": "Größtkorn ",
    "exposure_class": "",
    "grading_mm": "Körnung ",
}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9/.-]+", "-", text.lower()).strip("-")


def _price(value: object) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise ValueError("no price")
    price = Decimal(str(value))
    if not price.is_finite() or price < 0:
        raise ValueError("invalid price")
    return price


def _date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


class InterimCatalogue:
    def __init__(self, path: Path = DEFAULT_PATH):
        self.path = path
        self.observations: list[PriceObservation] = []
        #: (record id or position, German reason) for rows that could not be used.
        self.skipped: list[tuple[str, str]] = []
        try:
            raw = path.read_bytes()
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("unexpected structure")
        except (OSError, ValueError):
            # A missing or broken file must not stop project analysis or the pricing endpoints.
            self._version = "interim-unit-prices-unavailable"
            return
        self._version = "interim-unit-prices-" + hashlib.sha256(raw).hexdigest()[:12]
        sources = {source.get("source_id"): source for source in data.get("sources", []) if isinstance(source, dict)}
        for position, record in enumerate(data.get("records", [])):
            try:
                self._add(record, sources)
            except (KeyError, TypeError, ValueError, ArithmeticError):
                ident = record.get("reference_id") if isinstance(record, dict) else None
                self.skipped.append((str(ident or position), "Zeile nicht lesbar"))

    def _add(self, record: dict, sources: dict) -> None:
        if record.get("reference_kind") != "supplier_material_supply":
            return
        source = sources.get(record.get("source_id"), {})
        spec_values = [(name, str(record[name])) for name in SPEC_FIELDS if record.get(name)]
        description = record.get("description", "")
        key = "|".join([_slug(description), *[f"{n}={_slug(v)}" for n, v in spec_values], record.get("unit", "")])
        label = " ".join([GERMAN.get(description, description), *[f"{FIELD_LABELS[n]}{v}" for n, v in spec_values]])
        locator = ", ".join(
            part
            for part in (
                f"S. {record['pdf_page']}" if record.get("pdf_page") else None,
                f"Pos. {record['source_item_code']}" if record.get("source_item_code") else None,
            )
            if part
        )
        self.observations.append(
            PriceObservation(
                observation_id=record["reference_id"],
                source_id=record.get("source_id", ""),
                supplier=source.get("publisher") or source.get("name") or record.get("source_id", ""),
                source_url=source.get("url"),
                locator=locator or None,
                material_key=key,
                specification=label,
                cost_basis=CostBasis.MATERIAL_SUPPLY,
                price=_price(record["price_eur"]),
                unit=record.get("unit", ""),
                tax_basis=record.get("tax_basis") if record.get("tax_basis") in ("net", "gross") else "unknown",
                effective_date=_date(record.get("effective_from")),
                retrieval_date=_date(source.get("retrieved_on") or source.get("retrieved")),
                region=source.get("region"),
                delivery_basis=source.get("delivery_basis"),
                review_status=ReviewStatus.ACCEPTED
                if str(record.get("review_status", "")).startswith("source_verified")
                else ReviewStatus.PENDING,
                fingerprint=hashlib.sha256(
                    f"{record.get('source_id')}|{record.get('source_item_code')}|{record.get('price_eur')}|{record.get('effective_from')}".encode()
                ).hexdigest(),
            )
        )

    def list_candidates(self, material_key: str, normalized_unit: str, region: str | None) -> list[PriceObservation]:
        return [o for o in self.observations if o.material_key == material_key]

    def get_index(self, series_id: str, period: str) -> IndexPoint | None:
        return None  # No reviewed index snapshot yet; dates are combined only when identical or confirmed.

    def catalogue_version(self) -> str:
        return self._version

    def materials(self) -> list[PriceObservation]:
        return list(self.observations)

    def reviewed_materials(self) -> list[PriceObservation]:
        return [o for o in self.observations if o.review_status is ReviewStatus.ACCEPTED]


@lru_cache(maxsize=1)
def get_catalogue() -> InterimCatalogue:
    return InterimCatalogue()
