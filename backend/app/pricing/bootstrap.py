"""Fill Person A's catalogue from the tracked, user-authorised inputs at app start (Person B).

Idempotent: A's upsert skips known fingerprints, so a restart never duplicates rows. Only the
tracked files are read; no network access. Any failure is logged (type only) and never stops
project analysis.
"""

from __future__ import annotations

import json
import logging

from ..config import PROJECT_ROOT
from . import catalogue

logger = logging.getLogger("boq.pricing")

UNIT_PRICES_DIR = PROJECT_ROOT / "data" / "external" / "unit_prices"
PRICE_CATALOGUE = PROJECT_ROOT / "data" / "derived" / "price_catalogue" / "price_catalogue.json"
SCRAPED = PROJECT_ROOT / "data" / "external" / "scraped_prices"
#: Openly licensed price lists produced by scripts/fetch_reference_prices.py (git-ignored output).
REFERENCE_PRICES = PROJECT_ROOT / "data" / "external" / "reference_prices"


def _import_scraped(path) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    source = catalogue.PriceSource(**data["source"])
    observations = [catalogue.PriceObservation(**row) for row in data.get("observations", [])]
    inserted, _ = catalogue.upsert_observations(observations, source)
    return inserted


def ensure_catalogue() -> dict[str, int]:
    """Imports every tracked input that exists; returns counts of newly inserted rows."""
    counts: dict[str, int] = {}
    try:
        catalogue.init_catalogue()  # A's tables must exist before the first import
    except Exception as error:  # noqa: BLE001
        logger.warning("catalogue_init_failed type=%s", type(error).__name__)
        return counts
    steps = [
        ("unit_prices", lambda: catalogue.import_unit_prices(UNIT_PRICES_DIR) if UNIT_PRICES_DIR.exists() else None),
        ("price_catalogue", lambda: catalogue.import_price_catalogue(PRICE_CATALOGUE) if PRICE_CATALOGUE.exists() else None),
    ]
    for name, step in steps:
        try:
            result = step()
            if isinstance(result, dict):
                counts[name] = int(result.get("inserted", result.get("neu", 0)) or 0)
        except Exception as error:  # noqa: BLE001 - never block the app on catalogue input
            logger.warning("catalogue_import_failed step=%s type=%s", name, type(error).__name__)
    for folder in (SCRAPED, REFERENCE_PRICES):
        if not folder.exists():
            continue
        for path in sorted(folder.glob("*.json")):
            try:
                counts[f"{folder.name}:{path.stem}"] = _import_scraped(path)
            except Exception as error:  # noqa: BLE001
                logger.warning("catalogue_import_failed step=%s type=%s", folder.name, type(error).__name__)
    logger.info("catalogue_ready steps=%d", len(counts))
    return counts
