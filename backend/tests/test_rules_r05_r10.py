"""Hit and non-hit tests for R05-R10.

Documents built here are small synthetic fixtures; real-file expectations use the supplied
dataset (see conftest). Test names follow `test_<rule>_hits...` / `test_<rule>_does_not_hit...`
so that the registry meta-test in test_rules.py can prove both exist for every rule.
"""

import json
import random
import time
from decimal import Decimal

import pytest
from builders import make_document, make_item, run
from conftest import NUMMER_001, NUMMER_8209, PROJEKT_004, REAL_XML_FILES, SAS_501

from app.rules import r06, run_rules
from app.rules.r02 import UNIT_ALIASES
from app.schemas import Action, Category, Severity

# ----------------------------------------------------------------------- R05


def test_r05_hits_missing_long_text_as_medium():
    document = make_document(
        [
            make_item("01.0001", long_text=""),
            make_item("01.0002", long_text="   \n  "),
        ]
    )
    findings = run(document, "R05")
    assert sorted(f.item_numbers[0] for f in findings) == ["01.0001", "01.0002"]
    assert {f.severity for f in findings} == {Severity.MEDIUM}
    assert {f.category for f in findings} == {Category.ERROR}
    assert {f.action for f in findings} == {Action.BIDDER_QUESTION}
    assert "fehlt" in findings[0].reasoning


def test_r05_hits_very_short_long_text_as_low():
    document = make_document([make_item("01.0001", long_text="Facharbeiter")])
    (finding,) = run(document, "R05")
    assert finding.severity is Severity.LOW
    assert "12 Zeichen" in finding.reasoning and "auffällig kurz" in finding.reasoning
    assert finding.quote == "Kurztext 01.0001"


def test_r05_hits_a_text_of_24_characters_but_not_of_25():
    short = make_item("01.0001", long_text="a" * 24)
    border = make_item("01.0002", long_text="a" * 25)
    findings = run(make_document([short, border]), "R05")
    assert [f.item_numbers for f in findings] == [["01.0001"]]


def test_r05_counts_normalised_characters_not_whitespace_runs():
    # 12 letters padded with blanks and line breaks is still a short text.
    document = make_document([make_item("01.0001", long_text="Fach      \n\n   arbeiter     ")])
    (finding,) = run(document, "R05")
    assert "13 Zeichen" in finding.reasoning


def test_r05_does_not_hit_a_60_character_long_text():
    text = "Rohr DN 100 liefern und nach Vorgabe der Zeichnung einbauen."
    assert len(text) == 60
    assert run(make_document([make_item("01.0001", long_text=text)]), "R05") == []


def test_r05_hourly_wage_items_are_not_exempt():
    document = make_document([make_item("01.0001", unit="h", long_text="Facharbeiter")])
    assert len(run(document, "R05")) == 1


def test_r05_on_projekt_004_flags_short_long_texts_and_no_item_has_none(real_documents):
    findings = run_rules(real_documents[PROJEKT_004], {"R05"})
    by_oz = {f.item_numbers[0]: f for f in findings}
    assert "04.0003" in by_oz
    assert by_oz["04.0003"].severity is Severity.LOW
    assert by_oz["04.0003"].item_ids


@pytest.mark.parametrize("name", REAL_XML_FILES)
def test_r05_does_not_hit_empty_long_text_on_real_files(real_documents, name):
    findings = run_rules(real_documents[name], {"R05"})
    assert [f for f in findings if f.severity is Severity.MEDIUM] == []


# ----------------------------------------------------------------------- R06

BETONSTAHL = "Betonstahl BSt 500 liefern und einbauen"


@pytest.fixture(autouse=True)
def _fresh_r06_config():
    """load_config is lru_cached per path; every test starts and ends with an empty cache."""
    r06.load_config.cache_clear()
    yield
    r06.load_config.cache_clear()


