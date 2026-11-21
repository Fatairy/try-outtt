"""Hit and non-hit tests for every rule, plus registry and finding-schema checks.

Documents built here are small synthetic fixtures; real-file expectations use the supplied
dataset (see conftest).
"""

import inspect
import sys
import time
from decimal import Decimal

import pytest
from builders import make_document, make_item, numbered_items, run
from conftest import NUMMER_001, NUMMER_8209, PROJEKT_004, REAL_XML_FILES, SAS_501

from app.rules import registered_rules, rule_requirements, run_rules
from app.rules.common import make_finding
from app.rules.r03 import usual_step
from app.schemas import (
    Action,
    BoQNode,
    Category,
    Finding,
    Item,
    ItemType,
    NodeKind,
    Severity,
)

FINDING_FIELDS = {
    "check_id",
    "source",
    "category",
    "severity",
    "item_numbers",
    "quote",
    "reasoning",
    "value_share",
    "action",
    "confidence",
}


# ------------------------------------------------------------------ registry


ALL_RULES = [f"R{number:02d}" for number in range(1, 11)]
# Rules that existed before milestone 2; the new rules legitimately add findings on real files.
FORMAL_RULES = {"R01", "R02", "R03", "R04"}


def test_registry_contains_exactly_r01_to_r10():
    assert sorted(registered_rules()) == ALL_RULES


@pytest.mark.parametrize("check_id", ALL_RULES)
def test_every_rule_has_a_hit_and_a_non_hit_test(check_id):
    import test_rules_r05_r10

    names = [
        name
        for module in (sys.modules[__name__], test_rules_r05_r10)
        for name, function in inspect.getmembers(module, inspect.isfunction)
        if function.__module__ == module.__name__
    ]
    prefix = f"test_{check_id.lower()}_"
    assert any(name.startswith(f"{prefix}hits") for name in names), f"{check_id}: Treffer-Test fehlt"
    assert any(
        name.startswith(f"{prefix}does_not_hit") for name in names
    ), f"{check_id}: Nicht-Treffer-Test fehlt"


def test_make_finding_category_defaults_to_error_and_can_be_a_risk():
    item = make_item("01.0001")
    document = make_document([item])
    arguments = {
        "check_id": "R99",
        "severity": Severity.LOW,
        "item_numbers": ["01.0001"],
        "quote": "Kurztext 01.0001",
        "reasoning": "Test",
        "items": [item],
    }
    assert make_finding(document, **arguments).category is Category.ERROR
    assert make_finding(document, category=Category.RISK, **arguments).category is Category.RISK


def test_unknown_rule_is_rejected():
    with pytest.raises(ValueError):
        run_rules(make_document([]), {"R99"})


def test_failing_rule_is_reported_and_skipped_when_asked(monkeypatch):
    def broken(_document):
        raise RuntimeError("kaputt")

    rules = registered_rules()
    rules["R01"] = broken
    monkeypatch.setattr("app.rules.registered_rules", lambda: rules)
    document = make_document([make_item("01.0001", quantity="0")])
    errors: list[str] = []
    findings = run_rules(document, on_error=lambda check_id, error: errors.append(check_id))
    assert errors == ["R01"]
    assert all(finding.check_id != "R01" for finding in findings)
    with pytest.raises(RuntimeError):
        run_rules(document)


# ------------------------------------------------------------------ applicability


EXPECTED_REQUIREMENTS = {
    "R01": {"quantity"},
    "R02": {"unit"},
    "R03": set(),
    "R04": set(),
    "R05": {"long_text"},
    "R06": {"unit", "short_text"},
    "R07": {"short_text", "long_text"},
    "R08": {"quantity", "short_text"},
    "R09": {"short_text"},
    "R10": {"quantity", "unit"},
}


def test_every_rule_declares_the_fields_it_needs():
    requirements = rule_requirements()
    assert {check_id: set(fields) for check_id, fields in requirements.items()} == (
        EXPECTED_REQUIREMENTS
    )
    assert all(isinstance(fields, frozenset) for fields in requirements.values())
    # The registry itself still maps the ID to the plain rule function.
    assert all(callable(rule) for rule in registered_rules().values())


