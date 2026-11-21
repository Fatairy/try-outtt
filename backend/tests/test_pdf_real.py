"""PDF import against the real dataset: equivalence with the GAEB files of the same bills of
quantities, a never-crash sweep over all 34 PDFs and the runtime of the largest PDF.

Everything skips cleanly if the dataset is absent. Assertions use counts and OZ keys only; no
BoQ text is printed. The GAEB file is the reference for OZ, quantity, unit and price, not a defect
label: this checks the PDF reader, not the BoQ.
"""

import functools
import time

import pytest
from conftest import (
    D84_ANGEBOT,
    DATASET_CANDIDATES,
    NUMMER_001,
    NUMMER_8209,
    PDF_ABGABE,
    PDF_ANGEBOT,
    PDF_HEM,
    PDF_LV,
    PDF_LV_LEER,
    PDF_PROJEKT_004,
    PROJEKT_004,
)

from app.importers import ImportError_, parse_gaeb90, parse_gaeb_xml, parse_pdf
from app.oz import oz_key, oz_parts
from app.schemas import AnalysisResult, BoQDocument

ALL_PDFS = sorted(
    {path.name for folder in DATASET_CANDIDATES if folder.is_dir() for path in folder.glob("*.pdf")}
)
# The runtime target for the 136-page HEM PDF through the API (extraction alone takes ~7 s).
HEM_API_SECONDS = 15


def normalise_unit(unit: str | None) -> str:
    """Test-only: the importer keeps units as printed."""
    return (unit or "").casefold().replace("³", "3").replace("²", "2").replace(".", "").strip()


def keys(document: BoQDocument) -> list[tuple[str, ...]]:
    return [oz_key(oz_parts(item.oz)) for item in document.items]


def first_by_key(document: BoQDocument):
    result = {}
    for item in document.items:
        result.setdefault(oz_key(oz_parts(item.oz)), item)
    return result


@pytest.fixture(scope="session")
def pdf_documents(dataset_dir):
    """Every PDF is parsed once per test session: BoQDocument, or the ImportError_ it raised."""

    @functools.cache
    def parsed(name: str):
        path = dataset_dir / name
        if not path.is_file():
            pytest.skip(f"Dataset file missing: {name}")
        try:
            return parse_pdf(path.read_bytes(), name)
        except ImportError_ as error:
            return error

    return parsed


@pytest.fixture(scope="session")
def source_documents(dataset_dir):
    @functools.cache
    def parsed(name: str) -> BoQDocument:
        path = dataset_dir / name
        if not path.is_file():
            pytest.skip(f"Dataset file missing: {name}")
        data = path.read_bytes()
        if name.lower().endswith((".d83", ".d84", ".d86")):
            return parse_gaeb90(data, name)
        return parse_gaeb_xml(data, name)

    return parsed


def agreement(pdf: BoQDocument, source: BoQDocument) -> dict[str, float]:
    """Share of the source items whose OZ, quantity and unit the PDF import reproduces."""
    pdf_items, source_items = first_by_key(pdf), first_by_key(source)
    matched = [key for key in source_items if key in pdf_items]
    quantity = sum(1 for key in matched if pdf_items[key].quantity == source_items[key].quantity)
    unit = sum(
        1
        for key in matched
        if normalise_unit(pdf_items[key].unit) == normalise_unit(source_items[key].unit)
    )
    total = len(source_items)
    return {
        "oz": len(matched) / total,
        "quantity": quantity / total,
        "unit": unit / total,
    }


def parsed_document(pdf_documents, name: str) -> BoQDocument:
    document = pdf_documents(name)
    assert isinstance(document, BoQDocument), f"{name} was refused: {document}"
    return document


# ---------------------------------------------------------------- exact equivalence


def test_projekt_004_pdf_equals_the_x83_item_for_item(pdf_documents, source_documents):
    pdf = parsed_document(pdf_documents, PDF_PROJEKT_004)
    source = source_documents(PROJEKT_004)
    assert pdf.import_log.item_count == 50 == source.import_log.item_count
    assert keys(pdf) == keys(source)
    for got, wanted in zip(pdf.items, source.items, strict=True):
        assert got.quantity == wanted.quantity
        assert normalise_unit(got.unit) == normalise_unit(wanted.unit)
        # Both are unpriced: the price stays unknown, never zero.
        assert got.unit_price is None and got.total_price is None
        assert wanted.unit_price is None and wanted.total_price is None
    assert pdf.import_log.total_status == "unpriced"
    assert [node.name for node in pdf.nodes if node.parent_id is None] == [
        node.name for node in source.nodes if node.parent_id is None
    ]