def test_r06_hits_reinforcing_steel_measured_in_cubic_metres():
    document = make_document([make_item("01.0001", short_text=BETONSTAHL, unit="m3")])
    (finding,) = run(document, "R06")
    assert finding.severity is Severity.MEDIUM
    assert finding.category is Category.ERROR
    assert finding.action is Action.BIDDER_QUESTION
    assert finding.item_numbers == ["01.0001"]
    assert finding.quote == BETONSTAHL
    assert "„m3“" in finding.reasoning
    assert "Betonstahl wird nach Gewicht (t oder kg) abgerechnet" in finding.reasoning


def test_r06_hits_reinforcing_steel_in_square_metres_via_long_text():
    document = make_document(
        [make_item("01.0001", short_text="Matten", long_text="Baustahlmatte Q188", unit="m²")]
    )
    assert len(run(document, "R06")) == 1


def test_r06_hits_in_situ_concrete_measured_in_square_metres():
    document = make_document(
        [make_item("01.0001", short_text="Ortbeton C30/37 Wand herstellen", unit="m2")]
    )
    (finding,) = run(document, "R06")
    assert "Volumen (m³)" in finding.reasoning


def test_r06_reports_one_finding_per_item_even_if_two_entries_match():
    document = make_document(
        [make_item("01.0001", short_text="Bewehrung für Ortbeton C25/30", unit="m2")]
    )
    assert len(run(document, "R06")) == 1


def test_r06_does_not_hit_reinforcing_steel_in_tonnes_or_kilograms():
    for unit in ("t", "kg"):
        document = make_document([make_item("01.0001", short_text=BETONSTAHL, unit=unit)])
        assert run(document, "R06") == []


def test_r06_does_not_hit_excluded_concrete_works_in_square_metres():
    for text in (
        "Sauberkeitsschicht Beton C12/15",
        "Betonpflaster C30/37 verlegen",
        "Ortbeton C25/30 Estrich einbauen",
    ):
        document = make_document([make_item("01.0001", short_text=text, unit="m2")])
        assert run(document, "R06") == []


@pytest.mark.parametrize(
    "text",
    [
        "Stahlbetonwand C30/37, d=24 cm, inkl. Bewehrung",
        "Stahlbetondecke C25/30 einschl. Bewehrung",
        "Stahlbetonstütze C30/37 einschließlich Bewehrung",
        "Ortbeton C25/30 ohne Bewehrung",
    ],
)
def test_r06_does_not_hit_concrete_items_that_include_reinforcement(text):
    # "Bewehrung" only names a component of the concrete item; the concrete is rightly in m³.
    document = make_document([make_item("01.0001", short_text=text, unit="m³")])
    assert run(document, "R06") == []


def test_r06_does_not_hit_concrete_with_reinforcement_phrase_in_the_long_text():
    document = make_document(
        [
            make_item(
                "01.0001",
                short_text="Stahlbetonwand C30/37, d=24 cm",
                long_text="Wand schalen und betonieren, Preis inkl. Bewehrung nach Statik.",
                unit="m3",
            )
        ]
    )
    assert run(document, "R06") == []


def test_r06_still_hits_reinforcement_item_in_m3():
    document = make_document(
        [
            make_item(
                "01.0001",
                short_text="Bewehrung liefern und einbauen, Betonstahl B500B",
                unit="m³",
            )
        ]
    )
    (finding,) = run(document, "R06")
    assert finding.item_numbers == ["01.0001"]
    assert "Betonstahl wird nach Gewicht" in finding.reasoning


def test_r06_still_hits_concrete_with_included_reinforcement_in_square_metres():
    # The exclusions only silence the reinforcement entry; the concrete entry still applies.
    document = make_document(
        [make_item("01.0001", short_text="Ortbeton C25/30 Wand, inkl. Bewehrung", unit="m²")]
    )
    (finding,) = run(document, "R06")
    assert "Volumen (m³)" in finding.reasoning


def test_r06_does_not_hit_concrete_in_cubic_metres():
    document = make_document(
        [make_item("01.0001", short_text="Ortbeton C30/37 Wand herstellen", unit="m3")]
    )
    assert run(document, "R06") == []


