"""Tests for the GAEB 90 (fixed-width D83/D84/D86) importer.

Everything built in code is SYNTHETIC test data (gaeb90_builders.py). The real files of the
original dataset are only used for import facts (counts, totals, structure), never as defect
labels, and the tests skip cleanly when the dataset is absent.
"""

from decimal import Decimal

import gaeb90_builders as b
import pytest
from gaeb90_builders import (
    SMALL_TOTAL,
    assemble,
    record,
    small_document,
    small_document_records,
)

from app.importers.gaeb90 import (
    detect_encoding,
    fixed_number,
    oz_parts,
    parse_gaeb90,
    total_price,
    unit_price,
)
from conftest import (
    D83_8209,
    D84_ANGEBOT,
    D84_STBA,
    D86_LV24069,
    D86_STBA,
    NUMMER_8209,
    ROOT,
)

from app.importers import ImportError_
from app.oz import oz_key
from app.oz import oz_parts as oz_segments
from app.rules.common import descendants
from app.schemas import BoQDocument, Item, ItemType, NodeKind

# ---------------------------------------------------------------- primitives


def test_fixed_number_scales_a_signed_integer_field():
    assert fixed_number("00000032000", 3) == Decimal("32.000")
    assert fixed_number("  000000118 ", 2) == Decimal("1.18")
    assert fixed_number("-00000150", 2) == Decimal("-1.50")


@pytest.mark.parametrize("raw", ["", "   ", "12a4", "1.5", "--1"])
def test_fixed_number_rejects_blank_and_malformed_fields(raw):
    with pytest.raises(ValueError):
        fixed_number(raw, 2)


def _price_line(sign=" ", cents="0000004250", tenth=" ", gp_sign=" ", gp="000000178500") -> str:
    line = list(" " * 80)
    line[0:2] = "23"
    line[11:12] = sign
    line[12:22] = cents
    line[22:23] = tenth
    line[23:24] = gp_sign
    line[24:36] = gp
    return "".join(line)


def test_unit_price_reads_cents_and_the_tenth_cent_digit():
    assert unit_price(_price_line(cents="0000004250")) == Decimal("42.50")
    assert unit_price(_price_line(cents="0000004250", tenth="7")) == Decimal("42.507")
    assert unit_price(_price_line(sign="-", cents="0000000118")) == Decimal("-1.18")


@pytest.mark.parametrize(
    "line",
    [
        _price_line(cents="00000x4250"),
        _price_line(cents="          "),
        _price_line(tenth="x"),
        _price_line(sign="?"),
    ],
)
def test_unit_price_rejects_malformed_fields(line):
    with pytest.raises(ValueError):
        unit_price(line)


def test_total_price_reads_sign_and_twelve_digit_cents():
    assert total_price(_price_line(gp="000000178500")) == Decimal("1785.00")
    assert total_price(_price_line(gp_sign="-", gp="000000000118")) == Decimal("-1.18")


@pytest.mark.parametrize(
    "line", [_price_line(gp="00000017x500"), _price_line(gp="            "), _price_line(gp_sign="?")]
)
def test_total_price_rejects_malformed_fields(line):
    with pytest.raises(ValueError):
        total_price(line)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (" 8 1   1 ", ["8", "1", "1"]),
        ("01010001 ", ["1", "1", "1"]),
        (" 1 1  10 ", ["1", "1", "10"]),
        ("01       ", ["1"]),
        ("0101     ", ["1", "1"]),
        ("0501  51 ", ["5", "1", "51"]),
        ("01010001a", ["1", "1", "1", "a"]),
    ],
)
def test_oz_parts_splits_by_the_mask_and_drops_leading_zeros(raw, expected):
    assert oz_parts(raw, "1122PPPPI") == expected


def test_oz_parts_uses_only_as_many_characters_as_the_mask_has():
    # A mask of six characters (levels 11, 22 and a two-digit position) on a 9-character raw OZ.
    assert oz_parts("010203xxx", "1122PP") == ["1", "2", "3"]
    assert oz_parts("0102  3xx", "1122PP") == ["1", "2"]


@pytest.mark.parametrize("mask", ["", "1122XXXX", "PP11", "11 22PPPP", "1122PPPPII"])
def test_oz_parts_rejects_an_invalid_mask(mask):
    with pytest.raises(ValueError):
        oz_parts("010100010", mask)


def test_oz_parts_rejects_a_raw_oz_shorter_than_the_mask():
    with pytest.raises(ValueError):
        oz_parts("0101", "1122PPPPI")


# ---------------------------------------------------------------- encoding


def test_detect_encoding_prefers_cp850_for_cp850_umlauts():
    data = "Größe Übergabe Lärm Öl Fuß".encode("cp850")
    assert detect_encoding(data) == "cp850"


