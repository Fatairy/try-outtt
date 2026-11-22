"""Analysis run orchestrated as a LangGraph state graph.

load → sort → group → skim → evidence → negotiate → prices → risk

Graph state carries only the phase; all data lives in the blackboard. Every phase works without
a model (deterministic fallbacks), so tests and offline demos need no model calls.
"""

from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from decimal import Decimal
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from .. import service
from ..negotiation.ledger import Ledger
from ..negotiation.roles import negotiators
from ..negotiation.zeuthen import negotiate
from ..pricing.engine import round_money
from ..risk.score import aggregate, score_items
from . import adapters
from .blackboard import SqliteBlackboard
from .contracts import (
    Company,
    EvidenceKind,
    EvidencePack,
    Group,
    GroupInputs,
    Interval,
    ItemCard,
    ItemPrice,
    ItemView,
    ProjectBrief,
    SkimFinding,
    TitleSchedule,
)
from .evidence import CatalogueEvidence, build_price_inputs, default_inputs, years_until_execution
from .llm import LlmSettings, make_llm
from .skimmer import deep_skim, group_items, sort_items

logger = logging.getLogger("boq.agents")
PHASES = ("load", "sort", "group", "skim", "evidence", "negotiate", "prices", "risk")
SCHEDULE_NOTE = "Kein Zeitplan: keine Preissteigerung angesetzt"
ASSUMED_MATERIAL = "Annahme: Materialverbrauch 1:1 (gleiche Einheit), vom Kalkulator zu bestätigen"


class RunStatus(BaseModel):
    phase: str = "idle"
    done: int = 0
    total: int = len(PHASES)
    calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    cache_hits: int = 0
    model: bool = False
    error: str | None = None


class GroupStatus(BaseModel):
    group_id: str
    label: str
    missing: list[str]
    used_suggestion: bool


class TitleTotal(BaseModel):
    title_id: str
    name: str
    low: Decimal
    high: Decimal
    fair: Decimal
    priced: int
    unresolved: int


class BoqTotal(BaseModel):
    low: Decimal
    high: Decimal
    fair: Decimal
    complete: bool
    priced: int
    unresolved: int


class Totals(BaseModel):
    titles: list[TitleTotal]
    boq: BoqTotal


def group_label(group: Group) -> str:
    return f"{group.domain.value} · {group.material_family} · {group.work_type}" + (f" · {group.unit}" if group.unit else "")


@dataclass
class Run:
    project_id: str
    llm: object
    board: object
    evidence: object
    status: RunStatus
    items: list[ItemView] = field(default_factory=list)
    titles: dict = field(default_factory=dict)
    document_remarks: list[str] = field(default_factory=list)
    brief: ProjectBrief | None = None
    rule_severity: dict[str, str] = field(default_factory=dict)
    labels: dict = field(default_factory=dict)
    groups: list[Group] = field(default_factory=list)
    packs: dict[str, EvidencePack] = field(default_factory=dict)
    cards: dict[str, ItemCard] = field(default_factory=dict)
    findings: list[SkimFinding] = field(default_factory=list)
    intervals: dict[str, Interval] = field(default_factory=dict)
    group_missing: dict[str, list[str]] = field(default_factory=dict)
    prices: dict[str, ItemPrice] = field(default_factory=dict)

    @property
    def by_id(self) -> dict[str, ItemView]:
        return {item.item_id: item for item in self.items}

    def members(self, group: Group) -> list[ItemView]:
        by_id = self.by_id
        return [by_id[i] for i in group.member_ids]

    def remarks(self, item: ItemView) -> list[str]:
        return adapters.remarks_for(item.title_id, self.titles, self.document_remarks)


# ------------------------------------------------------------------ phases


def _load(run: Run) -> None:
    result = service.get_result(run.project_id)
    if result is None:
        raise LookupError("project")
    run.board.clear_computed(run.project_id)
    run.items = adapters.items_of(result)
    run.titles = adapters.titles_of(result)
    run.document_remarks = list(result.project.preliminary_remarks)
    order = {"low": 1, "medium": 2, "high": 3}
    for finding in result.findings:
        for item_id in finding.item_ids:
            old = run.rule_severity.get(item_id)
            if old is None or order[finding.severity.value] > order[old]:
                run.rule_severity[item_id] = finding.severity.value
    run.brief = adapters.brief_of(result)


def _sort(run: Run) -> None:
    run.labels = sort_items([i for i in run.items if i.in_total] or run.items, run.llm)
    for item in run.items:
        run.labels.setdefault(item.item_id, sort_items([item], _NO_MODEL)[item.item_id])


def _group(run: Run) -> None:
    run.groups = group_items(run.items, run.labels)
    for group in run.groups:
        run.board.put(run.project_id, "group", group.group_id, group)
    trades = tuple(dict.fromkeys(g.domain.value for g in run.groups))
    run.brief = run.brief.model_copy(update={"trades": trades})
    run.board.put(run.project_id, "brief", "project", run.brief)


