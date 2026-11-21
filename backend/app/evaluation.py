"""Evaluation of the rule findings against approved, reviewed labels of the real-data subset.

Only labels with review_status "approved" and the outcome issue_present or issue_absent are
scored. Uncertain, not applicable and pending labels are counted and reported, never scored.
Items that no approved label covers stay unknown: a finding there is "unreviewed", not a false
positive. Without approved labels (or with evaluation_ready=false) the status is
"not_measured" and recall/precision are None; an empty denominator is never shown as 100 %.

Label shape (data/ground_truth.json -> "labels"):
    label_id, check_id, source_id, scope ("item" | "title" | "document"),
    item_refs (GTI-... of data/evaluation/subset_manifest.json, scope "item"),
    title_rno (scope "title", first part of the OZ), outcome, review_status, reviewer,
    reviewed_at, evidence_location, rationale, exhaustive (every issue of this check was
    annotated within the scope, so unmatched findings there are false positives).

Sources in GAEB 90 (format "GAEB 1990 ...") are read with the fixed-width importer; their items
are located by the record number of the 21 record ("gaeb90_item_record").

Matching: a finding matches a positive label if it has the same check_id and its item set
equals the label's item set (scope item) or lies within the title/document scope.

This module reads the original files without modifying them and never logs or prints BoQ text.
"""

import hashlib
import json
from collections import defaultdict
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .formatting import decimal_de
from .importers import ImportError_, parse_gaeb90, parse_gaeb_xml
from .oz import oz_parts
from .rules import run_rules
from .schemas import Finding, Item

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GROUND_TRUTH = REPO_ROOT / "data" / "ground_truth.json"
SCORED_OUTCOMES = frozenset({"issue_present", "issue_absent"})

MESSAGE_MISSING_FILE = "Keine Labels vorhanden, Genauigkeit nicht gemessen"
PREFIX_NOT_MEASURED = "Genauigkeit nicht gemessen"

SourceState = Literal["ok", "unreadable", "missing", "hash_mismatch", "error"]


class Label(BaseModel):
    model_config = ConfigDict(extra="ignore")

    label_id: str
    check_id: str
    source_id: str
    scope: Literal["item", "title", "document"] = "item"
    item_refs: list[str] = Field(default_factory=list)
    title_rno: str | None = None
    outcome: Literal["issue_present", "issue_absent", "not_applicable", "uncertain"]
    review_status: str = "pending"
    reviewer: str | None = None
    reviewed_at: str | None = None
    evidence_location: str | None = None
    rationale: str | None = None
    exhaustive: bool = False


class SourceAnalysis(BaseModel):
    """A complete original document as imported: its items and the rule findings on them."""

    items: list[Item]
    findings: list[Finding]


class SourceStatus(BaseModel):
    source_id: str
    format: str = ""
    state: SourceState
    message: str
    selected_items: int = 0


class CheckResult(BaseModel):
    check_id: str
    approved_positives: int = 0
    approved_negatives: int = 0
    true_positives: int = 0
    false_negatives: int = 0
    correct_findings: int = 0
    false_positives: int = 0
    recall: Decimal | None = None
    precision: Decimal | None = None


class EvaluationReport(BaseModel):
    status: Literal["measured", "not_measured"]
    reason: str
    selected_items: int = 0
    approved_labels: int = 0
    scored_labels: int = 0
    pending_labels: int = 0
    uncertain_labels: int = 0
    not_applicable_labels: int = 0
    invalid_labels: int = 0
    unresolved_labels: int = 0
    unreviewed_items: int = 0
    outside_coverage_items: int = 0
    sources: list[SourceStatus] = Field(default_factory=list)
    true_positives: int = 0  # approved positives found by a matching finding
    false_negatives: int = 0  # approved positives without a matching finding
    correct_findings: int = 0  # distinct findings that match an approved positive
    false_positives: int = 0
    unreviewed_findings: int = 0  # findings outside the reviewed coverage, not scored
    recall: Decimal | None = None
    precision: Decimal | None = None
    per_check: list[CheckResult] = Field(default_factory=list)


