"""Plain decimal number validation shared by the GAEB XML and the Excel importer."""

import re
from decimal import Decimal, InvalidOperation

PLAIN_NUMBER = re.compile(r"^[+-]?\d+(?:[.,]\d+)?$")


def parse_decimal(raw: str) -> Decimal:
    """Plain decimal numbers only; exponents, NaN and Infinity are rejected."""
    candidate = raw.strip()
    if not PLAIN_NUMBER.match(candidate):
        raise ValueError("not a plain decimal number")
    try:
        return Decimal(candidate.replace(",", "."))
    except InvalidOperation as error:  # pragma: no cover - guarded by the pattern
        raise ValueError("not a decimal number") from error
