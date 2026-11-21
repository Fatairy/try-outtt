import re
import sqlite3

import pytest
from conftest import NUMMER_001, PROJEKT_004
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import project_details, service
from app.config import get_settings
from app.main import app as main_app
from app.project_details import setup

SYNTHETIC = """<?xml version="1.0" encoding="UTF-8"?>
<GAEB xmlns="{ns}">
  <GAEBInfo><Version>3.2</Version></GAEBInfo>
  <PrjInfo><NamePrj>4711</NamePrj><LblPrj>Neubau Halle</LblPrj></PrjInfo>
  <Award><DP>83</DP>
    <OWN><Address><Name1>Stadtwerke Beispiel</Name1></Address></OWN>
    <BoQ><BoQInfo><Name>01</Name><LblBoQ>Rohbau</LblBoQ></BoQInfo>
      <BoQBody><BoQCtgy RNoPart="01"><LblTx>Titel</LblTx><BoQBody><Itemlist>
        <Item RNoPart="0010"><Description><CompleteText><OutlineText>
          <OutlTxt><TextOutlTxt><span>Kurz</span></TextOutlTxt></OutlTxt>
        </OutlineText></CompleteText></Description></Item>
      </Itemlist></BoQBody></BoQCtgy></BoQBody></BoQ></Award></GAEB>"""


@pytest.fixture
def api():
    test_app = FastAPI()
    setup(test_app)
    # The upload endpoint of the real app shares the same data directory.
    return TestClient(test_app), TestClient(main_app)


def upload(main, name, data):
    response = main.post("/api/projects", files={"file": (name, data, "application/xml")})
    assert response.status_code == 200, response.text
    return response.json()["project"]["id"]


def bare() -> bytes:
    """Valid GAEB XML without any project metadata."""
    data = synthetic().decode()
    data = re.sub(r"<PrjInfo>.*?</PrjInfo>|<OWN>.*?</OWN>|<LblBoQ>.*?</LblBoQ>", "", data, flags=re.S)
    return data.encode()


def synthetic(ns="http://www.gaeb.de/GAEB_DA_XML/DA83/3.2") -> bytes:
    return SYNTHETIC.format(ns=ns).encode()


def test_unknown_project_404(api):
    details, _ = api
    for response in (
        details.get("/api/projects/nope/details"),
        details.patch("/api/projects/nope/details", json={"name": "x"}),
    ):
        assert response.status_code == 404
        assert response.json()["detail"] == "Projekt nicht gefunden."


def test_mock_fallback_stable(api):
    details, main = api
    project_id = upload(main, "x.X83", bare())
    first = details.get(f"/api/projects/{project_id}/details").json()
    second = details.get(f"/api/projects/{project_id}/details").json()
    assert first == second
    assert first["project_id"] == project_id and first["updated_at"] is None
    fields = first["fields"]
    assert fields["description"]["value"] == (
        "Demobeschreibung — Projektumfang vom Nutzer zu ergänzen."
    )
    number = project_details.mock_number(project_id)
    assert 1 <= int(number) <= 999 and len(number) == 3
    assert fields["name"]["value"] == f"Demo-Bauvorhaben {number}"
    assert fields["client"]["value"] == f"Musterauftraggeber {number}"
    for field in fields.values():
        assert field["provenance"] == "mock"
        assert field["locator"] is None and field["source_value"] is None


def test_mock_number_deterministic():
    assert project_details.mock_number("abc") == project_details.mock_number("abc")
    assert project_details.mock_values("abc")["name"].startswith("Demo-Bauvorhaben ")


@pytest.mark.parametrize("ns", ["http://www.gaeb.de/GAEB_DA_XML/DA83/3.2", "urn:other:ns", ""])
def test_source_extraction_namespace_independent(api, ns):
    details, main = api
    data = synthetic(ns)
    if not ns:
        data = data.replace(b' xmlns=""', b"")
    project_id = upload(main, "s.X83", data)
    fields = details.get(f"/api/projects/{project_id}/details").json()["fields"]
    assert fields["name"] == {
        "value": "Neubau Halle", "provenance": "source",
        "locator": "GAEB/PrjInfo/LblPrj", "source_value": "Neubau Halle",
    }
    assert fields["client"]["value"] == "Stadtwerke Beispiel"
    assert fields["client"]["locator"] == "GAEB/Award/OWN/Address/Name1"
    assert fields["description"]["value"] == "Rohbau"
    assert {f["provenance"] for f in fields.values()} == {"source"}


def test_name_falls_back_to_nameprj():
    data = synthetic().replace(b"<LblPrj>Neubau Halle</LblPrj>", b"")
    found = project_details.extract_source_fields(data)
    assert found["name"] == ("4711", "GAEB/PrjInfo/NamePrj")