def _ratio(numerator: int, denominator: int) -> Decimal | None:
    if denominator == 0:
        return None
    return (Decimal(numerator) / Decimal(denominator)).quantize(Decimal("0.0001"))


# ------------------------------------------------------------------ loading


def _read_json(path: Path, what: str) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"{what} ist nicht lesbar.") from error
    if not isinstance(data, dict):
        raise ValueError(f"{what} ist nicht lesbar (Objekt erwartet).")
    return data


def load_ground_truth(path: Path) -> dict | None:
    """The ground-truth dict, None if the file does not exist, ValueError if unreadable."""
    if not path.is_file():
        return None
    return _read_json(path, "Die Ground-Truth-Datei")


def _locate(root: Path, relative: str) -> Path | None:
    """Manifest paths start at 'Challenge A Dataset/'; the folder may also sit in 'Dataset/'."""
    candidates = [root / relative, root / "Dataset" / relative]
    if relative.startswith("Dataset/"):
        candidates.append(root / relative.removeprefix("Dataset/"))
    return next((path for path in candidates if path.is_file()), None)


def _unique_findings(findings: list[Finding]) -> list[Finding]:
    return list({finding.id: finding for finding in findings}.values())


def load_sources(
    manifest: dict, root: Path
) -> tuple[dict[str, SourceAnalysis], dict[str, SourceStatus]]:
    """Import and check every readable source of the manifest; verify its SHA-256 first."""
    analyses: dict[str, SourceAnalysis] = {}
    states: dict[str, SourceStatus] = {}
    selected = _selected_per_source(manifest)
    for source in manifest.get("sources", []):
        source_id = source.get("source_id", "")
        source_format = str(source.get("format", ""))

        def state(kind: SourceState, message: str) -> SourceStatus:
            return SourceStatus(
                source_id=source_id,
                format=source_format,
                state=kind,
                message=message,
                selected_items=selected.get(source_id, 0),
            )

        is_gaeb90 = source_format.startswith("GAEB 1990")
        if not is_gaeb90 and "XML" not in source_format:
            states[source_id] = state("unreadable", "nicht einlesbar (Format nicht unterstützt)")
            continue
        path = _locate(root, str(source.get("path", "")))
        if path is None:
            states[source_id] = state("missing", "Quelldatei nicht gefunden, nicht ausgewertet")
            continue
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != source.get("sha256"):
            states[source_id] = state(
                "hash_mismatch", "SHA-256 weicht vom Manifest ab, nicht ausgewertet"
            )
            continue
        try:
            document = (
                parse_gaeb90(data, path.name) if is_gaeb90 else parse_gaeb_xml(data, path.name)
            )
        except ImportError_:
            states[source_id] = state("error", "Quelldatei nicht lesbar, nicht ausgewertet")
            continue
        failed: list[str] = []
        findings = run_rules(document, on_error=lambda check_id, _error: failed.append(check_id))
        analyses[source_id] = SourceAnalysis(
            items=document.items, findings=_unique_findings(findings)
        )
        message = "eingelesen, SHA-256 geprüft"
        if failed:
            message += f"; Regel(n) {', '.join(sorted(failed))} fehlgeschlagen"
        states[source_id] = state("ok", message)
    return analyses, states


def _selected_per_source(manifest: dict) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for entry in manifest.get("items", []):
        counts[entry.get("source_id", "")] += 1
    return counts


def _default_states(
    manifest: dict, analyses: Mapping[str, SourceAnalysis]
) -> dict[str, SourceStatus]:
    selected = _selected_per_source(manifest)
    states: dict[str, SourceStatus] = {}
    for source in manifest.get("sources", []):
        source_id = source.get("source_id", "")
        source_format = str(source.get("format", ""))
        if source_id in analyses:
            kind, message = "ok", "eingelesen"
        else:
            kind, message = "missing", "nicht geladen, nicht ausgewertet"
        states[source_id] = SourceStatus(
            source_id=source_id,
            format=source_format,
            state=kind,
            message=message,
            selected_items=selected.get(source_id, 0),
        )
    return states


