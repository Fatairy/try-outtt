from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.importers import parse_gaeb90, parse_gaeb_xml
from app.main import app
from app.schemas import BoQDocument

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
DATASET_CANDIDATES = (
    ROOT / "Dataset" / "Challenge A Dataset",
    ROOT / "Challenge A Dataset",
)

PROJEKT_004 = "GAEB-[PROJEKT_004].X83"
NUMMER_001 = "[NUMMER_001]_leer.X83"
NUMMER_8209 = "8209.003_Leistungsverzeichnis_leer.X83"
SAS_501 = "501-24-01_GAEB-XML_sas.x83"
REAL_XML_FILES = (PROJEKT_004, NUMMER_8209, NUMMER_001, SAS_501)

D83_8209 = "8209.003_Leistungsverzeichnis_leer.D83"
D84_ANGEBOT = "Angebot AN24-0305.D84"
D84_STBA = "StBALV23040.D84"
D86_STBA = "StBALV23040.D86"
D86_LV24069 = "[ORT_024] LV24069.D86"
REAL_GAEB90_FILES = (D83_8209, D84_ANGEBOT, D84_STBA, D86_STBA, D86_LV24069)

PDF_PROJEKT_004 = "LV-Ausdruck-[PROJEKT_004].pdf"
PDF_ANGEBOT = "Angebot AN24-0305.pdf"
PDF_LV = "Leistungsverzeichnis.pdf"
PDF_LV_LEER = "Leistungsverzeichnis_leer.pdf"
PDF_ABGABE = "Abgabe LV.pdf"
PDF_HEM = "HEM2301-2_Gesamt-LV.pdf"


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    """Every test works on its own database and upload directory."""
    monkeypatch.setenv("BOQ_DATA_DIR", str(tmp_path / "boq-data"))
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def dataset_dir() -> Path:
    for candidate in DATASET_CANDIDATES:
        if candidate.is_dir():
            return candidate
    searched = ", ".join(str(path) for path in DATASET_CANDIDATES)
    pytest.skip(f"Original dataset not found (looked in: {searched})")


@pytest.fixture(scope="session")
def real_file(dataset_dir):
    def locate(name: str) -> Path:
        path = dataset_dir / name
        if not path.is_file():
            pytest.skip(f"Dataset file missing: {name}")
        return path

    return locate


@pytest.fixture(scope="session")
def real_documents(real_file) -> dict[str, BoQDocument]:
    return {
        name: parse_gaeb_xml(real_file(name).read_bytes(), name) for name in REAL_XML_FILES
    }


@pytest.fixture(scope="session")
def real_gaeb90_documents(real_file) -> dict[str, BoQDocument]:
    return {
        name: parse_gaeb90(real_file(name).read_bytes(), name) for name in REAL_GAEB90_FILES
    }


@pytest.fixture(scope="session")
def defects_bytes() -> bytes:
    return (FIXTURES / "synthetic_defects_x83.xml").read_bytes()


@pytest.fixture(scope="session")
def priced_bytes() -> bytes:
    return (FIXTURES / "synthetic_priced_x84.xml").read_bytes()


@pytest.fixture(scope="session")
def r09_r10_bytes() -> bytes:
    return (FIXTURES / "synthetic_r09_r10_x84.xml").read_bytes()


@pytest.fixture(scope="session")
def r09_r10_document(r09_r10_bytes) -> BoQDocument:
    return parse_gaeb_xml(r09_r10_bytes, "synthetic_r09_r10_x84.xml")


@pytest.fixture(scope="session")
def defects_document(defects_bytes) -> BoQDocument:
    return parse_gaeb_xml(defects_bytes, "synthetic_defects_x83.xml")


@pytest.fixture(scope="session")
def priced_document(priced_bytes) -> BoQDocument:
    return parse_gaeb_xml(priced_bytes, "synthetic_priced_x84.xml")


@pytest.fixture
def client():
    return TestClient(app)
