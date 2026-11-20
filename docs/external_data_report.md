# Reliable supplementary data collected from the web

Collected on 20 November 2026 for Challenge A. This supplements the original 44 files in `Challenge A Dataset/`; the original files remain unchanged.

Active evaluation update: ground truth now uses a reviewed subset of the existing BoQs; see [ground_truth_plan.md](ground_truth_plan.md). The 91 selected items are pending annotation. External examples and synthetic fixtures are separate; unreviewed data is unknown, not negative.

## What was collected

| Requested data | Delivered supplement | Source quality | Appropriate use |
| --- | --- | --- | --- |
| Historical planned/actual costs | Four completed-project/subproject comparisons, plus one account explicitly qualified for provisions | Official district council records | Demonstrate project-level budget/final-cost comparisons with scope and baseline versions. |
| Change-order summaries | Two approved contract changes with original value, change amount, revised value and decision date | Official Hochkirch council minutes | Demonstrate a small real change-order register; approval is distinct from payment. |
| Real faulty-BoQ examples | 5 source-documented cases, with evidence locations and separately identified proposed check mappings | Official audit and court/tribunal publications | Review patterns, build evidence-based examples and design tests. They are not labels for the supplied BoQs. |
| Public prices/benchmarks | 21 selected factual references: 16 supplier material prices and 5 official planning-cost assumptions | First-party supplier lists and Berlin government publication | Supplement matching material components or planning context after scope checks. |
| Internal project-price catalogue | 720 rows extracted from supplied bid/award files; 381 ready for initial matching, 339 need review | Original supplied GAEB records, with exact field verification | Main local project-price seed; keep source provenance and missing dates visible. |

The public collection is a curated starter dataset, not a comprehensive training corpus or a market-wide price database. Its strength is traceable evidence and explicit limits.

## Where the usable files are

Paths below are relative to the Mechatum project root. All are local files; no API is needed to read them.

| Directory | Files |
| --- | --- |
| `data/external/historical_costs/` | `historical_costs_and_change_orders.csv`, matching JSON, `source_manifest.json`, `README.md` |
| `data/external/faulty_cases/` | `faulty_boq_cases.json`, CSV index, `source_manifest.json`, verification and retrieval notes, `README.md` |
| `data/external/unit_prices/` | `unit_price_references.csv`, matching JSON, `sources.json`, `README.md` |
| `data/derived/price_catalogue/` | `price_catalogue.csv`, matching JSON, safe/verification summaries, `README.md` |
| `scripts/` | `extract_price_catalogue.py`, reproducible local GAEB price extractor |

CSV files can be viewed in a spreadsheet or imported into SQLite; JSON retains richer provenance and quality metadata. Use the source URLs and page/section locators to verify records. Full original web documents were cached as research intermediates, rather than republished as a substitute for the originals. The data directories are ignored by Git.

## Historical costs and approved changes

