"""Classification of single PDF text lines (pure functions).

The strings are SYNTHETIC lines with the shapes seen in the dataset's layouts; they are not BoQ
content.
"""

from decimal import Decimal

import pytest

from app.importers.pdf import (
    classify_combined_line,
    classify_labeled_heading,
    classify_oz_start,
    classify_quantity_line,
    is_relative_oz,
    item_type_marker,
)
from app.schemas import ItemType

# ---------------------------------------------------------------- quantity lines, form (a)


@pytest.mark.parametrize(
    ("text", "quantity", "unit"),
    [
        ("35 m3 .................... ....................", "35", "m3"),
        ("1 psch .... ....", "1", "psch"),
        ("10 Std. .... ....", "10", "Std."),
        ("1 Stk. .... ....", "1", "Stk."),
        ("6,000 St ......... .........", "6.000", "St"),
        ("1.300 m2 .................... ....................", "1300", "m2"),
        ("2.500,5 m ..... .....", "2500.5", "m"),
        # Quantity glued to the unit, with labelled placeholders.
        ("1psch GP ............................", "1", "psch"),
        ("200St EP.......................... GP ............................", "200", "St"),
    ],
)
def test_quantity_line_with_blank_price_columns(text, quantity, unit):
    line = classify_quantity_line(text)
    assert line is not None
    assert line.quantity == Decimal(quantity)
    assert line.unit == unit
    # A blank price column is unknown, never zero.
    assert line.unit_price is None and line.total_price is None
    assert line.unit_price_text is None and line.total_price_text is None
    assert line.only_unit_price is False


def test_quantity_line_keeps_the_printed_quantity_text():
    line = classify_quantity_line("6,000 St ......... .........")
    assert line is not None
    assert line.quantity_text == "6,000"


def test_priced_quantity_line_with_three_decimal_unit_price():
    line = classify_quantity_line("1,000 St 26.000,000 26.000,00")
    assert line is not None
    assert (line.quantity, line.unit) == (Decimal("1.000"), "St")
    assert line.unit_price == Decimal("26000.000")
    assert line.total_price == Decimal("26000.00")
    assert (line.unit_price_text, line.total_price_text) == ("26.000,000", "26.000,00")


def test_the_two_amounts_are_unit_price_then_total_price():
    line = classify_quantity_line("28,000 Wo 0,200 5,60")
    assert line is not None
    assert (line.unit_price, line.total_price) == (Decimal("0.200"), Decimal("5.60"))


def test_nur_einheitspreis_with_kerned_glyphs_has_no_total_and_is_flagged():
    line = classify_quantity_line("3.300,000 m . ........ N ur Einh. - Pr .")
    assert line is not None
    assert (line.quantity, line.unit) == (Decimal("3300.000"), "m")
    assert line.only_unit_price is True
    assert line.total_price is None


def test_nur_einheitspreis_with_a_printed_unit_price_keeps_it():
    line = classify_quantity_line("10,000 m 12,50 Nur Einheitspreis")
    assert line is not None
    assert line.only_unit_price is True
    assert line.unit_price == Decimal("12.50")
    assert line.total_price is None


# ---------------------------------------------------------------- kerned digits and dots


def test_a_digit_split_by_kerning_is_repaired_in_a_quantity_line():
    line = classify_quantity_line("4 8,000 m2 ......................... .........................")
    assert line is not None
    assert (line.quantity, line.unit) == (Decimal("48.000"), "m2")
    assert line.unit_price is None and line.total_price is None


def test_stray_dots_between_the_blank_price_columns_are_ignored():
    line = classify_quantity_line("7 0,000 m . ........................ . ........................")
    assert line is not None
    assert (line.quantity, line.unit) == (Decimal("70.000"), "m")
    assert line.only_unit_price is False


def test_kerned_nur_einheitspreis_with_a_comma_quantity():
    line = classify_quantity_line("9,000 m2 ......................... N ur Einh. -P r.")
    assert line is not None
    assert line.only_unit_price is True and line.quantity == Decimal("9.000")


@pytest.mark.parametrize(
    "text", ["1 2 Stück Bagger", "4 8 und 9 m", "5 St", "7 0 m", "70,000 m . ."]
)
def test_the_kerning_repair_does_not_invent_quantity_lines(text):
    assert classify_quantity_line(text) is None


def test_a_combined_line_needs_a_dotted_oz_so_kerned_quantities_are_not_taken_for_it():
    assert classify_combined_line("4 8,000 m2 ......................... .........................") is None


# ---------------------------------------------------------------- quantity lines, form (b)


def test_bare_quantity_line_needs_exactly_three_decimals():
    line = classify_quantity_line("1.140,000 m3")
    assert line is not None
    assert (line.quantity, line.unit) == (Decimal("1140.000"), "m3")
    assert line.unit_price is None and line.total_price is None
    bare = classify_quantity_line("20,000 St")
    assert bare is not None and bare.quantity == Decimal("20.000")