def _skim(run: Run) -> None:
    skip = set(run.rule_severity)

    def one(group: Group):
        members = run.members(group)
        remarks = list(dict.fromkeys(r for m in members[:3] for r in run.remarks(m)))
        return deep_skim(group, members, run.brief, remarks, run.llm, skip)

    with ThreadPoolExecutor(max_workers=_parallel()) as pool:
        results = list(pool.map(one, run.groups))
    for findings, cards in results:
        run.findings.extend(findings)
        for card in cards:
            run.cards[card.item_id] = card
            run.board.put(run.project_id, "card", card.item_id, card)
    for n, finding in enumerate(run.findings):
        run.board.put(run.project_id, "finding", f"{n:05d}", finding)


def _evidence(run: Run) -> None:
    for group in run.groups:
        pack = run.evidence.pack(group, run.members(group))
        run.packs[group.group_id] = pack
        run.board.put(run.project_id, "evidence", group.group_id, pack)


def _negotiate(run: Run) -> None:
    ledger = Ledger()
    company = run.board.get(run.project_id, "company", "project", Company) or Company()
    by_domain: dict = {}
    for group in run.groups:
        by_domain.setdefault(group.domain, []).append(group)
    waves = []
    depth = max((len(v) for v in by_domain.values()), default=0)
    for k in range(depth):
        waves.append([groups[k] for groups in by_domain.values() if k < len(groups)])

    def one(group: Group):
        pack = run.packs[group.group_id]
        entered = run.board.get(run.project_id, "inputs", group.group_id, GroupInputs)
        suggested = default_inputs(group, pack)
        run.board.put(run.project_id, "suggested", group.group_id, suggested)
        used = entered or suggested
        members = run.members(group)
        representative = run.by_id[group.representative_id]
        schedule = (run.board.get(run.project_id, "schedule", representative.title_id or "", TitleSchedule)
                    or run.board.get(run.project_id, "schedule", "*", TitleSchedule))
        material_ids = {i for use in used.materials for i in use.evidence_ids}
        dates = [e.price_date for e in pack.items
                 if e.kind is EvidenceKind.MATERIAL and e.evidence_id in material_ids and e.price_date]
        years = years_until_execution(schedule, dates)
        inputs, missing = build_price_inputs(group, pack, used, years, company)
        if entered is None and used.materials:
            missing.insert(0, ASSUMED_MATERIAL)
        if inputs is None:
            return group, None, None, missing, entered is None
        inputs = ledger.constrain(inputs)
        texts = [t for m in members for t in (m.short_text, m.long_text)] + run.remarks(representative)
        context = (f"Projekt: {run.brief.project_name}. Gruppe: {group_label(group)}, {len(members)} Positionen, "
                   f"Beispiel: {representative.short_text[:120]}")
        concede, challenge = negotiators(run.llm, context, pack, ledger.summary(group))
        return group, negotiate(inputs, concede, texts, challenge), inputs, missing, entered is None

    for wave in waves:
        with ThreadPoolExecutor(max_workers=_parallel()) as pool:
            results = list(pool.map(one, wave))
        for group, interval, inputs, missing, suggested in results:
            run.group_missing[group.group_id] = missing
            run.board.put(run.project_id, "group_status", group.group_id,
                          GroupStatus(group_id=group.group_id, label=group_label(group), missing=missing,
                                      used_suggestion=suggested))
            if interval is None:
                continue
            run.intervals[group.group_id] = interval
            run.board.put(run.project_id, "interval", group.group_id, interval)
            quantity = sum((m.quantity or Decimal("0") for m in run.members(group)), Decimal("0"))
            ledger.record(group, group_label(group), interval, inputs, quantity)


