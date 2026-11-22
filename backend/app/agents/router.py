"""Analysis API (docs/agents/CONTRACTS.md section 2). Reads results from the blackboard."""

from __future__ import annotations

import io

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.responses import Response

from .. import service
from . import pipeline
from .blackboard import SqliteBlackboard
from .contracts import (
    Company,
    EvidencePack,
    Group,
    GroupInputs,
    Interval,
    ItemCard,
    ItemPrice,
    RiskScore,
    SkimFinding,
    TitleSchedule,
)
from .llm import usage_rows

router = APIRouter(prefix="/api")
BASE = "/projects/{project_id}/analysis"
board = SqliteBlackboard()


def _result(project_id: str):
    result = service.get_result(project_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Projekt nicht gefunden.")
    return result


@router.post(BASE, response_model=pipeline.RunStatus)
def start_analysis(project_id: str, wait: bool = False) -> pipeline.RunStatus:
    _result(project_id)
    return pipeline.start(project_id, wait=wait)


@router.get(BASE, response_model=pipeline.RunStatus)
def analysis_status(project_id: str) -> pipeline.RunStatus:
    _result(project_id)
    return pipeline.current(project_id)


@router.get(BASE + "/groups")
def groups(project_id: str) -> list[dict]:
    result = _result(project_id)
    items = {item.id: item for item in result.items}
    cards = {c.item_id: c for c in board.all(project_id, "card", ItemCard)}
    out = []
    for group in board.all(project_id, "group", Group):
        status = board.get(project_id, "group_status", group.group_id, pipeline.GroupStatus)
        out.append({
            "group": group.model_dump(mode="json"),
            "label": pipeline.group_label(group),
            "members": [{
                "item_id": i, "oz": items[i].oz, "short_text": items[i].short_text,
                "quantity": str(items[i].quantity) if items[i].quantity is not None else None,
                "unit": items[i].unit, "deviation": bool(cards.get(i) and cards[i].deviation),
            } for i in group.member_ids if i in items],
            "inputs": _dump(board.get(project_id, "inputs", group.group_id, GroupInputs)),
            "suggested_inputs": _dump(board.get(project_id, "suggested", group.group_id, GroupInputs)),
            "evidence": _dump(board.get(project_id, "evidence", group.group_id, EvidencePack)),
            "interval": _dump(board.get(project_id, "interval", group.group_id, Interval)),
            "missing": status.missing if status else [],
        })
    return out


def _dump(model):
    return model.model_dump(mode="json") if model is not None else None


@router.put(BASE + "/groups/{group_id}/inputs", response_model=GroupInputs)
def put_inputs(project_id: str, group_id: str, body: GroupInputs) -> GroupInputs:
    _result(project_id)
    if body.group_id != group_id:
        raise HTTPException(status_code=422, detail="Gruppe passt nicht zur Adresse.")
    if board.get(project_id, "group", group_id, Group) is None:
        raise HTTPException(status_code=404, detail="Gruppe nicht gefunden. Bitte zuerst die Analyse starten.")
    board.put(project_id, "inputs", group_id, body)
    return body


@router.put(BASE + "/schedule", response_model=list[TitleSchedule])
def put_schedule(project_id: str, body: list[TitleSchedule]) -> list[TitleSchedule]:
    _result(project_id)
    for entry in body:
        board.put(project_id, "schedule", entry.title_id, entry)
    return body


@router.get(BASE + "/company", response_model=Company)
def get_company(project_id: str) -> Company:
    _result(project_id)
    return board.get(project_id, "company", "project", Company) or Company()


@router.put(BASE + "/company", response_model=Company)
def put_company(project_id: str, body: Company) -> Company:
    _result(project_id)
    if not (0 <= body.margin < 1) or body.overhead < 0 or body.risk < 0:
        raise HTTPException(status_code=422, detail="Marge muss zwischen 0 und 100 % liegen; Zuschläge nicht negativ.")
    board.put(project_id, "company", "project", body)
    return body


@router.get(BASE + "/prices")
def prices(project_id: str) -> dict:
    result = _result(project_id)
    totals = board.get(project_id, "totals", "project", pipeline.Totals)
    order = {item.id: n for n, item in enumerate(result.items)}   # BoQ order, not storage-key order
    items = sorted(board.all(project_id, "item_price", ItemPrice), key=lambda p: order.get(p.item_id, len(order)))
    return {
        "items": [p.model_dump(mode="json") for p in items],
        "titles": [t.model_dump(mode="json") for t in totals.titles] if totals else [],
        "boq": totals.boq.model_dump(mode="json") if totals else None,
    }


@router.get(BASE + "/risk", response_model=list[RiskScore])
def risk(project_id: str) -> list[RiskScore]:
    _result(project_id)
    return board.all(project_id, "risk", RiskScore)


@router.get(BASE + "/findings", response_model=list[SkimFinding])
def findings(project_id: str) -> list[SkimFinding]:
    _result(project_id)
    return board.all(project_id, "finding", SkimFinding)


@router.get(BASE + "/report.xlsx")
def report_xlsx(project_id: str) -> Response:
    from openpyxl import Workbook

    result = _result(project_id)
    prices_by_id = {p.item_id: p for p in board.all(project_id, "item_price", ItemPrice)}
    risk_by_id = {r.ref_id: r for r in board.all(project_id, "risk", RiskScore) if r.scope == "item"}
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Positionen"
    sheet.append(["OZ", "Kurztext", "Menge", "Einheit", "EP unten", "EP fair", "EP oben", "GP unten", "GP fair",
                  "GP oben", "Risiko", "Status", "Hinweise"])
    for item in result.items:
        p, r = prices_by_id.get(item.id), risk_by_id.get(item.id)
        sheet.append([
            item.oz, item.short_text, item.quantity, item.unit,
            *(getattr(p, f, None) if p else None for f in ("low_ep", "fair_ep", "high_ep", "low_gp", "fair_gp", "high_gp")),
            r.score if r else None, p.status if p else "", "; ".join(p.missing) if p else "",
        ])
    for row in sheet.iter_rows(min_row=2, min_col=5, max_col=10):
        for cell in row:
            cell.number_format = '#,##0.00 "€"'
    findings_sheet = workbook.create_sheet("Feststellungen")
    findings_sheet.append(["Prüfung", "OZ", "Zitat", "Begründung", "Schwere", "Kategorie", "Nachtragsart"])
    oz = {item.id: item.oz for item in result.items}
    for f in board.all(project_id, "finding", SkimFinding):
        findings_sheet.append([f.check_id, ", ".join(oz.get(i, i) for i in f.item_ids), f.quote, f.reasoning,
                               f.severity, f.category, f.change_order_class or ""])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return Response(buffer.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="risikobericht.xlsx"'})


@router.get("/dev/usage")
def usage() -> list[dict]:
    return usage_rows()


def setup(app: FastAPI) -> None:
    app.include_router(router)
