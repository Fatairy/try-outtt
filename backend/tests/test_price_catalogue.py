"""Person A: price catalogue (SQLite), importers, index CSV, Glueck Kies adapter, CLI.

All data in this module is SYNTHETIC (fake suppliers, fake prices); no network, no data/ access.
"""

import hashlib
import json
import sqlite3
import sys
from types import SimpleNamespace
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import get_settings
from app.database import Store
from app.pricing import catalogue
from app.pricing.catalogue import (
    CostBasis,
    PriceObservation,
    PriceSource,
    ReviewStatus,
    TaxBasis,
)


def make_source(source_id: str = "SYN_SRC_1", **overrides) -> PriceSource:
    values = {
        "source_id": source_id,
        "supplier": "SYNTHETIC Supplier",
        "url": "https://example.invalid/list",
        "retrieval_date": "2026-11-20",
        "effective_date": "2026-04-01",
    }
    values.update(overrides)
    return PriceSource(**values)


def make_obs(**overrides) -> PriceObservation:
    values = {
        "observation_id": "SYN-1",
        "source_id": "SYN_SRC_1",
        "supplier": "SYNTHETIC Supplier",
        "source_url": "https://example.invalid/list",
        "locator": "S. 1",
        "cost_basis": CostBasis.material_supply,
        "specification": "SYNTHETIC concrete aggregate",
        "price": "23.54",
        "unit": "t",
        "effective_date": "2026-04-01",
        "retrieval_date": "2026-11-20",
        "material_family": "concrete_aggregate",
        "material_key": "concrete_aggregate|0-8",
        "tax_basis": TaxBasis.net,
        "review_status": ReviewStatus.accepted,
    }
    values.update(overrides)
    return PriceObservation(**values)


def table_names(path) -> set[str]:
    connection = sqlite3.connect(path)
    try:
        rows = connection.execute("SELECT name FROM sqlite_master").fetchall()
    finally:
        connection.close()
    return {row[0] for row in rows}


# ---------------------------------------------------------------- A1


def test_init_is_idempotent():
    path = get_settings().database_path
    catalogue.init_catalogue()
    catalogue.init_catalogue()
    names = table_names(path)
    assert {"price_source", "price_observation", "price_index", "idx_price_obs_lookup"} <= names


def test_foreign_keys_enabled_per_connection():
    catalogue.init_catalogue()
    with catalogue.connect() as connection:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    with catalogue.connect() as connection:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1


@pytest.mark.parametrize("bad", [23.54, float("nan"), "NaN", "Infinity", "abc", "23,54"])
def test_observation_rejects_float_and_non_finite_price(bad):
    with pytest.raises(ValidationError):
        make_obs(price=bad)


def test_observation_accepts_decimal_string_and_none():
    assert make_obs(price="23.540").price == "23.540"
    assert make_obs(price=None).price is None


def test_existing_project_tables_untouched():
    path = get_settings().database_path
    Store(path)
    catalogue.init_catalogue()
    Store(path)
    names = table_names(path)
    assert {"project", "item", "finding", "price_observation"} <= names


# ---------------------------------------------------------------- A2


@pytest.fixture
def db():
    catalogue.init_catalogue()
    return get_settings().database_path


def stored(column: str, observation_id: str = "SYN-1"):
    with catalogue.connect() as connection:
        row = connection.execute(
            f"SELECT {column} FROM price_observation WHERE observation_id = ?", (observation_id,)
        ).fetchone()
    return row[0] if row else None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("m³", "m3"),
        ("m3", "m3"),
        ("m²", "m2"),
        ("m2", "m2"),
        ("t", "t"),
        ("  psch ", "psch"),
        ("", None),
        (None, None),
    ],
)
def test_normalize_unit(raw, expected):
    assert catalogue.normalize_unit(raw) == expected


def test_canonical_decimal_keeps_cent_scale_and_drops_exponent():
    assert catalogue.canonical_decimal("23.540") == "23.54"
    assert catalogue.canonical_decimal("168") == "168.00"
    assert catalogue.canonical_decimal("168.00") == "168.00"
    assert catalogue.canonical_decimal("1E+2") == "100.00"
    assert catalogue.canonical_decimal("0.0125") == "0.0125"


def test_same_quote_twice_is_stored_once(db):
    source = make_source()
    first = catalogue.upsert_observations([make_obs()], source)
    second = catalogue.upsert_observations(
        [make_obs(retrieval_date="2026-12-31", price="23.540")], source
    )
    assert first == (1, 0)
    assert second == (0, 1)
    assert stored("retrieval_date") == "2026-11-20"


def test_changed_price_with_same_id_is_kept_as_new_row(db):
    source = make_source()
    catalogue.upsert_observations([make_obs()], source)
    inserted, skipped = catalogue.upsert_observations([make_obs(price="25.00")], source)
    assert (inserted, skipped) == (1, 0)
    with catalogue.connect() as connection:
        count = connection.execute("SELECT COUNT(*) FROM price_observation").fetchone()[0]
    assert count == 2


def test_source_mismatch_is_rejected(db):
    with pytest.raises(ValueError):
        catalogue.upsert_observations([make_obs(source_id="OTHER")], make_source())


def test_cost_basis_separation(db):
    source = make_source()
    catalogue.upsert_observations(
        [
            make_obs(observation_id="A"),
            make_obs(
                observation_id="B",
                cost_basis=CostBasis.installed_selling_rate,
                review_status=ReviewStatus.ready,
            ),
        ],
        source,
    )
    found = catalogue.list_candidates("concrete_aggregate|0-8", "t", None)
    assert {o.observation_id: o.cost_basis for o in found} == {
        "A": CostBasis.material_supply,
        "B": CostBasis.installed_selling_rate,
    }


