from ..schemas import Severity
from .common import item_quote, make_finding
from .registry import register_rule
from .similarity import normalize_text

# A Langtext (normalised, whitespace collapsed) shorter than this is conspicuously short.
R05_MIN_LONG_TEXT_CHARS = 25


@register_rule("R05", requires=frozenset({"long_text"}))
def check_long_text(document):
    findings = []
    for item in document.items:
        length = len(normalize_text(item.long_text))
        if length >= R05_MIN_LONG_TEXT_CHARS:
            continue
        if length == 0:
            severity = Severity.MEDIUM
            reason = (
                "Der Langtext fehlt. Ohne Leistungsbeschreibung ist die Position "
                "nicht eindeutig kalkulierbar."
            )
        else:
            severity = Severity.LOW
            reason = (
                f"Der Langtext ist mit {length} Zeichen auffällig kurz. "
                "Bitte die Leistungsbeschreibung prüfen."
            )
        findings.append(
            make_finding(
                document,
                check_id="R05",
                severity=severity,
                item_numbers=[item.oz],
                quote=item_quote(item),
                reasoning=reason,
                items=[item],
            )
        )
    return findings
