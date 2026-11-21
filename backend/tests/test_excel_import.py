"""Tests for the Excel import (F1.2). All workbooks are built in code at test time."""

import re
import time
import zipfile
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace

import pytest
from conftest import REAL_XML_FILES
from excel_builders import EXCEL_CELL_LIMIT, HEADER_ROW_WITH_PREAMBLE, document_rows, make_xlsx
from openpyxl import Workbook
from pydantic import ValidationError

from app.importers import ImportError_
from app.importers import excel as excel_module
from app.importers.excel import (
    HEADER_SYNONYMS,
    cell_decimal,
    cell_line,
    cell_text,
    detect_mapping,
    parse_excel,
    preview_excel,
)
from app.rules import run_rules
from app.schemas import (
    REQUIRED_EXCEL_FIELDS,
    BoQDocument,
    ExcelField,
    ExcelMapping,
    ExcelPreview,
    ImportLog,
    ItemType,
    NodeKind,
    Project,
)

# --- T1: schemas -----------------------------------------------------------------------------


def test_excel_mapping_accepts_distinct_columns():
    mapping = ExcelMapping(
        sheet="LV", header_row=3, columns={ExcelField.OZ: 0, ExcelField.SHORT_TEXT: 1}
    )
    assert mapping.columns[ExcelField.OZ] == 0
    assert REQUIRED_EXCEL_FIELDS == (ExcelField.OZ, ExcelField.SHORT_TEXT)


def test_excel_mapping_rejects_a_column_used_twice():
    with pytest.raises(ValidationError):
        ExcelMapping(sheet="LV", header_row=1, columns={ExcelField.OZ: 2, ExcelField.SHORT_TEXT: 2})


def test_excel_mapping_rejects_header_row_zero_and_negative_columns():
    with pytest.raises(ValidationError):
        ExcelMapping(sheet="LV", header_row=0, columns={})
    with pytest.raises(ValidationError):
        ExcelMapping(sheet="LV", header_row=1, columns={ExcelField.OZ: -1})


def test_excel_mapping_parses_from_json_with_string_keys():
    mapping = ExcelMapping.model_validate_json(
        '{"sheet": "LV", "header_row": 2, "columns": {"oz": 0, "short_text": 1}}'
    )
    assert mapping.columns == {ExcelField.OZ: 0, ExcelField.SHORT_TEXT: 1}


def test_excel_preview_round_trips_through_json():
    preview = ExcelPreview(
        filename="lv.xlsx",
        sheets=["LV"],
        mapping=ExcelMapping(sheet="LV", header_row=1, columns={}),
        columns=[],
        missing_required=list(REQUIRED_EXCEL_FIELDS),
        detected=False,
    )
    assert ExcelPreview.model_validate_json(preview.model_dump_json()) == preview


def test_project_and_document_default_to_gaeb_xml_without_the_new_fields():
    project = Project.model_validate(
        {
            "id": "p1",
            "filename": "alt.x83",
            "source_sha256": "0" * 64,
            "created_at": datetime(2026, 1, 1).isoformat(),
            "import_log": ImportLog().model_dump(mode="json"),
        }
    )
    assert project.source_format == "gaeb_xml"
    assert project.excel_mapping is None
    document = BoQDocument(nodes=[], items=[], import_log=ImportLog())
    assert document.source_format == "gaeb_xml" and document.excel_mapping is None


# --- T3: cell values -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.234,56", Decimal("1234.56")),
        ("12,5", Decimal("12.5")),
        ("  12,5  ", Decimal("12.5")),
        ("12.5", Decimal("12.5")),
        ("-3,25", Decimal("-3.25")),
        ("0", Decimal("0")),
        ("0.123", Decimal("0.123")),
        ("1.234.567,8", Decimal("1234567.8")),
        ("1 234,5", Decimal("1234.5")),
        ("12,50 €", Decimal("12.50")),
        ("12,50 EUR", Decimal("12.50")),
        (12.5, Decimal("12.5")),
        (7, Decimal("7")),
        (0, Decimal("0")),
        (1234.56, Decimal("1234.56")),
    ],
)
def test_cell_decimal_reads_german_and_numeric_cells(raw, expected):
    number, raw_text, problem = cell_decimal(raw)
    assert number == expected and problem is None
    assert raw_text


def test_cell_decimal_float_goes_through_its_text_not_binary_expansion():
    number, _, _ = cell_decimal(0.1)
    assert number == Decimal("0.1")


@pytest.mark.parametrize("empty", [None, "", "   ", " ", "\n"])
def test_cell_decimal_empty_cell_is_unknown_never_zero(empty):
    number, raw_text, problem = cell_decimal(empty)
    assert number is None and raw_text is None and problem is None
    assert number != Decimal(0)


@pytest.mark.parametrize(
    "raw",
    ["abc", "ca. 5", "1,2,3", "1e5", "NaN", "Infinity", "€", "12 m", "1,234.56", "12.34,5", "--5"],
)
def test_cell_decimal_reports_text_that_is_not_a_number(raw):
    number, raw_text, problem = cell_decimal(raw)
    assert number is None and problem == "ungültig" and raw_text == raw.strip()


@pytest.mark.parametrize("raw", [True, False, date(2026, 1, 1), datetime(2026, 1, 1, 12, 0)])
def test_cell_decimal_rejects_booleans_and_dates(raw):
    number, _, problem = cell_decimal(raw)
    assert number is None and problem == "ungültig"


@pytest.mark.parametrize("raw", [float("nan"), float("inf"), float("-inf")])
def test_cell_decimal_rejects_nan_and_infinity_floats(raw):
    number, _, problem = cell_decimal(raw)
    assert number is None and problem == "ungültig"


def test_cell_decimal_one_dot_and_three_digits_is_thousands_with_an_ambiguity_flag():
    number, raw_text, problem = cell_decimal("1.234")
    assert number == Decimal("1234") and problem == "mehrdeutig" and raw_text == "1.234"
    assert cell_decimal("12.345.678")[0] == Decimal("12345678")
    assert cell_decimal("-1.500")[0] == Decimal("-1500")
    # Not a thousands group: stays a decimal point, no flag.
    assert cell_decimal("1.23") == (Decimal("1.23"), "1.23", None)
    assert cell_decimal("1.2345")[0] == Decimal("1.2345")


def test_cell_text_keeps_line_breaks_and_formats_numbers_without_a_trailing_zero():
    assert cell_text(None) == ""
    assert cell_text(5) == "5"
    assert cell_text(5.0) == "5"
    assert cell_text(5.25) == "5.25"
    assert cell_text("  Zeile 1\r\nZeile 2  ") == "Zeile 1\nZeile 2"


def test_cell_line_collapses_whitespace():
    assert cell_line("  01.  0010\n") == "01. 0010"
    assert cell_line(None) == ""
    assert cell_line(10.0) == "10"


# --- T4: header row and column detection -----------------------------------------------------