def test_variants_not_merged(db):
    source = make_source()
    rows = [
        make_obs(observation_id="V8", product_code="130099", material_key="concrete_aggregate|0-8"),
        make_obs(
            observation_id="V16", product_code="130053", material_key="concrete_aggregate|0-16"
        ),
    ]
    assert catalogue.upsert_observations(rows, source) == (2, 0)
    assert len(catalogue.list_candidates("concrete_aggregate|0-8", "t", None)) == 1
    assert len(catalogue.list_candidates("concrete_aggregate|0-16", "t", None)) == 1


def test_material_key_builder():
    concrete = catalogue.build_material_key(
        "ready_mix_concrete",
        {
            "strength_class": "C20/25",
            "exposure_class": "XC1",
            "consistency": "C3",
            "maximum_aggregate_mm": "16",
        },
    )
    assert concrete == "ready_mix_concrete|C20/25|XC1|C3|16"
    assert catalogue.build_material_key("kies", {"grading": "0 - 32 mm"}) == "kies|0-32"
    assert (
        catalogue.build_material_key("splitt", {"grading": "2-5", "qualifier": "gebrochen"})
        == "splitt|2-5|gebrochen"
    )
    assert catalogue.build_material_key("berlin_road", {}) == "berlin_road"


def test_family_slug_and_alias():
    assert catalogue.family_slug("Frost-protection gravel") == "frostschutzkies"
    assert catalogue.family_slug("Frostschutzkies") == "frostschutzkies"
    assert catalogue.family_slug("Ready-mix concrete") == "ready_mix_concrete"
    assert catalogue.family_slug("Gebrochenes Straßenbaumaterial") == (
        "gebrochenes_strassenbaumaterial"
    )


def test_decimal_text_round_trip(db):
    source = make_source()
    catalogue.upsert_observations(
        [
            make_obs(observation_id="D1", price="23.540", raw_price="23,540"),
            make_obs(observation_id="D2", price="168.00", product_code="x"),
        ],
        source,
    )
    assert stored("price", "D1") == "23.540"
    assert stored("price", "D2") == "168.00"
    assert stored("typeof(price)", "D1") == "text"
    with catalogue.connect() as connection:
        types = {
            row["name"]: row["type"]
            for row in connection.execute("PRAGMA table_info(price_observation)")
        }
    assert types["price"] == "TEXT"
    assert types["raw_price"] == "TEXT"
    got = catalogue.list_candidates("concrete_aggregate|0-8", "t", None)
    assert Decimal(got[0].price) == Decimal("23.54")


def test_list_candidates_filters_key_unit_region_and_excludes_rejected(db):
    source = make_source()
    catalogue.upsert_observations(
        [
            make_obs(observation_id="K1", region="Region A"),
            make_obs(observation_id="K2", region="Region B", price="30.00"),
            make_obs(observation_id="K3", unit="m3", price="31.00"),
            make_obs(observation_id="K4", material_key="other|1", price="32.00"),
            make_obs(observation_id="K5", review_status=ReviewStatus.rejected, price="33.00"),
            make_obs(observation_id="K6", review_status=ReviewStatus.needs_review, price="34.00"),
        ],
        source,
    )
    key = "concrete_aggregate|0-8"
    assert [o.observation_id for o in catalogue.list_candidates(key, "t", None)] == [
        "K1",
        "K2",
        "K6",
    ]
    assert [o.observation_id for o in catalogue.list_candidates(key, "t", "Region B")] == ["K2"]
    assert [o.observation_id for o in catalogue.list_candidates(key, "m3", None)] == ["K3"]
    assert catalogue.list_candidates(key, "m³", None)[0].observation_id == "K3"
    assert catalogue.list_candidates(key, None, None) == []
    assert catalogue.list_candidates("missing|key", "t", None) == []
    review = {o.observation_id: o.review_status for o in catalogue.list_candidates(key, "t", None)}
    assert review["K6"] == ReviewStatus.needs_review


def test_list_candidates_sorted_by_id_not_price_text(db):
    source = make_source()
    catalogue.upsert_observations(
        [
            make_obs(observation_id="B", price="9.00"),
            make_obs(observation_id="A", price="100.00"),
        ],
        source,
    )
    got = catalogue.list_candidates("concrete_aggregate|0-8", "t", None)
    assert [o.observation_id for o in got] == ["A", "B"]


def test_catalogue_version_stable_without_change_and_changes_on_accepted_change(db):
    source = make_source()
    empty = catalogue.catalogue_version()
    assert empty.startswith("cat-") and len(empty) == 4 + 16
    catalogue.upsert_observations([make_obs()], source)
    v1 = catalogue.catalogue_version()
    assert v1 != empty
    catalogue.upsert_observations([make_obs(retrieval_date="2027-01-01")], source)
    assert catalogue.catalogue_version() == v1
    catalogue.upsert_observations(
        [make_obs(observation_id="NR", price="99.00", review_status=ReviewStatus.needs_review)],
        source,
    )
    assert catalogue.catalogue_version() == v1
    catalogue.upsert_observations([make_obs(observation_id="NEW", price="50.00")], source)
    v2 = catalogue.catalogue_version()
    assert v2 != v1
    catalogue.set_review_status("NEW", ReviewStatus.rejected)
    assert catalogue.catalogue_version() == v1


# ---------------------------------------------------------------- A3

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "pricing"
UNIT_PRICES = FIXTURE_DIR / "synthetic_unit_prices"
PRICE_CATALOGUE = FIXTURE_DIR / "synthetic_price_catalogue.json"


def sha256_of(*paths: Path) -> str:
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.read_bytes())
    return digest.hexdigest()


def counts_by_basis() -> dict[tuple[str, str], int]:
    with catalogue.connect() as connection:
        rows = connection.execute(
            "SELECT cost_basis, review_status, COUNT(*) AS n FROM price_observation "
            "GROUP BY cost_basis, review_status"
        ).fetchall()
    return {(row["cost_basis"], row["review_status"]): row["n"] for row in rows}


