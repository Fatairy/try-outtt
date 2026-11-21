"""Collect and report public price observations for the price catalogue (Person A).

    uv run python scripts/collect_prices.py import-reviewed [--unit-prices DIR] [--price-catalogue FILE]
    uv run python scripts/collect_prices.py collect glueck_kies [--timeout SECONDS]
    uv run python scripts/collect_prices.py import-index FILE
    uv run python scripts/collect_prices.py report

The tracked inputs are only read. The database is the one of the app (BOQ_DATA_DIR respected).
The report prints counts only: never a specification, description, OZ text or price.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

from app.pricing import catalogue  # noqa: E402
from price_sources import glueck_kies  # noqa: E402

DEFAULT_UNIT_PRICES = ROOT / "data" / "external" / "unit_prices"
DEFAULT_PRICE_CATALOGUE = ROOT / "data" / "derived" / "price_catalogue" / "price_catalogue.json"
COLLECTORS = {"glueck_kies": glueck_kies.collect_glueck}


def _format_report(counts: dict) -> str:
    lines = ["Preiskatalog-Bericht (nur Zaehlungen)", f"sources: {counts['sources']}"]
    lines.append("observations per cost_basis / review_status:")
    lines += [f"  {basis} / {status}: {n}" for basis, status, n in counts["by_basis_status"]]
    lines.append("observations per material_family (ohne installed_selling_rate):")
    lines += [f"  {basis} | {family}: {n}" for basis, family, n in counts["families"]]
    lines.append("observations per material_key (ohne installed_selling_rate):")
    lines += [f"  {basis} | {key}: {n}" for basis, key, n in counts["keys"]]
    lines.append("independent suppliers per material_family (distinct source_id):")
    lines += [f"  {basis} | {family}: {n}" for basis, family, n in counts["suppliers_per_family"]]
    lines.append("independent suppliers per material_key (distinct source_id):")
    lines += [f"  {basis} | {key}: {n}" for basis, key, n in counts["suppliers_per_key"]]
    lines.append("missing fields per cost_basis:")
    for basis, gaps in sorted(counts["missing"].items()):
        lines.append(
            f"  {basis}: effective_date fehlt={gaps['effective_date']}, unit fehlt={gaps['unit']}, "
            f"tax unbekannt={gaps['tax_basis_unknown']}, region fehlt={gaps['region']}, "
            f"delivery_basis fehlt={gaps['delivery_basis']}"
        )
    lines.append(f"index_points: {counts['index_points']}")
    lines.append("date basis (same-period subset, no official index):")
    for basis, families in sorted(counts["date_basis"].items()):
        for family, entry in sorted(families.items()):
            periods = ", ".join(entry["periods"]) or "-"
            lines.append(
                f"  {basis} | {family}: n={entry['count']}, ohne Datum={entry['null_effective_date']}, "
                f"Perioden={periods}"
            )
    lines.append(f"catalogue_version: {counts['catalogue_version']}")
    return "\n".join(lines)


def _import_reviewed(arguments: argparse.Namespace) -> int:
    units = catalogue.import_unit_prices(arguments.unit_prices)
    projects = catalogue.import_price_catalogue(arguments.price_catalogue)
    for label, result in (("unit-prices", units), ("price-catalogue", projects)):
        print(
            f"{label}: {result['inserted']} neu, {result['skipped']} unveraendert, "
            f"{result['ignored']} ignoriert"
        )
    return 0


def _collect(arguments: argparse.Namespace) -> int:
    result = COLLECTORS[arguments.source](timeout=arguments.timeout)
    print(result.message)
    return 0 if result.ok else 1


def _import_index(arguments: argparse.Namespace) -> int:
    result = catalogue.import_index_csv(arguments.file)
    print(f"index: {result['inserted']} neu, {result['unchanged']} unveraendert")
    return 0


def _report(_arguments: argparse.Namespace) -> int:
    print(_format_report(catalogue.catalogue_counts()))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)

    reviewed = commands.add_parser("import-reviewed", help="tracked reviewed inputs (read-only)")
    reviewed.add_argument("--unit-prices", type=Path, default=DEFAULT_UNIT_PRICES)
    reviewed.add_argument("--price-catalogue", type=Path, default=DEFAULT_PRICE_CATALOGUE)
    reviewed.set_defaults(handler=_import_reviewed)

    collect = commands.add_parser("collect", help="fetch one allowlisted public source")
    collect.add_argument("source", choices=sorted(COLLECTORS))
    collect.add_argument("--timeout", type=float, default=20.0)
    collect.set_defaults(handler=_collect)

    index = commands.add_parser("import-index", help="reviewed index CSV")
    index.add_argument("file", type=Path)
    index.set_defaults(handler=_import_index)

    report = commands.add_parser("report", help="counts-only report")
    report.set_defaults(handler=_report)

    arguments = parser.parse_args(argv)
    catalogue.init_catalogue()
    try:
        return arguments.handler(arguments)
    except (OSError, ValueError, KeyError) as error:
        # Only the error class and a short message; never row content.
        detail = str(error) if type(error) is ValueError else ""
        print(f"Fehler ({type(error).__name__}): {detail}".rstrip(": ").rstrip())
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