def test_angebot_pdf_equals_the_d84_with_prices_and_total(pdf_documents, source_documents):
    pdf = parsed_document(pdf_documents, PDF_ANGEBOT)
    source = source_documents(D84_ANGEBOT)
    assert pdf.import_log.item_count == 274 == source.import_log.item_count
    assert keys(pdf) == keys(source)
    for got, wanted in zip(pdf.items, source.items, strict=True):
        assert got.unit_price == wanted.unit_price
        assert got.total_price == wanted.total_price
    assert pdf.import_log.total_amount == source.import_log.total_amount
    assert pdf.import_log.total_status == "priced"


# ---------------------------------------------------------------- agreement with a regression floor

# (PDF, GAEB file with the same bill of quantities, expected item count, floors). The floors are
# the agreement actually achieved (see docs/claude/adr/0012-f1-3-pdf-import.md), rounded down:
# OZ and quantity agree for every item; units differ only where the PDF prints another spelling
# (t / to, Jahr / Jahre).
PAIRS = [
    pytest.param(PDF_LV, D84_ANGEBOT, 274, 1.0, 1.0, 0.97, id="Leistungsverzeichnis-D84"),
    pytest.param(PDF_HEM, NUMMER_8209, 159, 1.0, 1.0, 0.99, id="HEM-8209"),
    pytest.param(PDF_LV_LEER, NUMMER_001, 248, 1.0, 1.0, 1.0, id="LV_leer-NUMMER_001"),
    pytest.param(PDF_ABGABE, NUMMER_001, 248, 1.0, 1.0, 1.0, id="Abgabe-NUMMER_001"),
]


@pytest.mark.parametrize(("pdf_name", "source_name", "count", "oz", "quantity", "unit"), PAIRS)
def test_pdf_agrees_with_the_gaeb_file_of_the_same_lv(
    pdf_documents, source_documents, pdf_name, source_name, count, oz, quantity, unit
):
    pdf = parsed_document(pdf_documents, pdf_name)
    source = source_documents(source_name)
    assert source.import_log.item_count == count
    ratios = agreement(pdf, source)
    assert ratios["oz"] >= oz
    assert ratios["quantity"] >= quantity
    assert ratios["unit"] >= unit
    assert pdf.import_log.item_count == count
    assert keys(pdf) == keys(source)


def test_the_priced_abgabe_pdf_keeps_its_prices_where_the_source_has_none(pdf_documents):
    pdf = parsed_document(pdf_documents, PDF_ABGABE)
    priced = [item for item in pdf.items if item.unit_price is not None]
    assert len(priced) >= 0.95 * len(pdf.items)
    assert pdf.import_log.total_status in {"priced", "partial"}


# ---------------------------------------------------------------- never crash


@pytest.mark.parametrize("name", ALL_PDFS)
def test_every_dataset_pdf_gives_a_document_or_a_german_refusal(pdf_documents, name):
    result = pdf_documents(name)
    if isinstance(result, BoQDocument):
        assert result.source_format == "pdf"
        assert result.import_log.uncertain is True
        assert result.import_log.item_count == len(result.items) > 0
        assert all(item.source_page and item.source_line for item in result.items)
        # An absent price is unknown, never zero: a PDF import never invents a 0.
        assert not any(
            item.unit_price == 0 and not item.unit_price_text for item in result.items
        )
    else:
        assert isinstance(result, ImportError_)
        assert result.message_de and result.message_de[0].isupper()
        assert "PDF" in result.message_de or "Layout" in result.message_de


def test_the_dataset_has_34_pdfs():
    if not ALL_PDFS:
        pytest.skip("Original dataset not found")
    assert len(ALL_PDFS) == 34


# ---------------------------------------------------------------- runtime through the API


def test_the_136_page_hem_pdf_imports_through_the_api_in_time(client, real_file):
    data = real_file(PDF_HEM).read_bytes()
    started = time.perf_counter()
    response = client.post(
        "/api/projects", files={"file": (PDF_HEM, data, "application/pdf")}
    )
    elapsed = time.perf_counter() - started
    assert response.status_code == 200
    body = AnalysisResult.model_validate(response.json())
    assert len(body.items) == 159
    assert body.project.import_log.uncertain is True
    assert all(finding.uncertain for finding in body.findings)
    print(f"HEM PDF API import: {elapsed:.1f} s, {len(body.findings)} findings")
    assert elapsed < HEM_API_SECONDS