# ------------------------------------------------------------------ scoring


def _manifest_oz_parts(entry: Mapping) -> tuple[str, ...]:
    """OZ segments of a manifest entry; falls back to the shared split of its "oz" text."""
    return tuple(entry.get("oz_parts") or oz_parts(entry.get("oz", "")))


def _manifest_items_in_scope(label: Label, manifest_items: list[dict]) -> set[str]:
    """item_refs of the manifest items a label covers (for the coverage count)."""
    if label.scope == "item":
        return set(label.item_refs)
    in_source = [entry for entry in manifest_items if entry.get("source_id") == label.source_id]
    if label.scope == "title":
        return {
            entry["item_ref"]
            for entry in in_source
            if (_manifest_oz_parts(entry) or ("",))[0] == label.title_rno
        }
    return {entry["item_ref"] for entry in in_source}


def _scope_item_ids(
    label: Label, manifest_by_ref: Mapping[str, dict], analysis: SourceAnalysis
) -> set[str] | None:
    """Item ids of the loaded document a label refers to; None if it cannot be resolved."""
    if label.scope == "document":
        return {item.id for item in analysis.items} or None
    if label.scope == "title":
        if not label.title_rno:
            return None
        return {
            item.id
            for item in analysis.items
            if (oz_parts(item.oz) or ("",))[0] == label.title_rno
        } or None
    if not label.item_refs:
        return None
    by_xml_id: dict[str, list[str]] = defaultdict(list)
    by_record: dict[int, list[str]] = defaultdict(list)
    for item in analysis.items:
        if item.source_id:
            by_xml_id[item.source_id].append(item.id)
        if item.source_line is not None:
            by_record[item.source_line].append(item.id)
    resolved: set[str] = set()
    for reference in label.item_refs:
        entry = manifest_by_ref.get(reference)
        locator = (entry or {}).get("source_locator") or {}
        if entry is None or entry.get("source_id") != label.source_id:
            return None
        kind = locator.get("kind")
        if kind == "xml_item_id" and locator.get("xml_id") in by_xml_id:
            resolved.update(by_xml_id[locator["xml_id"]])
        elif kind == "gaeb90_item_record" and locator.get("item_record_number") in by_record:
            # The record number (SATZNR) of the 21 record is the source line of the GAEB 90 item.
            resolved.update(by_record[locator["item_record_number"]])
        else:
            return None
    return resolved


def _matches(label: Label, scope: set[str], finding_items: frozenset[str]) -> bool:
    if not finding_items:
        return False
    if label.scope == "item":
        return finding_items == scope
    return finding_items <= scope


def _not_measured(reason: str, **values: object) -> EvaluationReport:
    return EvaluationReport(status="not_measured", reason=reason, **values)


