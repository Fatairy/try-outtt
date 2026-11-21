"""Tests for the shared similarity helper behind R07, R08 and R09 (synthetic items only)."""

from builders import make_item

from app.rules.similarity import (
    DUPLICATE_RATIO,
    SIMILAR_SHORT_TEXT_RATIO,
    canonical_unit,
    normalize_text,
    number_signature,
    similar_candidates,
    text_ratio,
)


def test_constants_are_the_accepted_thresholds():
    assert DUPLICATE_RATIO == 0.95
    assert SIMILAR_SHORT_TEXT_RATIO == 0.9


def test_normalize_text_casefolds_and_collapses_whitespace():
    assert normalize_text("  Flansch   DN\n150\t") == "flansch dn 150"
    assert normalize_text("") == ""


def test_number_signature_is_sorted_and_keeps_decimals():
    assert number_signature("Rohr DN 100, PN 16 mit 2,5 m") == ("100", "16", "2,5")
    assert number_signature("Ohne Zahlen") == ()
    assert number_signature("PN 10 DN 150") == number_signature("DN 150 PN 10")


def test_canonical_unit_maps_aliases_and_ignores_unknown_or_missing():
    assert canonical_unit(make_item("1", unit="Std")) == "h"
    assert canonical_unit(make_item("2", unit=" Std. ")) == "h"
    assert canonical_unit(make_item("3", unit="h")) == "h"
    assert canonical_unit(make_item("4", unit="m3")) == "m³"
    assert canonical_unit(make_item("5", unit="xyz")) is None
    assert canonical_unit(make_item("6", unit=None)) is None
    assert canonical_unit(make_item("7", unit="  ")) is None


def test_text_ratio_is_true_for_identical_and_false_for_unrelated_text():
    assert text_ratio("flansch dn 150", "flansch dn 150", 0.95) is True
    assert text_ratio("flansch dn 150", "baustelle einrichten", 0.9) is False


def test_text_ratio_respects_the_threshold():
    # One character differs out of 20: ratio 0.95.
    assert text_ratio("aaaaaaaaaaaaaaaaaaaa", "aaaaaaaaaaaaaaaaaaab", 0.9) is True
    assert text_ratio("aaaaaaaaaaaaaaaaaaaa", "aaaaaaaaaabbbbbbbbbb", 0.9) is False


def test_similar_candidates_separates_different_numbers():
    first = make_item("01.0001", short_text="Flansch DN 150")
    second = make_item("01.0002", short_text="Flansch DN 200")
    buckets = similar_candidates([first, second])
    assert len(buckets) == 2
    assert all(len(group) == 1 for group in buckets.values())


def test_similar_candidates_groups_the_same_text_and_numbers():
    first = make_item("01.0001", short_text="Edelstahl-Rohr DN 100")
    second = make_item("05.0001", short_text="Edelstahl-Rohr DN 100")
    other = make_item("05.0002", short_text="Edelstahl-Rohr DN 150")
    buckets = similar_candidates([first, second, other])
    groups = sorted(buckets.values(), key=len)
    assert [[item.oz for item in group] for group in groups] == [
        ["05.0002"],
        ["01.0001", "05.0001"],
    ]


def test_similar_candidates_uses_long_text_numbers_too_and_keeps_document_order():
    first = make_item("01.0001", short_text="Rohr", long_text="DN 100 PN 16")
    second = make_item("01.0002", short_text="Rohr", long_text="PN 16 DN 100")
    buckets = similar_candidates([first, second])
    assert [[item.oz for item in group] for group in buckets.values()] == [
        ["01.0001", "01.0002"]
    ]


def test_candidate_pairs_are_all_pairs_for_a_small_group():
    from app.rules.similarity import candidate_pairs

    texts = ["a", "b", "c", "d"]
    assert sorted(candidate_pairs(texts)) == [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]
    assert list(candidate_pairs(["a"])) == []
    assert list(candidate_pairs([])) == []


def test_candidate_pairs_stay_bounded_for_a_huge_group_but_keep_near_neighbours():
    from app.rules.similarity import FULL_COMPARISON_LIMIT, candidate_pairs

    texts = [f"{chr(97 + (index * 7) % 26)}{chr(97 + (index * 11) % 26)} text {index:04d} x"
             for index in range(1000)]
    # A near duplicate that differs at the very end, and one that differs at the very start.
    texts[10] = "positionen aus dem gleichen blatt einbauen"
    texts[800] = "positionen aus dem gleichen blatt einbauen."
    texts[20] = "abschlussarbeiten fuer den gleichen blatt"
    texts[900] = "xabschlussarbeiten fuer den gleichen blatt"
    pairs = set(candidate_pairs(texts))
    assert len(texts) > FULL_COMPARISON_LIMIT
    assert len(pairs) <= 25 * len(texts)
    assert all(first < second for first, second in pairs)
    assert (10, 800) in pairs
    assert (20, 900) in pairs


def test_similar_neighbours_links_items_with_similar_short_text_in_document_order():
    from app.rules.similarity import similar_neighbours

    items = [
        make_item("01.0001", short_text="Flansch DN 150, PN 10 liefern"),
        make_item("01.0002", short_text="Baustelle einrichten und räumen"),
        make_item("01.0003", short_text="Flansch DN 150, PN 10 liefern."),
        make_item("01.0004", short_text="Flansch DN 150, PN 10 liefern"),
    ]
    neighbours = similar_neighbours(items)
    assert [[other.oz for other in group] for group in neighbours] == [
        ["01.0003", "01.0004"],
        [],
        ["01.0001", "01.0004"],
        ["01.0001", "01.0003"],
    ]


def test_similar_neighbours_ignores_items_without_short_text():
    from app.rules.similarity import similar_neighbours

    items = [make_item("01.0001", short_text=""), make_item("01.0002", short_text="")]
    assert similar_neighbours(items) == [[], []]
