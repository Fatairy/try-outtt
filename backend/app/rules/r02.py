from collections import defaultdict

from ..schemas import Severity
from .common import item_quote, make_finding
from .registry import register_rule

UNIT_ALIASES = {
    "m": "m",
    "lfm": "m",
    "m1": "m",
    "m²": "m²",
    "m2": "m²",
    "qm": "m²",
    "m³": "m³",
    "m3": "m³",
    "cbm": "m³",
    "mm": "mm",
    "cm": "cm",
    "km": "km",
    "kg": "kg",
    "t": "t",
    "to": "t",
    "l": "l",
    "h": "h",
    "std": "h",
    "st": "stück",
    "st.": "stück",
    "stk": "stück",
    "stk.": "stück",
    "stück": "stück",
    "ps": "pauschal",
    "psch": "pauschal",
    "pauschal": "pauschal",
    "ls": "pauschal",
}


@register_rule("R02")
def check_unit(document):
    findings = []
    canonical_forms: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for item in document.items:
        raw = (item.unit or "").strip()
        if not raw:
            findings.append(
                make_finding(
                    document,
                    check_id="R02",
                    severity=Severity.HIGH,
                    item_numbers=[item.oz],
                    quote=item_quote(item),
                    reasoning="Die Einheit fehlt. Bitte die Abrechnungs- und Angebotseinheit klären.",
                    items=[item],
                )
            )
            continue
        canonical = UNIT_ALIASES.get(raw.casefold())
        if canonical is None:
            findings.append(
                make_finding(
                    document,
                    check_id="R02",
                    severity=Severity.MEDIUM,
                    item_numbers=[item.oz],
                    quote=item_quote(item),
                    reasoning=f"Die Einheit „{raw}“ ist im bekannten Einheitenverzeichnis nicht enthalten.",
                    items=[item],
                )
            )
            continue
        canonical_forms[canonical][raw].append(item)

    for forms in canonical_forms.values():
        if len(forms) < 2:
            continue
        affected = [item for group in forms.values() for item in group]
        grouped: dict[str, list] = {item.oz: item for item in affected}
        spellings = ", ".join(f"„{spelling}“" for spelling in sorted(forms))
        first = affected[0]
        findings.append(
            make_finding(
                document,
                check_id="R02",
                severity=Severity.LOW,
                item_numbers=list(grouped),
                quote=item_quote(first),
                reasoning=f"Gleiche Einheit mit uneinheitlicher Schreibweise: {spellings}. Bitte vereinheitlichen.",
                items=list(grouped.values()),
            )
        )
    return findings