def evaluate(
    ground_truth: dict,
    manifest: dict,
    analyses: Mapping[str, SourceAnalysis],
    source_states: Mapping[str, SourceStatus] | None = None,
) -> EvaluationReport:
    if source_states is not None:
        states = dict(source_states)
    else:
        states = _default_states(manifest, analyses)
    manifest_items = list(manifest.get("items", []))
    manifest_by_ref = {entry["item_ref"]: entry for entry in manifest_items if "item_ref" in entry}

    labels: list[Label] = []
    invalid = 0
    for raw in ground_truth.get("labels") or []:
        try:
            labels.append(Label.model_validate(raw))
        except ValidationError:
            invalid += 1
    approved = [label for label in labels if label.review_status == "approved"]

    scored: list[tuple[Label, set[str]]] = []
    unresolved = 0
    for label in approved:
        if label.outcome not in SCORED_OUTCOMES:
            continue
        analysis = analyses.get(label.source_id)
        source_state = states.get(label.source_id)
        scope = (
            _scope_item_ids(label, manifest_by_ref, analysis)
            if analysis is not None and source_state is not None and source_state.state == "ok"
            else None
        )
        if scope is None:
            unresolved += 1
        else:
            scored.append((label, scope))

    reviewed_refs: set[str] = set()
    for label in approved:
        if label.outcome != "uncertain":
            reviewed_refs |= _manifest_items_in_scope(label, manifest_items)
    outside = sum(
        1
        for entry in manifest_items
        if getattr(states.get(entry.get("source_id", "")), "state", None) != "ok"
    )

    coverage = {
        "selected_items": len(manifest_items),
        "approved_labels": len(approved),
        "scored_labels": len(scored),
        "pending_labels": sum(1 for label in labels if label.review_status != "approved"),
        "uncertain_labels": sum(1 for label in approved if label.outcome == "uncertain"),
        "not_applicable_labels": sum(1 for label in approved if label.outcome == "not_applicable"),
        "invalid_labels": invalid,
        "unresolved_labels": unresolved,
        "unreviewed_items": sum(
            1 for entry in manifest_items if entry.get("item_ref") not in reviewed_refs
        ),
        "outside_coverage_items": outside,
        "sources": list(states.values()),
    }

    if not approved:
        return _not_measured(f"{PREFIX_NOT_MEASURED}: keine freigegebenen Labels", **coverage)
    if ground_truth.get("evaluation_ready") is not True:
        return _not_measured(
            f"{PREFIX_NOT_MEASURED}: Ground Truth ist nicht als evaluation_ready freigegeben",
            **coverage,
        )
    if not scored:
        return _not_measured(
            f"{PREFIX_NOT_MEASURED}: keine bewertbaren freigegebenen Labels "
            "(unsicher, nicht anwendbar, nicht zuordenbar oder Quelle nicht auswertbar)",
            **coverage,
        )

    unique_findings = {
        source_id: _unique_findings(analysis.findings) for source_id, analysis in analyses.items()
    }
    per_check: dict[str, CheckResult] = {}
    matched: set[tuple[str, str]] = set()
    covered_by_negatives: dict[tuple[str, str], set[str]] = defaultdict(set)

    for label, scope in scored:
        result = per_check.setdefault(label.check_id, CheckResult(check_id=label.check_id))
        if label.outcome == "issue_absent":
            result.approved_negatives += 1
            covered_by_negatives[(label.source_id, label.check_id)] |= scope
        else:
            result.approved_positives += 1
        if label.exhaustive:
            covered_by_negatives[(label.source_id, label.check_id)] |= scope

    for label, scope in scored:
        if label.outcome != "issue_present":
            continue
        result = per_check[label.check_id]
        hits = [
            finding
            for finding in unique_findings[label.source_id]
            if finding.check_id == label.check_id
            and _matches(label, scope, frozenset(finding.item_ids))
        ]
        if hits:
            result.true_positives += 1
            matched.update((label.source_id, finding.id) for finding in hits)
        else:
            result.false_negatives += 1

    false_positives = 0
    unreviewed_findings = 0
    for source_id, findings in unique_findings.items():
        for finding in findings:
            if (source_id, finding.id) in matched:
                per_check[finding.check_id].correct_findings += 1
                continue
            items = set(finding.item_ids)
            covered = covered_by_negatives.get((source_id, finding.check_id), set())
            if items and items <= covered:
                per_check[finding.check_id].false_positives += 1
                false_positives += 1
            else:
                unreviewed_findings += 1

    for result in per_check.values():
        result.recall = _ratio(
            result.true_positives, result.true_positives + result.false_negatives
        )
        result.precision = _ratio(
            result.correct_findings, result.correct_findings + result.false_positives
        )
    true_positives = sum(result.true_positives for result in per_check.values())
    false_negatives = sum(result.false_negatives for result in per_check.values())
    correct_findings = sum(result.correct_findings for result in per_check.values())
    return EvaluationReport(
        status="measured",
        reason="Genauigkeit gemessen, nur innerhalb der freigegebenen Abdeckung",
        true_positives=true_positives,
        false_negatives=false_negatives,
        correct_findings=correct_findings,
        false_positives=false_positives,
        unreviewed_findings=unreviewed_findings,
        recall=_ratio(true_positives, true_positives + false_negatives),
        precision=_ratio(correct_findings, correct_findings + false_positives),
        per_check=sorted(per_check.values(), key=lambda result: result.check_id),
        **coverage,
    )