def test_r06_does_not_hit_missing_or_unknown_units_because_r02_covers_them():
    document = make_document(
        [
            make_item("01.0001", short_text=BETONSTAHL, unit=None),
            make_item("01.0002", short_text=BETONSTAHL, unit="xyz"),
        ]
    )
    assert run(document, "R06") == []


def test_r06_does_not_hit_unrelated_services():
    document = make_document([make_item("01.0001", short_text="Erdaushub", unit="m2")])
    assert run(document, "R06") == []


def write_config(path, entries) -> None:
    path.write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")


def test_r06_behaviour_follows_the_json_config_alone(tmp_path, monkeypatch):

    config = tmp_path / "r06.json"
    write_config(
        config,
        [
            {
                "trade": "Testgewerk",
                "keywords": ["rohrdämmung"],
                "exclude_keywords": [],
                "forbidden_units": ["m2", "St"],
                "expected": "Rohrdämmung wird nach Länge (m) abgerechnet",
            }
        ],
    )
    monkeypatch.setattr(r06, "CONFIG_PATH", config)
    document = make_document(
        [
            make_item("01.0001", short_text="Rohrdämmung 30 mm", unit="St"),
            make_item("01.0002", short_text="Rohrdämmung 30 mm", unit="m"),
            make_item("01.0003", short_text=BETONSTAHL, unit="m3"),
        ]
    )
    findings = run(document, "R06")
    assert [f.item_numbers for f in findings] == [["01.0001"]]
    assert "Länge (m)" in findings[0].reasoning


@pytest.mark.parametrize("content", ["{ kaputt", '{"trade": "kein Array"}', '[{"trade": "x"}]'])
def test_r06_broken_config_is_reported_through_on_error_and_does_not_crash(
    tmp_path, monkeypatch, content
):

    config = tmp_path / "r06.json"
    config.write_text(content, encoding="utf-8")
    monkeypatch.setattr(r06, "CONFIG_PATH", config)
    document = make_document([make_item("01.0001", short_text=BETONSTAHL, unit="m3")])
    errors: list[tuple[str, Exception]] = []
    findings = run_rules(
        document, {"R06"}, on_error=lambda check_id, error: errors.append((check_id, error))
    )
    assert findings == []
    assert [check_id for check_id, _ in errors] == ["R06"]
    assert isinstance(errors[0][1], ValueError)
    with pytest.raises(ValueError, match="R06"):
        run_rules(document, {"R06"})


def test_r06_missing_config_raises_a_german_value_error(tmp_path, monkeypatch):

    monkeypatch.setattr(r06, "CONFIG_PATH", tmp_path / "gibt-es-nicht.json")
    with pytest.raises(ValueError, match="nicht gefunden"):
        run(make_document([make_item("01.0001")]), "R06")


def test_r06_shipped_config_unit_names_are_canonical_units():

    entries = r06.load_config(r06.CONFIG_PATH)
    assert len(entries) == 2
    for entry in entries:
        assert entry.forbidden_units <= set(UNIT_ALIASES.values())


@pytest.mark.parametrize("name", REAL_XML_FILES)
def test_r06_runs_on_real_files_without_findings(real_documents, name):
    # Verified on the supplied files: no item combines such a keyword with a forbidden unit.
    assert run_rules(real_documents[name], {"R06"}) == []


# ----------------------------------------------------------------------- R07

FLANSCH = "Flansch DN 150, PN 10 liefern und montieren"


def duplicate_pair(*, unit_a="St", unit_b="St", quantity_a="2", quantity_b="2", text=FLANSCH):
    return make_document(
        [
            make_item("01.0001", short_text=text, unit=unit_a, quantity=quantity_a),
            make_item("05.0007", short_text=text, unit=unit_b, quantity=quantity_b),
        ]
    )


def test_r07_hits_same_text_with_different_unit_as_medium():
    (finding,) = run(duplicate_pair(unit_a="StWo", unit_b="Std"), "R07")
    assert finding.severity is Severity.MEDIUM
    assert finding.category is Category.ERROR
    assert finding.action is Action.BIDDER_QUESTION
    assert finding.item_numbers == ["01.0001", "05.0007"]
    assert len(finding.item_ids) == 2
    assert finding.quote == FLANSCH
    assert finding.reasoning == (
        "2 Positionen mit nahezu gleichem Text und abweichender Einheit "
        "(„StWo“ / „Std“): OZ 01.0001, 05.0007."
    )