def test_detect_encoding_prefers_cp1252_for_cp1252_umlauts():
    data = "Größe Übergabe Lärm Öl Fuß".encode("cp1252")
    assert detect_encoding(data) == "cp1252"


def test_detect_encoding_ties_go_to_cp850():
    assert detect_encoding(b"plain ascii text only") == "cp850"
    assert detect_encoding(b"") == "cp850"


def test_only_the_bid_d84_file_is_cp1252(real_file):
    expected = {
        "8209.003_Leistungsverzeichnis_leer.D83": "cp850",
        "Angebot AN24-0305.D84": "cp1252",
        "StBALV23040.D84": "cp850",
        "StBALV23040.D86": "cp850",
        "[ORT_024] LV24069.D86": "cp850",
    }
    detected = {name: detect_encoding(real_file(name).read_bytes()) for name in expected}
    assert detected == expected


# ---------------------------------------------------------------- builder


@pytest.mark.parametrize("encoding", ["cp850", "cp1252"])
def test_builder_lines_have_80_characters_and_continuous_record_numbers(encoding):
    data = small_document("84", encoding=encoding)
    assert data.endswith(b"\r\n")
    lines = data.decode(encoding).split("\r\n")[:-1]
    assert lines and all(len(line) == 80 for line in lines)
    assert [int(line[74:80]) for line in lines] == list(range(1, len(lines) + 1))


def test_builder_cuts_and_pads_payloads_to_72_characters():
    assert len(record("25", "x" * 200)) == 74
    assert record("25", "abc") == "25abc" + " " * 69
    assert assemble([record("T0")]).decode("cp850") == "T0" + " " * 72 + "000001\r\n"
    assert SMALL_TOTAL == Decimal("321.27")
    assert len(small_document_records()) > 40


# ---------------------------------------------------------------- happy path


def parse(records: list[str], filename: str = "synthetisch.d86", **options) -> BoQDocument:
    return parse_gaeb90(assemble(records, **options), filename)


def by_oz(document: BoQDocument, oz: str) -> Item:
    return next(item for item in document.items if item.oz == oz)


@pytest.fixture(scope="module")
def small() -> BoQDocument:
    return parse_gaeb90(small_document("86"), "synthetisch.d86")


def test_the_small_document_is_a_priced_gaeb90_document(small):
    assert small.source_format == "gaeb90"
    assert small.exchange_phase == "86"
    assert small.missing_fields == []
    assert len(small.items) == 5
    assert small.import_log.item_count == 5
    assert small.import_log.title_count == 4
    assert small.import_log.unreadable == []
    assert small.import_log.warnings == []


def test_levels_of_the_oz_mask_become_titles_and_subtitles(small):
    assert [(node.id, node.kind, node.parent_id, node.name) for node in small.nodes] == [
        ("1", NodeKind.TITLE, None, "Titel Eins"),
        ("1.1", NodeKind.SUBTITLE, "1", "Untertitel Eins"),
        ("2", NodeKind.TITLE, None, "Titel Zwei"),
        ("2.1", NodeKind.SUBTITLE, "2", "Untertitel Zwei"),
    ]
    assert [item.node_id for item in small.items] == ["1.1", "1.1", "1.1", "2.1", "2.1"]
    assert [node.source_quote for node in small.nodes][0] == "Titel Eins"


def test_item_numbers_quantities_units_and_prices_are_read_exactly(small):
    first = by_oz(small, "1.1.1")
    assert (first.quantity, first.unit) == (Decimal("10.000"), "m")
    assert str(first.quantity) == "10.000"
    assert (first.unit_price, first.total_price) == (Decimal("12.50"), Decimal("125.00"))
    third = by_oz(small, "1.1.3")
    # The tenth-cent digit of the EP is part of the price.
    assert third.unit_price == Decimal("42.507")
    assert third.total_price == Decimal("106.27")
    assert third.quantity == Decimal("2.500")
    assert (third.quantity_text, third.unit_text) == ("00000002500", "m2")


def test_texts_and_source_references_are_taken_from_the_records(small):
    first = by_oz(small, "1.1.1")
    assert first.short_text == "Rohr verlegen"
    assert first.long_text == "Rohr DN 100 liefern und verlegen.\nEinschließlich Formstücke."
    assert first.source_quote == "Rohr verlegen"
    records = small_document_records()
    item_record = next(
        number
        for number, text in enumerate(records, start=1)
        if text.startswith("21") and text[2:11] == b.raw_oz(1, 1, 1)
    )
    assert first.source_line == item_record
    assert first.possibly_incomplete is False


