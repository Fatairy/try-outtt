"""PDF import into the common data model, on SYNTHETIC PDFs built in code (pdf_builders.py)."""

import io
import logging
from decimal import Decimal

import pdfplumber
import pytest
from pdf_builders import build_partly_textless_pdf, build_pdf
from pdfplumber.page import Page

from app.importers import ImportError_, parse_pdf
from app.importers.common import single_line
from app.schemas import ItemType, NodeKind

UNCERTAIN_WARNING = (
    "PDF-Import: Die Struktur wurde regelbasiert aus der Textebene erkannt und ist unsicher. "
    "Bitte Positionen, Mengen und Preise mit dem Original abgleichen."
)

LAYOUT_A = [
    [
        "01 Erdarbeiten",
        "01.0001 Bodenaustausch innerhalb Rohrgraben",
        "Boden lösen, laden und fördern.",
        "Einschließlich Verdichtung.",
        "35 m3 .................... ....................",
        "01.0002 Rohr DN 100 liefern und verlegen",
        "120 m .... ....",
        "01.0003 Baustelleneinrichtung",
        "1 psch .... ....",
    ]
]


def parse(pages, name="synthetic.pdf"):
    return parse_pdf(build_pdf(pages), name)


# ---------------------------------------------------------------- layout A


def test_layout_a_gives_items_a_titled_node_and_unknown_prices():
    document = parse(LAYOUT_A)
    assert document.source_format == "pdf"
    assert document.exchange_phase is None
    assert document.missing_fields == []
    assert [item.oz for item in document.items] == ["01.0001", "01.0002", "01.0003"]
    assert [(item.quantity, item.unit) for item in document.items] == [
        (Decimal("35"), "m3"),
        (Decimal("120"), "m"),
        (Decimal("1"), "psch"),
    ]
    first = document.items[0]
    assert first.short_text == "Bodenaustausch innerhalb Rohrgraben"
    assert first.long_text == "Boden lösen, laden und fördern.\nEinschließlich Verdichtung."
    assert first.quantity_text == "35" and first.unit_text == "m3"
    # A blank price column is unknown, never zero.
    assert all(item.unit_price is None and item.total_price is None for item in document.items)
    assert all(item.unit_price_text is None for item in document.items)
    assert document.import_log.total_status == "unpriced"
    assert document.import_log.total_amount is None
    assert document.import_log.item_count == 3
    assert document.import_log.title_count == 1
    (node,) = document.nodes
    assert (node.kind, node.name, node.parent_id) == (NodeKind.TITLE, "Erdarbeiten", None)
    assert {item.node_id for item in document.items} == {node.id}
    assert [item.lump_sum for item in document.items] == [False, False, True]


def test_layout_a_bare_and_glued_quantity_lines():
    document = parse(
        [
            [
                "1.1.1 Aushub",
                "1.140,000 m3",
                "1.1.2 Wurzelbehandlung",
                "20,000 St",
                "1.1.3 Baustelle einrichten",
                "1psch GP ............................",
                "1.1.4 Rohrleitung",
                "200St EP.......................... GP ............................",
            ]
        ]
    )
    assert [(i.oz, i.quantity, i.unit) for i in document.items] == [
        ("1.1.1", Decimal("1140.000"), "m3"),
        ("1.1.2", Decimal("20.000"), "St"),
        ("1.1.3", Decimal("1"), "psch"),
        ("1.1.4", Decimal("200"), "St"),
    ]
    assert all(item.unit_price is None for item in document.items)


def test_a_priced_quantity_line_keeps_both_prices_and_the_total_is_summed_in_code():
    document = parse(
        [
            [
                "1.1.1 Sanitärcontainer",
                "1,000 St 26.000,000 26.000,00",
                "1.1.2 Heizung warten",
                "28,000 Wo 0,200 5,60",
            ]
        ]
    )
    first, second = document.items
    assert (first.unit_price, first.total_price) == (Decimal("26000.000"), Decimal("26000.00"))
    assert (first.unit_price_text, first.total_price_text) == ("26.000,000", "26.000,00")
    assert document.import_log.total_status == "priced"
    assert document.import_log.total_amount == Decimal("26005.60")
    assert second.total_price == Decimal("5.60")


