"""Seller (bidder) and buyer (client) negotiators. Models only rank levers to give up and name
holds with evidence IDs or literal quotes; prices are never asked for. Without a model the
deterministic concession from zeuthen.py is used."""

from __future__ import annotations

from ..agents.contracts import (
    ChallengeAnswer,
    ConcessionAnswer,
    EvidencePack,
    LedgerSummary,
    LlmPort,
    Side,
)
from .zeuthen import ChallengeFn, ConcedeFn, View, deterministic_concession

ROLE_CARD = {
    Side.SELLER: ("Du vertrittst den BIETER und willst einen hohen, aber belegbaren Einheitspreis. "
                  "Du gibst nur nach, wo dir Belege fehlen."),
    Side.BUYER: ("Du vertrittst den AUFTRAGGEBER und willst einen niedrigen, aber belegbaren Einheitspreis. "
                 "Du gibst nur nach, wo dir Belege fehlen."),
}
RULES = (
    "Zeuthen-Verhandlung: Der Code berechnet alle Preise. Du nennst KEINE Eurobeträge. Antworte nur als JSON: "
    "give_up = lever_ids, die du aufgibst (zuerst die schwächsten), holds = Hebel, die du hältst, je mit "
    "evidence_ids aus der Belegliste oder einem wörtlichen Zitat aus dem Positionstext; argument = ein Satz."
)


def _render(view: View, context: str, pack: EvidencePack, ledger: LedgerSummary | None) -> str:
    lines = [context, f"Eigenes Angebot {view.p_own} €, Gegenseite {view.p_other} €, Spanne {view.L}-{view.H} €."]
    lines.append("Hebel | Wert jetzt | Beleg jetzt | Bereich")
    for grid in view.inputs.grids:
        index = view.own[grid.lever_id]
        lines.append(f"{grid.lever_id} | {grid.values[index]} | {grid.attest[index] or '-'} | "
                     f"{grid.values[0]}-{grid.values[-1]}")
    lines.append("Belege: " + "; ".join(f"{e.evidence_id}={e.label} {e.value}" for e in pack.items[:12]))
    if ledger and ledger.similar:
        lines.append("Bereits verhandelt: " + "; ".join(f"{s[0]} {s[1]}-{s[2]}" for s in ledger.similar))
    if view.other_holds:
        lines.append("Gegenseite hält: " + ", ".join(h.lever_id for h in view.other_holds))
    return "\n".join(lines)


def negotiators(
    llm: LlmPort, context: str, pack: EvidencePack, ledger: LedgerSummary | None
) -> tuple[dict[Side, ConcedeFn], dict[Side, ChallengeFn] | None]:
    if not getattr(llm, "available", False):
        return {side: deterministic_concession for side in Side}, None

    def concede(view: View) -> ConcessionAnswer | None:
        system = f"{ROLE_CARD[view.side]} {RULES}"
        return llm.structured(f"negotiator_{view.side.value}", ConcessionAnswer, system,
                              _render(view, context, pack, ledger))

    def challenge(view: View) -> ChallengeAnswer | None:
        if not view.other_holds:
            return None
        system = (f"{ROLE_CARD[view.side]} Prüfe die gehaltenen Hebel der Gegenseite. Widersprich nur mit einer "
                  "evidence_id, die einen für dich besseren Wert belegt, oder mit einem wörtlichen Zitat. Nur JSON.")
        return llm.structured(f"challenger_{view.side.value}", ChallengeAnswer, system,
                              _render(view, context, pack, ledger))

    return {side: concede for side in Side}, {side: challenge for side in Side}