@pytest.mark.parametrize(
    "text",
    [
        "Die Gesamtlänge beträgt 121 m.",
        "DIN 4124",
        "28.11.25",
        "121 m",  # bare form needs 3 decimals
        "20,00 St",  # two decimals only
        "1 Stück 25,00",  # one amount and no placeholder: not a quantity line
        "Aushub 12 m3 .... ....",  # does not start with the quantity
        "01) Asphaltstärke bis 15 cm",
        "02.0011 Bodenaustausch innerhalb Rohrgraben",
        "01 Baustelleneinrichtung und -räumung",
        "2.1.60 550,000 m³ 28,50 15.675,00",  # the combined line is another form
        "",
    ],
)
def test_text_that_is_no_quantity_line(text):
    assert classify_quantity_line(text) is None


# ---------------------------------------------------------------- combined line (layout B)


def test_combined_line_has_oz_quantity_unit_and_both_prices():
    line = classify_combined_line("2.1.60 550,000 m³ 28,50 15.675,00")
    assert line is not None
    assert line.oz == "2.1.60"
    assert line.quantity == Decimal("550.000")
    assert line.unit == "m³"
    assert (line.unit_price, line.total_price) == (Decimal("28.50"), Decimal("15675.00"))


def test_combined_line_accepts_blank_price_columns_and_a_trailing_oz_dot():
    line = classify_combined_line("5.2.30. 4,000 St .... ....")
    assert line is not None
    assert line.oz == "5.2.30"
    assert line.unit_price is None and line.total_price is None


@pytest.mark.parametrize(
    "text",
    [
        "35 m3 .... ....",
        "02.0011 Bodenaustausch innerhalb Rohrgraben",
        "2.1.60 550,000 m³ 28,50",
        "Rohrgrabenaushub HB 1 - Schotter",
        "",
    ],
)
def test_text_that_is_no_combined_line(text):
    assert classify_combined_line(text) is None


# ---------------------------------------------------------------- OZ start


@pytest.mark.parametrize(
    ("text", "oz", "rest"),
    [
        ("02.0011 Bodenaustausch innerhalb Rohrgraben", "02.0011", "Bodenaustausch innerhalb Rohrgraben"),
        ("5.2.30. Schachtdeckel", "5.2.30", "Schachtdeckel"),
        ("01 Baustelleneinrichtung und -räumung", "01", "Baustelleneinrichtung und -räumung"),
        ("01.01.1 Baustelleneinrichtung", "01.01.1", "Baustelleneinrichtung"),
        # An OZ-shaped clause is an OZ start too; the assembler decides what it is.
        (
            "3.1 Das Angebot ist in deutscher Sprache abzufassen.",
            "3.1",
            "Das Angebot ist in deutscher Sprache abzufassen.",
        ),
    ],
)
def test_oz_start_is_the_item_number_and_the_rest_of_the_line(text, oz, rest):
    start = classify_oz_start(text)
    assert start is not None
    assert (start.oz, start.rest) == (oz, rest)


@pytest.mark.parametrize(
    "text",
    [
        "Die Gesamtlänge beträgt 121 m.",
        "DIN 4124",
        "28.11.25",
    ],
)
def test_text_that_is_no_oz_start(text):
    assert classify_oz_start(text) is None


def test_a_quantity_line_is_tried_before_the_oz_start():
    # Both shapes match; the assembler tries the quantity line first, so "1 psch" is no OZ.
    assert classify_quantity_line("1 psch .... ....") is not None
    assert classify_oz_start("1 psch .... ....") is not None


def test_labeled_heading_gives_the_oz_and_the_name():
    start = classify_labeled_heading("Abschnitt 2.1. Rohrgraben")
    assert start is not None
    assert (start.oz, start.rest) == ("2.1", "Rohrgraben")
    bereich = classify_labeled_heading("Bereich 2. Rohrgraben und Wege")
    assert bereich is not None
    assert (bereich.oz, bereich.rest) == ("2", "Rohrgraben und Wege")


@pytest.mark.parametrize(
    "text", ["Bereich Rohrgraben", "Abschnitt", "Hinweistext", "Titel 3", "Bereich 2."]
)
def test_text_that_is_no_labeled_heading(text):
    assert classify_labeled_heading(text) is None


# ---------------------------------------------------------------- relative OZ (layout C)


@pytest.mark.parametrize(
    "text", [".2 *** Wahlposition 1.1 zu 1.0", "1.2 .. 18 Steuerrelais", ".14 Schalter"]
)
def test_relative_and_split_oz_are_recognised(text):
    assert is_relative_oz(text) is True


@pytest.mark.parametrize(
    "text", ["02.0011 Bodenaustausch", "1.2 Steuerrelais", "35 m3 .... ....", "..., den ...."]
)
def test_absolute_oz_are_not_relative(text):
    assert is_relative_oz(text) is False


# ---------------------------------------------------------------- item type markers


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("*** Wahlposition", ItemType.ALTERNATIVE),
        ("Alternativposition", ItemType.ALTERNATIVE),
        ("*** Alternativposition zu 1.1", ItemType.ALTERNATIVE),
        ("Bedarfsposition", ItemType.CONTINGENCY),
        ("*** Eventualposition", ItemType.CONTINGENCY),
    ],
)
def test_item_type_marker_at_the_start_of_a_line(text, expected):
    assert item_type_marker(text) is expected


@pytest.mark.parametrize(
    "text",
    [
        "*** Bezugsbeschreibung",
        "Die Wahlposition ist nur nach Anordnung auszuführen.",
        "Rohr als Bedarfsposition liefern",
        "",
    ],
)
def test_no_item_type_marker_inside_running_text(text):
    assert item_type_marker(text) is None