def test_nur_einheitspreis_is_not_in_the_total_and_has_no_total_price():
    document = parse(
        [
            [
                "1.1.1 Bagger",
                "10,000 St 100,00 1.000,00",
                "1.1.2 Zulage Fels",
                "3.300,000 m . ........ N ur Einh. - Pr .",
            ]
        ]
    )
    normal, only_unit_price = document.items
    assert normal.in_total is True
    assert only_unit_price.in_total is False
    assert only_unit_price.total_price is None
    assert only_unit_price.quantity == Decimal("3300.000")
    # Without a type marker it stays a normal item; the total counts only what is in the total.
    assert only_unit_price.item_type is ItemType.NORMAL
    assert document.import_log.total_amount == Decimal("1000.00")
    assert document.import_log.total_status == "priced"


def test_an_explicit_marker_in_the_item_lines_sets_the_item_type():
    document = parse(
        [
            [
                "1.1.1 Pumpe",
                "*** Wahlposition",
                "1 St .... ....",
                "1.1.2 Schacht",
                "Bedarfsposition nach Anordnung",
                "2 St .... ....",
                "1.1.3 Rohr",
                "Die Wahlposition entfällt nicht.",
                "3 St .... ....",
            ]
        ]
    )
    assert [item.item_type for item in document.items] == [
        ItemType.ALTERNATIVE,
        ItemType.CONTINGENCY,
        ItemType.NORMAL,
    ]


# ---------------------------------------------------------------- layout B


def test_layout_b_combined_lines_with_kurztext_on_the_next_lines():
    document = parse(
        [
            [
                "Bereich 2. Rohrgraben",
                "Abschnitt 2.1. Rohrgraben",
                "Hinweistext",
                "2.1.10 3.200,000 m 1,50 4.800,00",
                "Wiederherstellen Wiesen- und Schotterwege",
                "2.1.20 3.600,000 m² 0,05 180,00",
                "Geotextil liefern und verlegen",
                "Breite 12 m",
            ]
        ]
    )
    first, second = document.items
    assert (first.oz, first.quantity, first.unit) == ("2.1.10", Decimal("3200.000"), "m")
    assert (first.unit_price, first.total_price) == (Decimal("1.50"), Decimal("4800.00"))
    assert first.short_text == "Wiederherstellen Wiesen- und Schotterwege"
    assert first.long_text == ""
    assert second.unit == "m²"
    assert (second.short_text, second.long_text) == ("Geotextil liefern und verlegen", "Breite 12 m")
    assert document.import_log.total_status == "priced"
    assert document.import_log.total_amount == Decimal("4980.00")
    assert [(n.name, n.kind) for n in document.nodes] == [
        ("Rohrgraben", NodeKind.TITLE),
        ("Rohrgraben", NodeKind.SUBTITLE),
    ]
    assert document.nodes[1].parent_id == document.nodes[0].id
    assert {item.node_id for item in document.items} == {document.nodes[1].id}
    assert document.nodes[1].preliminary_remarks == ["Hinweistext"]


# ---------------------------------------------------------------- structure


def test_nested_titles_get_parents_and_the_innermost_title_owns_the_item():
    document = parse(
        [
            [
                "01 Tiefbau",
                "01.01 Erdarbeiten",
                "01.01.0001 Aushub",
                "10 m3 .... ....",
                "01.02 Rohrleitungen",
                "01.02.0001 Rohr",
                "5 m .... ....",
            ]
        ]
    )
    by_name = {node.name: node for node in document.nodes}
    assert by_name["Tiefbau"].kind is NodeKind.TITLE
    assert by_name["Erdarbeiten"].kind is NodeKind.SUBTITLE
    assert by_name["Erdarbeiten"].parent_id == by_name["Tiefbau"].id
    assert by_name["Rohrleitungen"].parent_id == by_name["Tiefbau"].id
    assert [item.node_id for item in document.items] == [
        by_name["Erdarbeiten"].id,
        by_name["Rohrleitungen"].id,
    ]


def test_a_vorbemerkung_after_the_title_line_lands_in_the_title_remarks():
    document = parse(
        [
            [
                "Allgemeine Vorbemerkung zum Leistungsverzeichnis",
                "01 Erdarbeiten",
                "Vorbemerkung: Alle Erdarbeiten nach DIN 18300.",
                "Der Bodenaushub ist abzufahren.",
                "01.0001 Aushub",
                "10 m3 .... ....",
                "Verkehrsregelungen",
                "01.0002 Rohr",
                "5 m .... ....",
            ]
        ]
    )
    assert document.preliminary_remarks == ["Allgemeine Vorbemerkung zum Leistungsverzeichnis"]
    (node,) = document.nodes
    assert node.preliminary_remarks == [
        "Vorbemerkung: Alle Erdarbeiten nach DIN 18300.\nDer Bodenaushub ist abzufahren.",
        "Verkehrsregelungen",
    ]
    # Free text between two items is never guessed into the next item.
    assert document.items[1].long_text == ""


