"""Tests for the evaluation against approved reviewed-subset labels.

Every ground-truth and manifest dict built here is synthetic (marked "synthetic": true) and
only lives in memory or in tmp_path. The real data/ directory is read at most once and never
written. Accuracy is only ever computed from approved labels.
"""

import hashlib
import importlib.util
import json
import shutil
from decimal import Decimal
from pathlib import Path

import pytest
from builders import make_document, make_item
from gaeb90_builders import (
    assemble,
    group_begin,
    group_end,
    group_label,
    header,
    item,
    price,
    raw_oz,
    short_text,
    total_record,
)

from app.evaluation import (
    SourceAnalysis,
    evaluate,
    evaluate_files,
    format_report,
    load_ground_truth,
)
from app.rules.common import make_finding
from app.schemas import Item, Severity

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
SOURCE = "SRC-SYNTHETIC-X83"
D86_SOURCE = "SRC-SYNTHETIC-D86"


def synthetic_item(oz: str, xml_id: str) -> Item:
    return make_item(oz, item_id=oz).model_copy(update={"source_id": xml_id})


ITEMS = [
    synthetic_item("01.0001", "x1"),
    synthetic_item("01.0002", "x2"),
    synthetic_item("01.0003", "x3"),
    synthetic_item("02.0001", "x4"),
]


def manifest(*, d86_items: int = 3) -> dict:
    entries = [
        {
            "item_ref": f"GTI-{index}",
            "source_id": SOURCE,
            "oz": item.oz,
            "oz_parts": item.oz.split("."),
            "source_locator": {"kind": "xml_item_id", "xml_id": item.source_id},
            "review_status": "pending",
        }
        for index, item in enumerate(ITEMS, start=1)
    ]
    entries += [
        {
            "item_ref": f"GTI-D{index}",
            "source_id": D86_SOURCE,
            "oz": f"7.1.{index}",
            "oz_parts": ["7", "1", str(index)],
            "source_locator": {"kind": "gaeb90_item_record", "item_record_number": index},
            "review_status": "pending",
        }
        for index in range(1, d86_items + 1)
    ]
    return {
        "synthetic": True,
        "selection_id": "SYNTHETIC",
        "sources": [
            {
                "source_id": SOURCE,
                "path": "Challenge A Dataset/synthetic.x83",
                "format": "GAEB XML X83",
                "sha256": "0" * 64,
            },
            {
                "source_id": D86_SOURCE,
                "path": "Challenge A Dataset/synthetic.D86",
                "format": "GAEB 1990 D86",
                "sha256": "1" * 64,
            },
        ],
        "items": entries,
    }


def finding(check_id: str, *items: Item):
    document = make_document(list(items))
    return make_finding(
        document,
        check_id=check_id,
        severity=Severity.MEDIUM,
        item_numbers=[item.oz for item in items],
        quote=items[0].short_text,
        reasoning=f"synthetischer Befund {check_id}",
        items=list(items),
    )


def label(**overrides) -> dict:
    data = {
        "label_id": "LBL-1",
        "check_id": "R01",
        "source_id": SOURCE,
        "scope": "item",
        "item_refs": ["GTI-1"],
        "outcome": "issue_present",
        "review_status": "approved",
        "reviewer": "synthetic reviewer",
        "reviewed_at": "2026-01-01",
        "evidence_location": "synthetic",
        "rationale": "synthetic",
        "exhaustive": False,
    }
    data.update(overrides)
    return data


def ground_truth(*labels: dict, ready: bool = True) -> dict:
    return {
        "synthetic": True,
        "evaluation_ready": ready,
        "status": "synthetic_test",
        "labels": list(labels),
    }


def run_evaluation(truth: dict, findings: list, *, d86_items: int = 3):
    analyses = {SOURCE: SourceAnalysis(items=ITEMS, findings=findings)}
    return evaluate(truth, manifest(d86_items=d86_items), analyses)


# ------------------------------------------------------------------ not measured