def test_r07_hits_same_text_and_unit_with_different_quantity_as_low():
    (finding,) = run(duplicate_pair(quantity_a="2", quantity_b="3.5"), "R07")
    assert finding.severity is Severity.LOW
    assert "abweichender Menge" in finding.reasoning
    assert "2" in finding.reasoning and "3,5" in finding.reasoning


def test_r07_hits_nearly_identical_text():
    document = make_document(
        [
            make_item(
                "01.0001",
                short_text="Kabelrinne 200 mm liefern und montieren, Stahl verzinkt",
                unit="m",
            ),
            make_item(
                "02.0001",
                short_text="Kabelrinne 200 mm liefern und montieren, Stahl verzinkt.",
                unit="Std",
            ),
        ]
    )
    assert len(run(document, "R07")) == 1


def test_r07_reports_one_finding_per_cluster():
    items = [
        make_item("01.0001", short_text=FLANSCH, unit="St"),
        make_item("01.0002", short_text=FLANSCH, unit="Std"),
        make_item("01.0003", short_text=FLANSCH, unit="St"),
    ]
    (finding,) = run(make_document(items), "R07")
    assert finding.item_numbers == ["01.0001", "01.0002", "01.0003"]
    assert len(finding.item_ids) == 3
    assert finding.severity is Severity.MEDIUM
    assert "St" in finding.reasoning and "Std" in finding.reasoning
    assert finding.reasoning.startswith("3 Positionen mit nahezu gleichem Text")
    assert finding.quote == FLANSCH


def test_r07_hits_one_finding_per_cluster_of_quantity_differences_as_low():
    items = [
        make_item("01.0001", short_text=FLANSCH, unit="St", quantity="2"),
        make_item("01.0002", short_text=FLANSCH, unit="St", quantity="3.5"),
        make_item("01.0003", short_text=FLANSCH, unit="St", quantity="2"),
        make_item("01.0004", short_text=FLANSCH, unit="St", quantity="7"),
    ]
    (finding,) = run(make_document(items), "R07")
    assert finding.severity is Severity.LOW
    assert finding.item_numbers == ["01.0001", "01.0002", "01.0003", "01.0004"]
    assert "abweichender Menge" in finding.reasoning
    assert "2 / 3,5 / 7 St" in finding.reasoning


def test_r07_reports_separate_clusters_separately_in_document_order():
    other = "Kabelrinne 200 mm liefern und montieren, Stahl verzinkt"
    items = [
        make_item("01.0001", short_text=other, unit="m"),
        make_item("01.0002", short_text=FLANSCH, unit="St"),
        make_item("01.0003", short_text=other, unit="Std"),
        make_item("01.0004", short_text=FLANSCH, unit="Std"),
    ]
    findings = run(make_document(items), "R07")
    assert sorted(f.item_numbers for f in findings) == [
        ["01.0001", "01.0003"],
        ["01.0002", "01.0004"],
    ]


def test_r07_joins_a_chain_of_similar_texts_into_one_cluster():
    base = "Rohrleitung aus Kunststoff liefern und verlegen einschließlich Formstücken"
    items = [
        make_item("01.0001", short_text=base, unit="m"),
        make_item("01.0002", short_text=base + ".", unit="m"),
        make_item("01.0003", short_text=base + "..", unit="Std"),
    ]
    (finding,) = run(make_document(items), "R07")
    assert finding.item_numbers == ["01.0001", "01.0002", "01.0003"]