def test_bedarfs_and_alternative_positions_are_typed_and_the_total_follows_posart2(small):
    excluded = by_oz(small, "1.1.2")
    assert (excluded.item_type, excluded.in_total) == (ItemType.CONTINGENCY, False)
    included = by_oz(small, "2.1.2")
    assert (included.item_type, included.in_total) == (ItemType.CONTINGENCY, True)
    alternative = by_oz(small, "2.1.1")
    assert (alternative.item_type, alternative.in_total) == (ItemType.ALTERNATIVE, True)
    assert by_oz(small, "1.1.1").item_type == ItemType.NORMAL
    # 125,00 + 106,27 + 40,00 + 50,00; the excluded Bedarfsposition (100,00) is not counted.
    assert small.import_log.total_status == "priced"
    assert small.import_log.total_amount == SMALL_TOTAL


def test_title_sums_come_from_the_32_records(small):
    totals = {node.id: node.total_price for node in small.nodes}
    assert totals == {
        "1": Decimal("231.27"),
        "1.1": Decimal("231.27"),
        "2": Decimal("90.00"),
        "2.1": Decimal("90.00"),
    }


def test_a_note_belongs_to_the_open_group_and_the_contract_text_to_the_document(small):
    nodes = {node.id: node for node in small.nodes}
    assert nodes["1.1"].preliminary_remarks == ["Vorbemerkung zum Untertitel Eins"]
    assert nodes["1"].preliminary_remarks == []
    assert small.preliminary_remarks == [
        "Vertragstext SYNTHETISCH Zeile 1\nVertragstext SYNTHETISCH Zeile 2"
    ]


def test_a_sub_description_is_appended_to_the_long_text_after_a_blank_line(small):
    third = by_oz(small, "1.1.3")
    assert third.short_text == "Fläche beschichten"
    assert third.long_text == (
        "Beschichtung der Fläche.\n\nUnterleistung\nBeschreibung der Teilleistung."
    )


def test_umlauts_are_decoded_for_cp1252_files_too():
    document = parse(small_document_records("84"), "bid.d84", encoding="cp1252")
    assert by_oz(document, "1.1.3").long_text.startswith("Beschichtung der Fläche.")


def test_an_unpriced_d83_keeps_prices_unknown():
    records = [
        record
        for record in small_document_records("83", with_totals=False)
        if record[:2] not in ("23",)
    ]
    document = parse(records, "lv.d83")
    assert document.exchange_phase == "83"
    assert document.import_log.total_status == "unpriced"
    assert document.import_log.total_amount is None
    assert all(item.unit_price is None and item.total_price is None for item in document.items)
    assert all(node.total_price is None for node in document.nodes)
    assert document.missing_fields == []


def test_a_bid_d84_without_texts_declares_the_missing_text_fields():
    document = parse(small_document_records("84"), "angebot.d84")
    assert document.exchange_phase == "84"
    assert document.missing_fields == ["short_text", "long_text"]
    reasons = " ".join(issue.message for issue in document.import_log.warnings)
    assert "D84" in reasons and "Kurztext" in reasons


def test_a_price_only_d84_gives_items_without_quantity_and_unit():
    first, second = b.raw_oz(1, 1, 1), b.raw_oz(1, 1, 2)
    records = [
        b.header("84"),
        b.currency(),
        b.price(first, "12.50", "125.00"),
        b.price(second, "7.00", "7.00"),
        b.total_record(Decimal("132.00"), 2),
    ]
    document = parse(records, "preise.d84")
    assert [item.oz for item in document.items] == ["1.1.1", "1.1.2"]
    assert all(item.quantity is None and item.unit is None for item in document.items)
    assert document.missing_fields == ["quantity", "unit", "short_text", "long_text"]
    assert document.import_log.total_amount == Decimal("132.00")
    assert document.import_log.total_status == "priced"
    # The OZ mask 1122PPPPI is applied; without groups there are no nodes.
    assert document.nodes == [] and all(item.node_id is None for item in document.items)


def test_without_11_records_the_32_records_create_the_titles():
    first, second = b.raw_oz(1, 1, 1), b.raw_oz(2, None, 1)
    records = [
        b.header("84"),
        b.currency(),
        b.item(first, "1.000", "St"),
        b.price(first, "10.00", "10.00", "1.000"),
        b.item(second, "2.000", "m"),
        b.price(second, "5.00", "10.00", "2.000"),
        b.group_sum(b.raw_oz(1, 1), Decimal("10.00")),
        b.group_sum(b.raw_oz(1), Decimal("10.00")),
        b.group_sum(b.raw_oz(2), Decimal("10.00")),
        b.total_record(Decimal("20.00"), 2),
    ]
    document = parse(records, "angebot.d84")
    assert [(node.id, node.kind, node.parent_id, node.name) for node in document.nodes] == [
        ("1", NodeKind.TITLE, None, ""),
        ("1.1", NodeKind.SUBTITLE, "1", ""),
        ("2", NodeKind.TITLE, None, ""),
    ]
    assert {node.id: node.total_price for node in document.nodes} == {
        "1": Decimal("10.00"),
        "1.1": Decimal("10.00"),
        "2": Decimal("10.00"),
    }
    assert [item.node_id for item in document.items] == ["1.1", "2"]
    assert document.missing_fields == ["short_text", "long_text"]