def test_a_draft_without_labels_is_not_measured_and_has_no_scores():
    draft = {"synthetic": True, "evaluation_ready": False, "labels": [], "review_coverage": []}
    report = run_evaluation(draft, [finding("R01", ITEMS[0])])
    assert report.status == "not_measured"
    assert report.recall is None and report.precision is None
    assert report.selected_items == 7
    assert report.approved_labels == 0
    assert report.unreviewed_items == 7
    assert "keine freigegebenen Labels" in report.reason
    assert "Genauigkeit nicht gemessen" in format_report(report)


def test_approved_labels_without_evaluation_ready_are_not_scored():
    report = run_evaluation(ground_truth(label(), ready=False), [finding("R01", ITEMS[0])])
    assert report.status == "not_measured"
    assert report.true_positives == 0 and report.recall is None
    assert "evaluation_ready" in report.reason


def test_a_missing_file_is_not_measured(tmp_path):
    report = evaluate_files(tmp_path / "gibt-es-nicht.json", root=tmp_path)
    assert report.status == "not_measured"
    assert report.recall is None and report.precision is None
    assert "Keine Labels vorhanden, Genauigkeit nicht gemessen" in format_report(report)
    assert load_ground_truth(tmp_path / "gibt-es-nicht.json") is None


def test_a_broken_file_is_not_measured(tmp_path):
    path = tmp_path / "ground_truth.json"
    path.write_text("{ kaputt", encoding="utf-8")
    report = evaluate_files(path, root=tmp_path)
    assert report.status == "not_measured"
    assert "nicht lesbar" in report.reason


# ------------------------------------------------------------------ scoring


def test_an_approved_positive_matched_by_a_finding_is_a_true_positive():
    report = run_evaluation(ground_truth(label()), [finding("R01", ITEMS[0])])
    assert report.status == "measured"
    assert (report.true_positives, report.false_negatives, report.false_positives) == (1, 0, 0)
    assert report.recall == Decimal(1)
    assert report.precision == Decimal(1)
    assert report.scored_labels == 1


def test_an_approved_positive_without_a_finding_is_a_false_negative():
    report = run_evaluation(ground_truth(label()), [])
    assert (report.true_positives, report.false_negatives) == (0, 1)
    assert report.recall == Decimal(0)
    assert report.precision is None  # no scored findings: undefined, never 100 %


def test_the_check_id_must_match():
    report = run_evaluation(ground_truth(label()), [finding("R02", ITEMS[0])])
    assert (report.true_positives, report.false_negatives) == (0, 1)


def test_the_item_set_of_an_item_label_must_be_equal():
    truth = ground_truth(label(item_refs=["GTI-1", "GTI-2"]))
    assert run_evaluation(truth, [finding("R01", ITEMS[0], ITEMS[1])]).true_positives == 1
    assert run_evaluation(truth, [finding("R01", ITEMS[0])]).true_positives == 0
    assert run_evaluation(truth, [finding("R01", ITEMS[0], ITEMS[1], ITEMS[2])]).true_positives == 0


def test_a_title_scope_positive_is_matched_by_a_finding_inside_the_title():
    truth = ground_truth(
        label(scope="title", title_rno="01", item_refs=[], check_id="R03", exhaustive=False)
    )
    assert run_evaluation(truth, [finding("R03", ITEMS[0], ITEMS[2])]).true_positives == 1
    assert run_evaluation(truth, [finding("R03", ITEMS[3])]).true_positives == 0


def test_a_title_label_resolves_the_same_items_for_blank_oz_and_manifest_oz_parts():
    """Document side (OZ with blanks) and manifest side (no oz_parts) use one OZ split."""
    blank_items = [
        synthetic_item(" 01 .0001", "x1"),
        synthetic_item(" 01 .0002", "x2"),
        synthetic_item("02.0001", "x4"),
    ]
    entries = [
        {
            "item_ref": f"GTI-{index}",
            "source_id": SOURCE,
            "oz": item.oz,  # deliberately without oz_parts: the fallback must split the same way
            "source_locator": {"kind": "xml_item_id", "xml_id": item.source_id},
            "review_status": "pending",
        }
        for index, item in enumerate(blank_items, start=1)
    ]
    base = manifest()
    base["items"] = entries
    truth = ground_truth(
        label(scope="title", title_rno="01", item_refs=[], check_id="R03", exhaustive=False)
    )
    analyses = {
        SOURCE: SourceAnalysis(
            items=blank_items, findings=[finding("R03", blank_items[0], blank_items[1])]
        )
    }
    report = evaluate(truth, base, analyses)
    assert report.true_positives == 1
    assert report.unreviewed_items == 1  # only title 02 stays outside the reviewed title scope


