"""Text-layer extraction of PDFs: lines with page numbers, page furniture, German errors.

All PDFs are SYNTHETIC (pdf_builders.py), the line shapes mimic the layouts seen in the dataset.
"""

import logging

import pdfplumber
import pytest
from pdf_builders import (
    build_corrupt_pdf,
    build_partly_textless_pdf,
    build_pdf,
    build_textless_pdf,
)
from pdfminer.pdfdocument import PDFEncryptionError, PDFPasswordIncorrect
from pdfplumber.page import Page
from pdfplumber.utils.exceptions import PdfminerException

from app.importers import ImportError_
from app.importers.pdf_text import ExtractedPdf, PdfLine, extract_lines


def texts(extracted: ExtractedPdf) -> list[tuple[int, int, str]]:
    return [(line.page, line.line_no, line.text) for line in extracted.lines]


def test_lines_carry_page_and_line_numbers_and_empty_lines_are_skipped():
    data = build_pdf(
        [
            ["02.0011 Bodenaustausch", "", "35 m3 .... ....", "Die Gesamtlänge beträgt 121 m."],
            ["02.0012 Rohr", "1 psch .... ...."],
        ]
    )
    extracted = extract_lines(data)
    assert extracted.page_count == 2
    assert extracted.unreadable_pages == []
    assert extracted.textless_pages == []
    assert texts(extracted) == [
        (1, 1, "02.0011 Bodenaustausch"),
        (1, 2, "35 m3 .... ...."),
        (1, 3, "Die Gesamtlänge beträgt 121 m."),
        (2, 1, "02.0012 Rohr"),
        (2, 2, "1 psch .... ...."),
    ]
    assert isinstance(extracted.lines[0], PdfLine)


@pytest.mark.parametrize(
    "furniture",
    [
        "Übertrag: 1.234,56",
        "Seite 3 von 22",
        "Seite3von22",
        "Gesamtsumme 01 Erdarbeiten 1.234,56",
        "Zwischensumme 2.345,67",
        "MWSt. 19,0 % 234,56",
        "Gesamtsumme inkl. MWSt. 1.469,12",
        "Alle Einzelbeträge Netto",
        "Pos-Nr. Menge ME EP / EUR GP / EUR",
        "Ordnungszahl Leistungsbeschreibung Menge ME Einheitspreis Gesamtbetrag",
        "Nr. Leistungsbeschreibung Menge/ Einh. Preis (EP) Gesamt (GP)",
        "P os Stl-Nr. Menge / Einheit Einheitspreis Gesamtbetrag",
        "M enge E inheitspreis G esamtbetrag",
    ],
)
def test_always_dropped_page_furniture(furniture):
    data = build_pdf([["01 Titel", furniture, "35 m3 .... ...."]])
    extracted = extract_lines(data)
    assert [line.text for line in extracted.lines] == ["01 Titel", "35 m3 .... ...."]


@pytest.mark.parametrize(
    "text",
    [
        "Die Menge wird je Einheit nach Gesamtgewicht abgerechnet.",
        "Summenbildung erfolgt nach Aufmaß.",
        "Übertragung der Lasten in den Baugrund.",
        "Seitenwände sind zu sichern.",
        "Im EP ist die Menge je Einheit eingeschlossen, 3 Stück, Gesamt 5.",
    ],
)
def test_ordinary_text_lines_are_not_mistaken_for_furniture(text):
    data = build_pdf([["01 Titel", text]])
    assert [line.text for line in extract_lines(data).lines] == ["01 Titel", text]


def test_running_headers_and_footers_are_dropped_with_digits_masked():
    names = ["Bagger", "Rohr", "Schacht", "Deckel"]
    pages = [
        [
            "Bauvorhaben Beispielstraße 5",
            "Leistungsverzeichnis Stand 12.03.2025",
            f"01.{n:04d} Position {names[n - 1]}",
            f"Langtext zu {names[n - 1]}",
            f"Blatt {n}",
        ]
        for n in range(1, 5)
    ]
    extracted = extract_lines(build_pdf(pages))
    expected = [
        text
        for n in range(1, 5)
        for text in (f"01.{n:04d} Position {names[n - 1]}", f"Langtext zu {names[n - 1]}")
    ]
    assert [line.text for line in extracted.lines] == expected
    # Line numbers still count the physical lines of the page, furniture included.
    assert [line.line_no for line in extracted.lines if line.page == 1] == [3, 4]


def test_a_footer_is_found_on_short_and_long_pages_alike():
    long_page = ["a", "b", "c", "d", "e", "f", "g", "h", "Fußzeile Projekt 7"]
    short_page = ["x", "Fußzeile Projekt 8"]
    extracted = extract_lines(build_pdf([long_page, short_page, long_page, short_page]))
    assert not any("Fußzeile" in line.text for line in extracted.lines)


def test_protected_lines_are_never_taken_for_a_running_header():
    # The same quantity line at the same position of every page: only the caller can tell it is
    # BoQ content and not a header.
    pages = [[f"0{n} Titel {name}", "35 m3 .... ....", f"Text {name}"] for n, name in
             enumerate(["A", "B", "C"], start=1)]
    unprotected = extract_lines(build_pdf(pages))
    assert "35 m3 .... ...." not in [line.text for line in unprotected.lines]
    protected = extract_lines(build_pdf(pages), protect=lambda text: " m3 " in text)
    assert [line.text for line in protected.lines].count("35 m3 .... ....") == 3