def test_r07_names_at_most_ten_item_numbers_and_counts_the_rest():
    items = [
        make_item(f"01.{index:04d}", short_text=FLANSCH, unit="Std" if index == 12 else "St")
        for index in range(1, 14)
    ]
    (finding,) = run(make_document(items), "R07")
    assert len(finding.item_numbers) == 13 and len(finding.item_ids) == 13
    assert finding.reasoning.startswith("13 Positionen mit nahezu gleichem Text")
    assert "OZ 01.0001, 01.0002" in finding.reasoning
    assert "01.0010" in finding.reasoning and "01.0011" not in finding.reasoning
    assert "und 3 weitere" in finding.reasoning


def test_r07_does_not_hit_a_cluster_with_equal_units_and_quantities():
    items = [make_item(f"01.{index:04d}", short_text=FLANSCH, unit="St") for index in range(1, 6)]
    assert run(make_document(items), "R07") == []


def test_r07_does_not_hit_same_text_unit_and_quantity():
    assert run(duplicate_pair(), "R07") == []


def test_r07_treats_unit_spellings_of_one_canonical_unit_as_equal():
    assert run(duplicate_pair(unit_a="Std", unit_b="Std."), "R07") == []
    assert run(duplicate_pair(unit_a="m2", unit_b="qm"), "R07") == []


def test_r07_does_not_hit_different_nominal_sizes():
    document = make_document(
        [
            make_item("01.0001", short_text="Rohr DN 100", unit="m", quantity="10"),
            make_item("01.0002", short_text="Rohr DN 150", unit="m", quantity="30"),
        ]
    )
    assert run(document, "R07") == []


def test_r07_does_not_hit_different_texts():
    document = make_document(
        [
            make_item("01.0001", short_text="Erdaushub Bodenklasse 3", unit="m3", quantity="10"),
            make_item("01.0002", short_text="Baustelle einrichten", unit="psch", quantity="1"),
        ]
    )
    assert run(document, "R07") == []


def test_r07_does_not_hit_items_without_any_text():
    document = make_document(
        [
            make_item("01.0001", short_text="", unit="m", quantity="1"),
            make_item("01.0002", short_text="", unit="St", quantity="2"),
        ]
    )
    assert run(document, "R07") == []


def test_r07_does_not_compare_quantities_when_one_is_missing():
    # A missing quantity is R01's finding, not a duplicate difference.
    assert run(duplicate_pair(quantity_a="2", quantity_b=None), "R07") == []


def test_r07_on_nummer_001_finds_the_stwo_std_pair(real_documents):
    findings = run_rules(real_documents[NUMMER_001], {"R07"})
    medium = [f for f in findings if f.severity is Severity.MEDIUM]
    assert ["1.1.17", "5.4.10"] in [f.item_numbers for f in medium]
    pair = next(f for f in medium if f.item_numbers == ["1.1.17", "5.4.10"])
    assert "StWo" in pair.reasoning and "Std" in pair.reasoning


def test_r07_is_fast_on_2000_items_with_50_repeated_texts():
    items = []
    for index in range(2000):
        text_number = index % 50
        # Every 40th repeat of a text differs in unit, all others are identical.
        unit = "Std" if index // 50 == 39 else "St"
        items.append(
            make_item(
                f"01.{index:04d}",
                short_text=f"Synthetische Position Nummer {text_number} liefern und montieren",
                unit=unit,
                quantity="3",
            )
        )
    document = make_document(items)
    started = time.perf_counter()
    findings = run(document, "R07")
    assert time.perf_counter() - started < 2
    # One finding per text cluster of 40 items (was one per pair: 50 * 39 = 1,950).
    assert len(findings) == 50


def test_r07_stays_fast_when_thousands_of_items_share_one_bucket():
    random.seed(7)
    words = [f"wort{chr(97 + a)}{chr(97 + b)}" for a in range(26) for b in range(26)]
    items = [
        make_item(
            f"01.{index:04d}",
            short_text=" ".join(random.choices(words, k=6)),
            long_text=" ".join(random.choices(words, k=random.randint(10, 80))),
            unit=random.choice(["m", "St", "kg"]),
            quantity=str(random.randint(1, 50)),
        )
        for index in range(2000)
    ]
    started = time.perf_counter()
    run(make_document(items), "R07")
    assert time.perf_counter() - started < 2


