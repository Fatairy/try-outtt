"""Shared OZ (Ordnungszahl) helpers: one split and one comparison key for all modules."""

import pytest

from app.oz import oz_key, oz_parts, segment_key


@pytest.mark.parametrize(
    ("oz", "expected"),
    [
        ("01.0001", ("01", "0001")),
        ("7.1.1", ("7", "1", "1")),
        (" 01. 0010 ", ("01", "0010")),
        ("01..0010", ("01", "0010")),
        ("01.", ("01",)),
        ("", ()),
        ("   ", ()),
        (".", ()),
    ],
)
def test_oz_parts_splits_on_dots_strips_and_drops_empty_pieces(oz, expected):
    assert oz_parts(oz) == expected


@pytest.mark.parametrize(
    ("part", "expected"),
    [
        ("0010", "10"),
        ("01", "1"),
        ("1", "1"),
        ("000", "0"),
        ("0", "0"),
        ("A", "a"),
        ("Ab1", "ab1"),
        ("01a", "01a"),
    ],
)
def test_segment_key_drops_leading_zeros_of_numeric_parts_and_casefolds_others(part, expected):
    assert segment_key(part) == expected


def test_oz_key_compares_numeric_segments_without_leading_zeros():
    assert oz_key(oz_parts("01.0010")) == oz_key(oz_parts("1.10"))
    assert oz_key(oz_parts("01.0010")) == ("1", "10")
    assert oz_key(oz_parts("01.0010")) != oz_key(oz_parts("01.0011"))


def test_oz_key_accepts_any_iterable_of_parts_and_empty_input():
    assert oz_key(["01", "A"]) == ("1", "a")
    assert oz_key(()) == ()
