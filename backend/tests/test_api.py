import hashlib
import json
import sqlite3
import time
from decimal import Decimal

import pytest
from conftest import D84_ANGEBOT, D84_STBA, D86_LV24069, NUMMER_001, PROJEKT_004, SAS_501
from excel_builders import make_xlsx
from gaeb90_builders import small_document, small_document_records

from app import service
from app.config import get_settings
from app.database import Store
from app.rules import registry
from app.schemas import AnalysisResult, FindingReviewUpdate


def upload(client, name: str, data: bytes, content_type: str = "application/xml"):
    return client.post("/api/projects", files={"file": (name, data, content_type)})


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


FORMAL_RULES = {"R01", "R02", "R03", "R04"}


def test_upload_projekt_004_returns_items_and_only_short_long_text_findings(client, real_file):
    data = real_file(PROJEKT_004).read_bytes()
    started = time.perf_counter()
    response = upload(client, PROJEKT_004, data)
    assert time.perf_counter() - started < 5
    assert response.status_code == 200
    body = AnalysisResult.model_validate(response.json())
    assert len(body.items) == 50
    assert len(body.nodes) == 4
    # No formal finding (R01-R04); R05 flags the very short long texts. The file is unpriced,
    # so the price rules R09 and R10 stay silent.
    assert [f for f in body.findings if f.check_id in FORMAL_RULES] == []
    assert {f.check_id for f in body.findings} == {"R05"}
    log = body.project.import_log
    assert (log.title_count, log.item_count) == (4, 50)
    assert log.total_status == "unpriced" and log.total_amount is None
    assert body.project.filename == PROJEKT_004
    assert body.project.exchange_phase == "83"
    assert body.project.source_sha256 == hashlib.sha256(data).hexdigest()
    assert len(body.project.preliminary_remarks) >= 1
    assert body.project.created_at.tzinfo is not None


def test_upload_nummer_001_reports_one_low_std_h_finding(client, real_file):
    response = upload(client, NUMMER_001, real_file(NUMMER_001).read_bytes())
    assert response.status_code == 200
    findings = [f for f in response.json()["findings"] if f["check_id"] in FORMAL_RULES]
    assert [(f["check_id"], f["severity"], f["source"]) for f in findings] == [
        ("R02", "low", "rule")
    ]


def test_upload_contingency_items_are_not_in_total(client, real_file):
    response = upload(client, SAS_501, real_file(SAS_501).read_bytes())
    assert response.status_code == 200
    items = response.json()["items"]
    contingency = [item for item in items if item["item_type"] == "contingency"]
    assert len(items) == 296 and len(contingency) == 24
    assert all(item["in_total"] is False for item in contingency)


def test_upload_synthetic_defects_returns_rule_findings(client, defects_bytes):
    response = upload(client, "synthetic_defects_x83.xml", defects_bytes)
    assert response.status_code == 200
    findings = response.json()["findings"]
    assert {f["check_id"] for f in findings} == {"R01", "R02", "R03"}
    assert any("„02.0030“" in f["reasoning"] for f in findings)
    for finding in findings:
        assert finding["source"] == "rule" and finding["category"] == "error"
        assert finding["item_ids"] and finding["quote"] and finding["reasoning"]


def test_upload_synthetic_priced_returns_r04_and_total(client, priced_bytes):
    response = upload(client, "synthetic_priced_x84.xml", priced_bytes)
    assert response.status_code == 200
    body = response.json()
    # The fixture texts differ only in one letter, so R07 also reports them (low).
    assert {f["check_id"] for f in body["findings"]} == {"R04", "R07"}
    r04 = [f for f in body["findings"] if f["check_id"] == "R04"]
    assert len(r04) == 3
    assert body["project"]["import_log"]["total_status"] == "priced"
    assert Decimal(body["project"]["import_log"]["total_amount"]) == Decimal("252.50")
    shares = [Decimal(f["value_share"]) for f in r04 if f["value_share"]]
    assert shares and all(share > 0 for share in shares)


def test_upload_synthetic_price_fixture_returns_r09_and_the_r10_risk(client, r09_r10_bytes):
    response = upload(client, "synthetic_r09_r10_x84.xml", r09_r10_bytes)
    assert response.status_code == 200
    body = response.json()
    assert body["project"]["import_log"]["total_status"] == "priced"
    by_check: dict[str, list[dict]] = {}
    for finding in body["findings"]:
        by_check.setdefault(finding["check_id"], []).append(finding)
    assert sorted(by_check) == ["R09", "R10"]
    assert sorted(f["severity"] for f in by_check["R09"]) == ["high", "medium"]
    (lump_sum,) = by_check["R10"]
    assert lump_sum["category"] == "risk" and lump_sum["severity"] == "high"
    assert Decimal(lump_sum["value_share"]) == Decimal("53.05")
    assert {f["category"] for f in by_check["R09"]} == {"error"}
    assert all(item["lump_sum"] in (True, False) for item in body["items"])
    assert sum(item["lump_sum"] for item in body["items"]) == 2


def test_get_returns_same_result_as_upload(client, defects_bytes):
    created = upload(client, "defects.x83", defects_bytes).json()
    project_id = created["project"]["id"]
    fetched = client.get(f"/api/projects/{project_id}")
    assert fetched.status_code == 200
    assert fetched.json() == created