def test_a_price_record_adds_its_quantity_only_if_the_item_has_none():
    oz = b.raw_oz(1, 1, 1)
    records = [
        b.header("86"),
        b.item(oz, None, ""),
        b.price(oz, "2.00", "10.00", "5.000"),
        b.short_text("Ohne Menge im Positionssatz"),
        b.total_record(Decimal("10.00"), 1),
    ]
    document = parse(records)
    assert document.items[0].quantity == Decimal("5.000")
    assert document.items[0].unit is None


def test_differing_quantities_in_item_and_price_record_give_a_warning():
    oz = b.raw_oz(1, 1, 1)
    records = [
        b.header("86"),
        b.item(oz, "4.000", "m"),
        b.price(oz, "2.00", "10.00", "5.000"),
        b.short_text("Mengenkonflikt"),
        b.total_record(Decimal("10.00"), 1),
    ]
    document = parse(records)
    assert document.items[0].quantity == Decimal("4.000")
    assert any("1.1.1" == issue.item_number for issue in document.import_log.warnings)


def test_a_duplicate_21_record_creates_a_second_item_with_a_unique_id():
    oz = b.raw_oz(1, 1, 1)
    records = [
        b.header("83"),
        b.item(oz, "1.000", "m"),
        b.short_text("Erste"),
        b.item(oz, "2.000", "m"),
        b.short_text("Zweite"),
        b.total_record(None, 2),
    ]
    document = parse(records, "lv.d83")
    assert [item.id for item in document.items] == ["1.1.1", "1.1.1#2"]
    assert [item.short_text for item in document.items] == ["Erste", "Zweite"]


def _duplicate_oz_records(declared_count: int) -> list[str]:
    """Two 21 records with one raw OZ plus one with another: 3 items, 2 distinct raw OZ."""
    first, second = b.raw_oz(1, 1, 1), b.raw_oz(1, 1, 2)
    return [
        b.header("83"),
        b.item(first, "1.000", "m"),
        b.short_text("Erste"),
        b.item(first, "2.000", "m"),
        b.short_text("Zweite"),
        b.item(second, "3.000", "m"),
        b.short_text("Dritte"),
        b.total_record(None, declared_count),
    ]


def test_the_99_record_count_compares_distinct_raw_oz_not_item_records():
    document = parse(_duplicate_oz_records(2), "lv.d83")
    assert [item.id for item in document.items] == ["1.1.1", "1.1.1#2", "1.1.2"]
    assert not any("Abschlusssatz" in issue.message for issue in document.import_log.warnings)


def test_a_99_record_count_above_the_distinct_raw_oz_gives_a_warning_naming_the_numbers():
    document = parse(_duplicate_oz_records(3), "lv.d83")
    messages = [issue.message for issue in document.import_log.warnings]
    assert (
        "Der Abschlusssatz (99) nennt 3 Positionen, eingelesen wurden 2 verschiedene Nummern."
        in messages
    )


def test_the_short_text_falls_back_to_the_first_line_of_the_long_text():
    oz = b.raw_oz(1, 1, 1)
    records = [
        b.header("83"),
        b.item(oz, "1.000", "m"),
        b.long_text("Erste Zeile des Langtextes"),
        b.long_text("Zweite Zeile"),
        b.total_record(None, 1),
    ]
    document = parse(records, "lv.d83")
    assert document.items[0].short_text == "Erste Zeile des Langtextes"
    assert document.items[0].long_text == "Erste Zeile des Langtextes\nZweite Zeile"


def test_records_28_and_30_do_not_end_the_item_text():
    oz = b.raw_oz(1, 1, 1)
    records = [
        b.header("86"),
        b.item(oz, "1.000", "m"),
        b.price(oz, "1.00", "1.00", "1.000"),
        record("30", "0000150000"),
        b.text_complement(),
        b.short_text("Nach 28 und 30"),
        b.long_text("Langtext danach"),
        b.total_record(Decimal("1.00"), 1),
    ]
    item = parse(records).items[0]
    assert item.short_text == "Nach 28 und 30"
    assert item.long_text == "Langtext danach"


def test_the_25_and_26_text_after_41_and_42_is_a_note_of_the_open_group():
    group = b.raw_oz(1)
    oz = b.raw_oz(1, None, 1)
    records = [
        b.header("86"),
        b.group_begin(group),
        b.group_label("Titel"),
        record("41", "000"),
        record("42"),
        b.short_text("Zusatzbeschreibung SYNTHETISCH"),
        b.long_text("Hinweis zum Titel"),
        b.item(oz, "1.000", "m"),
        b.short_text("Position"),
        b.group_end(group),
        b.total_record(None, 1),
    ]
    document = parse(records)
    assert document.nodes[0].preliminary_remarks == ["Zusatzbeschreibung SYNTHETISCH\nHinweis zum Titel"]
    assert document.items[0].short_text == "Position"
    assert document.preliminary_remarks == []