def test_detect_mapping_finds_the_header_below_a_preamble():
    rows = [
        ("Leistungsverzeichnis Tiefbau",),
        (None,),
        ("Pos.-Nr.", "Bezeichnung", "Menge", "ME", "EP", "GP"),
        ("01", "Erdarbeiten", None, None, None, None),
        ("01.0010", "Aushub", 12, "m3", None, None),
    ]
    mapping, missing = detect_mapping(rows, "LV")
    assert mapping.sheet == "LV" and mapping.header_row == 3
    assert mapping.columns == {
        ExcelField.OZ: 0,
        ExcelField.SHORT_TEXT: 1,
        ExcelField.QUANTITY: 2,
        ExcelField.UNIT: 3,
        ExcelField.UNIT_PRICE: 4,
        ExcelField.TOTAL_PRICE: 5,
    }
    assert missing == []


def test_detect_mapping_keeps_kurztext_and_langtext_apart():
    rows = [("OZ", "Kurztext", "Langtext", "Menge", "Einheit", "EP", "GP", "Positionsart")]
    mapping, missing = detect_mapping(rows, "LV")
    assert mapping.header_row == 1 and missing == []
    assert mapping.columns[ExcelField.SHORT_TEXT] == 1
    assert mapping.columns[ExcelField.LONG_TEXT] == 2
    assert mapping.columns[ExcelField.ITEM_TYPE] == 7
    assert sorted(mapping.columns.values()) == list(range(8))


def test_detect_mapping_without_recognizable_headers_lists_both_required_fields():
    rows = [("Alpha", "Beta", "Gamma"), ("1", "2", "3")]
    mapping, missing = detect_mapping(rows, "Tabelle1")
    assert mapping.columns == {} and mapping.header_row == 1
    assert missing == [ExcelField.OZ, ExcelField.SHORT_TEXT]


def test_detect_mapping_a_row_with_only_summe_is_no_header():
    rows = [("Summe",), ("Text",), ("OZ", "Kurztext", "Menge")]
    mapping, missing = detect_mapping(rows, "LV")
    assert mapping.header_row == 3
    # "Text" alone (one match) must not have been taken as the header.
    assert missing == []


def test_detect_mapping_needs_two_matches_in_a_row():
    mapping, missing = detect_mapping([("Menge",), ("5",)], "LV")
    assert mapping.columns == {} and set(missing) == set(REQUIRED_EXCEL_FIELDS)


def test_detect_mapping_reports_a_missing_required_field():
    mapping, missing = detect_mapping([("Menge", "Einheit", "EP")], "LV")
    assert missing == [ExcelField.OZ, ExcelField.SHORT_TEXT]
    assert mapping.columns[ExcelField.QUANTITY] == 0


def test_detect_mapping_prefers_the_row_with_most_matches_and_the_earlier_on_a_tie():
    rows = [("OZ", "Text"), ("OZ", "Kurztext", "Menge"), ("OZ", "Kurztext", "Menge")]
    assert detect_mapping(rows, "LV")[0].header_row == 2


def test_detect_mapping_scans_only_the_first_30_rows():
    rows = [(None,)] * 30 + [("OZ", "Kurztext")]
    mapping, missing = detect_mapping(rows, "LV")
    assert mapping.columns == {} and len(missing) == 2


def test_detect_mapping_normalizes_case_punctuation_and_line_breaks():
    rows = [("lfd. Nr.", "KURZTEXT", "Einheits-\npreis", "Gesamt_preis", "Menge:")]
    mapping, missing = detect_mapping(rows, "LV")
    assert missing == []
    assert mapping.columns == {
        ExcelField.OZ: 0,
        ExcelField.SHORT_TEXT: 1,
        ExcelField.UNIT_PRICE: 2,
        ExcelField.TOTAL_PRICE: 3,
        ExcelField.QUANTITY: 4,
    }


def test_detect_mapping_uses_each_column_once_and_the_first_matching_column_wins():
    mapping, _ = detect_mapping([("Pos", "Nr", "Kurztext")], "LV")
    assert mapping.columns[ExcelField.OZ] == 0
    assert mapping.columns[ExcelField.SHORT_TEXT] == 2
    assert 1 not in mapping.columns.values()


def test_detect_mapping_positionsart_is_the_item_type_not_the_item_number():
    mapping, _ = detect_mapping([("Position", "Positionsart", "Kurztext")], "LV")
    assert mapping.columns[ExcelField.OZ] == 0
    assert mapping.columns[ExcelField.ITEM_TYPE] == 1


def test_detect_mapping_prefix_match_prefers_the_longest_synonym():
    rows = [("OZ", "Kurztext", "Mengeneinheit (ME)")]
    mapping, _ = detect_mapping(rows, "LV")
    assert mapping.columns[ExcelField.UNIT] == 2
    assert ExcelField.QUANTITY not in mapping.columns


def test_every_field_has_synonyms_and_synonyms_do_not_collide():
    assert set(HEADER_SYNONYMS) == set(ExcelField)
    seen: dict[str, ExcelField] = {}
    for field, synonyms in HEADER_SYNONYMS.items():
        for synonym in synonyms:
            assert seen.setdefault(synonym, field) == field


# --- T5: preview -----------------------------------------------------------------------------

LV_HEADER = ["OZ", "Kurztext", "Langtext", "Menge", "Einheit", "EP", "GP"]


def simple_lv_xlsx(extra_sheets: dict[str, list[list[object]]] | None = None) -> bytes:
    sheets: dict[str, list[list[object]]] = dict(extra_sheets or {})
    sheets["LV"] = [
        ["Leistungsverzeichnis"],
        [],
        LV_HEADER,
        ["01", "Erdarbeiten"],
        ["01.0010", "Aushub", "Boden lösen und laden", 12, "m3"],
        ["01.0020", "Verfüllung", "Lagenweise einbauen", "5,5", "m3"],
        ["01.0030", "Abfuhr", None, 3, "m3"],
        ["01.0040", "Entsorgung", None, 1, "St"],
    ]
    return make_xlsx(sheets)


def test_preview_detects_header_columns_and_samples():
    preview = preview_excel(simple_lv_xlsx(), "lv.xlsx")
    assert preview.filename == "lv.xlsx" and preview.sheets == ["LV"]
    assert preview.detected is True and preview.missing_required == []
    assert preview.mapping.sheet == "LV" and preview.mapping.header_row == 3
    assert preview.mapping.columns[ExcelField.OZ] == 0
    by_letter = {column.letter: column for column in preview.columns}
    assert [column.letter for column in preview.columns] == list("ABCDEFG")
    assert by_letter["A"].header == "OZ" and by_letter["A"].index == 0
    assert by_letter["B"].samples == ["Erdarbeiten", "Aushub", "Verfüllung"]
    assert by_letter["D"].samples == ["12", "5,5", "3"]
    assert all(len(column.samples) <= 3 for column in preview.columns)


