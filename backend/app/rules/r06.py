"""R06: the unit does not fit the service.

The keyword-to-unit table lives in `config/r06_unit_fit.json` (German, one entry per trade
rule). It is extended by editing the JSON only; no code change is needed. Each entry:

    trade            name of the trade (documentation only)
    keywords         the item matches if any keyword occurs in Kurztext + Langtext
    exclude_keywords the item is skipped if any of these occurs as well
    forbidden_units  units (any known spelling, e.g. "m3" or "m³") that do not fit
    expected         German text for the reasoning
"""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from ..schemas import Severity
from .common import item_quote, make_finding
from .r02 import UNIT_ALIASES
from .registry import register_rule
from .similarity import canonical_unit, normalize_text

CONFIG_PATH = Path(__file__).parent / "config" / "r06_unit_fit.json"


@dataclass(frozen=True)
class UnitFitEntry:
    trade: str
    keywords: tuple[str, ...]
    exclude_keywords: tuple[str, ...]
    forbidden_units: frozenset[str]
    expected: str


def _text_list(entry: dict, key: str, position: int, *, required: bool) -> tuple[str, ...]:
    value = entry.get(key, None if required else [])
    if (
        not isinstance(value, list)
        or (required and not value)
        or not all(isinstance(text, str) and text.strip() for text in value)
    ):
        raise ValueError(
            f"R06-Konfiguration: Eintrag {position} hat kein gültiges Feld „{key}“ "
            "(erwartet wird eine Liste mit Texten)."
        )
    return tuple(normalize_text(text) for text in value)


def _parse_entry(entry: object, position: int) -> UnitFitEntry:
    if not isinstance(entry, dict):
        raise ValueError(f"R06-Konfiguration: Eintrag {position} ist kein Objekt.")
    expected = entry.get("expected")
    if not isinstance(expected, str) or not expected.strip():
        raise ValueError(
            f"R06-Konfiguration: Eintrag {position} hat kein gültiges Feld „expected“."
        )
    units: set[str] = set()
    for unit in _text_list(entry, "forbidden_units", position, required=True):
        canonical = UNIT_ALIASES.get(unit)
        if canonical is None:
            raise ValueError(
                f"R06-Konfiguration: Eintrag {position} nennt die unbekannte Einheit „{unit}“."
            )
        units.add(canonical)
    trade = entry.get("trade")
    return UnitFitEntry(
        trade=trade if isinstance(trade, str) else "",
        keywords=_text_list(entry, "keywords", position, required=True),
        exclude_keywords=_text_list(entry, "exclude_keywords", position, required=False),
        forbidden_units=frozenset(units),
        expected=expected.strip(),
    )


@lru_cache(maxsize=4)
def load_config(path: Path) -> tuple[UnitFitEntry, ...]:
    """Read and validate the keyword config; a missing or malformed file raises ValueError.

    Cached with lru_cache(maxsize=4) per path: edits to the JSON take effect after a backend
    restart (tests call load_config.cache_clear()).
    """
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ValueError(
            f"R06-Konfiguration nicht gefunden: {path.name}. Die Regel R06 wurde übersprungen."
        ) from error
    except (OSError, ValueError) as error:
        raise ValueError(
            f"R06-Konfiguration {path.name} ist nicht lesbar oder kein gültiges JSON."
        ) from error
    if not isinstance(raw, list):
        raise ValueError(f"R06-Konfiguration {path.name} muss eine Liste von Einträgen sein.")
    return tuple(_parse_entry(entry, position) for position, entry in enumerate(raw, start=1))


@register_rule("R06", requires=frozenset({"unit", "short_text"}))
def check_unit_fit(document):
    entries = load_config(CONFIG_PATH)
    findings = []
    for item in document.items:
        unit = canonical_unit(item)
        if unit is None:
            continue  # missing or unknown units are reported by R02
        text = normalize_text(f"{item.short_text} {item.long_text}")
        for entry in entries:
            if unit not in entry.forbidden_units:
                continue
            if not any(keyword in text for keyword in entry.keywords):
                continue
            if any(keyword in text for keyword in entry.exclude_keywords):
                continue
            findings.append(
                make_finding(
                    document,
                    check_id="R06",
                    severity=Severity.MEDIUM,
                    item_numbers=[item.oz],
                    quote=item_quote(item),
                    reasoning=(
                        f"Die Einheit „{item.unit}“ passt nicht zur Leistung "
                        f"({entry.expected})."
                    ),
                    items=[item],
                )
            )
            break  # one finding per item, the first matching entry wins
    return findings
