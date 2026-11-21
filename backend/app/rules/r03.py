import re
from collections import Counter, defaultdict

from ..schemas import Item, Severity
from .common import item_quote, make_finding
from .registry import register_rule

TERMINAL_NUMBER = re.compile(r"^(?P<prefix>.*?)(?P<number>\d+)$")


def _oz_with_step(example: str, number: int) -> str:
    """Item number in the style of `example` (same prefix, same zero padding) for `number`."""
    match = TERMINAL_NUMBER.match(example)
    if match is None:
        return str(number)
    width = len(match.group("number"))
    return f"{match.group('prefix')}{number:0{width}d}"


def usual_step(numbers: list[int]) -> int:
    """Most common difference between neighbouring numbers; the smallest one on a tie.

    `numbers` must be sorted, distinct and contain at least two entries.
    """
    differences = Counter(right - left for left, right in zip(numbers, numbers[1:]))
    highest = max(differences.values())
    return min(difference for difference, count in differences.items() if count == highest)


def _describe_missing(left: Item, number_left: int, number_right: int, step: int) -> str:
    first = _oz_with_step(left.oz, number_left + step)
    last = _oz_with_step(left.oz, number_right - step)
    if first == last:
        return f"„{first}“"
    count = (number_right - number_left) // step - 1
    return f"„{first}“ bis „{last}“ ({count} Ordnungszahlen)"


@register_rule("R03")
def check_item_numbers(document):
    findings = []
    by_oz: dict[str, list[Item]] = defaultdict(list)
    by_parent: dict[str | None, list[Item]] = defaultdict(list)
    for item in document.items:
        normalized_oz = " ".join(item.oz.split()).casefold()
        by_oz[normalized_oz].append(item)
        by_parent[item.node_id].append(item)

    for group in by_oz.values():
        if len(group) < 2:
            continue
        first = group[0]
        findings.append(
            make_finding(
                document,
                check_id="R03",
                severity=Severity.HIGH,
                item_numbers=list(dict.fromkeys(item.oz for item in group)),
                quote=item_quote(first),
                reasoning=(
                    f"Die Ordnungszahl „{first.oz}“ ist {len(group)}-mal vergeben. "
                    "Eine eindeutige Zuordnung ist nicht möglich."
                ),
                items=group,
            )
        )

    for siblings in by_parent.values():
        numeric: dict[int, Item] = {}
        for item in siblings:
            match = TERMINAL_NUMBER.match(item.oz.strip())
            if match is not None:
                numeric.setdefault(int(match.group("number")), item)
        numbers = sorted(numeric)
        if len(numbers) < 2:
            continue
        step = usual_step(numbers)
        for number_left, number_right in zip(numbers, numbers[1:]):
            difference = number_right - number_left
            if difference == step:
                continue
            left, right = numeric[number_left], numeric[number_right]
            if difference > step and difference % step == 0:
                missing = _describe_missing(left, number_left, number_right, step)
                findings.append(
                    make_finding(
                        document,
                        check_id="R03",
                        severity=Severity.MEDIUM,
                        item_numbers=[left.oz, right.oz],
                        quote=item_quote(left),
                        reasoning=(
                            f"Nummernlücke innerhalb desselben Titels: {missing} fehlt zwischen "
                            f"„{left.oz}“ und „{right.oz}“ (übliche Schrittweite {step})."
                        ),
                        items=[left, right],
                    )
                )
            else:
                findings.append(
                    make_finding(
                        document,
                        check_id="R03",
                        severity=Severity.MEDIUM,
                        item_numbers=[right.oz, left.oz],
                        quote=item_quote(right),
                        reasoning=(
                            f"Abweichung von der üblichen Schrittweite {step}: Zwischen "
                            f"„{left.oz}“ und „{right.oz}“ liegt der Abstand {difference}."
                        ),
                        items=[right, left],
                    )
                )
    return findings
