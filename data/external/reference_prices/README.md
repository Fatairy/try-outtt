# Reference prices (public, openly licensed)

## suedtirol_rpv_2017.json
- **Source:** Autonome Provinz Bozen – Agentur für öffentliche Verträge (AOV), "Richtpreisverzeichnis für
  Tiefbauarbeiten 2017" (Opere civili non edili), dataset https://data.civis.bz.it/de/dataset/opere-civili-non-edili-2017
- **Licence:** Creative Commons CC0 (as stated on the open-data portal).
- **Retrieval:** the original download now answers 403; the official file was taken from a pinned
  Internet Archive snapshot by `scripts/fetch_reference_prices.py suedtirol-2017` (reproducible).
- **Content:** 7,884 rows: 5,607 complete unit prices (`installed_selling_rate`, status `ready`) and
  2,277 elementary material/labour prices (chapter 51, `material_supply`, status `needs_review`).
- **Basis:** net prices (no VAT), market averages Jan–Mar 2017, region South Tyrol (Italy). Not escalated.
  Use only as clearly labelled comparison/reference prices, never as German market prices.
- Imported automatically into the price catalogue by `app.pricing.bootstrap` at app start.