# ----------------------------------------------------------------------- R08

FLANSCH_TEXT = "Flansch DN 150, PN 10"


def flanges(*quantities: str, unit: str = "St", text: str = FLANSCH_TEXT):
    return make_document(
        [
            make_item(f"01.{position:04d}", short_text=text, unit=unit, quantity=quantity)
            for position, quantity in enumerate(quantities, start=1)
        ]
    )


def test_r08_hits_a_quantity_far_above_similar_items():
    (finding,) = run(flanges("2", "3", "50"), "R08")
    assert finding.item_numbers == ["01.0003"]
    assert finding.severity is Severity.MEDIUM
    assert finding.category is Category.ERROR
    assert finding.action is Action.BIDDER_QUESTION
    assert finding.quote == FLANSCH_TEXT
    # Median of the similar items 2, 3 and 50 is 3; the factor is computed in code.
    assert "50 St" in finding.reasoning and "Median 3 St" in finding.reasoning
    assert "01.0001" in finding.reasoning and "01.0002" in finding.reasoning


def test_r08_hits_a_quantity_far_below_similar_items():
    (finding,) = run(flanges("100", "120", "5"), "R08")
    assert finding.item_numbers == ["01.0003"]


def test_r08_names_at_most_five_comparison_items():
    (finding,) = run(flanges("1", "1", "1", "1", "1", "1", "1", "500"), "R08")
    assert finding.item_numbers == ["01.0008"]
    for position in range(1, 6):
        assert f"01.000{position}" in finding.reasoning
    assert "01.0006" not in finding.reasoning
    assert "2 weitere" in finding.reasoning


def test_r08_does_not_hit_quantities_within_the_factor():
    assert run(flanges("2", "3", "5"), "R08") == []
    assert run(flanges("2", "3", "29"), "R08") == []


def test_r08_does_not_hit_with_only_one_comparison_item():
    assert run(flanges("1", "100"), "R08") == []


def test_r08_does_not_hit_when_the_unit_differs():
    document = make_document(
        [
            make_item("01.0001", short_text=FLANSCH_TEXT, unit="St", quantity="2"),
            make_item("01.0002", short_text=FLANSCH_TEXT, unit="St", quantity="3"),
            make_item("01.0003", short_text=FLANSCH_TEXT, unit="m", quantity="50"),
        ]
    )
    assert run(document, "R08") == []


def test_r08_does_not_hit_different_nominal_sizes():
    document = make_document(
        [
            make_item("01.0001", short_text="Flansch DN 100", unit="St", quantity="2"),
            make_item("01.0002", short_text="Flansch DN 125", unit="St", quantity="3"),
            make_item("01.0003", short_text="Flansch DN 150", unit="St", quantity="50"),
        ]
    )
    assert run(document, "R08") == []


def test_r08_does_not_hit_missing_zero_or_unknown_unit_items():
    document = make_document(
        [
            make_item("01.0001", short_text=FLANSCH_TEXT, quantity="2"),
            make_item("01.0002", short_text=FLANSCH_TEXT, quantity="3"),
            make_item("01.0003", short_text=FLANSCH_TEXT, quantity="0"),
            make_item("01.0004", short_text=FLANSCH_TEXT, quantity=None),
            make_item("01.0005", short_text=FLANSCH_TEXT, quantity="500", unit="xyz"),
        ]
    )
    assert run(document, "R08") == []


def test_r08_on_8209_003_flags_the_175_piece_item(real_documents):
    findings = run_rules(real_documents[NUMMER_8209], {"R08"})
    flagged = {f.item_numbers[0] for f in findings}
    assert "05.01.36" in flagged
    item = next(i for i in real_documents[NUMMER_8209].items if i.oz == "05.01.36")
    assert str(item.quantity) == "175.000"


def test_r08_does_not_hit_projekt_004(real_documents):
    assert run_rules(real_documents[PROJEKT_004], {"R08"}) == []


# ----------------------------------------------------------------------- R09

ROHR = "Rohr DN 100 liefern und verlegen"