def test_a_contract_clause_before_the_first_item_is_a_document_remark_without_a_warning():
    document = parse(
        [
            [
                "3.1 Das Angebot ist in deutscher Sprache abzufassen.",
                "Weitere Bedingungen.",
                "01.0001 Aushub",
                "10 m3 .... ....",
            ]
        ]
    )
    assert [item.oz for item in document.items] == ["01.0001"]
    assert document.preliminary_remarks == [
        "3.1 Das Angebot ist in deutscher Sprache abzufassen.\nWeitere Bedingungen."
    ]
    assert document.nodes == []
    messages = [issue.message for issue in document.import_log.warnings]
    assert not any("ohne Menge" in message for message in messages)


def test_a_block_without_quantity_after_the_first_item_is_reported_with_page_and_line():
    document = parse(
        [
            [
                "01.0001 Aushub",
                "10 m3 .... ....",
                "01.0002 Position ohne Mengenzeile",
                "Beschreibung.",
            ],
            ["01.0003 Rohr", "5 m .... ...."],
        ]
    )
    assert [item.oz for item in document.items] == ["01.0001", "01.0003"]
    (issue,) = [
        issue
        for issue in document.import_log.warnings
        if issue.message == "Abschnitt ohne Menge/Einheit, nicht als Position übernommen."
    ]
    assert (issue.page, issue.line, issue.item_number) == (1, 3, "01.0002")
    # The text is not lost: it is kept as a document remark.
    assert any("Position ohne Mengenzeile" in remark for remark in document.preliminary_remarks)


def test_items_without_a_title_give_one_counted_warning():
    document = parse([["1.0001 Aushub", "10 m3 .... ....", "1.0002 Rohr", "5 m .... ...."]])
    assert document.nodes == []
    assert [item.node_id for item in document.items] == [None, None]
    messages = [issue.message for issue in document.import_log.warnings]
    assert "2 Positionen ohne zugehörigen Titel." in messages


def test_a_duplicate_oz_gets_a_unique_id_and_a_warning():
    document = parse(
        [["01.0001 Aushub", "10 m3 .... ....", "01.0001 Aushub anders", "20 m3 .... ...."]]
    )
    assert [item.id for item in document.items] == ["pdf-01.0001", "pdf-01.0001#2"]
    assert [item.oz for item in document.items] == ["01.0001", "01.0001"]
    assert any(
        issue.item_number == "01.0001" and "mehrfach" in issue.message
        for issue in document.import_log.warnings
    )


def test_a_running_title_header_does_not_cut_an_item_across_a_page_break():
    document = parse(
        [
            ["01 Erdarbeiten", "01.0001 Aushub", "Langtext Anfang"],
            ["01 Erdarbeiten", "Langtext Ende", "10 m3 .... ....", "01.0002 Rohr", "5 m .... ...."],
        ]
    )
    assert [item.oz for item in document.items] == ["01.0001", "01.0002"]
    assert document.items[0].long_text == "Langtext Anfang\nLangtext Ende"
    assert document.items[0].quantity == Decimal("10")
    assert [node.name for node in document.nodes] == ["Erdarbeiten"]
    assert document.nodes[0].preliminary_remarks == []


def test_a_table_of_contents_entry_does_not_name_the_title():
    document = parse(
        [
            ["Inhaltsverzeichnis", "01 Titel Erdarbeiten 3", "02 Titel Rohrleitungen 6"],
            [
                "01 Erdarbeiten",
                "Vorbemerkung Erdarbeiten",
                "01.0001 Aushub",
                "10 m3 .... ....",
                "02 Rohrleitungen",
                "02.0001 Rohr",
                "5 m .... ....",
            ],
        ]
    )
    assert [node.name for node in document.nodes] == ["Erdarbeiten", "Rohrleitungen"]
    assert document.nodes[0].preliminary_remarks == ["Vorbemerkung Erdarbeiten"]
    assert document.nodes[0].source_page == 2


# ---------------------------------------------------------------- numbers inside the text