def all_rows(where: str = "1=1") -> list[sqlite3.Row]:
    with catalogue.connect() as connection:
        return connection.execute(
            f"SELECT * FROM price_observation WHERE {where} ORDER BY observation_id"
        ).fetchall()


def import_both():
    first = catalogue.import_unit_prices(UNIT_PRICES)
    second = catalogue.import_price_catalogue(PRICE_CATALOGUE)
    return first, second


def test_import_twice_same_counts(db):
    before = sha256_of(
        UNIT_PRICES / "sources.json", UNIT_PRICES / "unit_price_references.json", PRICE_CATALOGUE
    )
    first = import_both()
    counts = counts_by_basis()
    version = catalogue.catalogue_version()
    assert first[0]["inserted"] == 5
    assert first[1]["inserted"] == 4
    again = import_both()
    assert again[0]["inserted"] == 0 and again[1]["inserted"] == 0
    assert counts_by_basis() == counts
    assert catalogue.catalogue_version() == version
    assert counts == {
        ("material_supply", "accepted"): 4,
        ("planning_benchmark", "accepted"): 1,
        ("installed_selling_rate", "ready"): 2,
        ("installed_selling_rate", "needs_review"): 2,
    }
    after = sha256_of(
        UNIT_PRICES / "sources.json", UNIT_PRICES / "unit_price_references.json", PRICE_CATALOGUE
    )
    assert before == after


def test_unknown_price_date_stays_null(db):
    import_both()
    rows = all_rows("cost_basis = 'installed_selling_rate'")
    assert len(rows) == 4
    assert all(row["effective_date"] is None for row in rows)
    with catalogue.connect() as connection:
        sources = connection.execute(
            "SELECT effective_date FROM price_source WHERE source_id LIKE 'SYN_PROJECT%'"
        ).fetchall()
    assert [row[0] for row in sources] == [None, None]


def test_installed_rows_never_direct_cost_and_keep_review_reasons(db):
    import_both()
    assert all_rows("cost_basis = 'direct_cost'") == []
    rows = {row["observation_id"]: row for row in all_rows("cost_basis = 'installed_selling_rate'")}
    flagged = rows["SYN_PROJECT_ONE:1.1.20"]
    assert flagged["review_status"] == "needs_review"
    assert json.loads(flagged["review_reasons_json"]) == ["synthetic_reason_a", "synthetic_reason_b"]
    assert flagged["material_key"] == "installed_work|SYN_PROJECT_ONE:1.1.20"
    assert flagged["locator"] == "OZ 1.1.20"
    assert flagged["supplier"] == "SYN_PROJECT_ONE" and flagged["source_id"] == "SYN_PROJECT_ONE"
    assert rows["SYN_PROJECT_ONE:1.1.10"]["review_status"] == "ready"
    assert rows["SYN_PROJECT_ONE:1.1.10"]["price"] == "111.110"
    assert rows["SYN_PROJECT_ONE:1.1.10"]["tax_basis"] == "unknown"


def test_planning_benchmark_kept_separate_and_tax_unknown(db):
    import_both()
    rows = all_rows("cost_basis = 'planning_benchmark'")
    assert len(rows) == 1
    row = rows[0]
    assert row["tax_basis"] == "unknown"
    assert "tax_basis_unstated" in json.loads(row["review_reasons_json"])
    assert row["unit"] == "m2"
    assert row["effective_date"] == "2025-04-01"
    assert row["observation_id"] == "SYN_PLANNING_2025_ROAD"
    assert row["locator"] == "PDF S. 2"
    assert row["delivery_basis"] is None
    assert row["source_review_status"] == "source_verified_selected_fact"


def test_material_specs_preserved(db):
    import_both()
    rows = {row["observation_id"]: row for row in all_rows("cost_basis = 'material_supply'")}
    concrete = rows["SYN_CONCRETE_2026_A"]
    assert json.loads(concrete["spec_attributes_json"]) == {
        "strength_class": "C20/25",
        "exposure_class": "XC1",
        "consistency": "F3",
        "maximum_aggregate_mm": "16",
    }
    assert concrete["material_key"] == "synthetic_ready_mix_concrete|C20/25|XC1|F3|16"
    assert concrete["region"] == "SYNTHETIC delivery area"
    assert concrete["tax_basis"] == "net"
    assert concrete["effective_date"] == "2026-04-01"
    assert concrete["retrieval_date"] == "2026-11-20"
    assert concrete["source_sha256"] == "1" * 64
    assert concrete["review_status"] == "accepted"
    assert concrete["supplier"] == "SYNTHETIC Concrete Supplier"
    assert concrete["source_url"].startswith("https://example.invalid/")
    assert concrete["delivery_basis"] is None
    # same family, same price, but different variants stay separate keys
    assert rows["SYN_CONCRETE_2026_B"]["material_key"] != concrete["material_key"]
    assert rows["SYN_AGGREGATE_2026_8"]["material_key"] == "synthetic_concrete_aggregate|0-8"
    assert rows["SYN_AGGREGATE_2026_16"]["material_key"] == "synthetic_concrete_aggregate|0-16"
    with catalogue.connect() as connection:
        terms = connection.execute(
            "SELECT terms FROM price_source WHERE source_id = 'SYN_CONCRETE_2026'"
        ).fetchone()[0]
    assert terms == "SYNTHETIC scope text: material supply only."


def test_blank_unit_stays_none(db):
    import_both()
    blank = all_rows("observation_id = 'SYN_PROJECT_ONE:1.1.20'")[0]
    assert blank["unit"] is None
    assert catalogue.list_candidates(blank["material_key"], "", None) == []
    square = all_rows("observation_id = 'SYN_PROJECT_TWO:2.1'")[0]
    assert square["unit"] == "m2" and square["raw_unit"] == "m²"


