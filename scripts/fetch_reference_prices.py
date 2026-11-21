"""Fetch and convert public, openly licensed unit-price lists into the price catalogue format.

    uv run python scripts/fetch_reference_prices.py suedtirol-2017

Source: Autonome Provinz Bozen – Agentur für öffentliche Verträge, "Richtpreisverzeichnis für
Tiefbauarbeiten 2017" (Opere civili non edili), dataset on data.civis.bz.it, licence
Creative Commons CC0. The original download URL now answers 403, so a pinned Internet Archive
snapshot of the official file is used (allowlisted host only, bounded size, timeout).

Output: data/external/reference_prices/suedtirol_rpv_2017.json in the same {source, observations}
format as data/external/scraped_prices/, imported by app.pricing.bootstrap at app start.
- Chapter 51 "ELEMENTARPREISE" = material and labour rates -> cost_basis material_supply,
  review needs_review (foreign 2017 list; not offered in the recipe picker automatically).
- All other chapters = complete unit prices incl. site costs -> installed_selling_rate, status
  "ready": used as clearly labelled comparison prices, never as bid prices.
Prices are net (the list states "keine Mehrwertsteuer"), price basis Jan–Mar 2017, region
South Tyrol (Italy). Nothing is escalated. Logs and output print counts only.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

from lxml import etree

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "external" / "reference_prices"
CACHE_DIR = ROOT / "cache" / "reference_prices"
ALLOWED_HOSTS = {"web.archive.org"}
MAX_BYTES = 20 * 1024 * 1024

SOURCES = {
    "suedtirol-2017": {
        "source_id": "BZ_RPV_2017",
        "supplier": "Autonome Provinz Bozen – Richtpreisverzeichnis Tiefbau 2017",
        "original_url": "http://www.provincia.bz.it/lavoro-economia/appalti/downloads/TBIN17_OpereNonEdili_20170328_Definitivo_SIX.zip",
        "snapshot_url": "https://web.archive.org/web/20240502023241id_/https://www.provincia.bz.it/lavoro-economia/appalti/downloads/TBIN17_OpereNonEdili_20170328_Definitivo_SIX.zip",
        "dataset_url": "https://data.civis.bz.it/de/dataset/opere-civili-non-edili-2017",
        "licence": "CC0 (Creative Commons CCZero)",
        "effective_date": "2017-03-01",
        "region": "Südtirol (IT)",
        "output": "suedtirol_rpv_2017.json",
    }
}
UNIT_MAP = {"Nr": "St"}
NS = {"s": "six.xsd"}


def fetch(url: str) -> bytes:
    host = urllib.request.urlparse(url).hostname
    if host not in ALLOWED_HOSTS:
        raise SystemExit(f"Host nicht freigegeben: {host}")
    request = urllib.request.Request(url, headers={"User-Agent": "mechatum-price-catalogue/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 - allowlisted host
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise SystemExit("Datei zu groß")
    return data


def parse_six(xml_bytes: bytes) -> list[dict]:
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    root = etree.fromstring(xml_bytes, parser)

    def german(product) -> str:
        node = product.find("s:prdDescrizione[@lingua='de']", NS)
        return (node.get("breve") or "").strip() if node is not None else ""

    units = {}
    for unit in root.iterfind(".//s:unitaDiMisura", NS):
        node = unit.find("s:udmDescrizione[@lingua='de']", NS)
        units[unit.get("unitaDiMisuraId")] = node.get("breve") if node is not None else unit.get("simbolo")

    headings: dict[str, str] = {}
    rows = []
    for product in root.iterfind(".//s:prodotto", NS):
        code, text = product.get("prdId") or "", german(product)
        quote = product.find("s:prdQuotazione", NS)
        if quote is None:
            headings[code] = text
            continue
        parts = code.split(".")
        chain = [headings.get(".".join(parts[:i])) for i in range(2, len(parts))]
        chain = [c for c in chain if c]
        rows.append(
            {
                "code": code,
                "chapter_code": parts[0],
                "chapter": " ".join(headings.get(parts[0], parts[0]).split()),
                "text": " ".join(" ".join([*chain[-2:], text]).split()),
                "unit": units.get(product.get("unitaDiMisuraId")),
                "price": quote.get("valore"),
            }
        )
    return rows


def convert(key: str) -> Path:
    config = SOURCES[key]
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cached = CACHE_DIR / Path(config["snapshot_url"]).name
    raw = cached.read_bytes() if cached.exists() else fetch(config["snapshot_url"])
    cached.write_bytes(raw)
    sha = hashlib.sha256(raw).hexdigest()
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = [name for name in archive.namelist() if name.lower().endswith(".xml")]
        xml_bytes = archive.read(names[0])
    rows = parse_six(xml_bytes)
    today = date.today().isoformat()
    observations = []
    for row in rows:
        material = row["chapter_code"] == "51"
        unit = UNIT_MAP.get(row["unit"] or "", row["unit"])
        if not unit or not row["price"]:
            continue
        observations.append(
            {
                "observation_id": f"{config['source_id']}:{row['code']}",
                "source_id": config["source_id"],
                "supplier": config["supplier"],
                "source_url": config["dataset_url"],
                "source_sha256": sha,
                "locator": f"Pos. {row['code']} ({row['chapter'].title()[:60]})",
                "cost_basis": "material_supply" if material else "installed_selling_rate",
                "specification": row["text"],
                "price": row["price"],
                "unit": unit,
                "effective_date": config["effective_date"],
                "retrieval_date": today,
                "region": config["region"],
                "delivery_basis": None,
                "material_family": f"bz_rpv_{row['chapter_code']}",
                "material_key": f"bz_rpv|{row['code']}",
                "currency": "EUR",
                "tax_basis": "net",
                "review_status": "needs_review" if material else "ready",
                "source_review_status": "needs_review" if material else "ready",
                "review_reasons": ["foreign_region_2017_list"],
            }
        )
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / config["output"]
    payload = {
        "schema_version": 1,
        "dataset": key,
        "licence": config["licence"],
        "description": "Richtpreisverzeichnis Tiefbau 2017, Provinz Bozen (CC0); netto, Preisstand Jan–Mär 2017.",
        "source": {
            "source_id": config["source_id"],
            "supplier": config["supplier"],
            "url": config["dataset_url"],
            "locator": config["original_url"],
            "retrieval_date": today,
            "effective_date": config["effective_date"],
            "content_sha256": sha,
            "region": config["region"],
            "terms": f"{config['licence']}; Internet-Archive-Kopie der Originaldatei",
            "kind": "public_price_list",
            "last_checked_at": today,
        },
        "observation_count": len(observations),
        "observations": observations,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    installed = sum(1 for o in observations if o["cost_basis"] == "installed_selling_rate")
    print(f"{key}: {len(observations)} Zeilen ({installed} Einheitspreise, {len(observations) - installed} Elementarpreise) -> {out.relative_to(ROOT)}")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", choices=sorted(SOURCES))
    convert(parser.parse_args(argv).source)
    return 0


if __name__ == "__main__":
    sys.exit(main())
