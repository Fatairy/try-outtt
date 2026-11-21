"""Derive an Excel file from a real GAEB X83 for the trial run of the Excel import.

    uv run python scripts/make_excel_sample.py [path-to-x83] [--out cache/samples/]

Without a path the file GAEB-[PROJEKT_004].X83 is taken from "Dataset/Challenge A Dataset/" or
"Challenge A Dataset/". The workbook is written to cache/samples/<name>.xlsx.

The output is derived from NDA data. It stays in the git-ignored cache/ folder and must never be
committed or shared. The script prints only the output path and the item count, no BoQ content.
There is no real Excel sample in the dataset; this export (columns OZ, Kurztext, Langtext, Menge,
Einheit, EP, GP, Positionsart, two preamble rows) is the stand-in for the trial run.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "tests"))

from app.importers import ImportError_, parse_gaeb_xml  # noqa: E402
from excel_builders import document_rows, make_xlsx  # noqa: E402

DATASET_CANDIDATES = (ROOT / "Dataset" / "Challenge A Dataset", ROOT / "Challenge A Dataset")
DEFAULT_SOURCE = "GAEB-[PROJEKT_004].X83"
DEFAULT_OUT = ROOT / "cache" / "samples"


def default_source() -> Path:
    for folder in DATASET_CANDIDATES:
        candidate = folder / DEFAULT_SOURCE
        if candidate.is_file():
            return candidate
    sys.exit(
        f"Die Datei {DEFAULT_SOURCE} wurde nicht gefunden "
        "(gesucht in 'Dataset/Challenge A Dataset/' und 'Challenge A Dataset/')."
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", nargs="?", type=Path, help="Pfad zu einer X83-Datei")
    parser.add_argument(
        "--out", type=Path, default=DEFAULT_OUT, help="Zielordner (Standard: cache/samples/)"
    )
    arguments = parser.parse_args(argv)
    source = arguments.source or default_source()
    if not source.is_file():
        sys.exit(f"Die Datei {source} wurde nicht gefunden.")
    try:
        document = parse_gaeb_xml(source.read_bytes(), source.name)
    except ImportError_ as error:
        sys.exit(error.message_de)
    arguments.out.mkdir(parents=True, exist_ok=True)
    target = arguments.out / f"{source.stem}.xlsx"
    target.write_bytes(make_xlsx({"LV": document_rows(document, preamble=True)}))
    print(f"{target} ({len(document.items)} Positionen)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