def evaluate_files(ground_truth_path: Path, root: Path | None = None) -> EvaluationReport:
    """Load ground truth, manifest and sources from disk and evaluate. Never raises for data."""
    root = root or REPO_ROOT
    try:
        truth = load_ground_truth(ground_truth_path)
    except ValueError as error:
        return _not_measured(f"{PREFIX_NOT_MEASURED}: {error}")
    if truth is None:
        return _not_measured(MESSAGE_MISSING_FILE)
    manifest_name = str(truth.get("subset_manifest") or "evaluation/subset_manifest.json")
    try:
        manifest = _read_json(
            ground_truth_path.parent / manifest_name, "Das Teildatensatz-Manifest"
        )
    except ValueError as error:
        return _not_measured(f"{PREFIX_NOT_MEASURED}: {error}")
    analyses, states = load_sources(manifest, root)
    return evaluate(truth, manifest, analyses, states)


# ------------------------------------------------------------------ report


def _percent(value: Decimal | None) -> str:
    if value is None:
        return "nicht definiert"
    return f"{decimal_de((value * 100).quantize(Decimal('0.1')))} %"


def format_report(report: EvaluationReport) -> str:
    """German summary with IDs and counts only, never BoQ text."""
    lines = [
        "Auswertung gegen den geprüften Teildatensatz",
        f"Ausgewählte Positionen: {report.selected_items}",
        f"Freigegebene Labels: {report.approved_labels} (bewertbar: {report.scored_labels})",
        f"Offene Labels: {report.pending_labels}, unsicher: {report.uncertain_labels}, "
        f"nicht anwendbar: {report.not_applicable_labels}",
    ]
    if report.invalid_labels or report.unresolved_labels:
        lines.append(
            f"Ungültige Labels: {report.invalid_labels}, "
            f"nicht zuordenbar: {report.unresolved_labels}"
        )
    lines.append(f"Nicht geprüfte Positionen: {report.unreviewed_items}")
    for source in report.sources:
        lines.append(
            f"Quelle {source.source_id}: {source.message} "
            f"({source.selected_items} ausgewählte Positionen)"
        )
    lines.append(
        f"Positionen außerhalb der messbaren Abdeckung: {report.outside_coverage_items}"
    )
    if report.status != "measured":
        lines.append(report.reason)
        return "\n".join(lines)
    lines += [
        f"Gefunden: {report.true_positives}",
        f"Verpasst: {report.false_negatives}",
        f"Fälschlich gemeldet: {report.false_positives}",
        f"Befunde ohne geprüfte Abdeckung (nicht gewertet): {report.unreviewed_findings}",
        f"Recall: {_percent(report.recall)} "
        f"(freigegebene Positive: {report.true_positives + report.false_negatives})",
        f"Precision: {_percent(report.precision)} "
        f"(bewertete Befunde: {report.correct_findings + report.false_positives})",
    ]
    for check in report.per_check:
        lines.append(
            f"  {check.check_id}: positiv {check.approved_positives}, "
            f"negativ {check.approved_negatives}, gefunden {check.true_positives}, "
            f"verpasst {check.false_negatives}, fälschlich {check.false_positives}"
        )
    lines.append(report.reason)
    return "\n".join(lines)
