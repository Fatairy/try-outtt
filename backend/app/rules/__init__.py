from collections.abc import Callable

from ..schemas import BoQDocument, Finding
from . import r01, r02, r03, r04, r05, r06, r07, r08, r09, r10  # noqa: F401  (registration side effects)
from .registry import registered_rules


def run_rules(
    document: BoQDocument,
    check_ids: set[str] | None = None,
    on_error: Callable[[str, Exception], None] | None = None,
) -> list[Finding]:
    """Run the selected rules. With `on_error`, a failing rule is reported to it and skipped."""
    findings: list[Finding] = []
    rules = registered_rules()
    selected = check_ids if check_ids is not None else set(rules)
    unknown = selected - set(rules)
    if unknown:
        raise ValueError(f"Unbekannte Regeln: {', '.join(sorted(unknown))}")
    for check_id in sorted(selected):
        try:
            findings.extend(rules[check_id](document))
        except Exception as error:  # noqa: BLE001 - isolate rule failures when asked to
            if on_error is None:
                raise
            on_error(check_id, error)
    return sorted(findings, key=lambda finding: (finding.check_id, finding.id))


__all__ = ["run_rules", "registered_rules"]