def test_a_rule_is_skipped_and_reported_if_the_document_lacks_a_field_it_needs():
    document = make_document([make_item("01.0001", quantity="0")]).model_copy(
        update={"missing_fields": ["quantity"]}
    )
    skipped: list[tuple[str, list[str]]] = []
    findings = run_rules(document, on_skipped=lambda check_id, fields: skipped.append((check_id, fields)))
    assert ("R01", ["quantity"]) in skipped
    assert all(finding.check_id != "R01" for finding in findings)
    # R10 needs quantity and unit: only the missing one is named.
    assert ("R10", ["quantity"]) in skipped
    assert not any(check_id in ("R03", "R04") for check_id, _ in skipped)


def test_the_same_document_without_missing_fields_runs_the_rule_and_skips_nothing():
    document = make_document([make_item("01.0001", quantity="0")])
    skipped: list[str] = []
    findings = run_rules(document, on_skipped=lambda check_id, fields: skipped.append(check_id))
    assert skipped == []
    assert any(finding.check_id == "R01" for finding in findings)


def test_a_skipped_rule_without_a_callback_is_skipped_silently():
    document = make_document([make_item("01.0001", quantity="0")]).model_copy(
        update={"missing_fields": ["quantity"]}
    )
    assert run_rules(document, {"R01"}) == []


def test_only_selected_rules_are_reported_as_skipped():
    document = make_document([make_item("01.0001")]).model_copy(
        update={"missing_fields": ["short_text", "long_text"]}
    )
    skipped: list[tuple[str, list[str]]] = []
    run_rules(document, {"R05", "R01"}, on_skipped=lambda c, f: skipped.append((c, f)))
    assert skipped == [("R05", ["long_text"])]


# ------------------------------------------------------------ incomplete items


FLANSCH_TEXT = "Flansch DN 150, PN 10 liefern und montieren"
INCOMPLETE_SUFFIX = " Hinweis: Position möglicherweise unvollständig eingelesen (Datei beschädigt)."


def test_findings_on_a_possibly_incomplete_item_carry_a_note_and_keep_their_id():
    damaged = make_item("01.0001", quantity=None).model_copy(update={"possibly_incomplete": True})
    intact = make_item("01.0002", quantity="0")
    document = make_document([damaged, intact])
    findings = {finding.item_numbers[0]: finding for finding in run_rules(document, {"R01"})}
    assert findings["01.0001"].reasoning.endswith(INCOMPLETE_SUFFIX)
    assert INCOMPLETE_SUFFIX not in findings["01.0002"].reasoning
    # The finding id stays the one of the unmarked reasoning, so that reviews remain stable.
    plain = make_document([make_item("01.0001", quantity=None), intact])
    plain_findings = {f.item_numbers[0]: f for f in run_rules(plain, {"R01"})}
    assert findings["01.0001"].id == plain_findings["01.0001"].id


def test_a_finding_that_includes_a_possibly_incomplete_item_among_several_is_marked():
    first = make_item("01.0001", short_text=FLANSCH_TEXT, unit="St")
    second = make_item("01.0002", short_text=FLANSCH_TEXT, unit="Std").model_copy(
        update={"possibly_incomplete": True}
    )
    (finding,) = run_rules(make_document([first, second]), {"R07"})
    assert finding.reasoning.endswith(INCOMPLETE_SUFFIX)


def test_a_truncated_xml_marks_the_finding_of_the_cut_off_item_only():
    from test_gaeb_xml import category_xml, item_xml, itemlist, minimal_xml

    from app.importers import parse_gaeb_xml

    full = minimal_xml(
        category_xml(
            "01",
            itemlist(item_xml("0001", qty="0"), item_xml("0002"), item_xml("0003")),
        )
    ).replace(b"><", b">\n<")
    # Cut inside the last item, before its Qty: the item is read without a quantity.
    cut = full[: full.index(b'<Item ID="i0003"') + len(b'<Item ID="i0003" RNoPart="0003">') + 3]
    document = parse_gaeb_xml(cut, "abgeschnitten.x83")
    assert document.items[-1].oz == "01.0003" and document.items[-1].quantity is None
    findings = {f.item_numbers[0]: f for f in run_rules(document, {"R01"})}
    assert findings["01.0003"].reasoning.endswith(INCOMPLETE_SUFFIX)
    assert "Die Menge fehlt" in findings["01.0003"].reasoning
    assert INCOMPLETE_SUFFIX not in findings["01.0001"].reasoning  # quantity 0, intact item


# ----------------------------------------------------------------------- R01


