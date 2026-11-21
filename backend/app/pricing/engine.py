"""Deterministic Decimal pricing engine (Person B). No model-generated numbers.

Formulas (pricing plan section 5):
  p_scenario = stat(p_base) * (1 + g)^h            stat in {min, median, max}
  D          = sum(consumption * (1 + waste) * p_scenario) + labour + equipment + transport + other
  EP         = round(D * (1 + o) * (1 + r) / (1 - m), 2, ROUND_HALF_UP)
  GP         = round(quantity * EP, 2, ROUND_HALF_UP)
All three totals use exactly the same item set. Missing costs stay unknown.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from statistics import median
from typing import Iterable

from ..schemas import BoQNode, Item
from .contracts import (
    Catalogue,
    CostBasis,
    CostRecipe,
    Coverage,
    Estimate,
    EstimateAssumptions,
    EstimateItem,
    EstimateRequest,
    Evidence,
    ItemStatus,
    MaterialGroup,
    PriceObservation,
    Scenario,
    TitleTotal,
)
from .matching import Selection, select_observations

ENGINE_VERSION = "engine-1"
CENT = Decimal("0.01")
SCENARIOS = ("lower", "optimal", "upper")


# ---------------------------------------------------------------- pure arithmetic


def price_statistics(prices: Iterable[Decimal]) -> tuple[Decimal, Decimal, Decimal]:
    """(minimum, median, maximum). Even count: mean of the middle two. Never trims extremes."""
    values = sorted(prices)
    if not values:
        raise ValueError("no prices")
    return values[0], Decimal(median(values)), values[-1]


def future_factor(annual_escalation: Decimal, years: int) -> Decimal:
    if years < 0:
        raise ValueError("negative horizon")
    return (Decimal("1") + annual_escalation) ** years


def round_money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def bid_unit_price(direct_cost: Decimal, overhead: Decimal, risk: Decimal, margin: Decimal) -> Decimal:
    if not (Decimal("0") <= margin < Decimal("1")):
        raise ValueError("margin must be in [0, 1)")
    cost = direct_cost * (Decimal("1") + overhead)
    return round_money(cost * (Decimal("1") + risk) / (Decimal("1") - margin))


def total_price(quantity: Decimal, ep: Decimal) -> Decimal:
    return round_money(quantity * ep)


# ---------------------------------------------------------------- estimate


def _evidence(observation: PriceObservation, treatment: str | None) -> Evidence:
    return Evidence(
        observation_id=observation.observation_id,
        supplier=observation.supplier,
        source_url=observation.source_url,
        locator=observation.locator,
        cost_basis=observation.cost_basis,
        specification=observation.specification,
        price=observation.price,
        unit=observation.unit,
        effective_date=observation.effective_date.isoformat() if observation.effective_date else None,
        retrieval_date=observation.retrieval_date.isoformat() if observation.retrieval_date else None,
        region=observation.region,
        delivery_basis=observation.delivery_basis,
        date_treatment=treatment,
    )


def _scenario(values: tuple[Decimal, Decimal, Decimal] | None) -> Scenario | None:
    if values is None:
        return None
    return Scenario(lower=values[0], optimal=values[1], upper=values[2])


def input_hash(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def calculate_estimate(
    *,
    project_id: str,
    estimate_id: str,
    created_at: str,
    items: list[Item],
    nodes: list[BoQNode],
    recipes: dict[str, CostRecipe],
    catalogue: Catalogue,
    request: EstimateRequest,
) -> Estimate:
    factor = future_factor(request.annual_escalation, request.future_years)
    estimate_items: list[EstimateItem] = []
    priced_gp: dict[str, tuple[Decimal, Decimal, Decimal]] = {}
    groups: dict[str, tuple[Selection, str]] = {}
    fixed_items = range_items = excluded = 0
    base_dates: set[str] = set()

    for item in items:
        record = EstimateItem(
            item_id=item.id,
            oz=item.oz,
            short_text=item.short_text,
            quantity=item.quantity,
            unit=item.unit,
            status=ItemStatus.NOT_PRICED,
        )
        estimate_items.append(record)
        if not item.in_total:
            record.status = ItemStatus.EXCLUDED
            record.assumptions.append("Nicht im LV-Gesamtbetrag (Bedarfs-/Wahlposition)")
            excluded += 1
            continue
        recipe = recipes.get(item.id)
        if recipe is None:
            record.missing.append("Kein Kostenansatz hinterlegt")
            continue

        material_totals = [Decimal("0")] * 3
        has_range = False
        problems: list[str] = []
        for material in recipe.materials:
            selection = select_observations(
                catalogue.list_candidates(material.material_key, material.unit, request.region), material, request
            )
            groups.setdefault(material.material_key, (selection, material.unit))
            record.observation_count += len(selection.accepted)
            record.supplier_count += selection.supplier_count
            record.evidence.extend(_evidence(o, selection.date_treatment) for o in selection.accepted)
            for observation_id, reason in selection.excluded:
                if reason != "Andere Spezifikation":
                    record.assumptions.append(f"Ausgeschlossen {observation_id}: {reason}")
            name = selection.accepted[0].specification if selection.accepted else material.material_key
            if not selection.accepted:
                problems.append(f"Keine zulässigen Preise für {name}")
                continue
            if selection.blocking_reason:
                problems.append(selection.blocking_reason)
                continue
            for observation in selection.accepted:
                if observation.effective_date:
                    base_dates.add(observation.effective_date.isoformat())
            prices = [o.price for o in selection.accepted]
            if len(prices) == 1:
                if not material.confirm_point_price:
                    problems.append(f"Einzelwert für {name} nicht als Festwert bestätigt")
                    continue
                stats = (prices[0], prices[0], prices[0])
                record.assumptions.append(f"Einzelwert {name} als Festwert bestätigt")
            else:
                stats = price_statistics(prices)
                has_range = True
                if len(prices) == 2:
                    record.assumptions.append(f"{name}: kleine Stichprobe (2 Werte)")
            usage = material.consumption * (Decimal("1") + material.waste)
            for index in range(3):
                material_totals[index] += usage * stats[index] * factor

        direct_parts = {
            "Lohn": recipe.labour,
            "Gerät": recipe.equipment,
            "Transport": recipe.transport,
            "Sonstige direkte Kosten": recipe.other_direct_cost,
        }
        supplied = {name: value for name, value in direct_parts.items() if value is not None}
        if not supplied:
            problems.append("Lohn-, Geräte- und Transportkosten fehlen (nur Materialkosten)")
        else:
            missing_parts = [name for name in ("Lohn", "Gerät", "Transport") if direct_parts[name] is None]
            if missing_parts:
                record.assumptions.append(
                    f"Nicht separat angegeben (als in den übrigen Kosten enthalten angenommen): {', '.join(missing_parts)}"
                )
        if request.future_years:
            record.assumptions.append(
                f"Preissteigerung auf Material: Faktor {factor.normalize()} ({request.future_years} Jahre)"
            )

        if item.quantity is None or item.quantity < 0:
            problems.append("Menge fehlt oder ist negativ")
        if problems:
            record.status = ItemStatus.NEEDS_REVIEW
            record.missing.extend(problems)
            continue

        extras = sum(supplied.values(), Decimal("0"))
        if recipe.materials:
            record.material_cost = _scenario(tuple(material_totals))  # type: ignore[arg-type]
        eps = tuple(
            bid_unit_price(material_totals[i] + extras, request.overhead, request.risk_allowance, request.company_margin)
            for i in range(3)
        )
        gps = tuple(total_price(item.quantity, ep) for ep in eps)  # type: ignore[arg-type]
        record.bid_unit_price = _scenario(eps)  # type: ignore[arg-type]
        record.bid_total = _scenario(gps)  # type: ignore[arg-type]
        record.status = ItemStatus.ESTIMATED if recipe.materials else ItemStatus.MANUAL_COST
        record.point_only = not has_range
        if item.quantity == 0:
            record.assumptions.append("Menge 0: GP 0,00 €, EP bleibt sichtbar")
        priced_gp[item.id] = gps  # type: ignore[assignment]
        if has_range:
            range_items += 1
        else:
            fixed_items += 1

    active = len(items) - excluded
    priced = len(priced_gp)
    unresolved = active - priced
    totals = (
        Scenario(**{name: sum((gps[i] for gps in priced_gp.values()), Decimal("0")) for i, name in enumerate(SCENARIOS)})
        if priced_gp
        else Scenario()
    )

    titles = _title_totals(items, nodes, priced_gp, {r.item_id: r for r in estimate_items})
    material_groups = [_material_group(key, selection, unit) for key, (selection, unit) in groups.items()]

    return Estimate(
        estimate_id=estimate_id,
        project_id=project_id,
        created_at=created_at,
        total_kind="complete_total" if active > 0 and unresolved == 0 else "partial_subtotal",
        totals=totals,
        coverage=Coverage(
            active_items=active,
            priced_items=priced,
            unresolved_items=unresolved,
            excluded_items=excluded,
            fixed_assumption_items=fixed_items,
            range_evidence_items=range_items,
        ),
        assumptions=EstimateAssumptions(
            **request.model_dump(), base_date=max(base_dates) if base_dates else None
        ),
        versions={"catalogue": catalogue.catalogue_version(), "calculation": ENGINE_VERSION},
        items=estimate_items,
        titles=titles,
        material_groups=material_groups,
    )


def _title_totals(
    items: list[Item],
    nodes: list[BoQNode],
    priced_gp: dict[str, tuple[Decimal, Decimal, Decimal]],
    records: dict[str, EstimateItem],
) -> list[TitleTotal]:
    by_node: dict[str, list[Item]] = defaultdict(list)
    for item in items:
        if item.node_id:
            by_node[item.node_id].append(item)
    result = []
    for node in nodes:
        members = by_node.get(node.id)
        if not members:
            continue
        priced = [priced_gp[i.id] for i in members if i.id in priced_gp]
        unresolved = sum(
            1 for i in members if i.id not in priced_gp and records[i.id].status is not ItemStatus.EXCLUDED
        )
        totals = (
            Scenario(**{name: sum((g[k] for g in priced), Decimal("0")) for k, name in enumerate(SCENARIOS)})
            if priced
            else Scenario()
        )
        result.append(
            TitleTotal(node_id=node.id, oz=None, name=node.name, totals=totals, priced_items=len(priced), unresolved_items=unresolved)
        )
    return result


def _material_group(key: str, selection: Selection, unit: str) -> MaterialGroup:
    accepted = selection.accepted
    if accepted:
        stats = price_statistics(o.price for o in accepted)
        prices = Scenario(lower=stats[0], optimal=stats[1], upper=stats[2])
    else:
        prices = Scenario()
    suppliers = selection.supplier_count
    level = "single" if len(accepted) <= 1 else ("small_sample" if len(accepted) == 2 or suppliers < 3 else "range")
    dates = sorted(o.effective_date.isoformat() for o in accepted if o.effective_date)
    return MaterialGroup(
        key=key,
        label=accepted[0].specification if accepted else key,
        unit=unit,
        cost_basis=CostBasis.MATERIAL_SUPPLY,
        observation_count=len(accepted),
        supplier_count=suppliers,
        prices=prices,
        evidence_level=level,
        base_date=dates[-1] if dates else None,
        date_treatment=selection.blocking_reason or selection.date_treatment,
    )