def _prices(run: Run) -> None:
    group_of = {item_id: g for g in run.groups for item_id in g.member_ids}
    for item in run.items:
        group = group_of[item.item_id]
        interval = run.intervals.get(group.group_id)
        missing = list(run.group_missing.get(group.group_id, []))
        card = run.cards.get(item.item_id)
        if card and card.deviation:
            missing.append("Abweichung von der Gruppe: Gruppenpreis übernommen, bitte prüfen")
        if not item.in_total:
            price = ItemPrice(item_id=item.item_id, status="excluded", missing=("Bedarfs-/Wahlposition",))
        elif interval is None:
            price = ItemPrice(item_id=item.item_id, status="no_evidence", missing=tuple(missing))
        else:
            eps = (interval.low_ep, interval.fair_ep, interval.high_ep)
            if item.quantity is None:
                gps = (None, None, None)
                missing.append("Menge fehlt")
            else:
                gps = tuple(round_money(item.quantity * ep) for ep in eps)
            blocking = [m for m in missing if m != SCHEDULE_NOTE]
            price = ItemPrice(
                item_id=item.item_id, status="partial" if blocking else "priced",
                low_ep=eps[0], fair_ep=eps[1], high_ep=eps[2], low_gp=gps[0], fair_gp=gps[1], high_gp=gps[2],
                missing=tuple(missing),
            )
        run.prices[item.item_id] = price
        run.board.put(run.project_id, "item_price", item.item_id, price)

    def total(prices: list[ItemPrice]) -> tuple[Decimal, Decimal, Decimal, int, int]:
        counted = [p for p in prices if p.low_gp is not None]
        unresolved = sum(1 for p in prices if p.status != "excluded" and p.low_gp is None)
        return (sum((p.low_gp for p in counted), Decimal("0")), sum((p.high_gp for p in counted), Decimal("0")),
                sum((p.fair_gp for p in counted), Decimal("0")), len(counted), unresolved)

    titles = []
    by_title: dict[str, list[ItemPrice]] = {}
    for item in run.items:
        by_title.setdefault(item.title_id or "", []).append(run.prices[item.item_id])
    for title_id, prices in by_title.items():
        low, high, fair, priced, unresolved = total(prices)
        name = run.titles[title_id].name if title_id in run.titles else "Ohne Titel"
        titles.append(TitleTotal(title_id=title_id, name=name, low=low, high=high, fair=fair, priced=priced,
                                 unresolved=unresolved))
    low, high, fair, priced, unresolved = total(list(run.prices.values()))
    complete = all(p.status in ("priced", "excluded") for p in run.prices.values())
    run.board.put(run.project_id, "totals", "project", Totals(
        titles=titles, boq=BoqTotal(low=low, high=high, fair=fair, complete=complete, priced=priced,
                                    unresolved=unresolved)))


def _risk(run: Run) -> None:
    scores = score_items(run.items, run.prices, run.cards, run.findings, run.rule_severity)
    for score in scores:
        run.board.put(run.project_id, "risk", f"item:{score.ref_id}", score)
    by_title: dict[str, list] = {}
    by_id = run.by_id
    for score in scores:
        by_title.setdefault(by_id[score.ref_id].title_id or "", []).append(score)
    for title_id, members in by_title.items():
        run.board.put(run.project_id, "risk", f"title:{title_id}", aggregate("title", title_id, members))
    run.board.put(run.project_id, "risk", "boq", aggregate("boq", "boq", scores))


STEPS = {"load": _load, "sort": _sort, "group": _group, "skim": _skim, "evidence": _evidence,
         "negotiate": _negotiate, "prices": _prices, "risk": _risk}


class _NoModel:
    available = False


_NO_MODEL = _NoModel()


def _parallel() -> int:
    return max(1, min(8, LlmSettings().max_parallel))


class GraphState(TypedDict):
    phase: str


def run_analysis(project_id: str, llm=None, board=None, evidence=None, status: RunStatus | None = None) -> RunStatus:
    llm = llm or make_llm()
    status = status or RunStatus()
    status.model = bool(getattr(llm, "available", False))
    run = Run(project_id=project_id, llm=llm, board=board or SqliteBlackboard(),
              evidence=evidence or CatalogueEvidence(), status=status)

    def node(name: str):
        def step(state: GraphState) -> GraphState:
            status.phase = name
            meter = getattr(llm, "meter", None)
            if meter is not None:
                meter.phase = name
            STEPS[name](run)
            status.done = PHASES.index(name) + 1
            if meter is not None:
                status.calls, status.tokens_in = meter.calls, meter.tokens_in
                status.tokens_out, status.cache_hits = meter.tokens_out, meter.cache_hits
            return {"phase": name}
        return step

    graph = StateGraph(GraphState)
    previous = START
    for name in PHASES:
        graph.add_node(name, node(name))
        graph.add_edge(previous, name)
        previous = name
    graph.add_edge(previous, END)
    try:
        graph.compile().invoke({"phase": "start"})
        status.phase = "done"
    except LookupError:
        status.error = "Projekt nicht gefunden."
    except Exception as error:  # noqa: BLE001 - partial results stay visible
        logger.warning("analysis_failed phase=%s kind=%s", status.phase, type(error).__name__)
        status.error = f"Analyse in Phase '{status.phase}' abgebrochen; Teilergebnisse bleiben sichtbar."
    return status


# ------------------------------------------------------------------ background jobs

_RUNS: dict[str, RunStatus] = {}
_LOCK = threading.Lock()


def current(project_id: str) -> RunStatus:
    with _LOCK:
        return _RUNS.get(project_id, RunStatus()).model_copy()


def start(project_id: str, wait: bool = False) -> RunStatus:
    with _LOCK:
        running = _RUNS.get(project_id)
        if running and running.phase not in ("idle", "done") and running.error is None:
            return running.model_copy()
        status = RunStatus(phase="queued")
        _RUNS[project_id] = status
    if wait:
        run_analysis(project_id, status=status)
    else:
        threading.Thread(target=run_analysis, kwargs={"project_id": project_id, "status": status},
                         daemon=True).start()
    return status.model_copy()
