# Scraped public price list: Glück Kies 2026

31 rows from the public Glück Kies price table (gravel, sand, chippings), collected by Person A's allowlisted collector (`scripts/collect_prices.py collect`, adapter `scripts/price_sources/glueck_kies.py`).

- Source: https://www.glueck-kies.de/kies-sand-hartsteinsplitt/preise.php, retrieved 2026-11-21, price basis 01.04.2026, page sha256 in `glueck_kies_2026.json` (`source.content_sha256`).
- Basis: `material_supply`, net EUR per t, ex works ("ab Werk", plant as stated per row). Small-quantity surcharges are kept in `quantity_tier`. Freight is not included.
- Review: 26 rows `accepted` (page-level checks passed, single grain size), 5 rows `needs_review` (`multi_variant_listing`: several grain sizes in one row; not split). One of the five ("Edelbrechsand 0-2, gewaschen") is a known false alarm: the comma introduces a qualifier.
- Prices are decimal strings, never floats. Raw price text and unit are kept next to the normalised values.

These are material input prices from one supplier and one region. They are not installed BoQ work prices and not a market-wide benchmark. Match material, specification, region, date and delivery basis before comparing them with other suppliers.

Sharing: added to the repository at the user's request on 22 November 2026 (private repository, collaborators only). The raw HTML page is not stored here; use the source URL. Re-create with `uv run python scripts/collect_prices.py collect` (the catalogue keeps the first retrieval date for an unchanged quote).