def test_identical_body_lines_at_changing_positions_are_not_furniture():
    # "35 m3 .... ...." is in the first six lines of every page, but at a different position.
    pages = [
        ["01 Titel A", "35 m3 .... ....", "x1", "x2", "x3", "x4", "x5"],
        ["02 Titel B", "y1", "35 m3 .... ....", "y2", "y3", "y4", "y5"],
        ["03 Titel C", "z1", "z2", "35 m3 .... ....", "z3", "z4", "z5"],
    ]
    extracted = extract_lines(build_pdf(pages))
    assert [line.text for line in extracted.lines].count("35 m3 .... ....") == 3


def test_a_heading_that_is_not_repeated_on_enough_pages_is_kept():
    pages = [["Kopf A", "01 Titel"], ["Kopf A", "02 Titel"], ["Kopf B", "03 Titel"], ["Kopf B", "x"]]
    extracted = extract_lines(build_pdf(pages))
    # Each header is on 2 of 4 pages: 50 % but below the minimum of 3 pages.
    assert "Kopf A" in [line.text for line in extracted.lines]


def test_a_repeated_line_in_the_middle_of_a_page_is_not_furniture():
    body = ["a1", "a2", "a3", "a4", "a5", "a6", "Wiederholung", "b1", "b2", "b3"]
    extracted = extract_lines(build_pdf([list(body)] * 4))
    assert [line.text for line in extracted.lines if line.page == 1].count("Wiederholung") == 1


def test_a_textless_pdf_raises_a_german_scan_message():
    with pytest.raises(ImportError_) as caught:
        extract_lines(build_textless_pdf(pages=2))
    assert "keine Textebene" in caught.value.message_de
    assert "Scan" in caught.value.message_de


def test_a_page_without_text_among_text_pages_is_listed_and_the_rest_kept():
    data = build_partly_textless_pdf([["01 Titel"], ["02 Titel"]], empty_page_index=1)
    extracted = extract_lines(data)
    assert extracted.textless_pages == [2]
    assert texts(extracted) == [(1, 1, "01 Titel"), (3, 1, "02 Titel")]


def test_a_corrupt_pdf_gives_a_german_message():
    with pytest.raises(ImportError_) as caught:
        extract_lines(build_corrupt_pdf())
    assert "beschädigt" in caught.value.message_de


def test_data_without_the_pdf_signature_is_no_valid_pdf():
    with pytest.raises(ImportError_) as caught:
        extract_lines(b"<?xml version='1.0'?><GAEB/>")
    assert caught.value.message_de == (
        "Die Datei ist keine gültige PDF-Datei und kann nicht gelesen werden."
    )


def test_the_signature_may_follow_a_short_preamble():
    data = b"\n\n" + build_pdf([["01 Titel"]])
    assert texts(extract_lines(data)) == [(1, 1, "01 Titel")]


@pytest.mark.parametrize(
    "error",
    [
        PDFPasswordIncorrect(),
        PDFEncryptionError("unsupported"),
        PdfminerException(PDFPasswordIncorrect()),
    ],
)
def test_an_encrypted_pdf_gives_a_german_message(monkeypatch, error):
    def refuse(*_args, **_kwargs):
        raise error

    monkeypatch.setattr(pdfplumber, "open", refuse)
    with pytest.raises(ImportError_) as caught:
        extract_lines(build_pdf([["01 Titel"]]))
    assert "verschlüsselt" in caught.value.message_de
    assert "passwortgeschützt" in caught.value.message_de


def test_an_unexpected_error_at_open_is_reported_as_damaged(monkeypatch):
    def broken(*_args, **_kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(pdfplumber, "open", broken)
    with pytest.raises(ImportError_) as caught:
        extract_lines(build_pdf([["01 Titel"]]))
    assert "beschädigt" in caught.value.message_de


def test_a_page_that_cannot_be_read_is_listed_and_the_other_pages_are_kept(monkeypatch):
    original = Page.extract_text

    def flaky(self, **kwargs):
        if self.page_number == 2:
            raise ValueError("cannot read this page")
        return original(self, **kwargs)

    monkeypatch.setattr(Page, "extract_text", flaky)
    extracted = extract_lines(build_pdf([["01 Titel"], ["02 Titel"], ["03 Titel"]]))
    assert extracted.unreadable_pages == [2]
    assert texts(extracted) == [(1, 1, "01 Titel"), (3, 1, "03 Titel")]


def test_all_pages_failing_is_reported_as_damaged_not_as_a_scan(monkeypatch):
    def failing(self, **kwargs):
        raise ValueError("no")

    monkeypatch.setattr(Page, "extract_text", failing)
    with pytest.raises(ImportError_) as caught:
        extract_lines(build_pdf([["01 Titel"], ["02 Titel"]]))
    assert "beschädigt" in caught.value.message_de


def test_extraction_logs_counts_only_never_text(caplog):
    secret = "Geheimer Positionstext XY-4711"
    with caplog.at_level(logging.DEBUG):
        extract_lines(build_pdf([[secret, "35 m3 .... ...."]]))
    assert secret not in caplog.text
    assert "4711" not in caplog.text