def test_unit_price_import_rejects_unknown_source(tmp_path, db):
    sources = json.loads((UNIT_PRICES / "sources.json").read_text(encoding="utf-8"))
    references = json.loads((UNIT_PRICES / "unit_price_references.json").read_text("utf-8"))
    (tmp_path / "sources.json").write_text(json.dumps(sources[:1]), encoding="utf-8")
    (tmp_path / "unit_price_references.json").write_text(json.dumps(references), encoding="utf-8")
    with pytest.raises(ValueError):
        catalogue.import_unit_prices(tmp_path)
    assert counts_by_basis() == {}


# ---------------------------------------------------------------- A4

INDEX_CSV = FIXTURE_DIR / "synthetic_index.csv"
INDEX_HEADER = "series_id,period,value,base,tax_basis,source_url,retrieval_date"


def write_index(tmp_path, *lines: str, header: str = INDEX_HEADER):
    path = tmp_path / "index.csv"
    path.write_text("\n".join([header, *lines]) + "\n", encoding="utf-8")
    return path


def index_count() -> int:
    with catalogue.connect() as connection:
        return connection.execute("SELECT COUNT(*) FROM price_index").fetchone()[0]


def test_index_import_and_get_index(db):
    assert catalogue.import_index_csv(INDEX_CSV) == {"inserted": 3, "unchanged": 0}
    point = catalogue.get_index("SYNTHETIC_TEST_SERIES", "2026-Q2")
    assert point is not None
    assert point.value == "103.250"
    assert point.base == "2021=100"
    assert point.tax_basis == "net"
    assert point.source_url == "https://example.invalid/synthetic-index"
    assert point.retrieval_date == "2026-11-20"
    assert catalogue.get_index("SYNTHETIC_TEST_SERIES", "2026-05").value == "104.00"


def test_get_index_returns_none_when_missing(db):
    assert catalogue.get_index("SYNTHETIC_TEST_SERIES", "2026-Q1") is None
    catalogue.import_index_csv(INDEX_CSV)
    assert catalogue.get_index("SYNTHETIC_TEST_SERIES", "2030-Q1") is None
    assert catalogue.get_index("OTHER", "2026-Q1") is None


def test_get_index_works_before_any_init():
    assert catalogue.get_index("SYNTHETIC_TEST_SERIES", "2026-Q1") is None


def test_index_reimport_idempotent(db):
    catalogue.import_index_csv(INDEX_CSV)
    version = catalogue.catalogue_version()
    assert catalogue.import_index_csv(INDEX_CSV) == {"inserted": 0, "unchanged": 3}
    assert index_count() == 3
    assert catalogue.catalogue_version() == version


def test_index_conflict_rejected_without_write(db, tmp_path):
    catalogue.import_index_csv(INDEX_CSV)
    conflicting = write_index(
        tmp_path,
        "SYNTHETIC_TEST_SERIES,2027-Q1,110.00,2021=100,net,u,2026-11-20",
        "SYNTHETIC_TEST_SERIES,2026-Q1,999.00,2021=100,net,u,2026-11-20",
    )
    with pytest.raises(ValueError) as error:
        catalogue.import_index_csv(conflicting)
    assert "SYNTHETIC_TEST_SERIES" in str(error.value) and "2026-Q1" in str(error.value)
    assert "999" not in str(error.value)
    assert index_count() == 3
    assert catalogue.get_index("SYNTHETIC_TEST_SERIES", "2027-Q1") is None
    assert catalogue.get_index("SYNTHETIC_TEST_SERIES", "2026-Q1").value == "101.50"


def test_index_conflict_inside_file_rejected(db, tmp_path):
    path = write_index(
        tmp_path,
        "S,2026-Q1,1.00,b,net,u,2026-11-20",
        "S,2026-Q1,2.00,b,net,u,2026-11-20",
    )
    with pytest.raises(ValueError):
        catalogue.import_index_csv(path)
    assert index_count() == 0


@pytest.mark.parametrize(
    "line",
    [
        "S,2026-Q5,1.00,b,net,u,2026-11-20",
        "S,26-Q1,1.00,b,net,u,2026-11-20",
        "S,2026-13,1.00,b,net,u,2026-11-20",
        "S,2026-Q1,abc,b,net,u,2026-11-20",
        "S,2026-Q1,NaN,b,net,u,2026-11-20",
        "S,2026-Q1,1.00,b,net,u,20.11.2026",
        "S,2026-Q1,1.00,b,vat,u,2026-11-20",
        ",2026-Q1,1.00,b,net,u,2026-11-20",
    ],
)
def test_index_invalid_rows_rejected_without_write(db, tmp_path, line):
    with pytest.raises(ValueError):
        catalogue.import_index_csv(write_index(tmp_path, "S,2025,1.00,b,net,u,2026-11-20", line))
    assert index_count() == 0


def test_index_wrong_header_rejected(db, tmp_path):
    with pytest.raises(ValueError):
        catalogue.import_index_csv(write_index(tmp_path, header="series_id,period,value"))


def test_index_value_stored_as_text(db):
    catalogue.import_index_csv(INDEX_CSV)
    with catalogue.connect() as connection:
        kind = connection.execute(
            "SELECT typeof(value) FROM price_index WHERE period = '2026-Q2'"
        ).fetchone()[0]
        declared = {
            row["name"]: row["type"] for row in connection.execute("PRAGMA table_info(price_index)")
        }
    assert kind == "text"
    assert declared["value"] == "TEXT"


def test_observation_period_quarters():
    assert catalogue.observation_period("2026-03-16") == "2026-Q1"
    assert catalogue.observation_period("2026-04-01") == "2026-Q2"
    assert catalogue.observation_period("2025-12-31") == "2025-Q4"
    assert catalogue.observation_period(None) is None
    with pytest.raises(ValueError):
        catalogue.observation_period("16.03.2026")