def test_a_document_scope_positive_is_matched_by_any_finding_of_the_check():
    truth = ground_truth(label(scope="document", item_refs=[], check_id="R03"))
    assert run_evaluation(truth, [finding("R03", ITEMS[3])]).true_positives == 1
    assert run_evaluation(truth, []).false_negatives == 1


def test_a_finding_on_an_unreviewed_item_is_unreviewed_not_a_false_positive():
    truth = ground_truth(label())
    report = run_evaluation(truth, [finding("R01", ITEMS[0]), finding("R01", ITEMS[3])])
    assert report.true_positives == 1
    assert report.unreviewed_findings == 1
    assert report.false_positives == 0


def test_a_finding_on_an_approved_issue_absent_item_is_a_false_positive():
    truth = ground_truth(
        label(),
        label(label_id="LBL-2", item_refs=["GTI-2"], outcome="issue_absent"),
    )
    report = run_evaluation(truth, [finding("R01", ITEMS[0]), finding("R01", ITEMS[1])])
    assert (report.true_positives, report.false_positives) == (1, 1)
    assert report.precision == Decimal("0.5")


def test_an_issue_absent_label_is_only_valid_for_its_own_check():
    truth = ground_truth(label(item_refs=["GTI-2"], outcome="issue_absent", check_id="R02"))
    report = run_evaluation(truth, [finding("R01", ITEMS[1])])
    assert report.false_positives == 0 and report.unreviewed_findings == 1


def test_an_exhaustive_scope_makes_unmatched_findings_false_positives():
    truth = ground_truth(
        label(scope="title", title_rno="01", item_refs=[], check_id="R03", exhaustive=True),
    )
    report = run_evaluation(
        truth, [finding("R03", ITEMS[0], ITEMS[1]), finding("R03", ITEMS[3])]
    )
    assert report.true_positives == 1
    assert report.false_positives == 0  # the first finding matches the positive
    assert report.unreviewed_findings == 1  # title 02 is outside the reviewed scope
    truth_negative = ground_truth(
        label(
            scope="title", title_rno="01", item_refs=[], check_id="R03",
            outcome="issue_absent", exhaustive=True,
        )
    )
    assert run_evaluation(truth_negative, [finding("R03", ITEMS[1])]).false_positives == 1


def test_uncertain_not_applicable_and_pending_labels_are_counted_but_never_scored():
    truth = ground_truth(
        label(label_id="U", outcome="uncertain"),
        label(label_id="N", outcome="not_applicable", item_refs=["GTI-2"]),
        label(label_id="P", review_status="pending", item_refs=["GTI-3"]),
    )
    report = run_evaluation(truth, [finding("R01", ITEMS[0])])
    assert report.status == "not_measured"
    assert report.scored_labels == 0
    assert (report.uncertain_labels, report.not_applicable_labels, report.pending_labels) == (1, 1, 1)
    assert report.approved_labels == 2
    assert report.false_negatives == 0 and report.false_positives == 0


def test_uncertain_labels_do_not_change_the_scores_of_scored_labels():
    truth = ground_truth(label(), label(label_id="U", outcome="uncertain", item_refs=["GTI-2"]))
    report = run_evaluation(truth, [finding("R01", ITEMS[0]), finding("R01", ITEMS[1])])
    assert report.status == "measured"
    assert (report.true_positives, report.false_negatives, report.false_positives) == (1, 0, 0)
    assert report.unreviewed_findings == 1


def test_no_approved_positives_gives_recall_none_not_one():
    truth = ground_truth(label(outcome="issue_absent"))
    report = run_evaluation(truth, [])
    assert report.status == "measured"
    assert report.recall is None
    assert report.precision is None


def test_duplicate_findings_are_counted_once():
    same = finding("R01", ITEMS[0])
    report = run_evaluation(ground_truth(label()), [same, same.model_copy()])
    assert report.true_positives == 1
    assert report.correct_findings == 1