def test_r01_hits_missing_zero_and_negative_quantity():
    document = make_document(
        [
            make_item("01.0001", quantity=None),
            make_item("01.0002", quantity="0"),
            make_item("01.0003", quantity="-1"),
        ]
    )
    findings = run(document, "R01")
    assert sorted(f.item_numbers[0] for f in findings) == ["01.0001", "01.0002", "01.0003"]
    assert {f.severity for f in findings} == {Severity.HIGH}


def test_r01_does_not_hit_positive_quantity():
    document = make_document([make_item("01.0001", quantity="0.001"), make_item("01.0002")])
    assert run(document, "R01") == []


# ----------------------------------------------------------------------- R02


def test_r02_hits_missing_unknown_and_inconsistent_units():
    document = make_document(
        [
            make_item("01.0001", unit=None),
            make_item("01.0002", unit="xyz"),
            make_item("01.0003", unit="m2"),
            make_item("01.0004", unit="qm"),
        ]
    )
    findings = {f.severity: f for f in run(document, "R02")}
    assert set(findings) == {Severity.HIGH, Severity.MEDIUM, Severity.LOW}
    assert findings[Severity.HIGH].item_numbers == ["01.0001"]
    assert findings[Severity.MEDIUM].item_numbers == ["01.0002"]
    assert findings[Severity.LOW].item_numbers == ["01.0003", "01.0004"]


def test_r02_does_not_hit_known_consistent_units():
    document = make_document(
        [make_item(f"01.{i:04d}", unit=unit) for i, unit in enumerate(["m", "m2", "m3", "St", "kg", "psch", "h"], 1)]
    )
    assert run(document, "R02") == []


@pytest.mark.parametrize("unit", ["StWo", "mWo", "m2d", "md", "Wo", "d", "Jahr", "Std.", "Std", "h"])
def test_r02_knows_the_user_confirmed_units(unit):
    assert run(make_document([make_item("01.0001", unit=unit)]), "R02") == []


def test_r02_std_and_h_give_exactly_one_low_finding():
    document = make_document(
        [
            make_item("01.0001", unit="Std"),
            make_item("01.0002", unit="Std."),
            make_item("01.0003", unit="h"),
            make_item("01.0004", unit="h"),
        ]
    )
    findings = run(document, "R02")
    assert len(findings) == 1
    assert findings[0].severity is Severity.LOW
    assert findings[0].item_numbers == ["01.0001", "01.0002", "01.0003", "01.0004"]
    assert all(spelling in findings[0].reasoning for spelling in ("„Std“", "„Std.“", "„h“"))


# ----------------------------------------------------------------------- R03


def test_r03_hits_duplicate_item_number():
    items = [
        make_item("01.0010", item_id="a"),
        make_item("01.0010", item_id="b"),
        make_item("01.0020", item_id="c"),
        make_item("01.0030", item_id="d"),
    ]
    findings = run(make_document(items), "R03")
    assert len(findings) == 1
    assert findings[0].severity is Severity.HIGH
    assert findings[0].item_numbers == ["01.0010"]
    assert findings[0].item_ids == ["a", "b"]


def test_r03_does_not_hit_unique_numbers():
    assert run(make_document(numbered_items([10, 20, 30])), "R03") == []


def test_r03_step_1_without_gap_is_not_a_hit():
    assert run(make_document(numbered_items([1, 2, 3, 4])), "R03") == []


def test_r03_step_1_gap_names_missing_number():
    findings = run(make_document(numbered_items([1, 2, 4])), "R03")
    assert len(findings) == 1
    assert findings[0].severity is Severity.MEDIUM
    assert "„01.0003“" in findings[0].reasoning
    assert findings[0].item_numbers == ["01.0002", "01.0004"]


def test_r03_step_10_without_gap_is_not_a_hit():
    assert run(make_document(numbered_items([10, 20, 30, 40])), "R03") == []


def test_r03_step_10_gap_names_only_the_missing_step():
    findings = run(make_document(numbered_items([10, 20, 40, 50])), "R03")
    assert len(findings) == 1
    assert "„01.0030“" in findings[0].reasoning
    assert "Schrittweite 10" in findings[0].reasoning
    # The numbers between the steps are not reported one by one.
    assert "0021" not in findings[0].reasoning and "0039" not in findings[0].reasoning


def test_r03_large_gap_is_one_range_finding():
    findings = run(make_document(numbered_items([10, 20, 30, 40, 100])), "R03")
    assert len(findings) == 1
    assert "„01.0050“ bis „01.0090“ (5 Ordnungszahlen)" in findings[0].reasoning