def test_catalogue_version_changes_on_index_import(db):
    before = catalogue.catalogue_version()
    catalogue.import_index_csv(INDEX_CSV)
    assert catalogue.catalogue_version() != before


def test_date_basis_summary_is_a_same_period_subset_not_an_index(db):
    import_both()
    summary = catalogue.date_basis_summary()
    material = summary["material_supply"]
    assert material["synthetic_concrete_aggregate"] == {
        "count": 2,
        "null_effective_date": 0,
        "periods": ["2026-Q1"],
    }
    assert material["synthetic_ready_mix_concrete"]["periods"] == ["2026-Q2"]
    assert summary["planning_benchmark"]["synthetic_road_area_construction"]["periods"] == [
        "2025-Q2"
    ]
    installed = summary["installed_selling_rate"]["installed_work"]
    assert installed == {"count": 4, "null_effective_date": 4, "periods": []}


# ---------------------------------------------------------------- A5

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from price_sources import glueck_kies  # noqa: E402

GLUECK_HTML = FIXTURE_DIR / "synthetic_glueck_kies.html"
GLUECK_CHANGED = FIXTURE_DIR / "synthetic_glueck_kies_changed.html"


def parse_glueck(html: bytes | None = None, retrieval_date: str = "2026-11-21"):
    body = GLUECK_HTML.read_bytes() if html is None else html
    return glueck_kies.parse(body, retrieval_date, hashlib.sha256(body).hexdigest())


def mutated(old: str, new: str) -> bytes:
    text = GLUECK_HTML.read_text(encoding="utf-8")
    assert old in text
    return text.replace(old, new).encode("utf-8")


def test_glueck_parser_extracts_rows_from_synthetic_snippet():
    result = parse_glueck()
    assert len(result.observations) == 3
    by_code = {o.product_code: o for o in result.observations}
    sand = by_code["9001"]
    assert sand.price == "24.90" and sand.raw_price == "24,90"
    assert sand.unit == "t" and sand.raw_unit == "€/t"
    assert sand.tax_basis == TaxBasis.net
    assert sand.cost_basis == CostBasis.material_supply
    assert sand.effective_date == "2026-04-01"
    assert sand.retrieval_date == "2026-11-21"
    assert sand.delivery_basis == "ab Werk"
    assert sand.region == "Werk Gräfelfing"
    assert sand.currency == "EUR"
    assert sand.review_status == ReviewStatus.accepted
    assert sand.spec_attributes == {
        "grading": "0 - 4 mm",
        "norm": "DIN EN 12620",
        "section": "SYNTHETIC Naturmaterial, gewaschen",
    }
    assert sand.material_family == "synthetic_sand"
    assert sand.material_key == "synthetic_sand|0-4"
    assert sand.locator == "Tabelle 1, Abschnitt SYNTHETIC Naturmaterial, gewaschen, Sorte 9001"
    assert sand.source_id == glueck_kies.SOURCE_ID == "GLUECK_KIES_2026"
    assert sand.source_url == glueck_kies.URL
    assert sand.source_sha256 == result.source.content_sha256
    assert "Mindermengenzuschlag" in sand.quantity_tier and "5,50" in sand.quantity_tier
    assert by_code["9004"].price == "19.20"
    assert result.source.effective_date == "2026-04-01"
    assert result.source.url == glueck_kies.URL
    assert "Nettopreise ab Werk" in result.source.terms
    assert len({o.observation_id for o in result.observations}) == 3


def test_glueck_parser_skips_on_request_service_and_commented_rows():
    result = parse_glueck()
    text = " ".join(f"{o.specification} {o.product_code}" for o in result.observations)
    assert "alte Zeile" not in text and "9999" not in text
    assert "Lader" not in text and "9003" not in text
    assert result.skipped_counts == {
        "empty_row": 1,
        "on_request": 1,
        "outside_eur_t_section": 1,
    }


def test_glueck_multi_grain_row_needs_review():
    result = parse_glueck()
    multi = [o for o in result.observations if o.product_code is None]
    assert len(multi) == 1
    row = multi[0]
    assert row.review_status == ReviewStatus.needs_review
    assert row.review_reasons == ["multi_variant_listing"]
    assert row.price == "31.50"
    assert row.material_key == "synthetic_mischkies|0-8,8-16"
    others = [o for o in result.observations if o.product_code is not None]
    assert all(o.review_status == ReviewStatus.accepted for o in others)


def test_glueck_colliding_material_keys_get_distinguished():
    html = mutated(
        "<tr><td>9004</td><td>SYNTHETIC Frostkies</td><td>0 - 32 mm</td>",
        "<tr><td>9005</td><td>SYNTHETIC Sand</td><td>0 - 4 mm</td><td>DIN EN 12620</td>"
        "<td>25,90</td></tr>\n<tr><td>9004</td><td>SYNTHETIC Frostkies</td><td>0 - 32 mm</td>",
    )
    result = parse_glueck(html)
    keys = [o.material_key for o in result.observations if o.specification.startswith("SYNTHETIC Sand")]
    assert len(keys) == 2 and len(set(keys)) == 2


@pytest.mark.parametrize(
    "html_factory",
    [
        lambda: GLUECK_CHANGED.read_bytes(),
        lambda: mutated("Nettopreise ab Werk", "Bruttopreise"),
        lambda: mutated("Preisbasis 01.04.2026", "Preisbasis ohne Datum"),
        lambda: mutated("Preisbasis 01.04.2026", "Preisbasis 01.05.2026"),
        lambda: mutated("<td>24,90</td>", "<td>24,9</td>"),
        lambda: mutated("<td>24,90</td>", "<td>24,90</td><td>x</td>"),
        lambda: mutated('<table border="0">', '<table border="1">'),
        lambda: mutated("&#8364;/t</b>", "&#8364;/kg</b>"),
        lambda: b"\xff\xfe not utf-8 \xff",
        lambda: b"",
    ],
)
def test_glueck_changed_html_raises_changed_html_error(html_factory):
    with pytest.raises(glueck_kies.ChangedHtmlError):
        parse_glueck(html_factory())


