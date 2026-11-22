"""Evidence Scout and lever grids (code only).

Evidence comes from the local SQLite catalogue: accepted supplier material prices, earlier-project
hourly rates (unit h) and earlier-project installed rates (plausibility only). The evaluation
project LV24069 is excluded. Labels are generic; catalogue source text never leaves this module.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

from ..pricing import catalogue as cat
from .contracts import (
    Company,
    Component,
    EvidenceItem,
    EvidenceKind,
    EvidencePack,
    Group,
    GroupInputs,
    ItemView,
    LeverGrid,
    MaterialUse,
    PriceInputs,
    TitleSchedule,
)
from .skimmer import canonical_unit

EXCLUDED_SOURCES = ("LV24069",)
MIN_MATCH = Decimal("0.5")
#: Reviewed German terms -> catalogue material families (supplier price lists use English slugs).
FAMILY_ALIASES = {
    "transportbeton": ("ready_mix_concrete",), "beton": ("ready_mix_concrete",),
    "mineralgemisch": ("graded_mineral_mix",), "schotter": ("graded_mineral_mix",),
    "frostschutz": ("frostschutzkies",), "splitt": ("crushed_stone",), "brechsand": ("crushed_sand",),
    "betonkies": ("concrete_aggregate",), "kies": ("concrete_aggregate", "frostschutzkies"),
    "putzsand": ("plastering_sand",), "waschsand": ("washed_sand",),
    "sand": ("washed_sand", "plastering_sand", "crushed_sand"),
}
GRADE = re.compile(r"\bc\s?(\d{1,2})\s?/\s?(\d{2})\b")
BAND_STEP = Decimal("0.05")
INFLATION_STEP = Decimal("0.0025")
Q4 = Decimal("0.0001")


def tokens(text: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9äöüß/]+", text.lower()) if len(t) >= 3}


def _score(wanted: set[str], offered: set[str]) -> Decimal:
    if not wanted:
        return Decimal("0")
    return Decimal(len(wanted & offered)) / Decimal(len(wanted))


def _date(text: str | None) -> date | None:
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


class CatalogueEvidence:
    def __init__(self, max_items: int = 6) -> None:
        self.max_items = max_items

    def _rows(self, sql: str, args: tuple) -> list:
        try:
            cat.init_catalogue()
            with cat.connect() as connection:
                return connection.execute(sql, args).fetchall()
        except Exception:  # noqa: BLE001 - a missing or broken catalogue must not stop the analysis
            return []

    def pack(self, group: Group, items: list[ItemView]) -> EvidencePack:
        members = [i for i in items if i.item_id in set(group.member_ids)]
        wanted = tokens(f"{group.material_family} {group.domain.value}") - {"allgemein", "sonstiges"}
        text_tokens = tokens(" ".join(m.short_text for m in members[:5]))
        evidence: list[EvidenceItem] = []
        missing: list[str] = []
        excluded = ",".join("?" * len(EXCLUDED_SOURCES))

        materials = self._rows(
            "SELECT observation_id, material_family, material_key, unit, price, effective_date FROM price_observation "
            "WHERE cost_basis = 'material_supply' AND review_status = 'accepted' AND price IS NOT NULL", ())
        text = f"{group.material_family} " + " ".join(f"{m.short_text} {m.long_text[:300]}" for m in members[:5])
        lowered = text.lower()
        families = {f for term, fams in FAMILY_ALIASES.items() if term in lowered for f in fams}
        grades = {f"c{a}/{b}" for a, b in GRADE.findall(lowered)}
        scored = []
        for row in materials:
            family, key = row["material_family"] or "", (row["material_key"] or "").lower()
            if family in families:
                # Specification gate: concrete only with the strength class named in the item.
                if family == "ready_mix_concrete" and (not grades or not any(f"|{g}|" in key for g in grades)):
                    continue
                scored.append((Decimal("1"), row))
                continue
            score = _score(wanted, tokens(f"{family} {key}"))
            if score >= MIN_MATCH:
                scored.append((score, row))
        for score, row in sorted(scored, key=lambda s: (-s[0], s[1]["observation_id"]))[: self.max_items]:
            family = (row["material_family"] or "Material").split("|")[0][:40]
            evidence.append(EvidenceItem(
                evidence_id=row["observation_id"], kind=EvidenceKind.MATERIAL,
                label=f"Lieferpreis {family} je {row['unit']}", unit=row["unit"] or "", value=Decimal(row["price"]),
                price_date=_date(row["effective_date"]), match_score=score.quantize(Decimal("0.01")),
            ))
        if not any(e.kind is EvidenceKind.MATERIAL for e in evidence):
            missing.append("Keine passenden Materialpreise im Katalog")

        rates = self._rows(
            "SELECT observation_id, price, effective_date FROM price_observation WHERE cost_basis = "
            "'installed_selling_rate' AND unit = 'h' AND review_status IN ('accepted', 'ready') AND price IS NOT NULL "
            f"AND source_id NOT IN ({excluded}) ORDER BY observation_id", EXCLUDED_SOURCES)
        for row in rates[: self.max_items]:
            evidence.append(EvidenceItem(
                evidence_id=row["observation_id"], kind=EvidenceKind.HOURLY_RATE, label="Stundensatz Vorprojekt",
                unit="h", value=Decimal(row["price"]), price_date=_date(row["effective_date"]),
            ))
        if not rates:
            missing.append("Keine Stundensätze im Katalog")

        installed = self._rows(
            "SELECT observation_id, specification, unit, price, effective_date FROM price_observation WHERE "
            "cost_basis = 'installed_selling_rate' AND review_status IN ('accepted', 'ready') AND price IS NOT NULL "
            f"AND source_id NOT IN ({excluded})", EXCLUDED_SOURCES)
        matches = []
        for row in installed:
            if canonical_unit(row["unit"]) != group.unit or not group.unit:
                continue
            score = _score(text_tokens, tokens(row["specification"] or ""))
            if score >= MIN_MATCH:
                matches.append((score, row))
        for score, row in sorted(matches, key=lambda s: (-s[0], s[1]["observation_id"]))[:5]:
            evidence.append(EvidenceItem(
                evidence_id=row["observation_id"], kind=EvidenceKind.INSTALLED_RATE,
                label=f"Vorprojekt-EP je {row['unit']}", unit=row["unit"] or "", value=Decimal(row["price"]),
                price_date=_date(row["effective_date"]), match_score=score.quantize(Decimal("0.01")),
            ))
        return EvidencePack(group_id=group.group_id, items=tuple(evidence), missing=tuple(missing))


def default_inputs(group: Group, pack: EvidencePack) -> GroupInputs:
    """Suggestion when the estimator has not entered anything: material 1:1 only where the material
    price unit equals the BoQ unit (labelled as assumption in the item result)."""
    same_unit = tuple(e.evidence_id for e in pack.items
                      if e.kind is EvidenceKind.MATERIAL and canonical_unit(e.unit) == group.unit and group.unit)
    materials = (MaterialUse(material_family=group.material_family, unit=group.unit, consumption=Decimal("1"),
                             evidence_ids=same_unit),) if same_unit else ()
    rate_ids = tuple(e.evidence_id for e in pack.items if e.kind is EvidenceKind.HOURLY_RATE)
    return GroupInputs(group_id=group.group_id, materials=materials, hourly_rate_ids=rate_ids)


def _band(value: Decimal, band: Decimal) -> tuple[tuple[Decimal, ...], tuple[str, ...]]:
    steps = int((band / BAND_STEP).to_integral_value()) if band > 0 else 0
    values = [(value * (1 + BAND_STEP * k)).quantize(Q4) for k in range(-steps, steps + 1)]
    attest = ["input" if k == 0 else "" for k in range(-steps, steps + 1)]
    return tuple(values), tuple(attest)


def years_until_execution(schedule: TitleSchedule | None, price_dates: list[date]) -> Decimal:
    if schedule is None:
        return Decimal("0")
    month = schedule.start.month - 1 + schedule.duration_months // 2
    midpoint = date(schedule.start.year + month // 12, month % 12 + 1, min(schedule.start.day, 28))
    base = max(price_dates) if price_dates else date.today()
    days = (midpoint - base).days
    return max(Decimal("0"), (Decimal(days) / Decimal("365.25")).quantize(Decimal("0.01")))


def build_price_inputs(
    group: Group, pack: EvidencePack, inputs: GroupInputs, years: Decimal, company: Company
) -> tuple[PriceInputs | None, list[str]]:
    """Lever grids for one group. Returns (None, missing) when nothing can be priced."""
    by_id = {e.evidence_id: e for e in pack.items}
    grids: list[LeverGrid] = []
    consumption: list[Decimal] = []
    missing: list[str] = []
    for use in inputs.materials:
        anchors = sorted((by_id[i] for i in use.evidence_ids if i in by_id and by_id[i].kind is EvidenceKind.MATERIAL),
                         key=lambda e: (e.value, e.evidence_id))
        if not anchors:
            missing.append(f"Kein Materialpreis für {use.material_family}")
            continue
        index = len(consumption)
        grids.append(LeverGrid(lever_id=f"material:{index}:anchor", component=Component.MATERIAL,
                               values=tuple(e.value for e in anchors), attest=tuple(e.evidence_id for e in anchors)))
        consumption.append(use.consumption)
    if not inputs.materials:
        missing.append("Material nicht zugeordnet")

    rates = sorted((by_id[i] for i in inputs.hourly_rate_ids if i in by_id), key=lambda e: (e.value, e.evidence_id))
    if inputs.hours_per_unit is None:
        missing.append("Lohnstunden je Einheit nicht angegeben")
    elif not rates:
        missing.append("Kein Stundensatz belegt")
    else:
        values, attest = _band(inputs.hours_per_unit, inputs.band)
        grids.append(LeverGrid(lever_id="manpower:hours", component=Component.MANPOWER, values=values, attest=attest))
        grids.append(LeverGrid(lever_id="manpower:rate", component=Component.MANPOWER,
                               values=tuple(e.value for e in rates), attest=tuple(e.evidence_id for e in rates)))

    for name, value in (("transport", inputs.transport_per_unit), ("equipment", inputs.equipment_per_unit)):
        if value is not None:
            values, attest = _band(value, inputs.band)
            grids.append(LeverGrid(lever_id=f"logistics:{name}", component=Component.LOGISTICS, values=values,
                                   attest=attest))
    if inputs.transport_per_unit is None and inputs.equipment_per_unit is None:
        missing.append("Logistikkosten nicht angegeben")

    low, high = sorted((inputs.inflation_min, inputs.inflation_max))
    if high > low:
        count = int(((high - low) / INFLATION_STEP).to_integral_value())
        values = tuple(min(high, low + INFLATION_STEP * k) for k in range(count + 1))
        if values[-1] != high:
            values = values + (high,)
        attest = tuple("index" if v in (low, high) else "" for v in values)
        grids.append(LeverGrid(lever_id="inflation:g", component=Component.INFLATION, values=values, attest=attest))
    elif high > 0:
        grids.append(LeverGrid(lever_id="inflation:g", component=Component.INFLATION, values=(high,), attest=("input",)))
    if years == 0:
        missing.append("Kein Zeitplan: keine Preissteigerung angesetzt")

    if not any(g.component is not Component.INFLATION for g in grids):
        return None, missing
    return PriceInputs(group_id=group.group_id, grids=tuple(grids), consumption=tuple(consumption), years=years,
                       company=company), missing
