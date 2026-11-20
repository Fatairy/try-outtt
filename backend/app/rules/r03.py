import re
from collections import defaultdict

from ..schemas import Severity
from .common import item_quote, make_finding
from .registry import register_rule

TERMINAL_NUMBER = re.compile(r"^(?P<prefix>.*?)(?P<number>\d+)$")


def _expected_oz(example: str, number: int) -> str:
    match = TERMINAL_NUMBER.match(example)
    if match is None:
        return str(number)
    width = len(match.group("number"))
    return f"{match.group('prefix')}{number:0{width}d}"


@register_rule("R03")
def check_item_numbers(document):
    findings = []
    by_oz: dict[str, list] = defaultdict(list)
    by_parent: dict[str | None, list] = defaultdict(list)
    for item in document.items:
        normalized_oz = " ".join(item.oz.split()).casefold()
        by_oz[normalized_oz].append(item)
        by_parent[item.node_id].append(item)

    for group in by_oz.values():
        if len(group) < 2:
            continue
        numbers = [item.oz for item in group]
        first = group[0]
        findings.append(
            make_finding(
                document,
                check_id="R03",
                severity=Severity.HIGH,
                item_numbers=numbers,
                quote=item_quote(first),
                reasoning=f"Die Ordnungszahl „{first.oz}“ ist {len(group)}-mal vergeben. Eine eindeutige Zuordnung ist nicht möglich.",
                items=group,
            )
        )

    for siblings in by_parent.values():
        numeric = []
        seen_numbers = set()
        for item in siblings:
            match = TERMINAL_NUMBER.match(item.oz.strip())
            if match is None:
                continue
            number = int(match.group("number"))
            if number in seen_numbers:
                continue
            seen_numbers.add(number)
            numeric.append((number, item))
        numeric.sort(key=lambda pair: pair[0])
        for (left_number, left), (right_number, right) in zip(numeric, numeric[1:]):
            if right_number - left_number <= 1:
                continue
            first_missing = _expected_oz(left.oz, left_number + 1)
            last_missing = _expected_oz(left.oz, right_number - 1)
            if first_missing == last_missing:
                missing = first_missing
            else:
                missing = f"{first_missing} bis {last_missing}"
            findings.append(
                make_finding(
                    document,
                    check_id="R03",
                    severity=Severity.MEDIUM,
                    item_numbers=[left.oz, right.oz],
                    quote=item_quote(left),
                    reasoning=f"Nummernlücke innerhalb desselben Titels: {missing} fehlt zwischen den Nachbarpositionen.",
                    items=[left, right],
                )
            )
    return findings
