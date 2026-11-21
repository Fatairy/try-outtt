import hashlib
import json
import time
from decimal import Decimal

import pytest
from conftest import NUMMER_001, PROJEKT_004, SAS_501
from excel_builders import make_xlsx

from app import service
from app.config import get_settings
from app.rules import registry
from app.schemas import AnalysisResult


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


def test_broken_xml_gives_german_422(client, real_file):
    truncated = real_file(PROJEKT_004).read_bytes()[:2000]
    response = upload(client, PROJEKT_004, truncated)
    assert response.status_code == 422
    assert "abgeschnitten" in response.json()["detail"]
    assert not get_settings().upload_dir.exists() or not list(get_settings().upload_dir.iterdir())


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