def test_unreadable_source_falls_back_to_mock():
    assert project_details.extract_source_fields(b"<GAEB><broken") == {}
    assert project_details.extract_source_fields(b"") == {}
    xxe = b'<!DOCTYPE g [<!ENTITY e SYSTEM "file:///etc/passwd">]><GAEB><PrjInfo><LblPrj>&e;</LblPrj></PrjInfo></GAEB>'
    assert "root:" not in str(project_details.extract_source_fields(xxe))


def test_user_edit_overrides_and_clearing_restores(api):
    details, main = api
    project_id = upload(main, "s.X83", synthetic())
    url = f"/api/projects/{project_id}/details"
    body = details.patch(url, json={"name": "  Mein Projekt  ", "client": "Bauherr GmbH"}).json()
    name, client, desc = (body["fields"][k] for k in ("name", "client", "description"))
    assert name["value"] == "Mein Projekt" and name["provenance"] == "user"
    assert name["source_value"] == "Neubau Halle"
    assert client["provenance"] == "user" and desc["provenance"] == "source"
    assert body["updated_at"]
    # Partial update keeps the other edit; reload persists.
    details.patch(url, json={"description": "Eigene Beschreibung"})
    again = details.get(url).json()["fields"]
    assert again["name"]["value"] == "Mein Projekt"
    assert again["description"]["value"] == "Eigene Beschreibung"
    # Empty string and null clear back to source.
    cleared = details.patch(url, json={"name": "   ", "client": None}).json()["fields"]
    assert cleared["name"]["provenance"] == "source" and cleared["name"]["value"] == "Neubau Halle"
    assert cleared["client"]["value"] == "Stadtwerke Beispiel"
    assert cleared["description"]["provenance"] == "user"


def test_user_edit_over_mock_and_clear(api):
    details, main = api
    project_id = upload(main, "p.X83", bare())
    url = f"/api/projects/{project_id}/details"
    assert details.patch(url, json={"name": "Eigen"}).json()["fields"]["name"]["provenance"] == "user"
    restored = details.patch(url, json={"name": ""}).json()["fields"]["name"]
    assert restored["provenance"] == "mock"


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "x" * 201},
        {"client": "x" * 201},
        {"description": "x" * 2001},
        {"name": 5},
        {"unbekannt": "x"},
    ],
)
def test_validation_422(api, payload):
    details, main = api
    project_id = upload(main, "s.X83", synthetic())
    response = details.patch(f"/api/projects/{project_id}/details", json=payload)
    assert response.status_code == 422


def test_length_message_german_and_limits_accepted(api):
    details, main = api
    project_id = upload(main, "s.X83", synthetic())
    url = f"/api/projects/{project_id}/details"
    response = details.patch(url, json={"name": "x" * 201})
    assert "200 Zeichen" in response.json()["detail"]
    ok = details.patch(url, json={"name": "x" * 200, "description": "y" * 2000})
    assert ok.status_code == 200


def test_cascade_delete_removes_details(api):
    details, main = api
    project_id = upload(main, "s.X83", synthetic())
    details.patch(f"/api/projects/{project_id}/details", json={"name": "Eigen"})
    path = get_settings().database_path
    with sqlite3.connect(path) as connection:
        count = "SELECT COUNT(*) FROM project_details WHERE project_id = ?"
        assert connection.execute(count, (project_id,)).fetchone()[0] == 1
    assert service.delete_project(project_id) is True
    with sqlite3.connect(path) as connection:
        assert connection.execute(count, (project_id,)).fetchone()[0] == 0
    assert details.get(f"/api/projects/{project_id}/details").status_code == 404


def test_gaeb90_upload_has_no_source_fields(api, real_file):
    details, main = api
    from conftest import D84_ANGEBOT

    project_id = upload(main, D84_ANGEBOT, real_file(D84_ANGEBOT).read_bytes())
    fields = details.get(f"/api/projects/{project_id}/details").json()["fields"]
    assert {f["provenance"] for f in fields.values()} == {"mock"}


def test_real_x83_projekt_004(api, real_file):
    details, main = api
    project_id = upload(main, PROJEKT_004, real_file(PROJEKT_004).read_bytes())
    fields = details.get(f"/api/projects/{project_id}/details").json()["fields"]
    assert fields["name"]["value"] == "[PROJEKT_004]"  # anonymised placeholder stays source
    assert fields["name"]["provenance"] == "source"
    assert fields["name"]["locator"] == "GAEB/PrjInfo/LblPrj"
    assert fields["client"]["provenance"] == "mock"


def test_real_x83_nummer_001_client(api, real_file):
    details, main = api
    project_id = upload(main, NUMMER_001, real_file(NUMMER_001).read_bytes())
    fields = details.get(f"/api/projects/{project_id}/details").json()["fields"]
    assert fields["client"]["value"] == "[FIRMA_005]"
    assert fields["client"]["provenance"] == "source"