# ---------------------------------------------------------------- A6

from urllib.error import HTTPError, URLError  # noqa: E402

from price_sources import fetch as fetch_module  # noqa: E402

HOSTS = glueck_kies.ALLOWED_HOSTS


class FakeResponse:
    def __init__(self, body: bytes, url: str = glueck_kies.URL):
        self._body = body
        self._url = url
        self.status = 200
        self.read_sizes: list[int] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, size: int = -1) -> bytes:
        self.read_sizes.append(size)
        return self._body if size < 0 else self._body[:size]

    def geturl(self) -> str:
        return self._url


class RecordingOpener:
    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.requests = []
        self.timeouts = []

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        self.timeouts.append(timeout)
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def no_sleep(_seconds: float) -> None:
    return None


def run_fetch(url=glueck_kies.URL, **kwargs):
    kwargs.setdefault("sleep", no_sleep)
    return fetch_module.fetch(url, allowed_hosts=HOSTS, **kwargs)


def test_fetch_rejects_other_host_and_http():
    opener = RecordingOpener(AssertionError("no I/O may happen"))
    for url in (
        "http://www.glueck-kies.de/kies-sand-hartsteinsplitt/preise.php",
        "https://example.com/preise.php",
        "https://www.glueck-kies.de.evil.example/preise.php",
        "https://www.glueck-kies.de@evil.example/preise.php",
        "https://www.glueck-kies.de/preise.php?q=project",
        "ftp://www.glueck-kies.de/preise.php",
        "file:///etc/passwd",
    ):
        with pytest.raises(fetch_module.DisallowedSourceError):
            run_fetch(url, opener=opener)
    assert opener.requests == []


def test_fetch_sends_generic_user_agent_and_timeout():
    opener = RecordingOpener(FakeResponse(b"<html></html>"))
    result = run_fetch(opener=opener, timeout=7.5)
    assert result.body == b"<html></html>"
    request = opener.requests[0]
    agent = request.get_header("User-agent")
    assert agent.startswith("boq-price-reference-collector/")
    assert request.get_method() == "GET" and request.data is None
    assert opener.timeouts == [7.5]


def test_fetch_enforces_max_size():
    response = FakeResponse(b"x" * 101)
    with pytest.raises(fetch_module.TooLargeError):
        run_fetch(opener=RecordingOpener(response), max_bytes=100)
    assert response.read_sizes == [101]
    assert run_fetch(opener=RecordingOpener(FakeResponse(b"x" * 100)), max_bytes=100).body


def test_fetch_retries_then_raises_on_timeout():
    opener = RecordingOpener(URLError(TimeoutError("timed out")))
    with pytest.raises(fetch_module.FetchError):
        run_fetch(opener=opener, retries=2)
    assert len(opener.requests) == 3


def test_fetch_retries_only_transient_errors():
    forbidden = HTTPError(glueck_kies.URL, 404, "Not Found", {}, None)
    opener = RecordingOpener(forbidden)
    with pytest.raises(fetch_module.FetchError):
        run_fetch(opener=opener, retries=2)
    assert len(opener.requests) == 1
    server_error = HTTPError(glueck_kies.URL, 503, "Unavailable", {}, None)
    opener = RecordingOpener(server_error, FakeResponse(b"ok"))
    assert run_fetch(opener=opener, retries=2).body == b"ok"
    assert len(opener.requests) == 2


def test_fetch_rejects_redirect_to_other_host():
    opener = RecordingOpener(FakeResponse(b"x", url="https://evil.example/preise.php"))
    with pytest.raises(fetch_module.DisallowedSourceError):
        run_fetch(opener=opener)


def test_redirect_handler_refuses_other_hosts():
    import urllib.request

    handler = fetch_module.AllowlistRedirectHandler(HOSTS)
    request = urllib.request.Request(glueck_kies.URL)
    with pytest.raises(fetch_module.DisallowedSourceError):
        handler.redirect_request(request, None, 302, "Found", {}, "https://evil.example/")
    with pytest.raises(fetch_module.DisallowedSourceError):
        handler.redirect_request(request, None, 302, "Found", {}, "http://www.glueck-kies.de/x")


def fixture_opener():
    return RecordingOpener(FakeResponse(GLUECK_HTML.read_bytes()))


def collect(opener, today="2026-11-21"):
    return glueck_kies.collect_glueck(opener=opener, sleep=no_sleep, today=today)


def observation_rows():
    with catalogue.connect() as connection:
        return connection.execute(
            "SELECT observation_id, retrieval_date, review_status FROM price_observation "
            "ORDER BY observation_id"
        ).fetchall()


def test_collect_inserts_candidates_and_marks_unverified_rows(db):
    result = collect(fixture_opener())
    assert result.ok and result.inserted == 3 and result.skipped == 0
    statuses = sorted(row["review_status"] for row in observation_rows())
    assert statuses == ["accepted", "accepted", "needs_review"]
    assert "Zeilen" in result.message


def test_refresh_timeout_keeps_accepted_rows_and_retrieval_date(db):
    assert collect(fixture_opener()).ok
    rows = [tuple(row) for row in observation_rows()]
    version = catalogue.catalogue_version()
    failing = RecordingOpener(URLError(TimeoutError("timed out")))
    result = glueck_kies.collect_glueck(
        opener=failing, sleep=no_sleep, today="2027-01-05", retries=1
    )
    assert not result.ok
    assert "bisherige Zeilen bleiben erhalten" in result.message
    assert len(failing.requests) == 2
    assert [tuple(row) for row in observation_rows()] == rows
    assert catalogue.catalogue_version() == version
    assert {row[1] for row in rows} == {"2026-11-21"}