def priced_rohre(*unit_prices: str | None, unit: str = "m"):
    return make_document(
        [
            make_item(
                f"01.{position:04d}",
                short_text=ROHR,
                unit=unit,
                quantity="10",
                unit_price=price,
            )
            for position, price in enumerate(unit_prices, start=1)
        ]
    )


def test_r09_hits_zero_unit_price_as_high():
    (finding,) = run(priced_rohre("0"), "R09")
    assert finding.severity is Severity.HIGH
    assert finding.category is Category.ERROR
    assert finding.action is Action.BIDDER_QUESTION
    assert finding.item_numbers == ["01.0001"]
    assert finding.quote == ROHR
    assert "0,00 €" in finding.reasoning and "nicht größer als null" in finding.reasoning


def test_r09_hits_negative_unit_price_as_high():
    (finding,) = run(priced_rohre("-5"), "R09")
    assert finding.severity is Severity.HIGH
    assert "-5,00 €" in finding.reasoning


def test_r09_hits_a_unit_price_far_above_similar_items_as_medium():
    (finding,) = run(priced_rohre("10", "12", "150"), "R09")
    assert finding.item_numbers == ["01.0003"]
    assert finding.severity is Severity.MEDIUM
    assert finding.category is Category.ERROR
    assert "150,00 €" in finding.reasoning and "12,00 €" in finding.reasoning
    assert "01.0001" in finding.reasoning and "01.0002" in finding.reasoning


def test_r09_hits_a_unit_price_far_below_similar_items():
    (finding,) = run(priced_rohre("100", "120", "5"), "R09")
    assert finding.item_numbers == ["01.0003"]


def test_r09_zero_prices_do_not_distort_the_comparison():
    findings = run(priced_rohre("0", "10", "12", "14"), "R09")
    assert [f.item_numbers for f in findings] == [["01.0001"]]
    assert findings[0].severity is Severity.HIGH


def test_r09_does_not_hit_unknown_unit_prices():
    # An absent price (unpriced X83) is unknown, never zero.
    assert run(priced_rohre(None, None, None), "R09") == []
    assert run(priced_rohre(None, "10", "12"), "R09") == []


def test_r09_does_not_hit_unit_prices_within_the_factor():
    assert run(priced_rohre("10", "12", "14"), "R09") == []
    assert run(priced_rohre("10", "12", "119"), "R09") == []


def test_r09_does_not_hit_with_only_one_comparison_item():
    assert run(priced_rohre("10", "500"), "R09") == []


def test_r09_does_not_compare_across_units_or_nominal_sizes():
    document = make_document(
        [
            make_item("01.0001", short_text=ROHR, unit="m", quantity="10", unit_price="10"),
            make_item("01.0002", short_text=ROHR, unit="m", quantity="10", unit_price="12"),
            make_item("01.0003", short_text=ROHR, unit="St", quantity="10", unit_price="150"),
            make_item(
                "01.0004", short_text="Rohr DN 200 liefern und verlegen", unit="m",
                quantity="10", unit_price="150",
            ),
        ]
    )
    assert run(document, "R09") == []


def test_r09_on_the_synthetic_priced_fixture(r09_r10_document):
    findings = run_rules(r09_r10_document, {"R09"})
    by_oz = {f.item_numbers[0]: f for f in findings}
    assert sorted(by_oz) == ["01.0030", "01.0040"]
    assert by_oz["01.0040"].severity is Severity.HIGH
    assert by_oz["01.0030"].severity is Severity.MEDIUM
    assert all(f.value_share is not None for f in findings)


@pytest.mark.parametrize("name", REAL_XML_FILES)
def test_r09_does_not_hit_the_unpriced_real_files(real_documents, name):
    assert run_rules(real_documents[name], {"R09"}) == []


# ----------------------------------------------------------------------- R10


def priced_document(items, total: str):
    return make_document(items, total_status="priced", total_amount=Decimal(total))