def test_a_lot_record_creates_a_lot_node_above_the_titles():
    group = b.raw_oz(1)
    oz = b.raw_oz(1, None, 1)
    records = [
        b.header("83"),
        b.lot_begin("01", "Erstes Los"),
        b.group_begin(group),
        b.group_label("Titel im Los"),
        b.item(oz, "1.000", "m"),
        b.short_text("Position"),
        b.group_end(group),
        b.lot_end(),
        b.total_record(None, 1),
    ]
    document = parse(records, "lv.d83")
    assert [(node.kind, node.parent_id) for node in document.nodes] == [
        (NodeKind.LOT, None),
        (NodeKind.TITLE, document.nodes[0].id),
    ]
    assert document.nodes[0].name == "Erstes Los"
    assert document.items[0].node_id == document.nodes[1].id


def test_group_name_falls_back_to_the_11_record_without_a_12_record():
    group = b.raw_oz(1)
    records = [
        b.header("83"),
        b.group_begin(group, "Bereich"),
        b.item(b.raw_oz(1, None, 1), "1.000", "m"),
        b.short_text("Position"),
        b.group_end(group),
        b.total_record(None, 1),
    ]
    assert parse(records, "lv.d83").nodes[0].name == "Bereich"


def test_unknown_posart2_gives_a_warning_and_a_normal_item():
    oz = b.raw_oz(1, 1, 1)
    records = [
        b.header("83"),
        b.item(oz, "1.000", "m", posart2="Z"),
        b.short_text("Position"),
        b.total_record(None, 1),
    ]
    document = parse(records, "lv.d83")
    assert document.items[0].item_type == ItemType.NORMAL
    assert document.items[0].in_total is True
    assert any(issue.item_number == "1.1.1" for issue in document.import_log.warnings)


def test_header_edition_phase_and_currency_are_checked():
    oz = b.raw_oz(1, 1, 1)
    records = [
        b.header("84", edition="85"),
        b.currency("USD", "Dollar"),
        b.item(oz, "1.000", "m"),
        b.short_text("Position"),
        b.total_record(None, 1),
    ]
    document = parse(records, "lv.d86")
    messages = [issue.message for issue in document.import_log.warnings]
    assert any("Ausgabe" in message and "85" in message for message in messages)
    assert any("Austauschphase" in message and "D84" in message for message in messages)
    assert any(
        "Währung" in message and "USD" in message and "ohne Umrechnung" in message
        for message in messages
    )
    euro = parse([b.header("83"), b.currency("euro"), b.item(oz), b.short_text("x")], "lv.d83")
    assert not any("Währung" in issue.message for issue in euro.import_log.warnings)


def test_the_99_record_is_compared_with_the_computed_total_and_item_count():
    records = small_document_records("86")
    records[-1] = b.total_record(Decimal("1.00"), 9)
    document = parse(records)
    messages = " ".join(issue.message for issue in document.import_log.warnings)
    assert "Abschlusssatz" in messages
    assert len(document.import_log.warnings) == 2
    # A zero total and a matching count are not compared / not reported.
    records[-1] = b.total_record(None, 5)
    assert parse(records).import_log.warnings == []


# ---------------------------------------------------------------- robustness


def small_lines(phase: str = "86") -> list[str]:
    return small_document(phase).decode("cp850").split("\r\n")[:-1]


def join_lines(lines: list[str]) -> bytes:
    return ("\r\n".join(lines) + "\r\n").encode("cp850")


def line_number_of(lines: list[str], kind: str, oz: str | None = None) -> int:
    return next(
        number
        for number, text in enumerate(lines, start=1)
        if text.startswith(kind) and (oz is None or text[2:11] == oz)
    )


def test_a_line_with_the_wrong_length_is_skipped_with_its_line_number():
    lines = small_lines()
    target = line_number_of(lines, "25")  # the Kurztext of the first item
    lines[target - 1] = lines[target - 1][:60]
    document = parse_gaeb90(join_lines(lines), "x.d86")
    assert [issue.line for issue in document.import_log.unreadable] == [target]
    assert document.import_log.unreadable[0].message == (
        f"Zeile {target} ist beschädigt (nicht 80 Zeichen bzw. Satznummer unlesbar) "
        "und wurde übersprungen."
    )
    # The import continues: all items are still there. The item being read may lack text.
    assert len(document.items) == 5
    assert by_oz(document, "1.1.1").possibly_incomplete is True
    assert by_oz(document, "2.1.1").possibly_incomplete is False