def test_labels_with_unknown_item_references_or_invalid_shape_are_reported_not_scored():
    truth = ground_truth(
        label(label_id="X", item_refs=["GTI-gibt-es-nicht"]),
        {"label_id": "kaputt", "outcome": "issue_present"},
    )
    report = run_evaluation(truth, [])
    assert report.unresolved_labels == 1
    assert report.invalid_labels == 1
    assert report.scored_labels == 0
    assert report.status == "not_measured"


def test_per_check_coverage_is_reported():
    truth = ground_truth(
        label(),
        label(label_id="L2", check_id="R02", item_refs=["GTI-2"], outcome="issue_absent"),
    )
    report = run_evaluation(truth, [finding("R01", ITEMS[0])])
    by_check = {entry.check_id: entry for entry in report.per_check}
    assert sorted(by_check) == ["R01", "R02"]
    assert by_check["R01"].approved_positives == 1 and by_check["R01"].true_positives == 1
    assert by_check["R01"].recall == Decimal(1)
    assert by_check["R02"].approved_negatives == 1 and by_check["R02"].recall is None
    text = format_report(report)
    assert "R01" in text and "R02" in text


# --------------------------------------------------------------- D86 coverage


def synthetic_d86() -> tuple[bytes, int]:
    """A SYNTHETIC D86 with one item without quantity (R01) and the record number of its 21."""
    group, oz = raw_oz(1), raw_oz(1, None, 1)
    records = [
        header("86"),
        group_begin(group),
        group_label("Titel"),
        item(oz, "0.000", "m"),
        price(oz, "1.00", "0.00", "0.000"),
        short_text("Position ohne Menge"),
        group_end(group),
        total_record(None, 1),
    ]
    # The 21 record is the fourth record of the file: its record number is 4.
    return assemble(records), 4


def write_d86(root: Path, *, sha256: str | None = None) -> str:
    data, _ = synthetic_d86()
    target_dir = root / "Challenge A Dataset"
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / "synthetic.D86").write_bytes(data)
    return sha256 or hashlib.sha256(data).hexdigest()


def d86_manifest(sha256: str, *, record: int = 4) -> dict:
    return {
        "synthetic": True,
        "sources": [
            {
                "source_id": D86_SOURCE,
                "path": "Challenge A Dataset/synthetic.D86",
                "format": "GAEB 1990 D86",
                "sha256": sha256,
            }
        ],
        "items": [
            {
                "item_ref": "GTI-D1",
                "source_id": D86_SOURCE,
                "oz": "1.1",
                "oz_parts": ["1", "1"],
                "source_locator": {"kind": "gaeb90_item_record", "item_record_number": record},
                "review_status": "pending",
            }
        ],
    }


def write_d86_ground_truth(root: Path, manifest_data: dict, labels: list[dict]) -> Path:
    data_dir = root / "data"
    (data_dir / "evaluation").mkdir(parents=True)
    (data_dir / "evaluation" / "subset_manifest.json").write_text(
        json.dumps(manifest_data), encoding="utf-8"
    )
    path = data_dir / "ground_truth.json"
    path.write_text(
        json.dumps(
            {
                "synthetic": True,
                "evaluation_ready": True,
                "subset_manifest": "evaluation/subset_manifest.json",
                "labels": labels,
            }
        ),
        encoding="utf-8",
    )
    return path


def test_a_readable_d86_is_inside_the_measurable_coverage(tmp_path):
    sha256 = write_d86(tmp_path)
    path = write_d86_ground_truth(tmp_path, d86_manifest(sha256), [])
    report = evaluate_files(path, root=tmp_path)
    (source,) = report.sources
    assert source.state == "ok"
    assert source.message == "eingelesen, SHA-256 geprüft"
    assert source.selected_items == 1
    assert report.outside_coverage_items == 0
    assert report.status == "not_measured"  # no approved labels
    assert "keine freigegebenen Labels" in report.reason
    assert "Quelle SRC-SYNTHETIC-D86: eingelesen, SHA-256 geprüft" in format_report(report)
    assert "Positionen außerhalb der messbaren Abdeckung: 0" in format_report(report)


