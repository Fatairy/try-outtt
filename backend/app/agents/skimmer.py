"""Skimmer: sort items into domains, group similar items, read each group once.

Pass A (sort) sends only OZ, Kurztext and unit. Pass B (deep read) sends one batch per group.
Both have deterministic fallbacks (keywords, phrases, quantity outliers), used when no model is
configured or an answer is discarded. Every model quote is checked literally against the text.
"""

from __future__ import annotations

import hashlib
from decimal import Decimal
from statistics import median

from pydantic import BaseModel, Field

from .contracts import (
    CheckId,
    Domain,
    Group,
    ItemCard,
    ItemView,
    LlmPort,
    ProjectBrief,
    SkimFinding,
    SortAnswer,
    Specificity,
    quote_found,
)

SORT_BATCH = 80
LONG_TEXT_CHARS = 400

DOMAIN_KEYWORDS: list[tuple[Domain, tuple[str, ...]]] = [
    (Domain.BAUSTELLE, ("baustelleneinrichtung", "baustelle einrichten", "vorhalten", "räumen der baustelle")),
    (Domain.ABBRUCH, ("abbruch", "abbrechen", "rückbau", "entsorg", "aufbrechen", "abtragen")),
    (Domain.BEWEHRUNG, ("bewehrung", "betonstahl", "baustahl", "stahlmatte", "stahl")),
    (Domain.BETON, ("beton", "schalung", "fundament")),
    (Domain.MAUERWERK, ("mauerwerk", "mauer", "ziegel", "kalksandstein")),
    (Domain.ASPHALT, ("asphalt", "bitumen", "deckschicht", "binderschicht", "tragschicht")),
    (Domain.PFLASTER, ("pflaster", "platten", "bordstein", "randstein", "kantenstein")),
    (Domain.ENTWAESSERUNG, ("rohr", "kanal", "schacht", "rinne", "entwässer", "ablauf", "drän")),
    (Domain.ERDARBEITEN, ("aushub", "boden", "erd", "graben", "verfüll", "planum", "schotter", "kies", "sand")),
    (Domain.LANDSCHAFT, ("rasen", "pflanz", "baum", "gehölz", "oberboden", "strauch", "saat")),
    (Domain.AUSSTATTUNG, ("bank", "poller", "zaun", "geländer", "schild", "leuchte", "spielgerät")),
]
WORK_TYPES = ("liefern", "einbauen", "herstellen", "abbrechen", "entsorgen", "ausheben", "verfüllen",
              "verlegen", "pflanzen", "vorhalten", "aufnehmen", "liefern und einbauen")
VAGUE_PHRASES = ("nach erfordernis", "nach angabe der bauleitung", "soweit erforderlich", "nach wahl des ag",
                 "nach anweisung", "nach bedarf", "gemäß beigefügter unterlagen", "wie vor")
CHECK_HINTS = (
    "L01 unklarer Umfang (nach Erfordernis), L02 Widerspruch (Kurz-/Langtext, Position/Vorbemerkung, "
    "verwandte Positionen), L03 Tippfehler in Normen/Klassen/Maßen, L04 fehlende Kalkulationsangabe "
    "(Homogenbereich, Transportweite, Schichtdicke, Expositionsklasse, Entsorgungsweg), L05 fehlende Position "
    "in Arbeitskette, L06 Mengen passen nicht zusammen, N01 Risikoverlagerung (ohne besondere Vergütung), "
    "N02 Besondere Leistung VOB/C ohne Position, N03 Baugrund-/Entsorgungsrisiko, N04 geschätzte Menge bei "
    "hohem Wert, N05 Terminrisiko, N06 Schnittstelle nicht abgegrenzt, N07 Produkt ohne 'oder gleichwertig'"
)


def canonical_unit(unit: str | None) -> str:
    return (unit or "").strip().lower().replace("³", "3").replace("²", "2").replace(" ", "")


# ------------------------------------------------------------------ pass A: sort


def heuristic_label(item: ItemView) -> tuple[Domain, str, str]:
    text = f"{item.short_text} {item.title_name}".lower()
    for domain, keywords in DOMAIN_KEYWORDS:
        for keyword in keywords:
            if keyword in text:
                family = keyword
                break
        else:
            continue
        break
    else:
        domain, family = Domain.SONSTIGES, "allgemein"
    work = next((w for w in sorted(WORK_TYPES, key=len, reverse=True) if w in text), "allgemein")
    return domain, family, work


