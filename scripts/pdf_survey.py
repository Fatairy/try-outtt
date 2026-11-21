"""Survey of the PDF import over every PDF of the dataset (counts and file names only).

    uv run python scripts/pdf_survey.py [--root .]

Per PDF: pages, items, titles, unreadable lines (of which relative OZ), warnings, seconds and
whether the layout is supported. Then, for the six PDF/source pairs found in the dataset, how
well the PDF import agrees with the GAEB file of the same bill of quantities (OZ, quantity,
unit, price). The output never contains BoQ text; the originals are only read.
"""

import argparse
import sys
import time
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import pdfplumber  # noqa: E402

from app.importers import ImportError_, parse_gaeb90, parse_gaeb_xml, parse_pdf  # noqa: E402
from app.oz import oz_key, oz_parts  # noqa: E402
from app.schemas import BoQDocument  # noqa: E402

DATASET_CANDIDATES = (ROOT / "Dataset" / "Challenge A Dataset", ROOT / "Challenge A Dataset")

# (PDF, source file with the same bill of quantities). Found by matching OZ line starts.
PAIRS = (
    ("LV-Ausdruck-[PROJEKT_004].pdf", "GAEB-[PROJEKT_004].X83"),
    ("Angebot AN24-0305.pdf", "Angebot AN24-0305.D84"),
    ("Leistungsverzeichnis.pdf", "Angebot AN24-0305.D84"),
    ("HEM2301-2_Gesamt-LV.pdf", "8209.003_Leistungsverzeichnis_leer.X83"),
    ("Leistungsverzeichnis_leer.pdf", "[NUMMER_001]_leer.X83"),
    ("Abgabe LV.pdf", "[NUMMER_001]_leer.X83"),
)

# Share of unreadable lines (of items + unreadable lines) up to which a layout counts as supported.
SUPPORTED_UNREADABLE_SHARE = 0.05


def find_dataset(root: Path) -> Path | None:
    for candidate in (root / "Dataset" / "Challenge A Dataset", root / "Challenge A Dataset"):
        if candidate.is_dir():
            return candidate
    return None


def normalise_unit(unit: str | None) -> str:
    """Test-style comparison only (the importer keeps units as printed)."""
    text = (unit or "").casefold().replace("³", "3").replace("²", "2")
    return text.replace(".", "").strip()


def parse_source(path: Path) -> BoQDocument:
    data = path.read_bytes()
    if path.suffix.lower().startswith(".d"):
        return parse_gaeb90(data, path.name)
    return parse_gaeb_xml(data, path.name)


@dataclass
class FileRow:
    name: str
    pages: int
    items: int
    titles: int
    unreadable: int
    relative_oz: int
    warnings: int
    seconds: float
    status: str
    message: str = ""


def page_count(path: Path) -> int:
    try:
        with pdfplumber.open(path) as pdf:
            return len(pdf.pages)
    except Exception:  # noqa: BLE001 - the survey only needs a number, never a crash
        return 0


def survey_file(path: Path) -> tuple[FileRow, BoQDocument | None]:
    started = time.perf_counter()
    try:
        document = parse_pdf(path.read_bytes(), path.name)
    except ImportError_ as error:
        seconds = time.perf_counter() - started
        row = FileRow(
            path.name, page_count(path), 0, 0, 0, 0, 0, seconds, "nicht unterstützt",
            error.message_de,
        )
        return row, None
    seconds = time.perf_counter() - started
    log = document.import_log
    unreadable = len(log.unreadable)
    relative = sum(1 for issue in log.unreadable if "relative" in issue.message)
    items = len(document.items)
    if unreadable <= SUPPORTED_UNREADABLE_SHARE * (items + unreadable):
        status = "unterstützt"
    else:
        status = "teilweise"
    pages = page_count(path)
    row = FileRow(
        path.name, pages, items, len(document.nodes), unreadable, relative,
        len(log.warnings), seconds, status,
    )
    return row, document


def first_by_key(document: BoQDocument):
    result = {}
    for item in document.items:
        result.setdefault(oz_key(oz_parts(item.oz)), item)
    return result


@dataclass
class PairRow:
    pdf: str
    source: str
    pdf_items: int
    source_items: int
    matched: int
    same_order: bool
    quantity_equal: int
    unit_equal: int
    priced_source: int
    price_equal: int
    pdf_has_prices: bool
    total_equal: bool | None