def test_store_round_trip_keeps_new_fields(client, priced_bytes):
    created = upload(client, "priced.x84", priced_bytes).json()
    stored = service.get_result(created["project"]["id"])
    assert stored is not None
    assert [item.in_total for item in stored.items] == [item["in_total"] for item in created["items"]]
    assert [item.in_total for item in stored.items].count(False) == 2
    assert all(item.source_id for item in stored.items)
    assert all(node.source_id for node in stored.nodes)
    assert stored.project.preliminary_remarks == created["project"]["preliminary_remarks"]
    assert stored.project.import_log.warnings == []


def test_delete_removes_project_and_upload(client, defects_bytes):
    created = upload(client, "defects.x83", defects_bytes).json()
    project_id = created["project"]["id"]
    stored_files = list(get_settings().upload_dir.iterdir())
    assert len(stored_files) == 1 and stored_files[0].read_bytes() == defects_bytes

    assert client.delete(f"/api/projects/{project_id}").status_code == 204
    assert client.get(f"/api/projects/{project_id}").status_code == 404
    assert list(get_settings().upload_dir.iterdir()) == []
    assert client.delete(f"/api/projects/{project_id}").status_code == 404


def test_unknown_project_gives_german_404(client):
    for response in (client.get("/api/projects/gibt-es-nicht"), client.delete("/api/projects/x")):
        assert response.status_code == 404
        assert "nicht gefunden" in response.json()["detail"]


def test_wrong_extension_gives_german_422(client):
    response = upload(client, "angebot.txt", b"Hallo", "text/plain")
    assert response.status_code == 422
    assert "nicht unterstützt" in response.json()["detail"]
    assert not get_settings().upload_dir.exists() or not list(get_settings().upload_dir.iterdir())


def test_extension_check_is_case_insensitive(client, defects_bytes):
    for name in ("LV.X83", "LV.XML", "lv.x84", "lv.X86", "lv.x81"):
        assert upload(client, name, defects_bytes).status_code == 200


def test_garbage_file_gives_german_422_and_stores_nothing(client):
    response = upload(client, "kaputt.x83", b"das ist kein GAEB")
    assert response.status_code == 422
    assert "keine lesbare XML-Datei" in response.json()["detail"]
    assert not get_settings().upload_dir.exists() or not list(get_settings().upload_dir.iterdir())


def test_truncation_before_the_first_item_gives_german_422(client, real_file):
    response = upload(client, PROJEKT_004, real_file(PROJEKT_004).read_bytes()[:2000])
    assert response.status_code == 422
    assert "abgeschnitten" in response.json()["detail"]
    assert not get_settings().upload_dir.exists() or not list(get_settings().upload_dir.iterdir())