def test_r10_hits_the_lump_sum_of_the_synthetic_fixture_as_a_risk(r09_r10_document):
    findings = run_rules(r09_r10_document, {"R10"})
    assert [f.item_numbers for f in findings] == [["02.0010"]]
    (finding,) = findings
    assert finding.category is Category.RISK
    assert finding.severity is Severity.HIGH
    assert finding.action is Action.BIDDER_QUESTION
    # 2.000,00 of 3.770,00 is 53,05 %; the share is computed in code.
    assert finding.value_share == Decimal("53.05")
    assert "53,05 %" in finding.reasoning and "Pauschalposition" in finding.reasoning


def test_r10_hits_quantity_one_in_psch_without_the_lump_sum_flag():
    document = priced_document(
        [
            make_item("01.0001", unit="psch", quantity="1", unit_price="300", total_price="300"),
            make_item("01.0002", unit="m", quantity="10", unit_price="70", total_price="700"),
        ],
        "1000",
    )
    (finding,) = run(document, "R10")
    assert finding.item_numbers == ["01.0001"]
    assert finding.category is Category.RISK
    assert finding.severity is Severity.HIGH
    assert "30 %" in finding.reasoning


def test_r10_hits_the_flagged_lump_sum_in_any_unit_and_the_5_percent_border():
    document = priced_document(
        [
            make_item(
                "01.0001", unit="St", quantity="3", unit_price="16.6667", total_price="50",
                lump_sum=True,
            ),
            make_item("01.0002", unit="m", quantity="1", unit_price="950", total_price="950"),
        ],
        "1000",
    )
    findings = run(document, "R10")
    assert [f.item_numbers for f in findings] == [["01.0001"]]
    assert findings[0].value_share == 5


def test_r10_severity_is_high_from_20_percent():
    def share_severity(total_price: str) -> Severity:
        document = priced_document(
            [
                make_item("01.0001", unit="psch", quantity="1", total_price=total_price),
                make_item("01.0002", unit="m", quantity="1", total_price="1000"),
            ],
            str(1000 + int(total_price)),
        )
        (finding,) = run(document, "R10")
        return finding.severity

    assert share_severity("250") is Severity.HIGH  # 20 %
    assert share_severity("200") is Severity.MEDIUM  # 16,7 %


def test_r10_does_not_hit_a_small_lump_sum():
    document = priced_document(
        [
            make_item("01.0001", unit="psch", quantity="1", total_price="10"),
            make_item("01.0002", unit="m", quantity="1", total_price="990"),
        ],
        "1000",
    )
    assert run(document, "R10") == []
    assert run(priced_document([make_item("01.0001", unit="psch", total_price="49.99")], "1000"), "R10") == []


def test_r10_does_not_hit_quantity_one_in_other_units():
    document = priced_document(
        [
            make_item("01.0001", unit="St", quantity="1", total_price="300"),
            make_item("01.0002", unit="m", quantity="10", total_price="700"),
        ],
        "1000",
    )
    assert run(document, "R10") == []


def test_r10_does_not_hit_psch_with_a_quantity_other_than_one():
    document = priced_document(
        [make_item("01.0001", unit="psch", quantity="2", total_price="300")], "300"
    )
    assert run(document, "R10") == []


def test_r10_does_not_hit_unpriced_or_partly_priced_documents():
    lump = make_item("01.0001", unit="psch", quantity="1", total_price="300", lump_sum=True)
    assert run(make_document([lump]), "R10") == []
    partial = make_document([lump], total_status="partial", total_amount=Decimal("300"))
    assert run(partial, "R10") == []


def test_r10_does_not_hit_lump_sums_without_a_total_price_or_outside_the_total():
    document = priced_document(
        [
            make_item("01.0001", unit="psch", quantity="1", lump_sum=True),
            make_item("01.0002", unit="psch", quantity="1", total_price="900", in_total=False),
            make_item("01.0003", unit="m", quantity="1", total_price="100"),
        ],
        "100",
    )
    assert run(document, "R10") == []


@pytest.mark.parametrize("name", REAL_XML_FILES)
def test_r10_does_not_hit_the_unpriced_real_files(real_documents, name):
    assert run_rules(real_documents[name], {"R10"}) == []