def test_a_line_with_an_unreadable_record_number_is_skipped():
    lines = small_lines()
    target = line_number_of(lines, "21", b.raw_oz(2, 1, 1))
    lines[target - 1] = lines[target - 1][:74] + "00x000"
    document = parse_gaeb90(join_lines(lines), "x.d86")
    assert [issue.line for issue in document.import_log.unreadable][:1] == [target]
    assert len(document.items) == 5  # the price record of that item creates it again


def test_a_malformed_quantity_is_reported_and_stays_unknown():
    oz = b.raw_oz(1, 1, 1)
    records = [
        b.header("86"),
        b.item(oz, quantity_raw="0000x000100"),
        b.short_text("Position"),
        b.item(b.raw_oz(1, 1, 2), "1.000", "m"),
        b.short_text("Zweite"),
        b.total_record(None, 2),
    ]
    document = parse(records)
    first = document.items[0]
    assert first.quantity is None and first.possibly_incomplete is True
    issue = document.import_log.unreadable[0]
    assert issue.item_number == "1.1.1"
    assert issue.message == "Die Menge ist keine gültige Zahl und wird nicht verwendet."
    assert document.items[1].possibly_incomplete is False


def test_a_malformed_price_is_reported_and_stays_unknown_never_zero():
    oz = b.raw_oz(1, 1, 1)
    records = [
        b.header("86"),
        b.item(oz, "1.000", "m"),
        b.price(oz, None, "10.00", "1.000", ep_raw="00000x1000"),
        b.short_text("Position"),
        b.total_record(Decimal("10.00"), 1),
    ]
    document = parse(records)
    item = document.items[0]
    assert item.unit_price is None and item.total_price == Decimal("10.00")
    assert item.possibly_incomplete is True
    assert "Einheitspreis" in document.import_log.unreadable[0].message
    gp_records = [
        b.header("86"),
        b.item(oz, "1.000", "m"),
        b.price(oz, "10.00", None, "1.000", gp_raw="0000000x1000"),
        b.short_text("Position"),
        b.total_record(None, 1),
    ]
    broken_total = parse(gp_records).items[0]
    assert broken_total.total_price is None and broken_total.unit_price == Decimal("10.00")


def test_a_gap_in_the_record_numbers_gives_one_warning():
    lines = small_lines()
    del lines[20]  # the record with the physical line number 21 disappears
    del lines[30]
    document = parse_gaeb90(join_lines(lines), "x.d86")
    gaps = [i for i in document.import_log.warnings if "nicht fortlaufend" in i.message]
    assert len(gaps) == 1
    assert gaps[0].message == (
        "Satznummern sind ab Zeile 21 nicht fortlaufend; Zeilen können fehlen."
    )


def test_a_missing_99_record_means_truncated_and_names_the_last_item():
    records = small_document_records("86")[:-1]
    document = parse(records)
    assert len(document.items) == 5
    truncation = [i for i in document.import_log.unreadable if "99" in i.message]
    assert len(truncation) == 1
    assert truncation[0].message == (
        "Die Datei endet ohne Abschlusssatz (99) und ist vermutlich abgeschnitten. "
        "Importiert wurden die lesbaren Teile (5 Positionen); die letzte Position (OZ 2.1.2) "
        "kann unvollständig sein. Bitte die Datei erneut exportieren."
    )
    assert [item.oz for item in document.items if item.possibly_incomplete] == ["2.1.2"]


def test_unknown_record_kinds_give_one_summary_warning_with_counts_only():
    records = small_document_records("86")
    records[8:8] = [record("ZZ", "geheimer Inhalt"), record("ZZ"), record("Q1")]
    document = parse(records)
    unknown = [i for i in document.import_log.warnings if "Satzart" in i.message]
    assert len(unknown) == 1
    assert "Q1 (1×)" in unknown[0].message and "ZZ (2×)" in unknown[0].message
    assert "geheimer" not in unknown[0].message
    assert len(document.items) == 5


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (b"", "ist leer"),
        (b"  \r\n \r\n", "ist leer"),
        (b"%PDF-1.7 \x00\x01 binary", "Kopfsatz 00 fehlt"),
        (b"just some text\r\nwithout records\r\n", "Kopfsatz 00 fehlt"),
    ],
)
def test_fatal_input_raises_a_german_import_error(data, expected):
    with pytest.raises(ImportError_) as error:
        parse_gaeb90(data, "kaputt.d86")
    assert expected in error.value.message_de
    assert "kaputt.d86" in error.value.message_de


def test_the_missing_header_message_names_the_file_and_the_format():
    with pytest.raises(ImportError_) as error:
        parse_gaeb90(b"abc\r\n", "x.d83")
    assert error.value.message_de == (
        "Die Datei „x.d83“ ist keine GAEB-90-Datei (Kopfsatz 00 fehlt)."
    )