def test_refresh_changed_html_keeps_accepted_rows_and_version(db):
    assert collect(fixture_opener()).ok
    rows = [tuple(row) for row in observation_rows()]
    version = catalogue.catalogue_version()
    changed = RecordingOpener(FakeResponse(GLUECK_CHANGED.read_bytes()))
    result = collect(changed, today="2027-01-05")
    assert not result.ok
    assert "ChangedHtmlError" in result.message
    assert [tuple(row) for row in observation_rows()] == rows
    assert catalogue.catalogue_version() == version
    with catalogue.connect() as connection:
        checked = connection.execute(
            "SELECT last_checked_at FROM price_source WHERE source_id = ?",
            (glueck_kies.SOURCE_ID,),
        ).fetchone()[0]
    assert checked == "2026-11-21"


def test_second_successful_refresh_does_not_duplicate_and_keeps_first_retrieval_date(db):
    assert collect(fixture_opener(), today="2026-11-21").ok
    second = collect(fixture_opener(), today="2026-12-01")
    assert second.ok and second.inserted == 0 and second.skipped == 3
    rows = observation_rows()
    assert len(rows) == 3
    assert {row["retrieval_date"] for row in rows} == {"2026-11-21"}
    with catalogue.connect() as connection:
        source = connection.execute(
            "SELECT retrieval_date, last_checked_at FROM price_source WHERE source_id = ?",
            (glueck_kies.SOURCE_ID,),
        ).fetchone()
    assert tuple(source) == ("2026-11-21", "2026-12-01")


def test_changed_price_on_refresh_adds_a_new_quote_and_keeps_the_old(db):
    assert collect(fixture_opener(), today="2026-11-21").ok
    repriced = mutated("<td>24,90</td>", "<td>26,90</td>")
    result = collect(RecordingOpener(FakeResponse(repriced)), today="2026-12-01")
    assert result.ok and result.inserted == 1 and result.skipped == 2
    prices = sorted(
        row[0] for row in sqlite3.connect(get_settings().database_path).execute(
            "SELECT price FROM price_observation WHERE product_code = '9001'"
        )
    )
    assert prices == ["24.90", "26.90"]


def test_raw_response_cached_under_data_dir(db):
    body = GLUECK_HTML.read_bytes()
    assert collect(RecordingOpener(FakeResponse(body))).ok
    folder = get_settings().data_dir / "price_sources"
    cached = list(folder.glob("*/*.html"))
    assert len(cached) == 1
    assert cached[0].read_bytes() == body
    assert cached[0].stem == hashlib.sha256(body).hexdigest()
    assert cached[0].parent.name == hashlib.sha256(glueck_kies.URL.encode()).hexdigest()[:16]
    assert collect(RecordingOpener(FakeResponse(body))).ok
    assert len(list(folder.glob("*/*.html"))) == 1


def test_no_db_write_during_fetch(db):
    observed = []

    def opener(request, timeout=None):
        connection = sqlite3.connect(get_settings().database_path, timeout=0.2)
        try:
            connection.execute("BEGIN IMMEDIATE")
            observed.append("write lock free")
            connection.rollback()
        finally:
            connection.close()
        return FakeResponse(GLUECK_HTML.read_bytes())

    assert glueck_kies.collect_glueck(opener=opener, sleep=no_sleep, today="2026-11-21").ok
    assert observed == ["write lock free"]


# ---------------------------------------------------------------- A7

import collect_prices  # noqa: E402


def run_cli(capsys, *argv: str) -> tuple[int, str]:
    capsys.readouterr()
    code = collect_prices.main(list(argv))
    return code, capsys.readouterr().out


def cli_import(capsys):
    return run_cli(
        capsys,
        "import-reviewed",
        "--unit-prices",
        str(UNIT_PRICES),
        "--price-catalogue",
        str(PRICE_CATALOGUE),
    )


def test_cli_import_twice_same_report_counts(capsys):
    code, _ = cli_import(capsys)
    assert code == 0
    code, first = run_cli(capsys, "report")
    assert code == 0
    code, second_import = cli_import(capsys)
    assert code == 0
    assert "0 neu" in second_import
    _, second = run_cli(capsys, "report")
    assert first == second
    assert "material_supply / accepted: 4" in first
    assert "installed_selling_rate / ready: 2" in first
    assert "installed_selling_rate / needs_review: 2" in first
    assert "planning_benchmark / accepted: 1" in first
    assert "sources: 5" in first
    assert "material_supply | synthetic_concrete_aggregate: 2" in first
    assert "installed_selling_rate: effective_date fehlt=4, unit fehlt=1" in first


def test_cli_report_contains_no_private_text(capsys):
    cli_import(capsys)
    _, report = run_cli(capsys, "report")
    assert "catalogue_version" in report
    for private in (
        "SYNTHETIC-SECRET",
        "111.110",
        "222.220",
        "33.330",
        "23.54",
        "170.00",
        "1.1.10",
        "OZ ",
        "SYN_PROJECT",
    ):
        assert private not in report
    assert "installed_work|" not in report


def test_cli_report_on_empty_catalogue(capsys):
    code, report = run_cli(capsys, "report")
    assert code == 0
    assert "sources: 0" in report and "catalogue_version: cat-" in report


def test_cli_import_index_and_conflict(capsys, tmp_path):
    code, output = run_cli(capsys, "import-index", str(INDEX_CSV))
    assert code == 0 and "3 neu" in output
    _, report = run_cli(capsys, "report")
    assert "index_points: 3" in report
    path = write_index(tmp_path, "SYNTHETIC_TEST_SERIES,2026-Q1,999.00,b,net,u,2026-11-20")
    code, output = run_cli(capsys, "import-index", str(path))
    assert code == 1
    assert "999" not in output
    assert catalogue.get_index("SYNTHETIC_TEST_SERIES", "2026-Q1").value == "101.50"
    code, _ = run_cli(capsys, "import-index", str(tmp_path / "missing.csv"))
    assert code == 1


