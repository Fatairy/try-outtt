from collections import defaultdict

from ..schemas import Item, Severity
from .common import item_quote, make_finding
from .registry import register_rule

# Known units (case-insensitive) mapped to a canonical unit. Different spellings that map to
# the same canonical unit are reported once as an inconsistency (low).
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
    "std.": "h",
    "st": "stück",
    "st.": "stück",
    "stk": "stück",
    "stk.": "stück",
    "stück": "stück",
    "ps": "pauschal",
    "psch": "pauschal",
    "pauschal": "pauschal",
    "ls": "pauschal",
    "d": "d",
    "md": "md",
    "m2d": "m2d",
    "wo": "wo",
    "mwo": "mwo",
    "stwo": "stwo",
    "jahr": "jahr",
}


@register_rule("R02", requires=frozenset({"unit"}))
def check_unit(document):
    findings = []
    canonical_forms: dict[str, dict[str, list[Item]]] = defaultdict(lambda: defaultdict(list))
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

    document_order = {item.id: position for position, item in enumerate(document.items)}
    for forms in canonical_forms.values():
        if len(forms) < 2:
            continue
        affected = sorted(
            (item for group in forms.values() for item in group),
            key=lambda item: document_order[item.id],
        )
        spellings = ", ".join(f"„{spelling}“" for spelling in sorted(forms))
        findings.append(
            make_finding(
                document,
                check_id="R02",
                severity=Severity.LOW,
                item_numbers=list(dict.fromkeys(item.oz for item in affected)),
                quote=item_quote(affected[0]),
                reasoning=(
                    f"Gleiche Einheit mit uneinheitlicher Schreibweise: {spellings}. "
                    "Bitte vereinheitlichen."
                ),
                items=affected,
            )
        )
    return findings