def test_r03_start_offset_is_not_reported():
    assert run(make_document(numbered_items([10, 20, 30])), "R03") == []
    assert run(make_document(numbered_items([5, 6, 7, 8])), "R03") == []


def test_r03_deviation_from_usual_step_is_reported():
    findings = run(make_document(numbered_items([10, 20, 30, 45, 55, 65])), "R03")
    assert len(findings) == 1
    assert findings[0].severity is Severity.MEDIUM
    assert "Abweichung von der üblichen Schrittweite 10" in findings[0].reasoning
    assert findings[0].item_numbers[0] == "01.0045"


def test_r03_difference_smaller_than_step_is_a_deviation():
    findings = run(make_document(numbered_items([10, 20, 30, 40, 45, 50, 60, 70])), "R03")
    assert len(findings) == 2
    assert all("Abweichung von der üblichen Schrittweite 10" in f.reasoning for f in findings)


def test_r03_checks_each_title_with_its_own_step():
    items = numbered_items([1, 2, 3, 4], node_id="01") + numbered_items([10, 20, 30], node_id="02")
    nodes = [
        BoQNode(id="01", kind=NodeKind.TITLE),
        BoQNode(id="02", kind=NodeKind.TITLE),
    ]
    assert run(make_document(items, nodes), "R03") == []


def test_r03_ignores_titles_with_fewer_than_two_numbers_and_non_numeric_oz():
    items = [make_item("01.0010"), make_item("01.A"), make_item("02.0100", node_id="02")]
    nodes = [BoQNode(id="01", kind=NodeKind.TITLE), BoQNode(id="02", kind=NodeKind.TITLE)]
    assert run(make_document(items, nodes), "R03") == []


@pytest.mark.parametrize(
    ("numbers", "expected"),
    [([1, 2, 3, 4], 1), ([10, 20, 40, 50], 10), ([1, 2, 4], 1), ([10, 30], 20), ([1, 3, 4, 5], 1)],
)
def test_usual_step_is_most_common_difference_smallest_on_tie(numbers, expected):
    assert usual_step(numbers) == expected


# ----------------------------------------------------------------------- R04


def test_r04_hits_item_total_that_differs_from_quantity_times_price():
    document = make_document(
        [make_item("01.0001", quantity="4", unit_price="2.50", total_price="11.00")],
        total_status="priced",
        total_amount=Decimal("11.00"),
    )
    findings = run(document, "R04")
    assert len(findings) == 1
    assert findings[0].severity is Severity.HIGH
    assert "11,00 €" in findings[0].reasoning and "10,00 €" in findings[0].reasoning


def test_r04_does_not_hit_matching_total_with_commercial_rounding():
    # 3 x 0.335 = 1.005, which rounds half up to 1.01.
    document = make_document(
        [
            make_item("01.0001", quantity="4", unit_price="2.50", total_price="10.00"),
            make_item("01.0002", quantity="3", unit_price="0.335", total_price="1.01"),
        ]
    )
    assert run(document, "R04") == []


def test_r04_unknown_prices_are_not_defects():
    document = make_document(
        [
            make_item("01.0001"),
            make_item("01.0002", unit_price="3.00"),
            make_item("01.0003", total_price="3.00"),
        ]
    )
    assert run(document, "R04") == []


def title_with_total(total: str) -> list[BoQNode]:
    return [BoQNode(id="01", kind=NodeKind.TITLE, name="Titel", total_price=Decimal(total))]


def test_r04_hits_title_total_that_differs_from_item_sum():
    items = [
        make_item("01.0001", quantity="1", unit_price="10", total_price="10.00"),
        make_item("01.0002", quantity="1", unit_price="5", total_price="5.00"),
    ]
    findings = run(make_document(items, title_with_total("16.00")), "R04")
    assert len(findings) == 1
    assert "16,00 €" in findings[0].reasoning and "15,00 €" in findings[0].reasoning


def test_r04_does_not_hit_matching_title_total():
    items = [
        make_item("01.0001", quantity="1", unit_price="10", total_price="10.00"),
        make_item("01.0002", quantity="1", unit_price="5", total_price="5.00"),
    ]
    assert run(make_document(items, title_with_total("15.00")), "R04") == []