The [Ostalbkreis decision paper](https://web.ostalbkreis.de/bi/vo020.asp?VOLFDNR=5114) and [Schwarzwald-Baar-Kreis cost determination](https://session.lrasbk.de/bi/getfile.asp?id=13674&type=do) provide the four completed comparisons. The records preserve whether the scope is a building, heating installation or a roof subproject. Initial budgets, revised baselines and later forecasts are not silently combined.

The [Karlsruhe account](https://www.landkreis-karlsruhe.de/loadDocument.phtml?Ext=PDF&ObjID=2814&ObjLa=1&ObjSvrID=3051) includes provisions. Its reported account amount, recorded cost and provisions are separate fields; `actual_final_cost` remains null. It must not enter a clean actual-cost training set as a fully paid final result.

The [Hochkirch minutes](https://www.hochkirch.de/files/media/ratsarbeit/protokolle/2025/2025-02-04-sitzungsprotokoll-gr-%C3%B6.pdf), PDF pages 3–4, provide two approved changes for roofing and heating/plumbing. They retain gross/net basis where stated, original and revised contract values, approval amounts and dates. The contract arithmetic was reconciled. These are real approved changes, not a complete register of every change on that project.

Unknown tax basis remains unknown. These records are useful examples of historical commercial outcomes, but do not provide source-item-level planned/actual quantities or enough examples to justify forecasting claims.

## Faulty-BoQ cases

The case files preserve the official source, publication/decision date, evidence location, issue summary and source outcome. Proposed R/L/N check mappings are our interpretation, recorded separately from the source's findings. Historical decisions illustrate observed cases; they are not presented as a statement of all current construction law.

The [Sächsischer Rechnungshof report](https://www.rechnungshof.sachsen.de/JB2000.pdf), pages 189–192, supplies three quantity/pricing cases. An [OLG Köln decision](https://nrwe.justiz.nrw.de/pdfdownload/downloadEntscheidung.php?entscheidung=%2Fnrwe%2Folgs%2Fkoeln%2Fj2014%2F22_U_185_11_Urteil_20140603.html), page 17, supplies an inconsistent aggregate specification. A [Vergabekammer München decision](https://www.gesetze-bayern.de/Content/Document/Y-300-Z-BECKRS-B-2022-N-11080?view=Print), paragraphs 9–10 and 83–88, supplies an unfulfillable technical specification case. An additional candidate was excluded when its old URL redirected to a general page instead of the decision.

A case from an external project must not be joined to a similarly numbered OZ in the supplied dataset. Where a publication gives only an excerpt, the missing full BoQ/context remains a limitation. Use the cases for reviewed examples or separately documented fixtures; do not silently turn them into `data/ground_truth.json` for the original files.

## Public price references

Eight selected ready-mix rates come from [Heidelberg Materials Grenzland's list effective April 2026](https://www.heidelbergmaterials.de/system/files/2026-03/Preisliste%20Heidelberg%20Materials%20Grenzland_01.04.2026.pdf), PDF page 4. Eight aggregate/sand rates come from [LAV Erdenwerke's list effective March 2026](https://www.lav-erdenwerk.de/wp-content/uploads/2026/06/Preisliste-2026.pdf), PDF page 1. Product specifications, units, dates and tax basis are retained. These are material supply references; a complete installed BoQ rate may include additional work and charges.

Five broader assumptions come from [Berlin's official cost update](https://www.berlin.de/sen/bauen/_assets/neubau/2025-03-28_fortschreibung_kostenkennwerte_wbl.pdf), PDF page 2. They apply from April 2025 and remain linked from the current government page. Their `reference_kind` is planning benchmark, not contractor item price or November 2026 spot rate.

All 21 public rows have source/page provenance. Price-table columns, units and effective dates were visually checked. No automatic BoQ price-outlier comparison is enabled for these rows: first match scope, specification, unit, geography, date, tax basis and delivery/installation coverage. Do not blend €/t, €/m³ and €/m², or material-only and installed-work prices, into one median.

## Extracted local price catalogue

The 969 original price records were reduced to 720 rows by merging the 249 verified duplicate StBALV bid/award pairs, retaining both sources. Exact decimal parsing preserves optional precision. All 720 quantity × unit-price calculations match the original total, and all original price references were rechecked against source fields.

`ready` means source fields are present and basic extraction checks passed, not that a market price or bidding recommendation is approved. The other 339 rows retain review reasons: incomplete bid-only descriptions, composite text or missing unit/zero scope. Unknown price dates remain null. The source catalogue is kept locally in ignored data, rather than copied into public output previews.

Rebuild from the project root:

```sh
python3 scripts/extract_price_catalogue.py \
  --data-dir "Challenge A Dataset" \
  --output-dir "data/derived/price_catalogue"
```

## How Kimi should use these datasets

1. Keep original BoQs, derived project prices, external historical outcomes, external cases and public material/planning references as distinct datasets with explicit provenance.
2. Use the original small X83 for the first import flow. Load supplementary data on demand; do not insert whole catalogues into every model prompt.
3. Use completed, comparable historical records for budget examples. Treat provisions, forecasts and approved changes according to their explicit status.
4. Use the local ready-price subset first for candidate matching, subject to missing-date and scope checks. Keep review rows visible for manual completion. Add public prices only when the source kind fits the intended comparison.
5. Use externally documented cases to design reviewed positive/negative examples. Continue to report detection accuracy as unmeasured until a suitable approved benchmark has been assembled.

The collection requires no paid account or private-source upload. Public availability is recorded separately from reuse permission; no general redistribution licence is inferred for a publisher's whole database.