def test_text_lines_that_start_with_a_number_do_not_split_the_item():
    document = parse(
        [
            [
                "1.1.4 Anschluss herstellen",
                "28 Wochen Vorhaltedauer sind einzukalkulieren.",
                "1.4301 mit Gummieinlage.",
                "40 cm bis 70 cm",
                "3 St .... ....",
                "1.1.5 Bagger vorhalten",
                "400 V / max 63 Amp.",
                "10 Wochen",
                "2 St .... ....",
                "1.1.6 Rohr",
                "5 m .... ....",
            ]
        ]
    )
    assert [item.oz for item in document.items] == ["1.1.4", "1.1.5", "1.1.6"]
    assert document.items[0].long_text == (
        "28 Wochen Vorhaltedauer sind einzukalkulieren.\n1.4301 mit Gummieinlage.\n40 cm bis 70 cm"
    )
    assert document.items[1].long_text == "400 V / max 63 Amp.\n10 Wochen"
    assert [item.quantity for item in document.items] == [Decimal(3), Decimal(2), Decimal(5)]
    assert not any(
        issue.message == "Abschnitt ohne Menge/Einheit, nicht als Position übernommen."
        for issue in document.import_log.warnings
    )


def test_contract_clauses_with_the_same_numbers_do_not_name_the_titles():
    document = parse(
        [
            [
                "3.2 Für das Angebot sind die Vordrucke zu verwenden.",
                "Weitere Zeile der Bedingung.",
                "1 Mitteilung von Unklarheiten in den Vergabeunterlagen",
                "Enthalten die Unterlagen Unklarheiten, so ist zu melden.",
                "01 Erdarbeiten",
                "01.01 Bereich Aushub",
                "01.01.1 Aushub",
                "10 m3 .... ....",
                "01.01.2 Verfüllen",
                "5 m3 .... ....",
            ]
        ]
    )
    assert [node.name for node in document.nodes] == ["Erdarbeiten", "Bereich Aushub"]
    assert [node.kind for node in document.nodes] == [NodeKind.TITLE, NodeKind.SUBTITLE]
    assert [node.preliminary_remarks for node in document.nodes] == [[], []]
    # The clauses are kept as text of the document, not lost.
    (remark,) = document.preliminary_remarks
    assert "3.2 Für das Angebot" in remark and "1 Mitteilung von Unklarheiten" in remark


def test_a_numbering_that_restarts_in_a_second_section_is_kept():
    def section(suffix):
        lines = []
        for number in range(1, 6):
            lines += [f"1.1.{number} Position {suffix}{number}", f"{number} St .... ...."]
        return lines

    document = parse([section("A"), section("B")])
    assert len(document.items) == 10
    assert [item.id for item in document.items].count("pdf-1.1.1#2") == 1


def test_a_number_inside_the_item_text_that_is_a_prefix_of_the_next_oz_is_no_heading():
    document = parse(
        [
            [
                "2.1.210 Lehmschürzen einbauen",
                "20 St .... ....",
                "2.1.220 Beton abbrechen und entsorgen",
                "Abbruch Beton in Kleinmengen bis",
                "2 m³ inkl. Zerkleinerung und Trennung",
                "Entsorgungsvorgaben.",
                "1 m³ .... ....",
                "2.1.230 Krümmerbeton",
                "5 m3 .... ....",
            ]
        ]
    )
    assert [item.oz for item in document.items] == ["2.1.210", "2.1.220", "2.1.230"]
    assert document.nodes == []
    assert "2 m³ inkl. Zerkleinerung und Trennung" in document.items[1].long_text
    assert document.items[1].quantity == Decimal(1)


def test_a_heading_without_an_item_below_it_is_plain_text():
    document = parse(
        [["1.0001 Aushub", "10 m3 .... ....", "9 Ausblick auf spätere Arbeiten", "1.0002 Rohr", "5 m .... ...."]]
    )
    assert document.nodes == []
    assert [item.oz for item in document.items] == ["1.0001", "1.0002"]


# ---------------------------------------------------------------- unreadable lines


def test_relative_oz_lines_are_unreadable_with_page_and_line_and_do_not_break_items():
    document = parse(
        [
            ["01.0001 Aushub", "10 m3 .... ...."],
            [
                ".2 *** Wahlposition 1.1 zu 1.0",
                "Text des Layouts mit relativer Nummer",
                "3.300,000 m . ........ N ur Einh. - Pr .",
                "01.0002 Rohr",
                "5 m .... ....",
            ],
        ]
    )
    assert [item.oz for item in document.items] == ["01.0001", "01.0002"]
    (issue,) = document.import_log.unreadable
    assert (issue.page, issue.line) == (2, 1)
    assert "relative" in issue.message
    assert not any("Relative" in remark for remark in document.preliminary_remarks)