def test_preview_picks_the_sheet_with_the_best_header_match():
    data = simple_lv_xlsx({"Deckblatt": [["Projekt", "Neubau"], ["Bauherr", "X"]]})
    # The workbook has the cover sheet first; the LV sheet must still be chosen.
    preview = preview_excel(data, "lv.xlsx")
    assert preview.sheets == ["Deckblatt", "LV"]
    assert preview.mapping.sheet == "LV" and preview.detected is True


def test_preview_honours_an_explicit_sheet():
    data = simple_lv_xlsx({"Deckblatt": [["Projekt", "Neubau"], ["Bauherr", "X"]]})
    preview = preview_excel(data, "lv.xlsx", sheet="Deckblatt")
    assert preview.mapping.sheet == "Deckblatt"
    assert preview.detected is False
    assert preview.missing_required == [ExcelField.OZ, ExcelField.SHORT_TEXT]
    assert preview.mapping.columns == {}
    assert [column.header for column in preview.columns] == ["Projekt", "Neubau"]


def test_preview_without_any_header_uses_the_first_sheet():
    data = make_xlsx({"A": [["x", "y"], ["1", "2"]], "B": [["z"]]})
    preview = preview_excel(data, "x.xlsx")
    assert preview.mapping.sheet == "A" and preview.detected is False


def test_preview_with_header_row_redetects_on_that_row_only():
    data = make_xlsx(
        {"LV": [["OZ", "Kurztext"], ["Pos", "Beschreibung", "Menge"], ["1", "a", "2"]]}
    )
    first = preview_excel(data, "x.xlsx")
    assert first.mapping.header_row == 2 and ExcelField.QUANTITY in first.mapping.columns
    forced = preview_excel(data, "x.xlsx", sheet="LV", header_row=1)
    assert forced.mapping.header_row == 1
    assert forced.mapping.columns == {ExcelField.OZ: 0, ExcelField.SHORT_TEXT: 1}
    unmatched = preview_excel(data, "x.xlsx", sheet="LV", header_row=3)
    assert unmatched.mapping.header_row == 3 and unmatched.mapping.columns == {}
    assert unmatched.detected is False
    beyond = preview_excel(data, "x.xlsx", sheet="LV", header_row=99)
    assert beyond.mapping.header_row == 99 and beyond.columns == []


def test_preview_samples_never_exceed_three_and_are_cut_to_60_characters():
    rows: list[list[object]] = [["OZ", "Kurztext"]]
    rows += [[f"01.{n:04d}", "x" * 200] for n in range(1, 40)]
    preview = preview_excel(make_xlsx({"LV": rows}), "x.xlsx")
    texts = preview.columns[1].samples
    assert len(texts) == 3 and all(len(sample) <= 60 for sample in texts)
    assert len(preview.columns[0].samples) == 3


def test_preview_skips_columns_that_are_empty_in_header_and_data():
    rows: list[list[object]] = [["OZ", None, "Kurztext"], ["1", None, "a"]]
    preview = preview_excel(make_xlsx({"LV": rows}), "x.xlsx")
    assert [column.index for column in preview.columns] == [0, 2]


def test_preview_unknown_sheet_gives_a_german_message():
    with pytest.raises(
        ImportError_, match="Das Tabellenblatt „Gibt es nicht“ wurde nicht gefunden"
    ):
        preview_excel(simple_lv_xlsx(), "lv.xlsx", sheet="Gibt es nicht")


def truncated_xlsx() -> bytes:
    data = simple_lv_xlsx()
    return data[: len(data) // 2]


def a_zip_that_is_no_workbook() -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", "<w:document/>")
    return buffer.getvalue()


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"\x00\x01 das ist keine Excel-Datei" * 50,
        b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 600,  # old binary .xls
        truncated_xlsx(),
        a_zip_that_is_no_workbook(),
    ],
    ids=["empty", "random", "old-xls", "truncated", "foreign-zip"],
)
def test_preview_corrupt_input_always_raises_import_error_in_german(data):
    with pytest.raises(ImportError_) as caught:
        preview_excel(data, "kaputt.xlsx")
    message = caught.value.message_de
    assert message.startswith("Die Datei „kaputt.xlsx“")
    assert "Traceback" not in message and "zipfile" not in message.lower()
    assert "File is not a zip" not in message


def test_preview_messages_for_empty_and_unreadable_files():
    with pytest.raises(ImportError_, match="ist leer"):
        preview_excel(b"", "leer.xlsx")
    with pytest.raises(ImportError_, match=r"keine lesbare Excel-Datei \(\.xlsx\)"):
        preview_excel(b"abc" * 100, "kaputt.xlsx")


def test_preview_workbook_without_worksheet_gives_a_german_message(monkeypatch):
    empty = SimpleNamespace(worksheets=[], close=lambda: None)
    monkeypatch.setattr(excel_module, "load_workbook", lambda *args, **kwargs: empty)
    with pytest.raises(ImportError_, match="enthält kein Tabellenblatt"):
        preview_excel(simple_lv_xlsx(), "lv.xlsx")


def test_preview_refuses_a_workbook_that_expands_beyond_the_limit(monkeypatch):
    monkeypatch.setattr(excel_module, "MAX_UNCOMPRESSED_BYTES", 500)
    with pytest.raises(ImportError_, match="zu groß"):
        preview_excel(simple_lv_xlsx(), "lv.xlsx")


def test_preview_reads_all_columns_even_if_the_stored_dimension_says_a1():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "LV"
    for row in ([*LV_HEADER], ["01.0010", "Aushub", "Text", 4, "m3", None, None]):
        sheet.append(row)
    buffer = BytesIO()
    workbook.save(buffer)
    source = zipfile.ZipFile(BytesIO(buffer.getvalue()))
    patched = BytesIO()
    with zipfile.ZipFile(patched, "w") as target:
        for entry in source.infolist():
            content = source.read(entry.filename)
            if entry.filename == "xl/worksheets/sheet1.xml":
                content, count = re.subn(
                    rb'<dimension ref="[^"]*"/>', b'<dimension ref="A1"/>', content
                )
                assert count == 1
            target.writestr(entry, content)
    preview = preview_excel(patched.getvalue(), "dim.xlsx")
    assert len(preview.columns) == 7 and preview.detected is True


# --- T6: parse ---------------------------------------------------------------------------------

FULL_HEADER = ["OZ", "Kurztext", "Langtext", "Menge", "Einheit", "EP", "GP", "Positionsart"]


def lv(rows: list[list[object]], header: list[object] | None = None) -> bytes:
    return make_xlsx({"LV": [list(header or FULL_HEADER), *rows]})