def contingency_items(with_total_included: bool = True) -> list[Item]:
    return [
        make_item("01.0001", quantity="1", unit_price="40", total_price="40.00"),
        make_item(
            "01.0002",
            quantity="1",
            unit_price="100",
            total_price="100.00",
            item_type=ItemType.CONTINGENCY,
            in_total=with_total_included,
        ),
        make_item(
            "01.0003",
            quantity="1",
            unit_price="50",
            total_price="50.00",
            item_type=ItemType.CONTINGENCY,
            in_total=False,
        ),
    ]


def test_r04_title_sum_excludes_without_total_and_includes_with_total():
    # 40 (normal) + 100 (WithTotal) = 140; the WithoutTotal item (50) is left out.
    assert run(make_document(contingency_items(), title_with_total("140.00")), "R04") == []


def test_r04_title_total_including_without_total_item_is_a_hit():
    findings = run(make_document(contingency_items(), title_with_total("190.00")), "R04")
    assert len(findings) == 1
    assert "140,00 €" in findings[0].reasoning
    assert "Bedarfspositionen ohne Gesamtbetrag (1)" in findings[0].reasoning
    assert findings[0].item_numbers == ["01.0001", "01.0002"]


def test_r04_title_total_missing_with_total_item_is_a_hit():
    # If the WithTotal item were excluded, 40 would match; it must be included.
    findings = run(make_document(contingency_items(), title_with_total("40.00")), "R04")
    assert len(findings) == 1


def test_r04_title_sum_skipped_when_an_included_item_is_unpriced():
    items = [
        make_item("01.0001", quantity="1", unit_price="10", total_price="10.00"),
        make_item("01.0002"),
    ]
    assert run(make_document(items, title_with_total("999.00")), "R04") == []


def test_r04_title_sum_covers_subtitles():
    nodes = [
        BoQNode(id="01", kind=NodeKind.TITLE, total_price=Decimal("30.00")),
        BoQNode(id="01.01", parent_id="01", kind=NodeKind.SUBTITLE),
    ]
    items = [
        make_item("01.01.0001", node_id="01.01", quantity="1", unit_price="10", total_price="10.00"),
        make_item("01.0001", node_id="01", quantity="2", unit_price="10", total_price="20.00"),
    ]
    assert run(make_document(items, nodes), "R04") == []


def test_r04_on_synthetic_priced_fixture(priced_document):
    findings = run_rules(priced_document, {"R04"})
    assert sorted(tuple(f.item_numbers) for f in findings) == [
        ("02.0010",),
        ("02.0010", "02.0020"),
        ("04.0010",),
    ]
    # Titles 01 and 03 are consistent (title 03 only when WithTotal in / WithoutTotal out).
    assert all(not any(oz.startswith(("01.", "03.")) for oz in f.item_numbers) for f in findings)


# ------------------------------------------------------- synthetic defects


def test_synthetic_defects_fixture_hits_r01_r02_r03(defects_document):
    findings = run_rules(defects_document)
    by_check: dict[str, list[Finding]] = {}
    for finding in findings:
        by_check.setdefault(finding.check_id, []).append(finding)
    assert sorted(by_check) == ["R01", "R02", "R03"]
    assert sorted(f.item_numbers[0] for f in by_check["R01"]) == ["01.0003", "01.0004", "01.0005"]
    assert sorted(f.severity.value for f in by_check["R02"]) == ["high", "low", "low", "medium"]
    reasons = " ".join(f.reasoning for f in by_check["R03"])
    assert "„02.0030“" in reasons and "„01.0002“" in reasons
    assert any(f.severity is Severity.HIGH and f.item_numbers == ["03.0010"] for f in by_check["R03"])


# ------------------------------------------------------- finding schema


def test_every_finding_has_the_full_schema(defects_document, priced_document):
    findings = run_rules(defects_document) + run_rules(priced_document)
    assert len(findings) > 10
    assert len({f.id for f in findings}) == len(findings)
    for finding in findings:
        dumped = finding.model_dump()
        assert FINDING_FIELDS <= set(dumped)
        assert finding.source == "rule"
        assert finding.category is Category.ERROR
        assert finding.severity in set(Severity)
        assert finding.action is Action.BIDDER_QUESTION
        assert finding.confidence is None
        assert finding.item_numbers and finding.quote and finding.reasoning
        assert finding.item_ids
        assert Finding.model_validate(dumped) == finding


def test_rule_quote_is_literal_text_of_the_item(defects_document):
    texts = {item.id: item for item in defects_document.items}
    for finding in run_rules(defects_document):
        item = texts[finding.item_ids[0]]
        assert finding.quote in (item.short_text, item.long_text, item.oz)


