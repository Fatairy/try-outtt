"""Glueck Kies public price list (static HTML) -> candidate price observations.

Pure parser: no network and no database access. Verified page structure (checked once against the
live page, tests use synthetic copies of it):

* the price table is the first <table border="0"> inside div#r3-c1
* a section header row has exactly 2 <td>: <td colspan="4"><b>name</b></td><td><b>EUR/t</b></td>
* a data row has exactly 5 <td>: Sorte-Nr, Bezeichnung, Koernung, Norm/Fussnote, price "24,90"
* rows inside HTML comments are not elements and are therefore ignored automatically

Anything that does not fit raises ChangedHtmlError and nothing partial is returned, so a changed
page can never silently replace reviewed rows.
"""

import hashlib
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from lxml import html as lxml_html

from app.config import get_settings
from app.pricing.catalogue import (
    CostBasis,
    PriceObservation,
    PriceSource,
    ReviewStatus,
    TaxBasis,
    build_material_key,
    family_slug,
    init_catalogue,
    upsert_observations,
)

from . import fetch as fetch_module

logger = logging.getLogger(__name__)

SOURCE_ID = "GLUECK_KIES_2026"
URL = "https://www.glueck-kies.de/kies-sand-hartsteinsplitt/preise.php"
ALLOWED_HOSTS = frozenset({"www.glueck-kies.de"})
SUPPLIER = "Glück Kies"

_EUR_PER_TONNE = "€/t"
_PRICE = re.compile(r"\d+,\d{2}")
_BASE_DATE = re.compile(r"Preisbasis (\d{2})\.(\d{2})\.(\d{4})")
_HEADING_DATE = re.compile(r"ab (\d{2})\.(\d{2})\.(\d{4})")
_TAX_SENTENCE = "Nettopreise ab Werk"
_PICKUP_REGION = "Werk Gräfelfing"
_MINIMUM_QUANTITY = re.compile(r"Mindermengenzuschlag[^.]*")


class ChangedHtmlError(ValueError):
    """The page no longer has the verified structure; no rows are returned."""


@dataclass
class ParseResult:
    source: PriceSource
    observations: list[PriceObservation]
    skipped_counts: dict[str, int] = field(default_factory=dict)


def _text(element) -> str:
    return " ".join(element.text_content().replace("\xa0", " ").split())


def _iso(match: re.Match) -> str:
    return f"{match.group(3)}-{match.group(2)}-{match.group(1)}"


def parse(html_bytes: bytes, retrieval_date: str, content_sha256: str) -> ParseResult:
    try:
        document = lxml_html.fromstring(html_bytes.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, lxml_html.etree.ParserError) as error:
        raise ChangedHtmlError("page could not be decoded or parsed") from error
    page_text = _text(document)

    tables = document.xpath('//div[@id="r3-c1"]//table')
    if not tables or tables[0].get("border") != "0":
        raise ChangedHtmlError("price table not found")
    if _TAX_SENTENCE not in page_text:
        raise ChangedHtmlError("net-price sentence not found")
    base_date = _BASE_DATE.search(page_text)
    headings = document.xpath("//h1")
    heading_date = _HEADING_DATE.search(_text(headings[0])) if headings else None
    if base_date is None or heading_date is None or _iso(base_date) != _iso(heading_date):
        raise ChangedHtmlError("price date missing or inconsistent")
    effective_date = _iso(base_date)

    skipped: dict[str, int] = {}

    def skip(reason: str) -> None:
        skipped[reason] = skipped.get(reason, 0) + 1

    rows: list[dict[str, str]] = []
    section = ""
    in_eur_t_section = False
    for row in tables[0].xpath(".//tr"):
        cells = row.xpath("./td")
        texts = [_text(cell) for cell in cells]
        if not cells or not any(texts):
            skip("empty_row")
            continue
        if len(cells) == 2 and cells[0].get("colspan") == "4":
            section = texts[0]
            in_eur_t_section = texts[1].replace(" ", "") == _EUR_PER_TONNE
            continue
        if not in_eur_t_section:
            skip("outside_eur_t_section")
            continue
        if len(cells) != 5:
            raise ChangedHtmlError("unexpected row shape in a EUR/t section")
        code, name, grading, norm, price = texts
        if "anfrage" in price.lower():
            skip("on_request")
            continue
        if not _PRICE.fullmatch(price) or not name:
            raise ChangedHtmlError("unexpected price or name format")
        rows.append(
            {
                "code": code,
                "name": name,
                "grading": grading,
                "norm": norm,
                "price": price,
                "section": section,
            }
        )
    if not rows:
        raise ChangedHtmlError("no priced EUR/t rows found")

    tier_match = _MINIMUM_QUANTITY.search(page_text)
    quantity_tier = " ".join(tier_match.group(0).split()) if tier_match else None
    region = _PICKUP_REGION if _PICKUP_REGION in page_text else None
    terms = [f"{_TAX_SENTENCE}, zuzueglich Mehrwertsteuer"]
    if quantity_tier:
        terms.append(quantity_tier)

    observations = _build_observations(
        rows, effective_date, retrieval_date, content_sha256, quantity_tier, region
    )
    source = PriceSource(
        source_id=SOURCE_ID,
        supplier=SUPPLIER,
        url=URL,
        locator="Tabelle 1",
        retrieval_date=retrieval_date,
        effective_date=effective_date,
        content_sha256=content_sha256,
        region=region,
        terms="; ".join(terms),
        kind="supplier_material_html",
    )
    return ParseResult(source=source, observations=observations, skipped_counts=skipped)