def test_parse_builds_title_subtitle_and_item_from_the_oz_prefixes():
    document = parse_excel(
        lv(
            [
                ["01", "Erdarbeiten"],
                ["01.01", "Aushub"],
                ["01.01.0010", "Boden lösen", "Lösen und Laden", 12, "m3"],
                ["01.01.0020", "Boden einbauen", None, "5,5", "m3"],
                ["02", "Entwässerung"],
                ["02.0010", "Rohr DN 300", None, 3, "m"],
            ]
        ),
        "lv.xlsx",
        None,
    )
    assert document.source_format == "excel" and document.exchange_phase is None
    assert [(n.id, n.parent_id, n.kind, n.name) for n in document.nodes] == [
        ("01", None, NodeKind.TITLE, "Erdarbeiten"),
        ("01.01", "01", NodeKind.SUBTITLE, "Aushub"),
        ("02", None, NodeKind.TITLE, "Entwässerung"),
    ]
    assert [(i.oz, i.node_id) for i in document.items] == [
        ("01.01.0010", "01.01"),
        ("01.01.0020", "01.01"),
        ("02.0010", "02"),
    ]
    first = document.items[0]
    assert (first.short_text, first.long_text) == ("Boden lösen", "Lösen und Laden")
    assert (first.quantity, first.unit, first.item_type, first.in_total) == (
        Decimal("12"),
        "m3",
        ItemType.NORMAL,
        True,
    )
    assert document.items[1].quantity == Decimal("5.5") and document.items[1].quantity_text == "5,5"
    assert document.import_log.title_count == 3 and document.import_log.item_count == 3


def test_parse_keeps_the_detected_mapping_and_source_references():
    document = parse_excel(
        lv([["01", "Titel"], ["01.0010", "Position", None, 1, "St"]]), "lv.xlsx", None
    )
    assert document.excel_mapping is not None
    assert document.excel_mapping.sheet == "LV" and document.excel_mapping.header_row == 1
    assert document.excel_mapping.columns[ExcelField.QUANTITY] == 3
    node, item = document.nodes[0], document.items[0]
    assert (node.source_id, node.source_line, node.source_quote) == ("LV!2", 2, "Titel")
    assert (item.source_id, item.source_line, item.source_quote) == ("LV!3", 3, "Position")


def test_parse_assigns_note_rows_to_the_current_title_or_the_document():
    document = parse_excel(
        lv(
            [
                [None, "Allgemeine Vorbemerkung zum ganzen LV"],
                ["01", "Erdarbeiten"],
                [None, "Vorbemerkung\nzweite Zeile"],
                ["01.0010", "Aushub", None, 1, "m3"],
                [None, None, "Hinweis nur im Langtext"],
                ["02", "Rohre"],
                ["02.0010", "Rohr", None, 1, "m"],
            ]
        ),
        "lv.xlsx",
        None,
    )
    assert document.preliminary_remarks == ["Allgemeine Vorbemerkung zum ganzen LV"]
    by_id = {node.id: node for node in document.nodes}
    assert by_id["01"].preliminary_remarks == [
        "Vorbemerkung\nzweite Zeile",
        "Hinweis nur im Langtext",
    ]
    assert by_id["02"].preliminary_remarks == []
    assert len(document.items) == 2


def test_parse_item_without_quantity_stays_an_item_and_r01_fires():
    document = parse_excel(
        lv(
            [
                ["01", "Titel"],
                ["01.0010", "Ohne Menge", None, None, "m"],
                ["01.0020", "Mit", None, 2, "m"],
            ]
        ),
        "lv.xlsx",
        None,
    )
    assert [i.oz for i in document.items] == ["01.0010", "01.0020"]
    assert document.items[0].quantity is None
    findings = run_rules(document, {"R01"})
    assert [f.item_numbers for f in findings] == [["01.0010"]]


def test_parse_priced_sheet_gets_the_total_of_the_counted_items():
    document = parse_excel(
        lv(
            [
                ["01", "Titel"],
                ["01.0010", "A", None, 2, "m", "10,00", "20,00"],
                ["01.0020", "B", None, 1, "m", "5,50", "5,50"],
                ["01.0030", "Bedarf", None, 1, "m", "100", "100", "Bedarfsposition"],
            ]
        ),
        "lv.xlsx",
        None,
    )
    log = document.import_log
    assert log.total_status == "priced" and log.total_amount == Decimal("25.50")
    assert document.items[0].unit_price == Decimal("10.00")


def test_parse_unpriced_sheet_never_turns_empty_prices_into_zero():
    document = parse_excel(
        lv(
            [
                ["01", "Titel"],
                ["01.0010", "A", None, 2, "m"],
                ["01.0020", "B", None, 1, "m", None, ""],
            ]
        ),
        "lv.xlsx",
        None,
    )
    assert all(item.unit_price is None and item.total_price is None for item in document.items)
    assert all(item.unit_price_text is None for item in document.items)
    assert document.import_log.total_status == "unpriced"
    assert document.import_log.total_amount is None


def test_parse_an_explicit_zero_price_is_kept_as_zero():
    document = parse_excel(
        lv([["01", "Titel"], ["01.0010", "A", None, 2, "m", 0, 0]]), "lv.xlsx", None
    )
    assert document.items[0].unit_price == Decimal("0")
    assert document.import_log.total_amount == Decimal("0")
    assert document.import_log.total_status == "priced"


def test_parse_marks_bedarfs_and_wahlpositionen():
    document = parse_excel(
        lv(
            [
                ["01", "Titel"],
                ["01.0010", "Bedarf", None, 1, "h", None, None, "Bedarfsposition"],
                ["01.0020", "Eventual", None, 1, "h", None, None, "Eventualposition"],
                ["01.0030", "Wahl", None, 1, "h", None, None, "Wahlposition"],
                ["01.0040", "Alternativ", None, 1, "h", None, None, "Alternativposition"],
                ["01.0050", "Normal", None, 1, "h", None, None, "Normalposition"],
            ]
        ),
        "lv.xlsx",
        None,
    )
    kinds = [(i.item_type, i.in_total) for i in document.items]
    assert kinds == [
        (ItemType.CONTINGENCY, False),
        (ItemType.CONTINGENCY, False),
        (ItemType.ALTERNATIVE, True),
        (ItemType.ALTERNATIVE, True),
        (ItemType.NORMAL, True),
    ]


def test_parse_invalid_number_is_listed_with_its_row_and_the_other_items_stay():
    document = parse_excel(
        lv(
            [
                ["01", "Titel"],
                ["01.0010", "A", None, "ca. 5", "m"],
                ["01.0020", "B", None, 2, "m"],
                ["01.0030", "C", None, 3, "m", "n. n.", None],
            ]
        ),
        "lv.xlsx",
        None,
    )
    assert [i.oz for i in document.items] == ["01.0010", "01.0020", "01.0030"]
    assert document.items[0].quantity is None and document.items[0].quantity_text == "ca. 5"
    assert document.items[1].quantity == Decimal("2")
    issues = document.import_log.unreadable
    assert [(issue.line, issue.item_number) for issue in issues] == [(3, "01.0010"), (5, "01.0030")]
    assert "Menge" in issues[0].message and "ca. 5" in issues[0].message
    assert "Einheitspreis" in issues[1].message