def test_a_pdf_that_is_mostly_relative_numbering_is_refused_with_a_clear_message():
    pages = [
        [
            "1. Fertigstellung der Schalung",
            "2. Einbringung der Bewehrung",
            "1 St .... ....",
            ".2 Modul verlegen",
            "3.300,000 m . ........ N ur Einh. - Pr .",
            ".3 Anbindeleitung",
            "2.000,000 m . ........ N ur Einh. - Pr .",
            "1.2 .. 18 Steuerrelais",
            ".4 Schalter",
        ]
    ]
    with pytest.raises(ImportError_) as caught:
        parse(pages)
    assert "relative Ordnungszahlen" in caught.value.message_de
    assert "GAEB- oder Excel-Datei" in caught.value.message_de


def test_a_quantity_line_without_a_position_is_unreadable():
    document = parse([["35 m3 .... ....", "01.0001 Aushub", "10 m3 .... ...."]])
    (issue,) = document.import_log.unreadable
    assert (issue.page, issue.line) == (1, 1)
    assert [item.oz for item in document.items] == ["01.0001"]


# ---------------------------------------------------------------- log, tracing, errors


def test_the_import_log_is_marked_uncertain_with_the_exact_first_warning():
    document = parse(LAYOUT_A)
    assert document.import_log.uncertain is True
    assert document.import_log.warnings[0].message == UNCERTAIN_WARNING


def test_every_item_and_node_carries_page_line_and_the_literal_line_as_quote():
    pages = [
        ["01 Erdarbeiten", "01.0001 Aushub", "10 m3 .... ...."],
        ["01.0002 Rohr  mit  Doppelblank", "5 m .... ....", "01.0003 Schacht", "2 St .... ...."],
    ]
    data = build_pdf(pages)
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        page_text = [single_line(page.extract_text() or "") for page in pdf.pages]
    document = parse_pdf(data, "x.pdf")
    assert len(document.items) == 3
    for item in document.items:
        assert item.source_page in (1, 2)
        assert item.source_line is not None and item.source_line >= 1
        assert item.source_quote
        assert item.source_quote in page_text[item.source_page - 1]
    (node,) = document.nodes
    assert (node.source_page, node.source_line, node.source_quote) == (1, 1, "01 Erdarbeiten")
    second = document.items[1]
    assert (second.source_page, second.source_line) == (2, 1)


def test_text_without_any_item_is_refused_in_german():
    with pytest.raises(ImportError_) as caught:
        parse([["Nur ein Brief ohne Positionen.", "Mit freundlichen Grüßen"]])
    assert "keine LV-Positionen" in caught.value.message_de
    assert "GAEB- oder Excel-Datei" in caught.value.message_de


def test_unreadable_and_textless_pages_are_listed_with_their_page_number():
    data = build_partly_textless_pdf([LAYOUT_A[0], ["01.0004 Weiter", "2 St .... ...."]], 1)
    document = parse_pdf(data, "x.pdf")
    messages = [(issue.page, issue.message) for issue in document.import_log.warnings]
    assert (2, "Seite enthält keine Textebene (vermutlich eingescannt).") in messages
    assert len(document.items) == 4


def test_a_page_that_cannot_be_read_is_an_unreadable_issue_and_the_rest_stays(monkeypatch):
    original = Page.extract_text

    def flaky(self, **kwargs):
        if self.page_number == 2:
            raise ValueError("cannot read this page")
        return original(self, **kwargs)

    monkeypatch.setattr(Page, "extract_text", flaky)
    data = build_pdf([LAYOUT_A[0], ["x"], ["01.0004 Weiter", "2 St .... ...."]])
    document = parse_pdf(data, "x.pdf")
    assert [(i.page, i.message) for i in document.import_log.unreadable] == [
        (2, "Seite konnte nicht gelesen werden.")
    ]
    assert len(document.items) == 4


def test_the_llm_fallback_is_only_an_extension_point_and_not_implemented():
    class Fallback:
        def structure_blocks(self, blocks):
            raise AssertionError("must not be called")

    with pytest.raises(NotImplementedError):
        parse_pdf(build_pdf(LAYOUT_A), "x.pdf", fallback=Fallback())


def test_parsing_logs_never_contain_item_text(caplog):
    secret = "Geheimer Positionstext Zeta-4711"
    with caplog.at_level(logging.DEBUG):
        parse([[f"01.0001 {secret}", "Langtext Omega-0815", "10 m3 .... ...."]])
    assert "Zeta" not in caplog.text and "4711" not in caplog.text
    assert "Omega" not in caplog.text
