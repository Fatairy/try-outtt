import hashlib
import time
from decimal import Decimal

from conftest import NUMMER_001, PROJEKT_004, SAS_501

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
