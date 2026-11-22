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
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from statistics import median
from typing import Iterable

from ..schemas import BoQNode, Item
from .contracts import (
    Catalogue,
    CostBasis,
    CostRecipe,
    BenchmarkCoverage,
    Coverage,
    Estimate,
    ExcludedSource,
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
from .benchmark import BenchmarkMatch, BenchmarkResult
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
    benchmarks: "BenchmarkResult | None" = None,
) -> Estimate:
    factor = future_factor(request.annual_escalation, request.future_years)
    estimate_items: list[EstimateItem] = []
    priced_gp: dict[str, tuple[Decimal, Decimal, Decimal]] = {}
    groups: dict[tuple[str, str], Selection] = {}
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
        match = benchmarks.matches.get(item.id) if benchmarks else None
        if match is not None:
            _attach_benchmark(record, match)
        recipe = recipes.get(item.id)
        if recipe is None:
            if match is not None:
                record.status = ItemStatus.BENCHMARK_ONLY
                record.missing.append("Kostenbasis für Angebotskalkulation fehlt (nur Vergleichspreis)")
            else:
                record.missing.append("Kein Kostenansatz und kein vergleichbarer Preis aus Vorprojekten")
            continue
        try:
            outcome = _price_item(item, recipe, record, catalogue, request, factor, groups)
        except (InvalidOperation, ArithmeticError):
            record.status = ItemStatus.NEEDS_REVIEW
            record.missing.append("Kostenangaben lassen sich nicht berechnen (Wert außerhalb des Rechenbereichs)")
            continue
        if outcome is None:
            continue
        gps, item_dates, kind = outcome
        priced_gp[item.id] = gps
        base_dates.update(item_dates)
        if kind == "range":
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

    benchmark_totals, benchmark_coverage = _benchmark_summary(items, estimate_items, benchmarks, active)
    titles = _title_totals(items, nodes, priced_gp, {r.item_id: r for r in estimate_items})
    material_groups = [_material_group(key, selection, unit) for (key, unit), selection in groups.items()]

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
        benchmark_totals=benchmark_totals,
        benchmark_coverage=benchmark_coverage,
        excluded_sources=[
            ExcludedSource(source_id=source_id, reason=reason, share=share)
            for source_id, reason, share in (benchmarks.excluded_sources if benchmarks else [])
        ],
    )


def _price_item(
    item: Item,
    recipe: CostRecipe,
    record: EstimateItem,
    catalogue: Catalogue,
    request: EstimateRequest,
    factor: Decimal,
    groups: dict[tuple[str, str], Selection],
) -> tuple[tuple[Decimal, Decimal, Decimal], set[str], str] | None:
    """Prices one item in place on `record`. Returns (GP triple, price dates, 'range'|'fixed') or None."""
    material_totals = [Decimal("0")] * 3
    has_range = has_fixed = False
    problems: list[str] = []
    dates: set[str] = set()
    suppliers: set[str] = set()
    seen_evidence: set[str] = set()
    for material in recipe.materials:
        candidates = catalogue.list_candidates(material.material_key, material.unit, request.region)
        selection = select_observations(candidates, material, request)
        groups.setdefault((material.material_key, material.unit), selection)
        named = selection.accepted or [c for c in candidates if c.material_key == material.material_key]
        name = named[0].specification if named else material.material_key
        for observation in selection.accepted:
            if observation.observation_id not in seen_evidence:
                seen_evidence.add(observation.observation_id)
                record.evidence.append(_evidence(observation, selection.date_treatment))
            suppliers.add(observation.supplier)
        record.observation_count += len(selection.accepted)
        record.assumptions.extend(selection.confirmed_terms)
        for observation_id, reason in selection.excluded:
            if reason != "Andere Spezifikation":
                record.assumptions.append(f"Ausgeschlossen {observation_id}: {reason}")
        if not selection.accepted:
            problems.append(f"Keine zulässigen Preise für {name}")
            continue
        if selection.blocking_reason:
            problems.append(f"{name}: {selection.blocking_reason}")
            continue
        prices = [o.price for o in selection.accepted]
        if selection.supplier_count < 2:
            # One publisher, even with several rows, is no independent market range (plan section 4).
            if not material.confirm_point_price:
                problems.append(f"Einzelwert für {name} (nur ein Anbieter) nicht als Festwert bestätigt")
                continue
            point = price_statistics(prices)[1]
            stats = (point, point, point)
            has_fixed = True
            record.assumptions.append(f"Einzelwert {name} als Festwert bestätigt (ein Anbieter)")
        else:
            stats = price_statistics(prices)
            has_range = True
            if selection.supplier_count == 2:
                record.assumptions.append(f"{name}: kleine Stichprobe (2 Anbieter)")
        dates.update(o.effective_date.isoformat() for o in selection.accepted if o.effective_date)
        usage = material.consumption * (Decimal("1") + material.waste)
        for index in range(3):
            material_totals[index] += usage * stats[index] * factor
    record.supplier_count = len(suppliers)

    if len(dates) > 1 and not request.confirm_common_date:
        problems.append("Materialpreise mit unterschiedlichem Preisstand; gemeinsamen Stichtag bestätigen")
    elif len(dates) > 1:
        record.assumptions.append("Gemeinsamer Preisstand für alle Materialien vom Nutzer bestätigt")

    direct_parts = {
        "labour": ("Lohn", recipe.labour),
        "equipment": ("Gerät", recipe.equipment),
        "transport": ("Transport", recipe.transport),
    }
    unresolved_parts = [
        label for key, (label, value) in direct_parts.items() if value is None and key not in recipe.included_elsewhere
    ]
    if unresolved_parts:
        problems.append(
            f"Nicht angegeben und nicht als enthalten bestätigt: {', '.join(unresolved_parts)}"
        )
    confirmed_included = [direct_parts[key][0] for key in recipe.included_elsewhere if direct_parts[key][1] is None]
    if confirmed_included:
        record.assumptions.append(f"Als in den übrigen Angaben enthalten bestätigt: {', '.join(confirmed_included)}")
    if request.future_years and recipe.materials:
        record.assumptions.append(
            f"Preissteigerung auf Material: Faktor {factor.normalize()} ({request.future_years} Jahre)"
        )
    if item.quantity is None or item.quantity < 0:
        problems.append("Menge fehlt oder ist negativ")
    if problems:
        record.status = ItemStatus.NEEDS_REVIEW
        record.missing.extend(problems)
        return None

    extras = sum(
        (value for value in (recipe.labour, recipe.equipment, recipe.transport, recipe.other_direct_cost) if value is not None),
        Decimal("0"),
    )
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
    if has_range and has_fixed:
        record.assumptions.append("Gemischt: Spanne nur für einen Teil der Materialien, Rest Festwerte")
    if item.quantity == 0:
        record.assumptions.append("Menge 0: GP 0,00 €, EP bleibt sichtbar")
    # Any fixed input makes the item a fixed-assumption item (conservative; plan section 5.1).
    kind = "range" if has_range and not has_fixed else "fixed"
    return gps, dates, kind  # type: ignore[return-value]


