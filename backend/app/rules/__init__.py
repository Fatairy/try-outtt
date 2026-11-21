from collections.abc import Callable

from ..schemas import BoQDocument, Finding
from . import r01, r02, r03, r04, r05, r06, r07, r08, r09, r10  # noqa: F401  (registration side effects)
from .registry import registered_rules, rule_requirements

INCOMPLETE_NOTE = " Hinweis: Position möglicherweise unvollständig eingelesen (Datei beschädigt)."


def run_rules(
    document: BoQDocument,
    check_ids: set[str] | None = None,
    on_error: Callable[[str, Exception], None] | None = None,
    on_skipped: Callable[[str, list[str]], None] | None = None,
) -> list[Finding]:
    """Run the selected rules. With `on_error`, a failing rule is reported to it and skipped.

    A rule is skipped (and reported to `on_skipped`) if the document lacks a field it needs,
    for example the quantities of a GAEB 90 bid file: such a field is unknown, not defective.
    """
    findings: list[Finding] = []
    rules = registered_rules()
    requirements = rule_requirements()
    selected = check_ids if check_ids is not None else set(rules)
    unknown = selected - set(rules)
    if unknown:
        raise ValueError(f"Unbekannte Regeln: {', '.join(sorted(unknown))}")
    missing = set(document.missing_fields)
    for check_id in sorted(selected):
        absent = sorted(requirements.get(check_id, frozenset()) & missing)
        if absent:
            if on_skipped is not None:
                on_skipped(check_id, absent)
            continue
        try:
            findings.extend(rules[check_id](document))
        except Exception as error:  # noqa: BLE001 - isolate rule failures when asked to
            if on_error is None:
                raise
            on_error(check_id, error)
    return sorted(_mark_incomplete(document, findings), key=lambda f: (f.check_id, f.id))


def _mark_incomplete(document: BoQDocument, findings: list[Finding]) -> list[Finding]:
    """Add a note to findings on items a damaged file may have cut off; the id stays the same."""
    incomplete = {item.id for item in document.items if item.possibly_incomplete}
    if not incomplete:
        return findings
    return [
        finding.model_copy(update={"reasoning": finding.reasoning + INCOMPLETE_NOTE})
        if incomplete.intersection(finding.item_ids)
        and not finding.reasoning.endswith(INCOMPLETE_NOTE)
        else finding
        for finding in findings
    ]


__all__ = ["run_rules", "registered_rules", "rule_requirements"]