def test_a_missing_d86_file_stays_missing_and_outside_the_coverage(tmp_path):
    path = write_d86_ground_truth(tmp_path, d86_manifest("0" * 64), [])
    report = evaluate_files(path, root=tmp_path)
    assert report.sources[0].state == "missing"
    assert report.outside_coverage_items == 1


def test_a_d86_with_a_wrong_hash_is_not_scored(tmp_path):
    write_d86(tmp_path)
    path = write_d86_ground_truth(tmp_path, d86_manifest("f" * 64), [])
    report = evaluate_files(path, root=tmp_path)
    assert report.sources[0].state == "hash_mismatch"
    assert report.outside_coverage_items == 1


def test_a_d86_label_resolves_the_gaeb90_item_record_locator_and_is_scored(tmp_path):
    sha256 = write_d86(tmp_path)
    labels = [label(source_id=D86_SOURCE, item_refs=["GTI-D1"], label_id="D1", check_id="R01")]
    path = write_d86_ground_truth(tmp_path, d86_manifest(sha256), labels)
    report = evaluate_files(path, root=tmp_path)
    # R01 reports the item without quantity; the label says the issue is present.
    assert report.status == "measured"
    assert (report.true_positives, report.false_negatives) == (1, 0)
    assert report.outside_coverage_items == 0


def test_an_unresolvable_gaeb90_record_number_is_not_scored(tmp_path):
    sha256 = write_d86(tmp_path)
    labels = [label(source_id=D86_SOURCE, item_refs=["GTI-D1"], label_id="D1", check_id="R01")]
    path = write_d86_ground_truth(tmp_path, d86_manifest(sha256, record=9999), labels)
    report = evaluate_files(path, root=tmp_path)
    assert report.scored_labels == 0 and report.unresolved_labels == 1
    assert report.status == "not_measured"


def test_unknown_non_xml_non_gaeb90_formats_stay_unreadable(tmp_path):
    manifest_data = d86_manifest("0" * 64)
    manifest_data["sources"][0]["format"] = "PDF"
    path = write_d86_ground_truth(tmp_path, manifest_data, [])
    report = evaluate_files(path, root=tmp_path)
    assert report.sources[0].state == "unreadable"
    assert report.outside_coverage_items == 1


def test_the_real_d86_subset_is_readable_coverage_but_still_not_measured():
    path = ROOT / "data" / "ground_truth.json"
    if not path.is_file():
        pytest.skip("data/ground_truth.json is not part of this checkout")
    truth = json.loads(path.read_text(encoding="utf-8"))
    if truth.get("evaluation_ready") or truth.get("labels"):
        pytest.skip("real labels exist; the draft expectation does not apply any more")
    report = evaluate_files(path, root=ROOT)
    states = {entry.source_id: entry for entry in report.sources}
    if states["SRC-LV24069-D86"].state == "missing":
        pytest.skip("the original D86 is not part of this checkout")
    assert report.status == "not_measured"
    assert "keine freigegebenen Labels" in report.reason
    assert states["SRC-LV24069-D86"].state == "ok"
    assert states["SRC-LV24069-D86"].selected_items == 41
    assert report.outside_coverage_items == 0
    assert report.selected_items == 91
    assert report.recall is None and report.precision is None


def test_a_label_on_an_unreadable_source_is_not_scored():
    truth = ground_truth(
        label(source_id=D86_SOURCE, item_refs=["GTI-D1"], label_id="D"),
    )
    report = run_evaluation(truth, [])
    assert report.scored_labels == 0
    assert report.status == "not_measured"


# ------------------------------------------------------------ files and hashes


def write_source(root: Path, directory: str) -> tuple[Path, str]:
    import hashlib

    target_dir = root / directory
    target_dir.mkdir(parents=True)
    target = target_dir / "synthetic.x83"
    shutil.copy(FIXTURES / "synthetic_defects_x83.xml", target)
    return target, hashlib.sha256(target.read_bytes()).hexdigest()


