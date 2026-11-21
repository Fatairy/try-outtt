"""Evaluate rule findings against the approved labels of the reviewed real-data subset.

    uv run python scripts/evaluate.py [--ground-truth data/ground_truth.json] [--root .]

Prints a German summary with IDs and counts only (no BoQ text). Without approved labels the
output says "Genauigkeit nicht gemessen". The exit code is 0 in both cases; the originals and
the files under data/ are only read, never written.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.evaluation import DEFAULT_GROUND_TRUTH, evaluate_files, format_report  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--ground-truth",
        type=Path,
        default=DEFAULT_GROUND_TRUTH,
        help="Pfad zu ground_truth.json (Standard: data/ground_truth.json)",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=ROOT,
        help="Projektwurzel, unter der 'Challenge A Dataset/' oder 'Dataset/' liegt",
    )
    arguments = parser.parse_args(argv)
    report = evaluate_files(arguments.ground_truth, root=arguments.root)
    print(format_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