@pytest.mark.parametrize("prefix", [b"", b"\xef\xbb\xbf", b"  \r\n"])
def test_xml_content_with_a_d8x_extension_points_to_the_xml_extensions(prefix):
    xml = prefix + b'<?xml version="1.0"?><GAEB><Award/></GAEB>'
    with pytest.raises(ImportError_) as error:
        parse_gaeb90(xml, "x.d86")
    assert "Kopfsatz 00 fehlt" in error.value.message_de
    assert "Bitte als .x83/.x84/.x86 hochladen." in error.value.message_de


@pytest.mark.parametrize("mask", ["", "1122XXXX", "PP11", "1122 PPPP"])
def test_an_invalid_oz_mask_is_fatal(mask):
    with pytest.raises(ImportError_) as error:
        parse([b.header("86", mask=mask), b.item(b.raw_oz(1, 1, 1)), b.total_record()])
    assert "Ordnungszahl-Maske" in error.value.message_de


def test_a_file_without_a_readable_item_or_price_record_is_fatal():
    with pytest.raises(ImportError_) as error:
        parse([b.header("86"), b.currency(), b.total_record(None, 0)])
    assert "keine lesbaren Positionen" in error.value.message_de


def test_no_exception_other_than_import_error_escapes_for_any_truncation():
    data = small_document("86")
    for cut in range(0, len(data), 37):
        try:
            document = parse_gaeb90(data[:cut], "abgeschnitten.d86")
        except ImportError_:
            continue
        assert document.items
        assert document.import_log.unreadable  # a cut file is always reported


def test_every_single_damaged_line_still_gives_a_partial_result():
    lines = small_lines()
    for index in range(len(lines)):
        damaged = list(lines)
        damaged[index] = damaged[index][:40]
        try:
            document = parse_gaeb90(join_lines(damaged), "beschädigt.d86")
        except ImportError_:
            continue
        assert document.import_log.unreadable


def test_a_truncated_real_file_gives_partial_items_and_the_truncation_issue(real_file):
    data = real_file("[ORT_024] LV24069.D86").read_bytes()[:200_000]
    document = parse_gaeb90(data, "[ORT_024] LV24069.D86")
    assert 0 < len(document.items) < 197
    messages = [issue.message for issue in document.import_log.unreadable]
    assert any("Abschlusssatz (99)" in message and "abgeschnitten" in message for message in messages)
    last = document.items[-1]
    assert last.possibly_incomplete is True
    assert any(f"OZ {last.oz}" in message for message in messages)


# ---------------------------------------------------------------- real files
# Import facts only (counts, structure, totals). D84/D86 prices are source values, not labels.

EXPECTED_ITEMS = {
    D83_8209: 159,
    D84_ANGEBOT: 274,
    D84_STBA: 249,
    D86_STBA: 249,
    D86_LV24069: 197,
}
EXPECTED_TOTALS = {
    D84_ANGEBOT: Decimal("988913.89"),
    D84_STBA: Decimal("897305.45"),
    D86_STBA: Decimal("897305.45"),
    D86_LV24069: Decimal("536991.65"),
}


def test_real_files_have_the_expected_item_counts(real_gaeb90_documents):
    counts = {name: len(doc.items) for name, doc in real_gaeb90_documents.items()}
    assert counts == EXPECTED_ITEMS
    for name, doc in real_gaeb90_documents.items():
        assert doc.source_format == "gaeb90"
        assert doc.import_log.item_count == EXPECTED_ITEMS[name]


def test_real_files_have_the_expected_group_nodes(real_gaeb90_documents):
    nodes = {name: len(doc.nodes) for name, doc in real_gaeb90_documents.items()}
    assert nodes[D83_8209] == 28
    assert nodes[D86_STBA] == 34
    assert nodes[D86_LV24069] == 35
    assert nodes[D84_ANGEBOT] > 0  # created from the 32 records, the file has no 11 records
    assert nodes[D84_STBA] == 34
    for name in (D83_8209, D86_STBA, D86_LV24069):
        titles = [n for n in real_gaeb90_documents[name].nodes if n.kind == NodeKind.TITLE]
        assert titles and all(node.parent_id is None for node in titles)
        assert all(item.node_id is not None for item in real_gaeb90_documents[name].items)


def test_real_files_have_the_expected_totals(real_gaeb90_documents):
    unpriced = real_gaeb90_documents[D83_8209].import_log
    assert unpriced.total_status == "unpriced" and unpriced.total_amount is None
    assert all(item.unit_price is None for item in real_gaeb90_documents[D83_8209].items)
    for name, total in EXPECTED_TOTALS.items():
        log = real_gaeb90_documents[name].import_log
        assert (log.total_status, log.total_amount) == ("priced", total), name