def test_parse_ambiguous_thousands_number_is_read_and_reported_as_warning():
    document = parse_excel(
        lv([["01", "Titel"], ["01.0010", "A", None, "1.234", "m"]]), "lv.xlsx", None
    )
    assert document.items[0].quantity == Decimal("1234")
    assert document.import_log.unreadable == []
    (warning,) = document.import_log.warnings
    assert warning.line == 3 and warning.item_number == "01.0010"
    assert "„1.234“" in warning.message and "1234" in warning.message


def test_parse_manual_mapping_can_swap_kurztext_and_langtext():
    data = lv([["01", "Titel"], ["01.0010", "Kurz", "Lang", 1, "m"]])
    detected = parse_excel(data, "lv.xlsx", None).excel_mapping
    assert detected is not None
    swapped = detected.model_copy(
        update={
            "columns": {
                **detected.columns,
                ExcelField.SHORT_TEXT: detected.columns[ExcelField.LONG_TEXT],
                ExcelField.LONG_TEXT: detected.columns[ExcelField.SHORT_TEXT],
            }
        }
    )
    document = parse_excel(data, "lv.xlsx", swapped)
    assert (document.items[0].short_text, document.items[0].long_text) == ("Lang", "Kurz")
    assert document.excel_mapping == swapped


def test_parse_manual_mapping_works_without_any_header_text():
    data = make_xlsx({"Daten": [["a", "b", "c"], ["01", "Titel", None], ["01.0010", "Pos", 4]]})
    mapping = ExcelMapping(
        sheet="Daten",
        header_row=1,
        columns={ExcelField.OZ: 0, ExcelField.SHORT_TEXT: 1, ExcelField.QUANTITY: 2},
    )
    document = parse_excel(data, "x.xlsx", mapping)
    assert [i.oz for i in document.items] == ["01.0010"]
    assert document.items[0].quantity == Decimal("4")


def test_parse_mapping_without_short_text_raises_a_german_error():
    data = lv([["01", "Titel"], ["01.0010", "Pos"]])
    mapping = ExcelMapping(sheet="LV", header_row=1, columns={ExcelField.OZ: 0})
    with pytest.raises(ImportError_, match="Kurztext"):
        parse_excel(data, "lv.xlsx", mapping)


def test_parse_mapping_with_unknown_sheet_or_column_raises_a_german_error():
    data = lv([["01", "Titel"], ["01.0010", "Pos"]])
    columns = {ExcelField.OZ: 0, ExcelField.SHORT_TEXT: 1}
    with pytest.raises(ImportError_, match="Tabellenblatt „Nope“ wurde nicht gefunden"):
        parse_excel(data, "lv.xlsx", ExcelMapping(sheet="Nope", header_row=1, columns=columns))
    with pytest.raises(ImportError_, match="Spalte ZZ"):
        parse_excel(
            data,
            "lv.xlsx",
            ExcelMapping(sheet="LV", header_row=1, columns={**columns, ExcelField.UNIT: 701}),
        )


def test_parse_without_recognizable_headers_asks_for_a_manual_mapping():
    data = make_xlsx({"LV": [["a", "b"], ["1", "2"]]})
    with pytest.raises(ImportError_) as caught:
        parse_excel(data, "lv.xlsx", None)
    assert caught.value.message_de == (
        "Die Spalten für Ordnungszahl (OZ) und Kurztext wurden nicht erkannt. "
        "Bitte die Spaltenzuordnung manuell festlegen."
    )


def test_parse_corrupt_file_raises_import_error():
    with pytest.raises(ImportError_, match="keine lesbare Excel-Datei"):
        parse_excel(b"kein excel" * 20, "kaputt.xlsx", None)


def test_parse_one_failing_row_is_recorded_and_the_import_continues(monkeypatch):
    original = excel_module._ImportState.add_item

    def failing(self, row, *args, **kwargs):
        if row.oz == "01.0020":
            raise RuntimeError("GEHEIMER LV-INHALT")
        return original(self, row, *args, **kwargs)

    monkeypatch.setattr(excel_module._ImportState, "add_item", failing)
    document = parse_excel(
        lv(
            [
                ["01", "Titel"],
                ["01.0010", "A", None, 1, "m"],
                ["01.0020", "B", None, 1, "m"],
                ["01.0030", "C", None, 1, "m"],
            ]
        ),
        "lv.xlsx",
        None,
    )
    assert [i.oz for i in document.items] == ["01.0010", "01.0030"]
    (issue,) = document.import_log.unreadable
    assert issue.line == 4 and issue.item_number == "01.0020"
    assert "GEHEIMER" not in issue.message and "Zeile 4" in issue.message


def test_parse_rows_without_oz_but_with_numbers_are_skipped_with_a_warning():
    document = parse_excel(
        lv(
            [
                ["01", "Titel"],
                ["01.0010", "A", None, 1, "m", "5", "5"],
                [None, "Summe Titel 01", None, None, None, None, "5"],
                [None, None, None, None, None, None, "5"],
                [None, None, None, None, None, None, None],
                [None, None, None, None, "m"],
            ]
        ),
        "lv.xlsx",
        None,
    )
    assert len(document.items) == 1
    assert document.nodes[0].preliminary_remarks == []
    assert [w.line for w in document.import_log.warnings] == [4, 5]
    assert "Zeile 4" in document.import_log.warnings[0].message


def test_parse_title_row_with_a_total_keeps_it_as_the_title_total():
    document = parse_excel(
        lv(
            [
                ["01", "Titel", None, None, None, None, "25,5"],
                ["01.0010", "A", None, 1, "m", "25,5", "25,5"],
            ]
        ),
        "lv.xlsx",
        None,
    )
    assert document.nodes[0].total_price == Decimal("25.5")
    assert document.import_log.total_amount == Decimal("25.5")
    assert run_rules(document, {"R04"}) == []


def test_parse_repeated_numbers_get_unique_ids():
    document = parse_excel(
        lv(
            [
                ["01", "Titel"],
                ["01.0010", "A", None, 1, "m"],
                ["01.0010", "B", None, 1, "m"],
                ["01", "Zweiter Titel"],
                ["01.0020", "C", None, 1, "m"],
            ]
        ),
        "lv.xlsx",
        None,
    )
    assert [i.id for i in document.items] == ["01.0010", "01.0010#2", "01.0020"]
    assert [n.id for n in document.nodes] == ["01", "01#2"]
    assert document.items[2].node_id == "01#2"


def test_parse_items_before_any_title_have_no_node():
    document = parse_excel(lv([["0010", "Lose Position", None, 1, "St"]]), "lv.xlsx", None)
    assert document.nodes == [] and document.items[0].node_id is None