def sort_items(items: list[ItemView], llm: LlmPort) -> dict[str, tuple[Domain, str, str]]:
    labels = {item.item_id: heuristic_label(item) for item in items}
    if not getattr(llm, "available", False):
        return labels
    system = (
        "Du ordnest Positionen eines deutschen Leistungsverzeichnisses. Antworte nur als JSON. "
        f"domain ist genau einer dieser Werte: {', '.join(d.value for d in Domain)}. material_family: "
        "Material oder Leistungsart in 1-3 Wörtern (z. B. 'Beton C25/30', 'Kies 0/32'), work_type: Tätigkeit "
        "in 1-2 Wörtern. Keine Preise."
    )
    for start in range(0, len(items), SORT_BATCH):
        batch = items[start:start + SORT_BATCH]
        refs = {f"i{n}": item for n, item in enumerate(batch, 1)}
        user = "\n".join(f"{ref} | {item.short_text[:120]} | {item.unit or '-'}" for ref, item in refs.items())
        answer = llm.structured("skimmer_sort", SortAnswer, system, user)
        for label in answer.labels if answer else []:
            item = refs.get(label.ref)
            if item:
                labels[item.item_id] = (label.domain, label.material_family.strip().lower() or "allgemein",
                                        label.work_type.strip().lower() or "allgemein")
    return labels


def group_items(items: list[ItemView], labels: dict[str, tuple[Domain, str, str]]) -> list[Group]:
    buckets: dict[tuple, list[ItemView]] = {}
    for item in items:
        domain, family, work = labels[item.item_id]
        buckets.setdefault((domain, family, work, canonical_unit(item.unit)), []).append(item)
    groups = []
    for (domain, family, work, unit), members in buckets.items():
        key = "|".join([domain.value, family, work, unit])
        representative = max(members, key=lambda i: (i.quantity or Decimal("-1"), -members.index(i)))
        groups.append(Group(
            group_id=hashlib.sha1(key.encode()).hexdigest()[:12], domain=domain, material_family=family,
            work_type=work, unit=unit, member_ids=tuple(m.item_id for m in members),
            representative_id=representative.item_id,
        ))
    order = {d: n for n, d in enumerate(Domain)}
    return sorted(groups, key=lambda g: (order[g.domain], g.group_id))


# ------------------------------------------------------------------ pass B: deep read


class DeepFinding(BaseModel):
    refs: list[str] = Field(max_length=20)
    check_id: CheckId
    quote: str = Field(max_length=400)
    reasoning: str = Field(max_length=600)
    severity: str
    category: str
    change_order_class: str | None = None


class DeepCard(BaseModel):
    ref: str
    specificity: Specificity
    deviation: bool = False
    deviation_reason: str | None = None
    quote: str | None = None


class DeepAnswer(BaseModel):
    findings: list[DeepFinding] = Field(default_factory=list, max_length=30)
    cards: list[DeepCard] = Field(default_factory=list)


def _texts(item: ItemView) -> list[str]:
    return [item.short_text, item.long_text]


def _quantity_outliers(members: list[ItemView]) -> set[str]:
    values = [m.quantity for m in members if m.quantity is not None and m.quantity > 0]
    if len(values) < 3:
        return set()
    mid = Decimal(median(values))
    return {m.item_id for m in members if m.quantity and mid > 0 and (m.quantity > 5 * mid or m.quantity * 5 < mid)}