def test_every_32_sum_equals_the_item_sums_below_the_node(real_gaeb90_documents):
    for name, doc in real_gaeb90_documents.items():
        for node in doc.nodes:
            if node.total_price is None:
                continue
            below = descendants(doc, node.id)
            total = sum(
                (i.total_price for i in doc.items if i.node_id in below and i.in_total),
                Decimal("0"),
            )
            assert total == node.total_price, (name, node.id)


def test_the_d83_matches_the_x83_of_the_same_stem(real_gaeb90_documents, real_documents):
    def facts(document: BoQDocument) -> dict:
        return {oz_key(oz_segments(i.oz)): (i.quantity, i.unit) for i in document.items}

    d83 = facts(real_gaeb90_documents[D83_8209])
    x83 = facts(real_documents[NUMMER_8209])
    assert len(d83) == len(x83) == 159
    assert set(d83) == set(x83)
    assert [key for key in x83 if x83[key] != d83[key]] == []


def test_the_stbalv_bid_and_award_files_carry_identical_prices(real_gaeb90_documents):
    def prices(document: BoQDocument) -> dict:
        return {
            oz_key(oz_segments(i.oz)): (i.unit_price, i.total_price) for i in document.items
        }

    bid, award = prices(real_gaeb90_documents[D84_STBA]), prices(real_gaeb90_documents[D86_STBA])
    assert len(bid) == len(award) == 249
    assert bid == award


def test_no_unreadable_passages_in_the_five_originals(real_gaeb90_documents):
    for name, doc in real_gaeb90_documents.items():
        assert doc.import_log.unreadable == [], name
        assert not any(item.possibly_incomplete for item in doc.items), name


def test_the_d86_items_have_short_and_the_expected_long_texts(real_gaeb90_documents):
    for name in (D86_STBA, D86_LV24069):
        items = real_gaeb90_documents[name].items
        assert all(item.short_text for item in items), name
    # The 38 items of title 8 of LV24069 carry no Langtext and no unit (a source property).
    assert sum(1 for i in real_gaeb90_documents[D86_LV24069].items if not i.long_text) == 38
    assert sum(1 for i in real_gaeb90_documents[D86_STBA].items if not i.long_text) <= 1
    assert all(i.long_text for i in real_gaeb90_documents[D83_8209].items)


def test_umlauts_of_the_cp850_and_cp1252_files_are_decoded(real_gaeb90_documents):
    for name in (D83_8209, D86_STBA, D86_LV24069, D84_ANGEBOT):
        text = " ".join(i.short_text + i.long_text for i in real_gaeb90_documents[name].items)
        assert "\ufffd" not in text and "Ã" not in text
        assert any(char in text for char in "äöüß"), name


def test_missing_fields_of_the_real_files(real_gaeb90_documents):
    missing = {name: doc.missing_fields for name, doc in real_gaeb90_documents.items()}
    assert missing[D83_8209] == []
    assert missing[D86_STBA] == []
    assert missing[D86_LV24069] == []
    assert missing[D84_ANGEBOT] == ["short_text", "long_text"]
    assert missing[D84_STBA] == ["quantity", "unit", "short_text", "long_text"]


def test_the_contract_text_becomes_a_document_remark(real_gaeb90_documents):
    assert len(real_gaeb90_documents[D84_STBA].preliminary_remarks) == 1
    assert len(real_gaeb90_documents[D86_STBA].preliminary_remarks) == 1
    assert real_gaeb90_documents[D84_STBA].preliminary_remarks[0]
    assert real_gaeb90_documents[D86_LV24069].preliminary_remarks == []


def test_the_41_manifest_locators_of_the_d86_resolve_to_their_items(real_gaeb90_documents):
    manifest_path = ROOT / "data" / "evaluation" / "subset_manifest.json"
    if not manifest_path.is_file():
        pytest.skip("data/evaluation/subset_manifest.json is not part of this checkout")
    import json

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = [e for e in manifest["items"] if e["source_id"] == "SRC-LV24069-D86"]
    by_line = {item.source_line: item for item in real_gaeb90_documents[D86_LV24069].items}
    assert len(entries) == 41
    for entry in entries:
        item = by_line[entry["source_locator"]["item_record_number"]]
        assert oz_key(oz_segments(item.oz)) == oz_key(entry["oz_parts"])


def test_the_real_file_tests_skip_without_the_dataset(monkeypatch, tmp_path):
    import conftest

    monkeypatch.setattr(conftest, "DATASET_CANDIDATES", (tmp_path / "fehlt",))
    fixture = conftest.dataset_dir
    # The plain function behind the session fixture (the attribute differs between versions).
    function = getattr(fixture, "__wrapped__", None) or fixture._get_wrapped_function()
    with pytest.raises(pytest.skip.Exception):
        function()