def test_parse_short_text_falls_back_to_the_first_line_of_the_long_text():
    document = parse_excel(
        lv([["01", "Titel"], ["01.0010", None, "Erste Zeile\nZweite Zeile", 1, "m"]]),
        "lv.xlsx",
        None,
    )
    item = document.items[0]
    assert item.short_text == "Erste Zeile" and item.long_text == "Erste Zeile\nZweite Zeile"


def test_parse_numeric_oz_cells_are_read_as_text():
    document = parse_excel(lv([[1, "a"], [2.0, "b"]], header=["Pos", "Text"]), "lv.xlsx", None)
    assert [item.oz for item in document.items] == ["1", "2"]


def test_parse_formula_without_cached_value_stays_unknown_and_is_reported():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "LV"
    sheet.append(FULL_HEADER)
    sheet.append(["01", "Titel"])
    sheet.append(["01.0010", "A", None, 2, "m", 10, "=D3*F3"])
    sheet.append(["01.0020", "B", None, "=1+1", "m"])
    buffer = BytesIO()
    workbook.save(buffer)  # openpyxl stores no cached value for formulas
    document = parse_excel(buffer.getvalue(), "f.xlsx", None)
    first, second = document.items
    assert first.total_price is None and second.quantity is None
    messages = [w.message for w in document.import_log.warnings]
    assert len(messages) == 2 and all("Formel" in m for m in messages)
    assert any("Gesamtpreis" in m for m in messages) and any("Menge" in m for m in messages)
    assert document.import_log.unreadable == []