def test_cli_collect_failure_exit_code_nonzero_and_counts_unchanged(capsys, monkeypatch):
    cli_import(capsys)
    _, before = run_cli(capsys, "report")

    def raise_timeout(request, timeout=None):
        raise URLError(TimeoutError("timed out"))

    monkeypatch.setattr(
        fetch_module.urllib.request, "build_opener", lambda *handlers: SimpleNamespace(open=raise_timeout)
    )
    monkeypatch.setattr(fetch_module.time, "sleep", no_sleep)
    code, output = run_cli(capsys, "collect", "glueck_kies", "--timeout", "0.001")
    assert code == 1
    assert "bisherige Zeilen bleiben erhalten" in output
    _, after = run_cli(capsys, "report")
    assert before == after


def test_cli_collect_success_with_fake_opener(capsys, monkeypatch):
    response = FakeResponse(GLUECK_HTML.read_bytes())
    monkeypatch.setattr(
        fetch_module.urllib.request,
        "build_opener",
        lambda *handlers: SimpleNamespace(open=lambda request, timeout=None: response),
    )
    code, output = run_cli(capsys, "collect", "glueck_kies")
    assert code == 0 and "3 neue" in output
    _, report = run_cli(capsys, "report")
    assert "material_supply / accepted: 2" in report
    assert "material_supply / needs_review: 1" in report


# ---------------------------------------------------------------- adapter for B's contracts (SYNTHETIC)


def test_sqlite_catalogue_returns_b_contract_types(db):
    from datetime import date

    from app.pricing import contracts

    catalogue.upsert_observations(
        [
            make_obs(observation_id="C1"),
            make_obs(observation_id="C2", review_status=ReviewStatus.ready, price="25.00"),
            make_obs(observation_id="C3", review_status=ReviewStatus.needs_review, price="26.00"),
            make_obs(observation_id="C4", review_status=ReviewStatus.rejected, price="27.00"),
        ],
        make_source(),
    )
    found = catalogue.get_catalogue().list_candidates("concrete_aggregate|0-8", "t", None)
    assert [o.observation_id for o in found] == ["C1", "C2", "C3"]
    first = found[0]
    assert isinstance(first, contracts.PriceObservation)
    assert first.price == Decimal("23.54")
    assert first.effective_date == date(2026, 4, 1)
    assert first.cost_basis is contracts.CostBasis.MATERIAL_SUPPLY
    assert first.tax_basis == "net"
    assert first.fingerprint
    status = {o.observation_id: o.review_status for o in found}
    # Only truly accepted rows are ACCEPTED; 'ready' and 'needs_review' are PENDING for B.
    assert status == {
        "C1": contracts.ReviewStatus.ACCEPTED,
        "C2": contracts.ReviewStatus.PENDING,
        "C3": contracts.ReviewStatus.PENDING,
    }


def test_sqlite_catalogue_skips_unknown_price_and_keeps_basis_separate(db):
    catalogue.upsert_observations(
        [
            make_obs(observation_id="M1"),
            make_obs(observation_id="M2", price=None),
            make_obs(observation_id="I1", cost_basis=CostBasis.installed_selling_rate, price="90.00"),
            make_obs(observation_id="P1", cost_basis=CostBasis.planning_benchmark, price="1500.00"),
        ],
        make_source(),
    )
    materials = catalogue.get_catalogue().materials()
    assert [o.observation_id for o in materials] == ["M1"]
    catalogue.upsert_observations(
        [make_obs(observation_id="M3", review_status=ReviewStatus.needs_review, price="40.00")], make_source()
    )
    assert [o.observation_id for o in catalogue.get_catalogue().materials()] == ["M1", "M3"]
    assert [o.observation_id for o in catalogue.get_catalogue().reviewed_materials()] == ["M1"]
    candidates = catalogue.get_catalogue().list_candidates("concrete_aggregate|0-8", "t", None)
    basis = {o.observation_id: o.cost_basis.value for o in candidates}
    assert "M2" not in basis  # unknown price is not offered, never treated as zero
    assert basis["I1"] == "installed_selling_rate"
    assert basis["P1"] == "planning_benchmark"


def test_sqlite_catalogue_index_and_version(db):
    from app.pricing import contracts

    adapter = catalogue.get_catalogue()
    assert adapter.get_index("SYNTHETIC_TEST_SERIES", "2026-Q2") is None
    before = adapter.catalogue_version()
    catalogue.import_index_csv(INDEX_CSV)
    point = adapter.get_index("SYNTHETIC_TEST_SERIES", "2026-Q2")
    assert isinstance(point, contracts.IndexPoint)
    assert point.value == Decimal("103.250")
    assert point.source == "https://example.invalid/synthetic-index"
    assert adapter.catalogue_version() != before


def test_supplier_counts_count_suppliers_not_sources(db):
    catalogue.upsert_observations([make_obs(observation_id="S1")], make_source("SYN_SRC_1"))
    catalogue.upsert_observations(
        [make_obs(observation_id="S2", source_id="SYN_SRC_2", price="24.00", effective_date="2026-04-02")],
        make_source("SYN_SRC_2"),
    )
    catalogue.upsert_observations(
        [
            make_obs(
                observation_id="S3",
                source_id="SYN_SRC_3",
                supplier="SYNTHETIC Other Supplier",
                price="25.00",
            )
        ],
        make_source("SYN_SRC_3", supplier="SYNTHETIC Other Supplier"),
    )
    counts = catalogue.catalogue_counts()
    per_key = {key: n for basis, key, n in counts["suppliers_per_key"] if basis == "material_supply"}
    # Two sources of the same supplier count once; a different supplier counts separately.
    assert per_key["concrete_aggregate|0-8"] == 2
