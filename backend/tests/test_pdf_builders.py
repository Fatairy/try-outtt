"""The synthetic PDF builder produces files that pdfplumber reads back exactly."""

import io

import pdfplumber
import pytest
from pdf_builders import (
    build_corrupt_pdf,
    build_partly_textless_pdf,
    build_pdf,
    build_textless_pdf,
)


def read_pages(data: bytes) -> list[str]:
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        return [page.extract_text() or "" for page in pdf.pages]


def test_pdfplumber_reads_back_the_lines_of_every_page_exactly():
    page_one = [
        "02.0011 Bodenaustausch für Rohrgraben",
        "35,000 m³ 12,50 437,50",
        "Übertrag: 1.234,56",
    ]
    page_two = ["Seite 2 von 2", "1psch GP ............................"]
    pages = read_pages(build_pdf([page_one, page_two]))
    assert pages[0].split("\n") == page_one
    assert pages[1].split("\n") == page_two


def test_parentheses_and_backslashes_are_escaped():
    line = r"Rohr (DN 100) \ Bogen 45°"
    assert read_pages(build_pdf([[line]]))[0] == line


def test_the_pdf_has_one_page_per_list_entry_and_a_valid_header():
    data = build_pdf([["a"], ["b"], ["c"]])
    assert data.startswith(b"%PDF-1.4")
    assert len(read_pages(data)) == 3


def test_a_page_with_too_many_lines_is_rejected():
    with pytest.raises(ValueError):
        build_pdf([["x"] * 200])


def test_the_textless_pdf_has_pages_but_no_text():
    assert read_pages(build_textless_pdf(pages=2)) == ["", ""]


def test_the_partly_textless_pdf_has_one_empty_page_at_the_given_index():
    data = build_partly_textless_pdf([["eins"], ["zwei"]], empty_page_index=1)
    assert read_pages(data) == ["eins", "", "zwei"]


def test_the_corrupt_pdf_cannot_be_opened():
    data = build_corrupt_pdf()
    assert data.startswith(b"%PDF-")
    with pytest.raises(Exception):  # noqa: B017, PT011 - any pdfminer error shows it is broken
        read_pages(data)
