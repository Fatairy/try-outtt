from ..schemas import BoQDocument, Finding
from . import r01, r02, r03, r04  # noqa: F401  (registration side effects)
from .registry import registered_rules


def run_rules(document: BoQDocument, check_ids: set[str] | None = None) -> list[Finding]:
    findings: list[Finding] = []
    rules = registered_rules()
    selected = check_ids if check_ids is not None else set(rules)
    unknown = selected - set(rules)
    if unknown:
        raise ValueError(f"Unbekannte Regeln: {', '.join(sorted(unknown))}")
    for check_id in sorted(selected):
        findings.extend(rules[check_id](document))
    return sorted(findings, key=lambda finding: (finding.check_id, finding.id))


__all__ = ["run_rules", "registered_rules"]
