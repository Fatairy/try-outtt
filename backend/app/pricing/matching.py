"""Eligibility of catalogue observations for one recipe material (Person B).

Gates from the pricing plan section 4: compatible cost basis, same material/specification key,
same unit (no conversion without a documented factor), known net tax basis, known date,
accepted review status and a resolvable source; duplicates count once.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .contracts import CostBasis, EstimateRequest, PriceObservation, RecipeMaterial, ReviewStatus


@dataclass
class Selection:
    accepted: list[PriceObservation] = field(default_factory=list)
    excluded: list[tuple[str, str]] = field(default_factory=list)  # (observation_id, German reason)
    date_treatment: str | None = None
    #: Assumptions the reviewer confirmed (shown with the item).
    confirmed_terms: list[str] = field(default_factory=list)
    #: Set when the accepted observations cannot be combined (e.g. different dates without index).
    blocking_reason: str | None = None

    @property
    def supplier_count(self) -> int:
        return len({observation.supplier for observation in self.accepted})


def _canonical_unit(unit: str) -> str:
    return unit.strip().lower().replace("³", "3").replace("²", "2")


def select_observations(
    candidates: list[PriceObservation], material: RecipeMaterial, request: EstimateRequest
) -> Selection:
    selection = Selection()
    seen: set[str] = set()
    wanted_unit = _canonical_unit(material.unit)
    for observation in candidates:
        reason: str | None = None
        if observation.material_key != material.material_key:
            reason = "Andere Spezifikation"
        elif observation.cost_basis is not CostBasis.MATERIAL_SUPPLY:
            reason = "Keine Materialkosten (andere Kostenbasis)"
        elif _canonical_unit(observation.unit) != wanted_unit:
            reason = "Andere Einheit ohne dokumentierte Umrechnung"
        elif observation.tax_basis != "net":
            reason = "Steuerbasis nicht netto oder unbekannt"
        elif observation.effective_date is None:
            reason = "Preisstand unbekannt"
        elif observation.review_status is not ReviewStatus.ACCEPTED:
            reason = "Nicht freigegeben"
        elif not (observation.source_url or observation.locator):
            reason = "Quelle nicht nachvollziehbar"
        elif request.region and observation.region and observation.region != request.region:
            reason = "Andere Region"
        elif request.region and not observation.region and not material.confirm_terms:
            reason = "Region unbekannt (Bedingungen nicht bestätigt)"
        elif observation.delivery_basis is None and not material.confirm_terms:
            reason = "Lieferbasis unbekannt (Bedingungen nicht bestätigt)"
        elif observation.fingerprint in seen:
            reason = "Dublette"
        if reason:
            selection.excluded.append((observation.observation_id, reason))
            continue
        seen.add(observation.fingerprint)
        selection.accepted.append(observation)

    bases = {observation.delivery_basis for observation in selection.accepted}
    if len(bases) > 1:
        selection.blocking_reason = "Unterschiedliche Lieferbedingungen in einer Vergleichsgruppe"
    if material.confirm_terms and any(o.delivery_basis is None for o in selection.accepted):
        selection.confirmed_terms.append("Lieferbasis unbekannt – vom Nutzer als vergleichbar bestätigt")
    if material.confirm_terms and request.region and any(o.region is None for o in selection.accepted):
        selection.confirmed_terms.append("Region unbekannt – vom Nutzer als vergleichbar bestätigt")

    dates = {observation.effective_date for observation in selection.accepted}
    if len(dates) == 1:
        selection.date_treatment = "Gleicher Preisstand, keine Datumsanpassung"
    elif len(dates) > 1 and not selection.blocking_reason:
        if request.confirm_common_date:
            selection.date_treatment = "Gemeinsamer Preisstand vom Nutzer bestätigt (keine Indexanpassung)"
        else:
            selection.blocking_reason = (
                "Unterschiedliche Preisstände ohne kompatiblen Index; gemeinsamen Stichtag bestätigen"
            )
    return selection
