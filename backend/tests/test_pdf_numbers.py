"""Tests of the shared German amount parser used by the PDF importer (inputs are synthetic)."""

from decimal import Decimal

import pytest

from app.importers.numbers import parse_de_amount


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1.234,56", Decimal("1234.56")),
        ("26.000,000", Decimal("26000.000")),
        ("3.200,000", Decimal("3200.000")),
        ("550,000", Decimal("550.000")),
        ("0,05", Decimal("0.05")),
        ("35", Decimal("35")),
        ("-1,5", Decimal("-1.5")),
        ("1.234.567,89", Decimal("1234567.89")),
        # A dot is only ever a thousands separator in German notation.
        ("1.140", Decimal("1140")),
        ("  12,50 ", Decimal("12.50")),
    ],
)
def test_accepted_german_notations(text, expected):
    result = parse_de_amount(text)
    assert result == expected
    # The scale is kept: "26.000,000" is a 3-decimal printout and stays one.
    assert result is not None and result.as_tuple().exponent == expected.as_tuple().exponent


@pytest.mark.parametrize(
    "text",
    ["....................", "...", "GP ............", "EP..........", "EP ....", "GP...."],
)
def test_placeholders_are_unknown_never_zero(text):
    assert parse_de_amount(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "abc",
        "1,2,3",
        "",
        "   ",
        "1.2",
        "12.34,5",
        "1e5",
        "NaN",
        "Infinity",
        "1,5e3",
        "35 m3",
        "--1",
    ],
)
def test_anything_else_is_rejected(text):
    assert parse_de_amount(text) is None