def _build_observations(
    rows: list[dict[str, str]],
    effective_date: str,
    retrieval_date: str,
    content_sha256: str,
    quantity_tier: str | None,
    region: str | None,
) -> list[PriceObservation]:
    keyed = []
    seen_codes: set[str] = set()
    for row in rows:
        attributes = {"grading": row["grading"], "norm": row["norm"], "section": row["section"]}
        family = family_slug(row["name"])
        key = build_material_key(family, {"grading": row["grading"]} if row["grading"] else {})
        code = row["code"] or None
        if code is not None and code in seen_codes:
            code = f"{code}@{row['section']}"
        if code is not None:
            seen_codes.add(code)
        keyed.append((row, attributes, family, key, code))

    key_counts: dict[str, int] = {}
    for _, _, _, key, _ in keyed:
        key_counts[key] = key_counts.get(key, 0) + 1

    observations = []
    for row, attributes, family, key, code in keyed:
        identity = code or hashlib.sha1(
            f"{row['section']}|{row['name']}|{row['grading']}".encode()
        ).hexdigest()[:8]
        if key_counts[key] > 1:
            key = f"{key}|sorte-{identity}"
        reasons = []
        if "," in row["grading"]:
            reasons.append("multi_variant_listing")
        if not row["grading"]:
            reasons.append("missing_grading")
        observations.append(
            PriceObservation(
                observation_id=f"{SOURCE_ID}:{effective_date}:{identity}",
                source_id=SOURCE_ID,
                supplier=SUPPLIER,
                source_url=URL,
                source_sha256=content_sha256,
                locator=f"Tabelle 1, Abschnitt {row['section']}, Sorte {code or row['name']}",
                cost_basis=CostBasis.material_supply,
                specification=", ".join(part for part in (row["name"], row["grading"]) if part),
                price=row["price"].replace(",", "."),
                unit="t",
                effective_date=effective_date,
                retrieval_date=retrieval_date,
                region=region,
                delivery_basis="ab Werk",
                material_family=family,
                material_key=key,
                spec_attributes=attributes,
                product_code=code,
                raw_price=row["price"],
                raw_unit=_EUR_PER_TONNE,
                tax_basis=TaxBasis.net,
                quantity_tier=quantity_tier,
                review_status=ReviewStatus.needs_review if reasons else ReviewStatus.accepted,
                review_reasons=reasons,
            )
        )
    return observations


# ---------------------------------------------------------------------------- refresh


@dataclass
class CollectResult:
    ok: bool
    message: str
    inserted: int = 0
    skipped: int = 0


def cache_raw(url: str, body: bytes) -> tuple[Path, str]:
    """Store the raw response under cache/price_sources/<url hash>/<content hash>.html."""
    content_hash = hashlib.sha256(body).hexdigest()
    folder = get_settings().data_dir / "price_sources" / hashlib.sha256(url.encode()).hexdigest()[:16]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{content_hash}.html"
    if not path.exists():
        path.write_bytes(body)
    return path, content_hash


def collect_glueck(
    database_path: Path | None = None,
    opener: Callable | None = None,
    *,
    timeout: float = 20.0,
    retries: int = 2,
    sleep: Callable[[float], None] | None = None,
    today: str | None = None,
) -> CollectResult:
    """Fetch -> cache -> parse -> one short upsert transaction.

    No database connection is open while the network is used. On any fetch or parse failure
    nothing is written, so previously accepted rows and their retrieval dates stay untouched.
    Observations are never deleted by a refresh.
    """
    init_catalogue(database_path)
    retrieval_date = today or date.today().isoformat()
    try:
        response = fetch_module.fetch(
            URL,
            allowed_hosts=ALLOWED_HOSTS,
            timeout=timeout,
            retries=retries,
            opener=opener,
            sleep=sleep,
        )
        _, content_hash = cache_raw(URL, response.body)
        parsed = parse(response.body, retrieval_date, content_hash)
    except (fetch_module.FetchError, ChangedHtmlError) as error:
        name = type(error).__name__
        logger.warning("glueck_kies refresh failed (%s); previous rows kept", name)
        return CollectResult(
            ok=False,
            message=f"Abruf fehlgeschlagen ({name}); bisherige Zeilen bleiben erhalten.",
        )
    inserted, skipped = upsert_observations(
        parsed.observations,
        parsed.source,
        checked_at=retrieval_date,
        database_path=database_path,
    )
    review = sum(1 for o in parsed.observations if o.review_status == ReviewStatus.needs_review)
    logger.info("glueck_kies refresh: %d new, %d unchanged, %d to review", inserted, skipped, review)
    return CollectResult(
        ok=True,
        message=(
            f"Glueck Kies: {inserted} neue Zeilen, {skipped} unveraendert, "
            f"{review} zur Pruefung."
        ),
        inserted=inserted,
        skipped=skipped,
    )