def heuristic_skim(group: Group, members: list[ItemView], skip: set[str]) -> tuple[list[SkimFinding], list[ItemCard]]:
    outliers = _quantity_outliers(members)
    findings: list[SkimFinding] = []
    cards: list[ItemCard] = []
    for item in members:
        text = f"{item.short_text}\n{item.long_text}"
        lowered = text.lower()
        phrase = next((p for p in VAGUE_PHRASES if p in lowered), None)
        quote = None
        if phrase:
            start = lowered.index(phrase)
            quote = text[start:start + len(phrase)]
            if item.item_id not in skip:
                findings.append(SkimFinding(
                    check_id="L01", item_ids=(item.item_id,), quote=quote,
                    reasoning=f"Umfang nicht eindeutig festgelegt („{quote}“); Mengen- und Nachtragsrisiko.",
                    severity="medium", category="risk", change_order_class="quantity",
                ))
        specificity = Specificity.VAGUE if phrase else (
            Specificity.PARTIAL if not item.long_text.strip() else Specificity.SPECIFIC)
        cards.append(ItemCard(
            item_id=item.item_id, group_id=group.group_id, specificity=specificity,
            deviation=item.item_id in outliers,
            deviation_reason="Menge weicht stark von der Gruppe ab" if item.item_id in outliers else None,
            quote=quote,
        ))
    return findings, cards


def deep_skim(
    group: Group, members: list[ItemView], brief: ProjectBrief, remarks: list[str], llm: LlmPort, skip: set[str]
) -> tuple[list[SkimFinding], list[ItemCard]]:
    findings, cards = heuristic_skim(group, members, skip)
    if not getattr(llm, "available", False):
        return findings, cards
    refs = {f"p{n}": item for n, item in enumerate(members, 1)}
    system = (
        "Du prüfst eine Gruppe ähnlicher Positionen eines deutschen LV. Melde nur, was ein regelbasierter "
        f"Check nicht findet. Prüfungen: {CHECK_HINTS}. Jede Feststellung braucht ein wörtliches Zitat aus "
        "dem Positionstext. Für jede Position eine Karte: specificity (specific|partial|vague), deviation "
        "(weicht von der Gruppe ab). severity high|medium|low, category error|risk|change_order, "
        "change_order_class quantity|changed|additional oder null. Keine Preise, keine Summen. Nur JSON."
    )
    head = (f"Projekt: {brief.project_name}; Gewerke: {', '.join(brief.trades) or '-'}; "
            f"Gruppe: {group.domain.value} / {group.material_family} / {group.work_type} / {group.unit or '-'}")
    remark_text = " | ".join(r[:300] for r in remarks[:3])
    lines = [head, f"Vorbemerkungen: {remark_text}" if remark_text else ""]
    for ref, item in refs.items():
        skipped = " [Regel-Feststellung vorhanden]" if item.item_id in skip else ""
        lines.append(f"{ref} | OZ {item.oz} | {item.quantity if item.quantity is not None else '-'} "
                     f"{item.unit or '-'} | {item.short_text}{skipped}\n   {item.long_text[:LONG_TEXT_CHARS]}")
    answer = llm.structured("skimmer_deep", DeepAnswer, system, "\n".join(line for line in lines if line))
    if answer is None:
        return findings, cards
    by_id = {c.item_id: c for c in cards}
    for card in answer.cards:
        item = refs.get(card.ref)
        if not item:
            continue
        quote = card.quote if card.quote and quote_found(card.quote, _texts(item)) else None
        old = by_id[item.item_id]
        reason = card.deviation_reason or old.deviation_reason
        by_id[item.item_id] = ItemCard(
            item_id=item.item_id, group_id=group.group_id, specificity=card.specificity,
            deviation=card.deviation or old.deviation, deviation_reason=reason[:200] if reason else None,
            quote=quote or old.quote,
        )
    model_findings = []
    for finding in answer.findings:
        items = [refs[r] for r in finding.refs if r in refs]
        texts = [t for item in items for t in _texts(item)] + remarks
        if not items or not quote_found(finding.quote, texts):
            continue  # literal quote required; otherwise discarded
        if finding.severity not in ("high", "medium", "low") or finding.category not in ("error", "risk", "change_order"):
            continue
        model_findings.append(SkimFinding(
            check_id=finding.check_id, item_ids=tuple(i.item_id for i in items), quote=finding.quote[:400],
            reasoning=finding.reasoning[:600] if len(finding.reasoning) >= 10 else finding.reasoning + " (Modell)",
            severity=finding.severity, category=finding.category,
            change_order_class=finding.change_order_class
            if finding.change_order_class in ("quantity", "changed", "additional") else None,
        ))
    seen = {(f.check_id, f.item_ids) for f in model_findings}
    merged = model_findings + [f for f in findings if (f.check_id, f.item_ids) not in seen]
    return merged, [by_id[c.item_id] for c in cards]