def _attach_benchmark(record: EstimateItem, match: BenchmarkMatch) -> None:
    stats = price_statistics(row.price for row in match.rows)
    record.installed_benchmark = _scenario(stats)
    record.benchmark_projects = match.projects
    for row, similarity in list(zip(match.rows, match.similarities))[:5]:
        record.evidence.append(
            Evidence(
                observation_id=row.observation_id,
                supplier=row.supplier if row.supplier and row.supplier != row.source_id else f"Vorprojekt {row.source_id}",
                source_url=None,
                locator=row.locator,
                cost_basis=CostBasis.INSTALLED_SELLING_RATE,
                specification=row.text,
                price=row.price,
                unit=row.unit,
                effective_date=row.effective_date,
                retrieval_date=None,
                region=row.region,
                delivery_basis=None,
                date_treatment=(
                    f"Preisstand {row.effective_date[:7] if row.effective_date else 'unbekannt'}"
                    f"{', ' + row.region if row.region else ''}, nicht hochgerechnet · "
                    + ("KI-Abgleich (Zitate geprüft)" if similarity == 0.0 else f"Ähnlichkeit {similarity:.2f}")
                ),
            )
        )
    level = "einer Quelle" if match.projects == 1 else f"{match.projects} Quellen"
    record.assumptions.append(
        f"Vergleichspreis aus {len(match.rows)} Einheitspreis(en) aus {level}; Preise inkl. Zuschlägen, "
        "keine weitere Marge, nicht hochgerechnet, Prüfstatus 'ready' (nicht freigegeben)"
    )
    foreign = sorted({row.region for row in match.rows if row.region})
    if foreign:
        record.assumptions.append(f"Enthält Richtpreise aus anderer Region: {', '.join(foreign)}")


def _benchmark_summary(
    items: list[Item], records: list[EstimateItem], benchmarks: BenchmarkResult | None, active: int
) -> tuple[Scenario, BenchmarkCoverage | None]:
    if benchmarks is None:
        return Scenario(), None
    by_id = {record.item_id: record for record in records}
    sums = [Decimal("0")] * 3
    counted = 0
    projects: set[str] = set()
    for item in items:
        record = by_id[item.id]
        match = benchmarks.matches.get(item.id)
        if match is None or record.installed_benchmark is None or item.quantity is None or item.quantity < 0:
            continue
        values = (record.installed_benchmark.lower, record.installed_benchmark.optimal, record.installed_benchmark.upper)
        for index in range(3):
            sums[index] += total_price(item.quantity, values[index])  # type: ignore[arg-type]
        counted += 1
        projects.update(row.source_id for row in match.rows)
    totals = Scenario(**dict(zip(SCENARIOS, sums))) if counted else Scenario()
    coverage = BenchmarkCoverage(
        matched_items=counted,
        active_items=active,
        source_projects=len(projects),
        pool_size=benchmarks.pool_size,
        total_kind="complete_total" if active > 0 and counted == active else "partial_subtotal",
    )
    return totals, coverage


def _title_totals(
    items: list[Item],
    nodes: list[BoQNode],
    priced_gp: dict[str, tuple[Decimal, Decimal, Decimal]],
    records: dict[str, EstimateItem],
) -> list[TitleTotal]:
    """Totals per node over all descendant items (Los > Titel > Untertitel), same item set."""
    parent = {node.id: node.parent_id for node in nodes}
    members: dict[str, list[Item]] = defaultdict(list)
    for item in items:
        node_id = item.node_id
        guard = 0
        while node_id is not None and guard < 64:
            members[node_id].append(item)
            node_id = parent.get(node_id)
            guard += 1
    result = []
    for node in nodes:
        group = members.get(node.id)
        if not group:
            continue
        priced = [priced_gp[i.id] for i in group if i.id in priced_gp]
        unresolved = sum(
            1 for i in group if i.id not in priced_gp and records[i.id].status is not ItemStatus.EXCLUDED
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
