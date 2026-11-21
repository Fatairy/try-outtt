"""Plain decimal number validation shared by the GAEB XML, Excel and PDF importers."""

import re
from decimal import Decimal, InvalidOperation

PLAIN_NUMBER = re.compile(r"^[+-]?\d+(?:[.,]\d+)?$")
# German notation: the dot groups thousands, the comma separates the decimals.
THOUSANDS_ONLY = re.compile(r"^-?[1-9]\d{0,2}(?:\.\d{3})+$")
THOUSANDS_AND_DECIMAL = re.compile(r"^-?[1-9]\d{0,2}(?:\.\d{3})+,\d+$")
# A printed blank price column: "....................", "EP.......", "GP ......".
PLACEHOLDER = re.compile(r"^(?:EP|GP)?\s*\.{3,}$")


def parse_decimal(raw: str) -> Decimal:
    """Plain decimal numbers only; exponents, NaN and Infinity are rejected."""
    candidate = raw.strip()
    if not PLAIN_NUMBER.match(candidate):
        raise ValueError("not a plain decimal number")
    try:
        return Decimal(candidate.replace(",", "."))
    except InvalidOperation as error:  # pragma: no cover - guarded by the pattern
        raise ValueError("not a decimal number") from error


def parse_de_amount(text: str) -> Decimal | None:
    """A printed German amount or quantity (`1.234,56`, `26.000,000`, `35`, `-1,5`).

    The dot is a thousands separator only, so `1.140` is 1140 and `1.2` is no number. A blank
    price column (`....`, `EP....`, `GP ....`) and everything else that is not a plain German
    number gives None: unknown is never turned into zero. The scale of the printout is kept.
    """
    candidate = text.strip()
    if PLACEHOLDER.match(candidate):
        return None
    if "." in candidate and "," in candidate:
        if not THOUSANDS_AND_DECIMAL.match(candidate):
            return None
        candidate = candidate.replace(".", "")
    elif "." in candidate:
        if not THOUSANDS_ONLY.match(candidate):
            return None
        candidate = candidate.replace(".", "")
    try:
        return parse_decimal(candidate)
    except ValueError:
        return None