def test_truncated_real_file_gives_200_with_partial_items_and_an_unreadable_entry(
    client, real_file
):
    data = real_file(PROJEKT_004).read_bytes()
    response = upload(client, PROJEKT_004, data[: len(data) // 2])
    assert response.status_code == 200
    body = response.json()
    assert 1 <= len(body["items"]) <= 49
    log = body["project"]["import_log"]
    assert log["item_count"] == len(body["items"])
    assert any(
        "abgeschnitten" in entry["message"] or "beschädigt" in entry["message"]
        for entry in log["unreadable"]
    )
    # The partial project is stored like any other and can be fetched again.
    stored = client.get(f"/api/projects/{body['project']['id']}")
    assert stored.status_code == 200 and stored.json() == body


def test_non_gaeb_and_empty_files_give_german_422(client):
    for data in (b"", b"<html><body/></html>", b"<GAEB><Award/></GAEB>"):
        response = upload(client, "datei.xml", data)
        assert response.status_code == 422
        assert response.json()["detail"].startswith("Die Datei")


def test_missing_file_part_gives_german_422(client):
    response = client.post("/api/projects")
    assert response.status_code == 422
    assert "Datei" in response.json()["detail"]


def test_too_large_upload_gives_413(client, defects_bytes, monkeypatch):
    monkeypatch.setenv("BOQ_MAX_UPLOAD_BYTES", "1000")
    get_settings.cache_clear()
    response = upload(client, "gross.x83", defects_bytes)
    assert response.status_code == 413
    assert "größer" in response.json()["detail"]
    assert not get_settings().upload_dir.exists() or not list(get_settings().upload_dir.iterdir())


def test_filename_is_reduced_to_its_base_name(client, defects_bytes):
    response = upload(client, "..\\..\\evil/pfad\\lv.x83", defects_bytes)
    assert response.status_code == 200
    assert response.json()["project"]["filename"] == "lv.x83"
    stored = list(get_settings().upload_dir.iterdir())
    assert len(stored) == 1 and stored[0].parent == get_settings().upload_dir


def test_rule_exception_becomes_warning_and_keeps_parsed_data(client, defects_bytes, monkeypatch):
    def broken(_document):
        raise RuntimeError("GEHEIMER LV-INHALT")

    monkeypatch.setitem(registry._REGISTRY, "R03", broken)
    response = upload(client, "defects.x83", defects_bytes)
    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 12
    assert {f["check_id"] for f in body["findings"]} == {"R01", "R02"}
    warnings = body["project"]["import_log"]["warnings"]
    assert len(warnings) == 1 and "R03" in warnings[0]["message"]
    assert "GEHEIMER" not in warnings[0]["message"]


@pytest.mark.parametrize("parser_returns_same_object", [False, True])
def test_a_rule_failure_warning_does_not_accumulate_over_repeated_uploads(
    client, defects_bytes, monkeypatch, parser_returns_same_object
):
    """The same bytes uploaded twice give exactly 1 warning each, even if the parser were cached.

    parse_gaeb_xml has no document cache today; the second variant simulates one so that
    analyse_upload is proven not to mutate the parsed document.
    """

    def broken(_document):
        raise RuntimeError("GEHEIMER LV-INHALT")

    monkeypatch.setitem(registry._REGISTRY, "R03", broken)
    if parser_returns_same_object:
        parsed: dict[tuple[bytes, str], object] = {}
        original = service.parse_gaeb_xml

        def cached_parse(data, name):
            return parsed.setdefault((data, name), original(data, name))

        monkeypatch.setattr(service, "parse_gaeb_xml", cached_parse)
    for _ in range(2):
        body = upload(client, "defects.x83", defects_bytes).json()
        messages = [
            warning["message"] for warning in body["project"]["import_log"]["warnings"]
        ]
        assert len(messages) == 1
        assert messages[0].startswith("Die Regel R03 konnte nicht ausgeführt werden")


def test_logs_contain_no_boq_content(client, real_file, caplog):
    caplog.set_level("INFO")
    upload(client, PROJEKT_004, real_file(PROJEKT_004).read_bytes())
    messages = " ".join(record.getMessage() for record in caplog.records if record.name.startswith("boq"))
    assert "project_analysed" in messages and "items=50" in messages
    assert "Baustelleneinrichtung" not in messages and PROJEKT_004 not in messages


# --- Excel upload, mapping and preview (F1.2) ----------------------------------------------------

XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
SYNTHETIC_HEADER = ["OZ", "Kurztext", "Langtext", "Menge", "Einheit"]
SECRET_HEADER = "Geheime Spaltenueberschrift"
SECRET_CELL = "Geheimer Positionstext"


def synthetic_xlsx(header: list[object] | None = None) -> bytes:
    """SYNTHETIC workbook: one title, two items, the second without quantity (R01)."""
    return make_xlsx(
        {
            "LV": [
                ["Leistungsverzeichnis"],
                header or SYNTHETIC_HEADER,
                ["01", "Erdarbeiten"],
                ["01.0010", SECRET_CELL, "Boden lösen", 12, "m3"],
                ["01.0020", "Verfüllen", "Lagenweise", None, "m3"],
            ]
        }
    )


def upload_excel(client, data: bytes, name: str = "lv.xlsx", mapping: str | None = None):
    form = {"mapping": mapping} if mapping is not None else None
    return client.post("/api/projects", files={"file": (name, data, XLSX_TYPE)}, data=form)


def preview(client, data: bytes, name: str = "lv.xlsx", **form):
    return client.post(
        "/api/excel/preview",
        files={"file": (name, data, XLSX_TYPE)},
        data={key: str(value) for key, value in form.items()},
    )


def test_excel_upload_without_mapping_detects_columns_and_returns_findings(client):
    response = upload_excel(client, synthetic_xlsx())
    assert response.status_code == 200
    body = response.json()
    assert body["project"]["source_format"] == "excel"
    assert body["project"]["exchange_phase"] is None
    mapping = body["project"]["excel_mapping"]
    assert mapping["sheet"] == "LV" and mapping["header_row"] == 2
    assert mapping["columns"] == {
        "oz": 0, "short_text": 1, "long_text": 2, "quantity": 3, "unit": 4
    }
    assert [item["oz"] for item in body["items"]] == ["01.0010", "01.0020"]
    r01 = next(f for f in body["findings"] if f["check_id"] == "R01")
    assert r01["item_numbers"] == ["01.0020"] and r01["source"] == "rule"
    assert body["project"]["import_log"]["total_status"] == "unpriced"
    stored = list(get_settings().upload_dir.iterdir())
    assert [path.suffix for path in stored] == [".xlsx"]


def test_excel_upload_with_manual_mapping_is_honoured(client):
    data = synthetic_xlsx()
    mapping = {
        "sheet": "LV",
        "header_row": 2,
        "columns": {"oz": 0, "short_text": 2, "long_text": 1, "quantity": 3, "unit": 4},
    }
    response = upload_excel(client, data, mapping=json.dumps(mapping))
    assert response.status_code == 200
    body = response.json()
    assert body["items"][0]["short_text"] == "Boden lösen"
    assert body["items"][0]["long_text"] == SECRET_CELL
    assert body["project"]["excel_mapping"] == mapping


def test_excel_upload_with_a_duplicate_column_mapping_gives_german_422(client):
    mapping = '{"sheet": "LV", "header_row": 2, "columns": {"oz": 1, "short_text": 1}}'
    response = upload_excel(client, synthetic_xlsx(), mapping=mapping)
    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Die Spaltenzuordnung ist ungültig (z. B. eine Spalte doppelt zugeordnet)."
    )
    assert not get_settings().upload_dir.exists() or not list(get_settings().upload_dir.iterdir())


@pytest.mark.parametrize(
    "mapping",
    ["kein json", "[]", '{"sheet": "LV"}', '{"sheet": "LV", "header_row": 0, "columns": {}}'],
)
def test_excel_upload_with_an_invalid_mapping_gives_german_422(client, mapping):
    response = upload_excel(client, synthetic_xlsx(), mapping=mapping)
    assert response.status_code == 422
    assert response.json()["detail"].startswith("Die Spaltenzuordnung ist ungültig")


def test_mapping_for_a_gaeb_file_gives_german_422(client, defects_bytes):
    mapping = '{"sheet": "LV", "header_row": 1, "columns": {"oz": 0, "short_text": 1}}'
    response = client.post(
        "/api/projects",
        files={"file": ("lv.x83", defects_bytes, "application/xml")},
        data={"mapping": mapping},
    )
    assert response.status_code == 422
    assert response.json()["detail"].startswith("Die Spaltenzuordnung ist ungültig")


def test_empty_mapping_field_is_treated_as_no_mapping(client):
    assert upload_excel(client, synthetic_xlsx(), mapping="").status_code == 200


def test_old_excel_and_csv_formats_give_german_422(client):
    xls = upload_excel(client, b"irgendwas", name="alt.xls")
    assert xls.status_code == 422
    assert xls.json()["detail"] == (
        "Das alte Excel-Format .xls wird nicht unterstützt. "
        "Bitte die Datei als .xlsx speichern."
    )
    csv = upload_excel(client, b"OZ;Kurztext\n01;a", name="lv.csv")
    assert csv.status_code == 422
    assert "nicht unterstützt" in csv.json()["detail"]
    assert ".xlsx" in csv.json()["detail"] and ".x83" in csv.json()["detail"]
    assert not get_settings().upload_dir.exists() or not list(get_settings().upload_dir.iterdir())


def test_excel_extension_check_is_case_insensitive(client):
    for name in ("LV.XLSX", "lv.xlsm", "Lv.XlsM"):
        assert upload_excel(client, synthetic_xlsx(), name=name).status_code == 200


def test_excel_upload_without_headers_asks_for_a_manual_mapping_and_preview_says_so(client):
    data = make_xlsx({"Tabelle1": [["Alpha", "Beta"], ["1", "2"]]})
    response = upload_excel(client, data)
    assert response.status_code == 422
    assert "Spaltenzuordnung manuell festlegen" in response.json()["detail"]
    assert not get_settings().upload_dir.exists() or not list(get_settings().upload_dir.iterdir())

    shown = preview(client, data)
    assert shown.status_code == 200
    body = shown.json()
    assert body["detected"] is False
    assert body["missing_required"] == ["oz", "short_text"]
    assert [column["header"] for column in body["columns"]] == ["Alpha", "Beta"]


def test_preview_returns_sheets_columns_samples_and_the_proposed_mapping(client):
    response = preview(client, synthetic_xlsx())
    assert response.status_code == 200
    body = response.json()
    assert body["filename"] == "lv.xlsx" and body["sheets"] == ["LV"]
    assert body["detected"] is True and body["missing_required"] == []
    assert body["mapping"]["header_row"] == 2
    assert [c["letter"] for c in body["columns"]] == ["A", "B", "C", "D", "E"]
    assert body["columns"][1]["samples"] == ["Erdarbeiten", SECRET_CELL, "Verfüllen"]
    # The preview stores nothing.
    assert not get_settings().upload_dir.exists() or not list(get_settings().upload_dir.iterdir())


def test_preview_accepts_sheet_and_header_row(client):
    data = make_xlsx(
        {"A": [["x"]], "LV": [["Pos", "Text"], ["OZ", "Kurztext", "Menge"], ["1", "a", 2]]}
    )
    first = preview(client, data).json()
    assert first["mapping"]["sheet"] == "LV" and first["mapping"]["header_row"] == 2
    forced = preview(client, data, sheet="LV", header_row=1).json()
    assert forced["mapping"]["header_row"] == 1
    assert forced["mapping"]["columns"] == {"oz": 0, "short_text": 1}
    other = preview(client, data, sheet="A").json()
    assert other["mapping"]["sheet"] == "A" and other["detected"] is False


def test_preview_errors_are_german_422(client, defects_bytes):
    assert preview(client, b"kein excel" * 10).status_code == 422
    unknown = preview(client, synthetic_xlsx(), sheet="Nope")
    assert unknown.status_code == 422 and "Tabellenblatt „Nope“" in unknown.json()["detail"]
    zero = preview(client, synthetic_xlsx(), header_row=0)
    assert zero.status_code == 422 and "Kopfzeile" in zero.json()["detail"]
    gaeb = client.post(
        "/api/excel/preview", files={"file": ("lv.x83", defects_bytes, "application/xml")}
    )
    assert gaeb.status_code == 422 and "Excel" in gaeb.json()["detail"]
    xls = preview(client, b"x", name="alt.xls")
    assert xls.status_code == 422 and ".xls" in xls.json()["detail"]
    missing = client.post("/api/excel/preview")
    assert missing.status_code == 422 and "Datei" in missing.json()["detail"]


@pytest.mark.parametrize("raw", ["abc", "2.5", "-1", "1e3", "２", "²"])
def test_preview_with_an_invalid_header_row_gives_the_header_row_message(client, raw, caplog):
    caplog.set_level("DEBUG")
    response = preview(client, synthetic_xlsx(), header_row=raw)
    assert response.status_code == 422
    assert response.json()["detail"] == (
        f"Die Kopfzeile „{raw}“ ist keine gültige Zeilennummer. "
        "Bitte eine ganze Zahl ab 1 angeben."
    )
    # The raw value is never logged.
    assert raw not in " ".join(record.getMessage() for record in caplog.records)


def test_preview_shortens_a_very_long_invalid_header_row_in_the_message(client):
    response = preview(client, synthetic_xlsx(), header_row="x" * 200)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "x" * 30 not in detail and detail.startswith("Die Kopfzeile „xxx")
    assert detail.endswith("Bitte eine ganze Zahl ab 1 angeben.")


def test_preview_with_header_row_zero_keeps_the_from_one_message(client):
    response = preview(client, synthetic_xlsx(), header_row=0)
    assert response.status_code == 422
    assert response.json()["detail"] == "Die Kopfzeile muss eine Zeilennummer ab 1 sein."


def test_preview_with_a_blank_header_row_means_detect_automatically(client):
    response = preview(client, synthetic_xlsx(), header_row="  ")
    assert response.status_code == 200
    assert response.json()["mapping"]["header_row"] == 2


def test_preview_with_a_valid_header_row_text_still_works(client):
    response = preview(client, synthetic_xlsx(), header_row=" 2 ")
    assert response.status_code == 200
    assert response.json()["mapping"]["header_row"] == 2


NO_FILE_MESSAGE = (
    "Es wurde keine Datei übermittelt. Bitte eine GAEB-XML-, GAEB-90- oder Excel-Datei auswählen."
)


def test_a_missing_file_still_gives_the_no_file_message_everywhere(client):
    for path in ("/api/projects", "/api/excel/preview"):
        response = client.post(path)
        assert response.status_code == 422
        assert response.json()["detail"] == NO_FILE_MESSAGE
    # Also when other fields are present but the file part is missing.
    response = client.post("/api/excel/preview", data={"header_row": "abc"})
    assert response.json()["detail"] == NO_FILE_MESSAGE


def test_preview_too_large_gives_413(client, monkeypatch):
    monkeypatch.setenv("BOQ_MAX_UPLOAD_BYTES", "100")
    get_settings.cache_clear()
    assert preview(client, synthetic_xlsx()).status_code == 413


def test_get_returns_the_stored_excel_mapping(client):
    created = upload_excel(client, synthetic_xlsx()).json()
    fetched = client.get(f"/api/projects/{created['project']['id']}").json()
    assert fetched == created
    assert fetched["project"]["source_format"] == "excel"
    assert fetched["project"]["excel_mapping"]["columns"]["short_text"] == 1
    stored = service.get_result(created["project"]["id"])
    assert stored is not None and stored.project.excel_mapping is not None


def test_gaeb_projects_keep_the_gaeb_source_format(client, defects_bytes):
    body = upload(client, "defects.x83", defects_bytes).json()
    assert body["project"]["source_format"] == "gaeb_xml"
    assert body["project"]["excel_mapping"] is None


def test_reimport_with_a_corrected_mapping_creates_a_new_project_and_keeps_the_old_one(client):
    data = synthetic_xlsx()
    first = upload_excel(client, data).json()
    mapping = {"sheet": "LV", "header_row": 2, "columns": {"oz": 0, "short_text": 2}}
    second = upload_excel(client, data, mapping=json.dumps(mapping)).json()
    assert first["project"]["id"] != second["project"]["id"]
    assert client.get(f"/api/projects/{first['project']['id']}").status_code == 200
    assert client.get(f"/api/projects/{second['project']['id']}").status_code == 200
    assert len(list(get_settings().upload_dir.iterdir())) == 2


def test_delete_removes_the_stored_excel_upload(client):
    created = upload_excel(client, synthetic_xlsx()).json()
    assert client.delete(f"/api/projects/{created['project']['id']}").status_code == 204
    assert list(get_settings().upload_dir.iterdir()) == []


def test_excel_logs_contain_no_headers_or_cell_content(client, caplog):
    caplog.set_level("DEBUG")
    data = synthetic_xlsx([*SYNTHETIC_HEADER[:4], SECRET_HEADER])
    mapping = (
        '{"sheet": "LV", "header_row": 2, "columns": {"oz": 0, "short_text": 1, "unit": 4}}'
    )
    upload_excel(client, data, mapping=mapping)
    preview(client, data)
    upload_excel(client, b"kein excel" * 10, name="kaputt.xlsx")
    messages = " ".join(record.getMessage() for record in caplog.records)
    assert "project_analysed" in messages and "format=excel" in messages
    assert "excel_previewed" in messages
    for secret in (SECRET_HEADER, SECRET_CELL, "Erdarbeiten", "lv.xlsx", "kaputt.xlsx"):
        assert secret not in messages


def test_excel_rule_exception_keeps_parsed_data(client, monkeypatch):
    def broken(_document):
        raise RuntimeError("GEHEIMER LV-INHALT")

    monkeypatch.setitem(registry._REGISTRY, "R03", broken)
    response = upload_excel(client, synthetic_xlsx())
    assert response.status_code == 200
    assert len(response.json()["items"]) == 2


def test_too_large_excel_upload_gives_413(client, monkeypatch):
    monkeypatch.setenv("BOQ_MAX_UPLOAD_BYTES", "100")
    get_settings.cache_clear()
    assert upload_excel(client, synthetic_xlsx()).status_code == 413


# --- F2.5: confirm, reject and comment on a finding ------------------------------------------------

REVIEW_ERROR = (
    "Ungültige Bewertung: Status muss offen, bestätigt oder abgelehnt sein, "
    "Kommentar höchstens 2.000 Zeichen."
)
FINDING_NOT_FOUND = "Der Befund wurde nicht gefunden."


def review(client, project_id: str, finding_id: str, **body):
    return client.put(f"/api/projects/{project_id}/findings/{finding_id}/review", json=body)


@pytest.fixture
def reviewable(client, defects_bytes):
    """Project id and the ids of two of its findings (synthetic defects fixture)."""
    created = upload(client, "defects.x83", defects_bytes).json()
    return created["project"]["id"], [finding["id"] for finding in created["findings"]]


def test_a_new_project_has_no_reviews(client, defects_bytes):
    created = upload(client, "defects.x83", defects_bytes).json()
    assert created["reviews"] == {}
    assert client.get(f"/api/projects/{created['project']['id']}").json()["reviews"] == {}


def test_a_review_is_stored_returned_and_overwritten(client, reviewable):
    project_id, (first, second, *_) = reviewable
    rejected = review(client, project_id, first, status="rejected", comment="bereits geklärt")
    assert rejected.status_code == 200
    body = rejected.json()
    assert body["status"] == "rejected" and body["comment"] == "bereits geklärt"
    assert body["updated_at"] is not None

    fetched = client.get(f"/api/projects/{project_id}").json()
    assert fetched["reviews"] == {first: body}

    confirmed = review(client, project_id, first, status="confirmed", comment="")
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "confirmed" and confirmed.json()["comment"] == ""
    review(client, project_id, second, status="confirmed", comment="Rückfrage stellen")
    reviews = client.get(f"/api/projects/{project_id}").json()["reviews"]
    assert reviews[first]["status"] == "confirmed"
    assert reviews[second]["comment"] == "Rückfrage stellen"
    assert set(reviews) == {first, second}


def test_a_review_with_open_and_an_empty_comment_resets_the_finding(client, reviewable):
    project_id, (finding_id, *_) = reviewable
    review(client, project_id, finding_id, status="rejected", comment="nein")
    reset = review(client, project_id, finding_id, status="open", comment="")
    assert reset.status_code == 200
    assert reset.json()["status"] == "open" and reset.json()["comment"] == ""
    stored = client.get(f"/api/projects/{project_id}").json()["reviews"][finding_id]
    assert stored["status"] == "open" and stored["comment"] == ""


def test_a_comment_alone_can_be_saved_and_is_stripped(client, reviewable):
    project_id, (finding_id, *_) = reviewable
    response = review(client, project_id, finding_id, status="open", comment="  Notiz\n ")
    assert response.status_code == 200 and response.json()["comment"] == "Notiz"


def test_reviews_do_not_change_the_findings(client, reviewable):
    project_id, (finding_id, *_) = reviewable
    before = client.get(f"/api/projects/{project_id}").json()["findings"]
    review(client, project_id, finding_id, status="rejected", comment="x")
    after = client.get(f"/api/projects/{project_id}").json()["findings"]
    assert after == before  # rejected findings are only marked, never removed


def test_reviews_are_kept_per_project(client, defects_bytes):
    first = upload(client, "a.x83", defects_bytes).json()
    second = upload(client, "a.x83", defects_bytes).json()
    # The same file gives the same finding ids; the review still belongs to one project only.
    finding_id = first["findings"][0]["id"]
    assert finding_id == second["findings"][0]["id"]
    review(client, first["project"]["id"], finding_id, status="rejected", comment="")
    assert client.get(f"/api/projects/{second['project']['id']}").json()["reviews"] == {}


def test_review_of_an_unknown_project_or_finding_gives_german_404(client, reviewable):
    project_id, (finding_id, *_) = reviewable
    for path in (
        f"/api/projects/gibt-es-nicht/findings/{finding_id}/review",
        f"/api/projects/{project_id}/findings/gibt-es-nicht/review",
    ):
        response = client.put(path, json={"status": "rejected", "comment": ""})
        assert response.status_code == 404
        assert response.json()["detail"] == FINDING_NOT_FOUND
    assert client.get(f"/api/projects/{project_id}").json()["reviews"] == {}


@pytest.mark.parametrize(
    "body",
    [
        {"status": "foo", "comment": ""},
        {"status": "rejected", "comment": "x" * 2001},
        {"comment": "kein Status"},
        {"status": 3},
        {"status": "rejected", "comment": ["liste"]},
    ],
)
def test_an_invalid_review_gives_the_german_422_and_stores_nothing(client, reviewable, body):
    project_id, (finding_id, *_) = reviewable
    response = review(client, project_id, finding_id, **body)
    assert response.status_code == 422
    assert response.json()["detail"] == REVIEW_ERROR
    assert client.get(f"/api/projects/{project_id}").json()["reviews"] == {}


def test_a_review_without_a_body_gives_the_german_422(client, reviewable):
    project_id, (finding_id, *_) = reviewable
    response = client.put(f"/api/projects/{project_id}/findings/{finding_id}/review")
    assert response.status_code == 422
    assert response.json()["detail"] == REVIEW_ERROR


def test_a_comment_of_exactly_2000_characters_is_accepted(client, reviewable):
    project_id, (finding_id, *_) = reviewable
    response = review(client, project_id, finding_id, status="confirmed", comment="x" * 2000)
    assert response.status_code == 200 and len(response.json()["comment"]) == 2000


def test_deleting_a_project_removes_its_reviews(client, reviewable):
    project_id, (finding_id, *_) = reviewable
    review(client, project_id, finding_id, status="rejected", comment="weg damit")

    def review_rows() -> int:
        connection = sqlite3.connect(get_settings().database_path)
        try:
            return connection.execute("SELECT COUNT(*) FROM finding_review").fetchone()[0]
        finally:
            connection.close()

    assert review_rows() == 1
    assert client.delete(f"/api/projects/{project_id}").status_code == 204
    assert review_rows() == 0


def test_review_logs_contain_no_comment_text(client, reviewable, caplog):
    caplog.set_level("DEBUG")
    project_id, (finding_id, *_) = reviewable
    review(client, project_id, finding_id, status="rejected", comment="GEHEIMER KOMMENTARTEXT")
    messages = " ".join(record.getMessage() for record in caplog.records)
    assert "finding_reviewed" in messages and "status=rejected" in messages
    assert "GEHEIMER" not in messages


def test_an_existing_database_without_the_review_table_still_opens(client, reviewable):
    project_id, (finding_id, *_) = reviewable
    connection = sqlite3.connect(get_settings().database_path)
    try:
        connection.execute("DROP TABLE finding_review")
        connection.commit()
    finally:
        connection.close()
    store = Store(get_settings().database_path)  # CREATE TABLE IF NOT EXISTS adds the table
    assert store.get(project_id).reviews == {}
    stored = store.set_review(
        project_id, finding_id, FindingReviewUpdate(status="rejected", comment="")
    )
    assert stored is not None and stored.status.value == "rejected"


# --- Runtime: a 2,000-item BoQ through the whole API (parse, rules, store) -----------------------

LARGE_NAMESPACE = "http://www.gaeb.de/GAEB_DA_XML/DA83/3.2"


def synthetic_large_x83(titles: int = 20, items_per_title: int = 100) -> bytes:
    """SYNTHETIC X83 with 2,000 items built in code (no real BoQ data).

    The element structure is the one verified on the supplied files: GAEB > Award > {DP, BoQ >
    {BoQInfo > BoQBkdn*, BoQBody > BoQCtgy > {LblTx, BoQBody > Itemlist > Item}}}. 100 texts
    repeat about 20 times each with varying units and quantities, so that R07 and R08 have real
    comparison work to do.
    """
    trades = ["Rohr", "Kabel", "Dämmung", "Putz", "Anstrich", "Fliese", "Estrich", "Pumpe"]
    units = ["m", "St", "kg"]
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>\n',
        "<!-- SYNTHETIC TEST FIXTURE (generated in test_api.py) - not real BoQ data -->\n",
        f'<GAEB xmlns="{LARGE_NAMESPACE}"><Award><DP>83</DP><BoQ>',
        "<BoQInfo>",
        "<BoQBkdn><Type>BoQLevel</Type><Length>2</Length></BoQBkdn>",
        "<BoQBkdn><Type>Item</Type><Length>4</Length></BoQBkdn>",
        "</BoQInfo><BoQBody>",
    ]
    index = 0
    for title in range(1, titles + 1):
        parts.append(
            f'<BoQCtgy ID="c{title}" RNoPart="{title:02d}">'
            f"<LblTx><p><span>Synthetischer Titel {title}</span></p></LblTx>"
            "<BoQBody><Itemlist>"
        )
        for position in range(1, items_per_title + 1):
            text_id = index % 100
            trade = trades[text_id % len(trades)]
            quantity = 1 + (index * 7) % 40
            unit = units[(index // 100) % len(units)]
            parts.append(
                f'<Item ID="i{index}" RNoPart="{position:04d}">'
                f"<Qty>{quantity}.000</Qty><QU>{unit}</QU>"
                "<Description><CompleteText>"
                "<DetailTxt><Text><p>"
                f"Synthetischer Langtext zu {trade} Typ {20 + text_id}, Ausführung nach Vorgabe."
                "</p></Text></DetailTxt>"
                "<OutlineText><OutlTxt><TextOutlTxt><p>"
                f"Synthetisch {trade} Typ {20 + text_id} liefern und montieren"
                "</p></TextOutlTxt></OutlTxt></OutlineText>"
                "</CompleteText></Description></Item>"
            )
            index += 1
        parts.append("</Itemlist></BoQBody></BoQCtgy>")
    parts.append("</BoQBody></BoQ></Award></GAEB>")
    return "".join(parts).encode("utf-8")


def test_upload_of_2000_item_synthetic_x83_returns_findings_in_under_5_seconds(client):
    data = synthetic_large_x83()
    started = time.perf_counter()
    response = client.post(
        "/api/projects", files={"file": ("synthetisch-2000.x83", data, "application/xml")}
    )
    elapsed = time.perf_counter() - started
    assert response.status_code == 200
    body = response.json()
    assert body["project"]["import_log"]["item_count"] == 2000
    assert len(body["items"]) == 2000 and len(body["nodes"]) == 20
    assert elapsed < 5, f"{elapsed:.2f} s"
    # The document really exercises the comparison rules.
    assert {"R07", "R08"} & {finding["check_id"] for finding in body["findings"]}
    # 100 texts repeat 20 times each: R07 reports one finding per text cluster (it used to
    # report one per pair, about 16,600 findings for this file).
    duplicates = [finding for finding in body["findings"] if finding["check_id"] == "R07"]
    assert 0 < len(duplicates) <= 100
    assert max(len(finding["item_numbers"]) for finding in duplicates) >= 20
    assert body["project"]["import_log"]["unreadable"] == []


# ------------------------------------------------------------------ GAEB 90 (D83/D84/D86)

GAEB2000_MESSAGE = (
    "GAEB 2000 (.p8x) wird nicht unterstützt, da keine Beispieldatei vorliegt. "
    "Bitte als GAEB DA XML (.x83, .x84, .x86) oder GAEB 90 (.d83, .d84, .d86) exportieren."
)


def test_upload_of_a_real_d86_gives_priced_findings_with_value_shares(client, real_file):
    response = upload(client, D86_LV24069, real_file(D86_LV24069).read_bytes())
    assert response.status_code == 200
    body = AnalysisResult.model_validate(response.json())
    project = body.project
    assert (project.source_format, project.exchange_phase) == ("gaeb90", "86")
    log = project.import_log
    assert (log.item_count, log.title_count) == (197, 35)
    assert (log.total_status, log.total_amount) == ("priced", Decimal("536991.65"))
    assert log.unreadable == []
    assert body.findings, "the 38 items of title 8 without quantity and unit are reported"
    checks = {finding.check_id for finding in body.findings}
    assert {"R01", "R02", "R05"} <= checks
    # The file is priced, so every finding that references items has a share of the total.
    referencing = [finding for finding in body.findings if finding.item_ids]
    assert referencing and all(f.value_share is not None for f in referencing)
    assert all(Decimal("0") <= f.value_share <= Decimal("100") for f in referencing)
    assert any(f.value_share > 0 for f in referencing)


@pytest.mark.parametrize("name", ["lv.d83", "lv.D84", "LV.D86", "lv.d86"])
def test_the_gaeb90_extensions_are_accepted_in_any_case(client, name):
    response = upload(client, name, small_document("84" if "84" in name else "86"))
    assert response.status_code == 200
    assert response.json()["project"]["source_format"] == "gaeb90"
    assert len(response.json()["items"]) == 5


def test_a_bid_d84_reports_the_skipped_checks_as_one_german_warning(client):
    response = upload(client, "angebot.d84", small_document("84"))
    assert response.status_code == 200
    body = response.json()
    warnings = [w["message"] for w in body["project"]["import_log"]["warnings"]]
    skipped = [w for w in warnings if "nicht ausgeführt" in w]
    assert skipped == [
        "Die Prüfungen R05, R06, R07, R08, R09 wurden nicht ausgeführt: die Datei enthält "
        "keine Positionstexte (Angebotsabgabe D84). Bitte das zugehörige LV (D83 oder D86) "
        "hochladen."
    ]
    assert not {"R05", "R06", "R07", "R08", "R09"} & {f["check_id"] for f in body["findings"]}


def test_a_real_price_only_d84_skips_the_checks_for_missing_fields(client, real_file):
    response = upload(client, D84_STBA, real_file(D84_STBA).read_bytes())
    assert response.status_code == 200
    body = response.json()
    log = body["project"]["import_log"]
    assert (log["item_count"], log["total_status"]) == (249, "priced")
    assert log["total_amount"] in ("897305.45", 897305.45)
    messages = [w["message"] for w in log["warnings"]]
    assert any(
        "nicht ausgeführt" in m and "Mengen/Einheiten/Positionstexte" in m for m in messages
    )
    assert not {"R01", "R02", "R05"} & {f["check_id"] for f in body["findings"]}


def test_a_real_bid_d84_skips_the_text_checks(client, real_file):
    response = upload(client, D84_ANGEBOT, real_file(D84_ANGEBOT).read_bytes())
    assert response.status_code == 200
    body = response.json()
    assert body["project"]["import_log"]["item_count"] == 274
    assert not {"R05", "R07", "R08", "R09"} & {f["check_id"] for f in body["findings"]}


@pytest.mark.parametrize("name", ["x.P83", "x.p81", "x.p86", "x.P8X", "x.p8x"])
def test_gaeb_2000_gives_the_german_not_supported_message(client, name):
    response = upload(client, name, b"irrelevant", "application/octet-stream")
    assert response.status_code == 422
    assert response.json()["detail"] == GAEB2000_MESSAGE
    assert not get_settings().upload_dir.exists() or not list(get_settings().upload_dir.iterdir())


def test_the_unsupported_format_message_lists_the_gaeb90_extensions(client):
    response = upload(client, "lv.docx", b"x", "application/octet-stream")
    assert response.status_code == 422
    assert ".d83, .d84, .d86" in response.json()["detail"]


def test_a_damaged_d86_gives_200_with_an_unreadable_entry_and_partial_results(client):
    lines = small_document("86").decode("cp850").split("\r\n")[:-1]
    lines[20] = lines[20][:50]
    data = ("\r\n".join(lines) + "\r\n").encode("cp850")
    response = upload(client, "beschaedigt.d86", data)
    assert response.status_code == 200
    body = response.json()
    unreadable = body["project"]["import_log"]["unreadable"]
    assert [entry["line"] for entry in unreadable] == [21]
    assert "beschädigt" in unreadable[0]["message"]
    assert len(body["items"]) == 5


def test_a_d86_with_xml_content_gives_german_422_and_stores_nothing(client, defects_bytes):
    response = upload(client, "falsch.D86", defects_bytes)
    assert response.status_code == 422
    assert "GAEB-90-Datei" in response.json()["detail"]
    assert "Bitte als .x83/.x84/.x86 hochladen." in response.json()["detail"]
    assert not get_settings().upload_dir.exists() or not list(get_settings().upload_dir.iterdir())


def test_an_empty_d83_gives_german_422(client):
    response = upload(client, "leer.d83", b"")
    assert response.status_code == 422
    assert "ist leer" in response.json()["detail"]


def test_an_xml_file_with_a_gaeb90_content_is_not_mistaken_for_one(client):
    # The extension decides: a D86 payload under .x83 is a damaged XML file, not GAEB 90.
    response = upload(client, "falsch.x83", small_document("86"))
    assert response.status_code == 422
    assert "XML" in response.json()["detail"]


def test_gaeb90_logs_contain_only_counts(client, caplog, real_file):
    import logging

    with caplog.at_level(logging.INFO):
        response = upload(client, D86_LV24069, real_file(D86_LV24069).read_bytes())
    assert response.status_code == 200
    text = " ".join(record.getMessage() for record in caplog.records)
    assert "format=gaeb90" in text and "items=197" in text
    for item in response.json()["items"][:20]:
        assert item["short_text"] not in text