def formula_workbook(rows: list[list[object]], header: list[object] | None = None) -> bytes:
    """Workbook with formulas and no stored values (openpyxl writes none)."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "LV"
    sheet.append(list(header or FULL_HEADER))
    for row in rows:
        sheet.append(row)
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_parse_a_failing_formula_check_does_not_stop_the_import(monkeypatch):
    def broken(*args, **kwargs):
        raise ImportError_("zweiter Lesevorgang fehlgeschlagen")

    monkeypatch.setattr(excel_module, "_formula_warnings", broken)
    data = formula_workbook([["01", "Titel"], ["01.0010", "A", None, "=1+1", "m"]])
    document = parse_excel(data, "lv.xlsx", None)
    assert [item.oz for item in document.items] == ["01.0010"]
    assert document.import_log.unreadable == []


class CountingLoader:
    """Counts how often a workbook is opened through `excel.load_workbook`."""

    def __init__(self, monkeypatch):
        self.calls = 0
        original = excel_module.load_workbook

        def counting(*args, **kwargs):
            self.calls += 1
            return original(*args, **kwargs)

        monkeypatch.setattr(excel_module, "load_workbook", counting)


def test_unpriced_sheet_without_formulas_is_opened_once(monkeypatch):
    loader = CountingLoader(monkeypatch)
    rows = [["01", "Titel"], ["01.0010", "A", None, 1, "m"], ["01.0020", "B", None, 2, "m"]]
    document = parse_excel(lv(rows), "lv.xlsx", None)  # EP and GP columns are empty
    assert len(document.items) == 2
    assert document.import_log.warnings == []
    assert loader.calls == 1


def test_sheet_with_formulas_is_opened_a_second_time_for_the_formula_check(monkeypatch):
    loader = CountingLoader(monkeypatch)
    data = formula_workbook([["01", "Titel"], ["01.0010", "A", None, "=1+1", "m"]])
    document = parse_excel(data, "lv.xlsx", None)
    assert loader.calls == 2
    assert any("Formel" in w.message for w in document.import_log.warnings)


def test_fully_filled_sheet_is_opened_once_even_with_formulas_elsewhere(monkeypatch):
    # No empty numeric cell: nothing can hide a formula without value, so no second read.
    loader = CountingLoader(monkeypatch)
    data = formula_workbook([["01.0010", "A", None, 2, "m", 5, 10, "=D2*F2"]])
    document = parse_excel(data, "lv.xlsx", None)
    assert len(document.items) == 1
    assert loader.calls == 1


def test_has_formulas_detects_formula_elements_only():
    assert excel_module._has_formulas(formula_workbook([["01", "T"], ["01.1", "A", None, "=1+1"]]))
    assert not excel_module._has_formulas(lv([["01", "Titel"], ["01.0010", "1+1 als Text", None, 3]]))
    # A text that merely looks like markup is escaped in the XML and is no formula.
    assert not excel_module._has_formulas(lv([["01", "<f>x</f>"], ["01.0010", "<f t='x'>"]]))
    # Unreadable input: cannot tell, so the full check decides (it handles the error itself).
    assert excel_module._has_formulas(b"kein zip")


def test_formula_check_reads_only_the_mapped_numeric_columns_and_names_the_right_rows():
    # Only EP (F) and GP (G) are mapped as numbers; formulas in Menge (D) must not be reported.
    columns = {
        ExcelField.OZ: 0,
        ExcelField.SHORT_TEXT: 1,
        ExcelField.UNIT_PRICE: 5,
        ExcelField.TOTAL_PRICE: 6,
    }
    data = formula_workbook(
        [
            ["01", "Titel"],
            ["01.0010", "A", None, "=1+1", "m", None, "=D3*F3"],
            ["01.0020", "B", None, "=2+2", "m", "=3+3", 7],
        ]
    )
    mapping = ExcelMapping(sheet="LV", header_row=1, columns=columns)
    document = parse_excel(data, "lv.xlsx", mapping)
    warnings = {w.line: w.message for w in document.import_log.warnings}
    assert set(warnings) == {3, 4}
    assert "Gesamtpreis (GP)" in warnings[3] and "zuerst in Zeile 3" in warnings[3]
    assert "Einheitspreis (EP)" in warnings[4] and "zuerst in Zeile 4" in warnings[4]
    assert not any("Menge" in message for message in warnings.values())


def test_parse_cuts_sheets_above_the_row_limit_and_says_so(monkeypatch):
    monkeypatch.setattr(excel_module, "MAX_ROWS", 4)
    rows = [["01", "Titel"], *[[f"01.{n:04d}", "x", None, 1, "m"] for n in range(1, 10)]]
    document = parse_excel(lv(rows), "lv.xlsx", None)
    assert len(document.items) == 2
    assert any("4" in w.message and "Zeilen" in w.message for w in document.import_log.warnings)


def test_parse_sheet_without_positions_warns_instead_of_failing():
    document = parse_excel(
        lv([]),
        "lv.xlsx",
        ExcelMapping(
            sheet="LV", header_row=1, columns={ExcelField.OZ: 0, ExcelField.SHORT_TEXT: 1}
        ),
    )
    assert document.items == [] and document.nodes == []
    assert any("keine Positionen" in w.message for w in document.import_log.warnings)


# --- gap closure: OZ keys, items without a title, numeric OZ cells, trailing titles -----------------


def warning_messages(document: BoQDocument) -> list[str]:
    return [warning.message for warning in document.import_log.warnings]


def test_parse_matches_titles_and_items_whose_leading_zeros_differ():
    document = parse_excel(
        lv(
            [
                ["1", "Erdarbeiten"],
                ["01.0010", "Aushub", None, 3, "m3"],
                ["01.0020", "Verfüllen", None, 4, "m3"],
            ]
        ),
        "lv.xlsx",
        None,
    )
    assert [node.id for node in document.nodes] == ["1"]
    assert [item.node_id for item in document.items] == ["1", "1"]
    # The displayed numbers keep the original text.
    assert [item.oz for item in document.items] == ["01.0010", "01.0020"]
    assert not any("ohne zugehörigen Titel" in message for message in warning_messages(document))


def test_parse_matches_subtitles_with_different_leading_zeros_and_letter_case():
    document = parse_excel(
        lv(
            [
                ["A", "Titel A"],
                ["a.01", "Untertitel"],
                ["A.1.0010", "Position", None, 1, "m"],
            ]
        ),
        "lv.xlsx",
        None,
    )
    by_id = {node.id: node for node in document.nodes}
    assert by_id["a.01"].parent_id == "A"
    assert document.items[0].node_id == "a.01"


def test_parse_warns_once_about_items_without_a_matching_title():
    document = parse_excel(
        lv(
            [
                ["01", "Erdarbeiten"],
                ["01.0010", "Aushub", None, 3, "m3"],
                ["9.0010", "Streuner", None, 1, "St"],
                ["9.0020", "Noch einer", None, 1, "St"],
            ]
        ),
        "lv.xlsx",
        None,
    )
    assert [item.node_id for item in document.items] == ["01", None, None]
    matching = [m for m in warning_messages(document) if "ohne zugehörigen Titel" in m]
    assert matching == [
        "Positionen ohne zugehörigen Titel: 2 (zuerst OZ 9.0010, Zeile 4). "
        "Bitte die Ordnungszahlen prüfen."
    ]
    (warning,) = [w for w in document.import_log.warnings if "ohne zugehörigen Titel" in w.message]
    assert warning.line == 4


def test_parse_warns_about_a_single_stray_item_with_the_exact_message():
    document = parse_excel(
        lv([["01", "Erdarbeiten"], ["01.0010", "Aushub", None, 3, "m3"], ["9.0010", "X", None, 1, "St"]]),
        "lv.xlsx",
        None,
    )
    assert (
        "Positionen ohne zugehörigen Titel: 1 (zuerst OZ 9.0010, Zeile 4). "
        "Bitte die Ordnungszahlen prüfen."
    ) in warning_messages(document)


def test_parse_flat_sheet_without_any_title_gives_no_title_warning():
    document = parse_excel(
        lv([["0010", "Lose Position", None, 1, "St"], ["0020", "Noch eine", None, 2, "St"]]),
        "lv.xlsx",
        None,
    )
    assert document.nodes == []
    assert not any("Titel" in message for message in warning_messages(document))


def test_parse_numeric_oz_cells_that_lose_digits_give_one_aggregated_warning():
    document = parse_excel(
        lv([[1.1, "a", None, 1, "m"], [2, "b", None, 1, "m"], [3.2, "c", None, 1, "m"]],
           header=["Pos", "Text", "Langtext", "Menge", "Einheit"]),
        "lv.xlsx",
        None,
    )
    messages = [m for m in warning_messages(document) if "als Zahl gespeichert" in m]
    assert messages == [
        "2 Ordnungszahl(en) sind in Excel als Zahl gespeichert (zuerst Zeile 2). "
        "Nachkommanullen können dabei verloren gehen (z. B. 1.10 → 1.1). "
        "Bitte die OZ-Spalte als Text formatieren und erneut importieren."
    ]


def test_parse_single_numeric_oz_warns_with_its_row():
    document = parse_excel(
        lv([[1.1, "a", None, 1, "m"], [2, "b", None, 1, "m"]],
           header=["Pos", "Text", "Langtext", "Menge", "Einheit"]),
        "lv.xlsx",
        None,
    )
    messages = [m for m in warning_messages(document) if "als Zahl gespeichert" in m]
    assert len(messages) == 1 and messages[0].startswith("1 Ordnungszahl(en) sind in Excel als")
    assert "(zuerst Zeile 2)" in messages[0]


def test_parse_text_and_whole_number_oz_cells_give_no_numeric_warning():
    document = parse_excel(
        lv([["1.10", "a", None, 1, "m"], [2, "b", None, 1, "m"], [3.0, "c", None, 1, "m"],
            [True, "d", None, 1, "m"]],
           header=["Pos", "Text", "Langtext", "Menge", "Einheit"]),
        "lv.xlsx",
        None,
    )
    assert not any("als Zahl gespeichert" in m for m in warning_messages(document))


def test_parse_numeric_oz_warning_ignores_blank_rows_and_header_rows():
    document = parse_excel(
        make_xlsx({"LV": [[1.5, "Kopf"], ["Pos", "Text", "Menge"], [None, None, None],
                          ["01.0010", "A", 1]]}),
        "lv.xlsx",
        ExcelMapping(
            sheet="LV",
            header_row=2,
            columns={ExcelField.OZ: 0, ExcelField.SHORT_TEXT: 1, ExcelField.QUANTITY: 2},
        ),
    )
    assert not any("als Zahl gespeichert" in m for m in warning_messages(document))


def test_parse_trailing_title_without_numbers_becomes_a_title_with_a_warning():
    document = parse_excel(
        lv(
            [
                ["01", "Erdarbeiten"],
                ["01.0010", "Aushub", None, 5, "m"],
                ["02", "Außenanlagen"],
            ]
        ),
        "lv.xlsx",
        None,
    )
    assert [node.id for node in document.nodes] == ["01", "02"]
    assert [item.oz for item in document.items] == ["01.0010"]
    assert document.import_log.item_count == 1
    assert "Titel 02 enthält keine Positionen." in warning_messages(document)
    (warning,) = [w for w in document.import_log.warnings if "enthält keine Positionen" in w.message]
    assert warning.line == 4


def test_parse_title_followed_only_by_note_rows_keeps_the_notes_as_remarks():
    document = parse_excel(
        lv(
            [
                ["01", "Erdarbeiten"],
                ["01.0010", "Aushub", None, 5, "m"],
                ["02", "Außenanlagen"],
                [None, "Vorbemerkung zu Außenanlagen"],
                [None, None, "Weitere Hinweise im Langtext"],
            ]
        ),
        "lv.xlsx",
        None,
    )
    by_id = {node.id: node for node in document.nodes}
    assert by_id["02"].preliminary_remarks == [
        "Vorbemerkung zu Außenanlagen",
        "Weitere Hinweise im Langtext",
    ]
    assert [item.oz for item in document.items] == ["01.0010"]
    assert by_id["01"].preliminary_remarks == []


def test_parse_item_with_only_a_short_text_at_item_depth_stays_an_item_and_r01_fires():
    document = parse_excel(
        lv(
            [
                ["01", "Erdarbeiten"],
                ["01.0010", "Aushub", None, 5, "m"],
                ["01.0020", "Nur Kurztext"],
            ]
        ),
        "lv.xlsx",
        None,
    )
    assert [item.oz for item in document.items] == ["01.0010", "01.0020"]
    assert not any("enthält keine Positionen" in m for m in warning_messages(document))
    assert ("R01", ("01.0020",)) in finding_keys(document)


def test_parse_row_with_a_unit_or_price_is_never_turned_into_a_title():
    for extra in ([None, "m"], [None, None, 5], [None, None, None, 12]):
        document = parse_excel(
            lv(
                [
                    ["01", "Erdarbeiten"],
                    ["01.0010", "Aushub", None, 5, "m"],
                    ["02", "Lose Position mit Angaben", None, *extra],
                ]
            ),
            "lv.xlsx",
            None,
        )
        assert [item.oz for item in document.items] == ["01.0010", "02"], extra


def test_parse_sheet_without_any_quantity_or_unit_skips_the_trailing_title_rule():
    document = parse_excel(
        lv([["01", "Titel"], ["01.0010", "Nur Text"], ["02", "Noch ein Text"]]),
        "lv.xlsx",
        None,
    )
    assert [item.oz for item in document.items] == ["01.0010", "02"]
    assert not any("enthält keine Positionen" in m for m in warning_messages(document))


# --- T7: equivalence with the XML import on the real files, and runtime ---------------------------

EXPECTED_EXPORT_COLUMNS = {
    ExcelField.OZ: 0,
    ExcelField.SHORT_TEXT: 1,
    ExcelField.LONG_TEXT: 2,
    ExcelField.QUANTITY: 3,
    ExcelField.UNIT: 4,
    ExcelField.UNIT_PRICE: 5,
    ExcelField.TOTAL_PRICE: 6,
    ExcelField.ITEM_TYPE: 7,
}


def squash(text: str) -> str:
    return " ".join(text.split())


def finding_keys(document: BoQDocument) -> set[tuple[str, tuple[str, ...]]]:
    return {(f.check_id, tuple(f.item_numbers)) for f in run_rules(document)}


@pytest.mark.parametrize("name", REAL_XML_FILES)
def test_excel_export_of_a_real_x83_is_detected_completely(name, real_documents):
    # The Excel workbook is derived from the real file in memory only; nothing is written to disk.
    data = make_xlsx({"LV": document_rows(real_documents[name], preamble=True)})
    preview = preview_excel(data, "export.xlsx")
    assert preview.detected is True and preview.missing_required == []
    assert preview.mapping.sheet == "LV"
    assert preview.mapping.header_row == HEADER_ROW_WITH_PREAMBLE
    assert preview.mapping.columns == EXPECTED_EXPORT_COLUMNS


@pytest.mark.parametrize("name", REAL_XML_FILES)
def test_excel_import_equals_the_xml_import_on_the_real_files(name, real_documents):
    xml = real_documents[name]
    data = make_xlsx({"LV": document_rows(xml, preamble=True)})
    excel = parse_excel(data, "export.xlsx", None)

    assert len(excel.items) == len(xml.items)
    assert [
        (i.oz, i.short_text, i.quantity, i.unit, i.item_type, i.in_total) for i in excel.items
    ] == [(i.oz, i.short_text, i.quantity, i.unit, i.item_type, i.in_total) for i in xml.items]
    # Excluded by the format, not by the importer: a cell holds at most 32,767 characters, so the
    # text of the one item with a longer Langtext (SAS file) is compared up to that limit.
    assert [squash(i.long_text) for i in excel.items] == [
        squash(i.long_text[:EXCEL_CELL_LIMIT]) for i in xml.items
    ]
    assert [i.node_id for i in excel.items] == [i.node_id for i in xml.items]
    assert [(n.id, n.parent_id, n.kind, n.name) for n in excel.nodes] == [
        (n.id, n.parent_id, n.kind, n.name) for n in xml.nodes
    ]
    assert [squash(r) for r in excel.preliminary_remarks] == [
        squash(r[:EXCEL_CELL_LIMIT]) for r in xml.preliminary_remarks
    ]
    assert [[squash(r) for r in n.preliminary_remarks] for n in excel.nodes] == [
        [squash(r[:EXCEL_CELL_LIMIT]) for r in n.preliminary_remarks] for n in xml.nodes
    ]
    assert excel.import_log.total_status == "unpriced" and excel.import_log.total_amount is None
    assert all(i.unit_price is None and i.total_price is None for i in excel.items)
    assert (excel.import_log.title_count, excel.import_log.item_count) == (
        xml.import_log.title_count,
        xml.import_log.item_count,
    )
    assert excel.import_log.unreadable == []
    assert finding_keys(excel) == finding_keys(xml)


def test_excel_import_of_the_real_files_differs_only_in_the_documented_fields(real_documents):
    # Documented exclusions of the equivalence: `Item.lump_sum` has no Excel column (only R10 reads
    # it, and R10 needs a fully priced BoQ), `source_*` points to sheet and row instead of the XML
    # element, and cell texts are limited to 32,767 characters.
    xml = real_documents[REAL_XML_FILES[0]]
    rows = document_rows(xml)
    excel = parse_excel(make_xlsx({"LV": rows}), "export.xlsx", None)
    assert any(i.lump_sum for i in xml.items) and not any(i.lump_sum for i in excel.items)
    first_item_row = 1 + next(n for n, row in enumerate(rows) if row and row[0] == xml.items[0].oz)
    assert excel.items[0].source_id == f"LV!{first_item_row}"
    assert excel.items[0].source_line == first_item_row


def synthetic_workbook(titles: int, items_per_title: int) -> bytes:
    rows: list[list[object]] = [list(FULL_HEADER)]
    for title in range(1, titles + 1):
        rows.append([f"{title:02d}", f"Titel {title}"])
        for number in range(1, items_per_title + 1):
            rows.append(
                [
                    f"{title:02d}.{number:04d}",
                    f"Position {title}-{number}",
                    "Langtext der Position " * 3,
                    number % 17 + 1,
                    "m",
                ]
            )
    return make_xlsx({"LV": rows})


def test_two_thousand_items_are_imported_and_checked_in_under_five_seconds():
    data = synthetic_workbook(20, 100)  # SYNTHETIC load fixture: 20 titles x 100 items
    started = time.perf_counter()
    document = parse_excel(data, "last.xlsx", None)
    findings = run_rules(document)
    elapsed = time.perf_counter() - started
    assert len(document.items) == 2000 and len(document.nodes) == 20
    assert isinstance(findings, list)
    assert elapsed < 5, f"Import und Regeln dauerten {elapsed:.2f} s"