def write_files(root: Path, *, directory: str, sha256: str | None = None, labels=None):
    target, real_sha = write_source(root, directory)
    manifest_data = {
        "synthetic": True,
        "sources": [
            {
                "source_id": SOURCE,
                "path": "Challenge A Dataset/synthetic.x83",
                "format": "GAEB XML X83",
                "sha256": sha256 or real_sha,
            }
        ],
        "items": [
            {
                "item_ref": "GTI-R01",
                "source_id": SOURCE,
                "oz": "01.0003",
                "oz_parts": ["01", "0003"],
                "source_locator": {"kind": "xml_item_id", "xml_id": "D2"},
                "review_status": "pending",
            }
        ],
    }
    data_dir = root / "data"
    (data_dir / "evaluation").mkdir(parents=True)
    (data_dir / "evaluation" / "subset_manifest.json").write_text(
        json.dumps(manifest_data), encoding="utf-8"
    )
    truth = {
        "synthetic": True,
        "evaluation_ready": True,
        "subset_manifest": "evaluation/subset_manifest.json",
        "labels": labels
        if labels is not None
        else [label(item_refs=["GTI-R01"], check_id="R01")],
    }
    path = data_dir / "ground_truth.json"
    path.write_text(json.dumps(truth), encoding="utf-8")
    return path


@pytest.mark.parametrize("directory", ["Challenge A Dataset", "Dataset/Challenge A Dataset"])
def test_files_are_loaded_from_either_dataset_location(tmp_path, directory):
    path = write_files(tmp_path, directory=directory)
    report = evaluate_files(path, root=tmp_path)
    # Item 01.0003 has quantity 0, so R01 reports it: a true positive on synthetic data.
    assert report.status == "measured"
    assert (report.true_positives, report.false_negatives) == (1, 0)
    assert report.sources[0].state == "ok"


def test_a_hash_mismatch_means_the_source_is_not_scored(tmp_path):
    path = write_files(tmp_path, directory="Challenge A Dataset", sha256="f" * 64)
    report = evaluate_files(path, root=tmp_path)
    assert report.sources[0].state == "hash_mismatch"
    assert report.scored_labels == 0
    assert report.status == "not_measured"
    assert report.outside_coverage_items == 1


def test_a_missing_source_file_means_the_source_is_not_scored(tmp_path):
    path = write_files(tmp_path, directory="Challenge A Dataset")
    (tmp_path / "Challenge A Dataset" / "synthetic.x83").unlink()
    report = evaluate_files(path, root=tmp_path)
    assert report.sources[0].state == "missing"
    assert report.status == "not_measured"


# ------------------------------------------------------------------ cli


def load_script():
    spec = importlib.util.spec_from_file_location("evaluate_script", ROOT / "scripts" / "evaluate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_cli_prints_not_measured_for_a_draft_and_exits_zero(tmp_path, capsys):
    path = write_files(tmp_path, directory="Challenge A Dataset", labels=[])
    exit_code = load_script().main(["--ground-truth", str(path), "--root", str(tmp_path)])
    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Genauigkeit nicht gemessen: keine freigegebenen Labels" in output
    assert "Ausgewählte Positionen: 1" in output


def test_cli_with_a_missing_file_exits_zero(tmp_path, capsys):
    exit_code = load_script().main(["--ground-truth", str(tmp_path / "fehlt.json")])
    assert exit_code == 0
    assert "Keine Labels vorhanden, Genauigkeit nicht gemessen" in capsys.readouterr().out


def test_cli_reports_counts_when_measured_and_prints_no_boq_text(tmp_path, capsys):
    path = write_files(tmp_path, directory="Challenge A Dataset")
    exit_code = load_script().main(["--ground-truth", str(path), "--root", str(tmp_path)])
    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Gefunden: 1" in output and "Verpasst: 0" in output
    assert "Fälschlich gemeldet: 0" in output
    assert "Genauigkeit nicht gemessen" not in output
    assert "Synthetischer" not in output and "Kurztext" not in output


def test_the_real_draft_is_not_measured_if_it_exists_locally():
    path = ROOT / "data" / "ground_truth.json"
    if not path.is_file():
        pytest.skip("data/ground_truth.json is not part of this checkout")
    truth = json.loads(path.read_text(encoding="utf-8"))
    report = evaluate_files(path, root=ROOT)
    if truth.get("evaluation_ready") or truth.get("labels"):
        pytest.skip("real labels exist; the draft expectation does not apply any more")
    assert report.status == "not_measured"
    assert report.recall is None and report.precision is None
    assert report.selected_items == 91
    assert report.approved_labels == 0