def test_value_share_only_for_priced_documents(priced_document, defects_document):
    priced = {tuple(f.item_numbers): f for f in run_rules(priced_document, {"R04"})}
    # 11.00 of the 252.50 BoQ total.
    assert priced[("02.0010",)].value_share == Decimal("4.36")
    assert all(f.value_share is None for f in run_rules(defects_document))


def test_findings_are_deterministic(defects_document):
    first = [f.model_dump() for f in run_rules(defects_document)]
    second = [f.model_dump() for f in run_rules(defects_document)]
    assert first == second


# ------------------------------------------------------------- real files


def formal_findings(document):
    return [f for f in run_rules(document) if f.check_id in FORMAL_RULES]


def test_projekt_004_has_no_formal_findings(real_documents):
    assert formal_findings(real_documents[PROJEKT_004]) == []


@pytest.mark.parametrize("name", [PROJEKT_004, NUMMER_8209, NUMMER_001, SAS_501])
def test_no_numbering_quantity_or_total_findings_on_real_files(real_documents, name):
    findings = run_rules(real_documents[name])
    assert [f for f in findings if f.check_id in {"R01", "R03", "R04"}] == []
    assert [f for f in findings if f.check_id == "R02" and f.severity is not Severity.LOW] == []


def test_nummer_001_has_exactly_one_low_std_h_finding(real_documents):
    findings = formal_findings(real_documents[NUMMER_001])
    assert len(findings) == 1
    assert findings[0].check_id == "R02" and findings[0].severity is Severity.LOW
    assert "„Std“" in findings[0].reasoning and "„h“" in findings[0].reasoning


def test_sas_501_reports_st_stk_spelling_once(real_documents):
    findings = formal_findings(real_documents[SAS_501])
    assert len(findings) == 1
    assert "„St“" in findings[0].reasoning and "„Stk“" in findings[0].reasoning


@pytest.mark.parametrize("name", REAL_XML_FILES)
def test_every_finding_on_real_files_quotes_literal_text(real_documents, name):
    document = real_documents[name]
    items = {item.id: item for item in document.items}
    node_quotes = [node.source_quote or node.name for node in document.nodes]
    findings = run_rules(document)
    assert findings, "every real file produces at least one finding in milestone 2"
    for finding in findings:
        assert finding.quote
        item_texts = [
            text
            for item_id in finding.item_ids
            for text in (items[item_id].short_text, items[item_id].long_text, items[item_id].oz)
        ]
        assert any(finding.quote in text for text in item_texts + node_quotes), finding.check_id


def synthetic_large_document(count: int = 2000):
    """2,000 items built in code. 100 texts repeat about 20 times each with varying units,
    quantities and prices, so that R07, R08 and R09 have real comparison work to do."""
    trades = ["Rohr", "Kabel", "Dämmung", "Putz", "Anstrich", "Fliese", "Estrich", "Pumpe"]
    units = ["m", "St", "kg"]
    items = []
    for index in range(count):
        text_id = index % 100
        trade = trades[text_id % len(trades)]
        quantity = Decimal(1 + (index * 7) % 40)
        price = Decimal(5 + (index * 11) % 90)
        if index % 97 == 0:
            price *= 40  # a clear unit-price outlier now and then
        items.append(
            make_item(
                f"{index // 100 + 1:02d}.{index % 100 + 1:04d}",
                node_id="01",
                short_text=f"Synthetisch {trade} Typ {20 + text_id} liefern und montieren",
                long_text=f"Synthetischer Langtext zu {trade} Typ {20 + text_id}, Ausführung "
                "nach Vorgabe der Zeichnung.",
                unit=units[(index // 100) % len(units)],
                quantity=str(quantity),
                unit_price=str(price),
                total_price=str(quantity * price),
            )
        )
    total = sum((item.total_price for item in items), Decimal("0"))
    return make_document(items, total_status="priced", total_amount=total)


def test_all_rules_run_on_2000_synthetic_items_in_under_5_seconds():
    document = synthetic_large_document()
    assert len(document.items) == 2000
    started = time.perf_counter()
    findings = run_rules(document)
    elapsed = time.perf_counter() - started
    assert elapsed < 5, f"{elapsed:.2f} s"
    # The document really exercises the comparison rules.
    assert {"R07", "R08", "R09"} <= {finding.check_id for finding in findings}