def compare(pdf_name: str, source_name: str, pdf: BoQDocument, source: BoQDocument) -> PairRow:
    pdf_items = first_by_key(pdf)
    source_items = first_by_key(source)
    matched = [key for key in source_items if key in pdf_items]
    quantity_equal = unit_equal = priced = price_equal = 0
    for key in matched:
        wanted, got = source_items[key], pdf_items[key]
        if wanted.quantity is not None and got.quantity == wanted.quantity:
            quantity_equal += 1
        if normalise_unit(wanted.unit) == normalise_unit(got.unit):
            unit_equal += 1
        if wanted.unit_price is not None or wanted.total_price is not None:
            priced += 1
            if (got.unit_price, got.total_price) == (wanted.unit_price, wanted.total_price):
                price_equal += 1
    source_total = source.import_log.total_amount
    pdf_total: Decimal | None = pdf.import_log.total_amount
    total_equal = None if source_total is None or pdf_total is None else pdf_total == source_total
    pdf_has_prices = any(
        item.unit_price is not None or item.total_price is not None for item in pdf.items
    )
    return PairRow(
        pdf_name, source_name, len(pdf.items), len(source.items), len(matched),
        [oz_key(oz_parts(i.oz)) for i in pdf.items] == [oz_key(oz_parts(i.oz)) for i in source.items],
        quantity_equal, unit_equal, priced, price_equal, pdf_has_prices, total_equal,
    )


def print_files(rows: list[FileRow]) -> None:
    print("PDF-Import je Datei (nur Zahlen)")
    print(
        f"{'Datei':<48} {'Seiten':>6} {'Pos.':>5} {'Titel':>5} {'unles.':>6} "
        f"{'relOZ':>5} {'Warn.':>5} {'Sek.':>6}  Status"
    )
    for row in rows:
        print(
            f"{row.name:<48} {row.pages:>6} {row.items:>5} {row.titles:>5} {row.unreadable:>6} "
            f"{row.relative_oz:>5} {row.warnings:>5} {row.seconds:>6.1f}  {row.status}"
        )
        if row.message:
            print(f"    {row.message}")
    states = [row.status for row in rows]
    print(
        f"Dateien: {len(rows)}, unterstützt: {states.count('unterstützt')}, "
        f"teilweise: {states.count('teilweise')}, nicht unterstützt: "
        f"{states.count('nicht unterstützt')}; Positionen gesamt: {sum(r.items for r in rows)}"
    )


def print_pairs(rows: list[PairRow]) -> None:
    print()
    print("Abgleich PDF gegen GAEB-Datei desselben LV (OZ-Schlüssel ohne führende Nullen)")
    print(
        f"{'PDF':<34} {'Quelle':<40} {'PDF':>4} {'Quelle':>6} {'OZ ok':>5} {'Reihenf.':>8} "
        f"{'Menge':>5} {'Einh.':>5} {'Preis':>9} {'Summe':>6}"
    )
    for row in rows:
        total = {None: "-", True: "gleich", False: "anders"}[row.total_equal]
        if not row.priced_source:
            price = "-"
        elif not row.pdf_has_prices:
            price = "PDF o.Pr."
        else:
            price = f"{row.price_equal}/{row.priced_source}"
        print(
            f"{row.pdf:<34} {row.source:<40} {row.pdf_items:>4} {row.source_items:>6} "
            f"{row.matched:>5} {'ja' if row.same_order else 'nein':>8} "
            f"{row.quantity_equal:>5} {row.unit_equal:>5} {price:>9} {total:>6}"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT, help="Projektwurzel")
    arguments = parser.parse_args(argv)
    dataset = find_dataset(arguments.root)
    if dataset is None:
        print("Datensatz nicht gefunden (gesucht in 'Dataset/Challenge A Dataset/' und "
              "'Challenge A Dataset/'): Umfrage nicht durchgeführt.")
        return 0
    rows: list[FileRow] = []
    documents: dict[str, BoQDocument] = {}
    for path in sorted(dataset.glob("*.pdf")):
        row, document = survey_file(path)
        rows.append(row)
        if document is not None:
            documents[path.name] = document
    print_files(rows)

    pair_rows: list[PairRow] = []
    for pdf_name, source_name in PAIRS:
        source_path = dataset / source_name
        if pdf_name in documents and source_path.is_file():
            pair_rows.append(
                compare(pdf_name, source_name, documents[pdf_name], parse_source(source_path))
            )
    print_pairs(pair_rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
