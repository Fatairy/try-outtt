"""PDF upload through the API, on SYNTHETIC PDFs (pdf_builders.py) and the synthetic X83 fixture."""

from decimal import Decimal

import pytest
from pdf_builders import build_corrupt_pdf, build_pdf, build_textless_pdf

from app.schemas import AnalysisResult

PDF_TYPE = "application/pdf"

# R01 hits the item with quantity 0, so the findings list of the upload is not empty.
PAGES_WITH_FINDING = [
    [
        "01 Erdarbeiten",
        "01.0001 Bodenaustausch innerhalb Rohrgraben",
        "Boden lösen, laden und fördern.",
        "35 m3 .... ....",
        "01.0002 Position ohne Menge",
        "Beschreibung einer Position.",
        "0 m3 .... ....",
        "01.0003 Rohr DN 100 liefern und verlegen",
        "120 m .... ....",
    ]
]


def upload(client, name: str, data: bytes, content_type: str = PDF_TYPE):
    return client.post("/api/projects", files={"file": (name, data, content_type)})


def test_pdf_upload_gives_an_uncertain_project_with_page_numbers_and_uncertain_findings(client):
    response = upload(client, "lv.pdf", build_pdf(PAGES_WITH_FINDING))
    assert response.status_code == 200
    body = AnalysisResult.model_validate(response.json())
    assert body.project.source_format == "pdf"
    assert body.project.import_log.uncertain is True
    assert body.project.import_log.warnings[0].message.startswith("PDF-Import:")
    assert len(body.items) == 3
    assert all(item.source_page == 1 and item.source_line for item in body.items)
    assert [node.source_page for node in body.nodes] == [1]
    assert body.findings, "the item with quantity 0 must give a finding"
    assert {finding.check_id for finding in body.findings} >= {"R01"}
    assert all(finding.uncertain is True for finding in body.findings)
    assert all(finding.source == "rule" for finding in body.findings)


def test_the_stored_pdf_project_is_returned_unchanged(client):
    created = upload(client, "lv.pdf", build_pdf(PAGES_WITH_FINDING)).json()
    stored = client.get(f"/api/projects/{created['project']['id']}")
    assert stored.status_code == 200
    again = AnalysisResult.model_validate(stored.json())
    assert again.project.source_format == "pdf"
    assert again.project.import_log.uncertain is True
    assert [item.source_page for item in again.items] == [1, 1, 1]
    assert all(finding.uncertain for finding in again.findings)
    assert stored.json() == created


def test_an_uppercase_pdf_extension_is_accepted(client):
    response = upload(client, "LV.PDF", build_pdf(PAGES_WITH_FINDING))
    assert response.status_code == 200
    assert response.json()["project"]["source_format"] == "pdf"


def test_a_scan_without_text_layer_gives_a_german_422(client):
    response = upload(client, "scan.pdf", build_textless_pdf(pages=2))
    assert response.status_code == 422
    assert "keine Textebene" in response.json()["detail"]


def test_a_corrupt_pdf_gives_a_german_422_and_stores_nothing(client):
    response = upload(client, "kaputt.pdf", build_corrupt_pdf())
    assert response.status_code == 422
    assert "beschädigt" in response.json()["detail"]


def test_a_renamed_non_pdf_gives_a_german_422(client):
    response = upload(client, "x.pdf", b"<?xml version='1.0'?><GAEB/>")
    assert response.status_code == 422
    assert "keine gültige PDF-Datei" in response.json()["detail"]


def test_a_pdf_without_any_item_gives_a_german_422(client):
    response = upload(client, "brief.pdf", build_pdf([["Sehr geehrte Damen und Herren,"]]))
    assert response.status_code == 422
    assert "keine LV-Positionen" in response.json()["detail"]


def test_the_unsupported_format_message_names_pdf(client):
    response = upload(client, "lv.txt", b"x", "text/plain")
    assert response.status_code == 422
    assert "PDF-Datei mit Textebene (.pdf)" in response.json()["detail"]


def test_the_excel_mapping_preview_still_rejects_pdf(client):
    response = client.post(
        "/api/excel/preview", files={"file": ("lv.pdf", build_pdf(PAGES_WITH_FINDING), PDF_TYPE)}
    )
    assert response.status_code == 422
    assert "Excel" in response.json()["detail"]


def test_an_x83_upload_is_not_marked_uncertain(client, defects_bytes):
    response = client.post(
        "/api/projects", files={"file": ("synthetic_defects_x83.xml", defects_bytes, "text/xml")}
    )
    assert response.status_code == 200
    body = AnalysisResult.model_validate(response.json())
    assert body.project.import_log.uncertain is False
    assert body.project.source_format == "gaeb_xml"
    assert body.findings
    assert not any(finding.uncertain for finding in body.findings)
    assert all(item.source_page is None for item in body.items)


def test_projects_stored_before_the_pdf_fields_still_load():
    old = {
        "project": {
            "id": "p1",
            "filename": "alt.x83",
            "source_sha256": "0" * 64,
            "created_at": "2026-01-01T00:00:00Z",
            "import_log": {
                "title_count": 0,
                "item_count": 1,
                "unreadable": [{"line": 3, "message": "x"}],
                "warnings": [],
            },
        },
        "nodes": [{"id": "n", "kind": "title"}],
        "items": [{"id": "i", "oz": "1"}],
        "findings": [
            {
                "id": "f",
                "check_id": "R01",
                "severity": "high",
                "item_numbers": ["1"],
                "quote": "q",
                "reasoning": "r",
            }
        ],
    }
    result = AnalysisResult.model_validate(old)
    assert result.project.import_log.uncertain is False
    assert result.project.import_log.unreadable[0].page is None
    assert result.items[0].source_page is None
    assert result.nodes[0].source_page is None
    assert result.findings[0].uncertain is False


@pytest.mark.parametrize(
    ("lines", "quantity", "price"),
    [
        (["1.1.1 Prüfmuster", "1,000 St 1250,00 1250,00"], "1.000", "1250.00"),
        (["1.1.1 1,000 St 1250,00 1250,00", "Prüfmuster"], "1.000", "1250.00"),
        (["1.1.1 Prüfmuster", "-1,000 m3 .... ...."], "-1.000", None),
        (["1.1.1 Prüfmuster", "-1250,000 m3"], "-1250.000", None),
        (["1.1.1 -1,000 m3 .... ....", "Prüfmuster"], "-1.000", None),
    ],
    ids=["ungrouped-price-a", "ungrouped-price-b", "negative-a", "negative-bare", "negative-b"],
)
def test_pdf_upload_preserves_ungrouped_prices_and_negative_quantities(client, lines, quantity, price):
    response = upload(client, "synthetic-numbers.pdf", build_pdf([lines]))
    assert response.status_code == 200
    result = AnalysisResult.model_validate(response.json())
    (item,) = result.items
    assert item.quantity == Decimal(quantity)
    assert item.unit_price == (Decimal(price) if price is not None else None)
    assert item.total_price == (Decimal(price) if price is not None else None)
    assert result.project.import_log.uncertain is True
    if Decimal(quantity) < 0:
        assert any(finding.check_id == "R01" for finding in result.findings)
        assert all(finding.uncertain for finding in result.findings)
