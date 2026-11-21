# Dataset inventory for Kimi

## Upload-test additions (21 November 2026)

`data/upload_tests/` contains 15 XML and 5 XLSX files, including a schema-valid synthetic 2,000-item X86 and a real 50-item Excel derivative. See [upload_test_data.md](upload_test_data.md) for exact filenames, expected results and private/public boundaries. Statements below about fixtures not originally supplied describe the original delivery; the new synthetic upload fixtures now exist separately.

External labelled CUAD/ContractNLI smoke samples are in `data/external/risk_benchmarks/`; see [risk_benchmarks.md](risk_benchmarks.md) for task limits. They are not BoQ risk-severity labels. The primary91-item selection and its review status were not changed by this data addition.

Project root: `/Users/omarelfatairy/Desktop/My Computer/D/Mechatum`.
Actual input directory: `Challenge A Dataset/`. Resolve this path from the project root and quote it in shell commands. Keep source files unchanged.

## Added datasets now available

- `data/derived/price_catalogue/price_catalogue.json` and CSV: 720 extracted project-price rows; 381 ready for initial matching, 339 need review. Unknown price dates remain null; ready is not market-price approval.
- `data/external/historical_costs/`: 4 final-cost comparisons, 1 account qualified for provisions and 2 approved changes (7 observations).
- `data/external/faulty_cases/`: 5 official source-documented case seeds; our check mappings are provisional and `evaluation_eligible` is false.
- `data/external/unit_prices/`: 16 supplier material-price references and 5 planning assumptions (21 records); do not compare them automatically to installed-work prices.
- Read [external_data_report.md](external_data_report.md) before using these data. Keep source provenance, status, units, scope and dates. They supplement rather than relabel the original BoQs.

Data directories are ignored by Git. Read these explicit paths; use `rg --files --no-ignore "Challenge A Dataset"` when listing original inputs rather than interpreting a default ignored-file listing as an empty dataset.

## Available now

| Type | Files | Use |
| --- | ---: | --- |
| GAEB X83 XML | 4 | Structured unpriced BoQs; start here. |
| GAEB D83 | 1 | GAEB 1990 fixed-width tender text. |
| GAEB D84 | 2 | Bid/price data; one file is price-only. |
| GAEB D86 | 2 | Award data with descriptions, quantities and prices. |
| PDF | 34 | 836 pages, all with text layers; test PDF import later. |
| DOCX | 1 | Grouped item/measurement reference; not an adjudicated error list. |
| Total | 44 | Sources may be related formats/versions; not 44 independent projects. |

## First import files

| Path under Challenge A Dataset/ | XML Item nodes | Hierarchy category nodes | UP price nodes |
| --- | ---: | ---: | ---: |
| `GAEB-[PROJEKT_004].X83` | 50 | 4 | 0 |
| `8209.003_Leistungsverzeichnis_leer.X83` | 159 | 28 | 0 |
| `[NUMMER_001]_leer.X83` | 248 | 32 | 0 |
| `501-24-01_GAEB-XML_sas.x83` | 296 | 25 | 0 |

Use `Challenge A Dataset/GAEB-[PROJEKT_004].X83` (50 items) for the first real-file smoke test. These are raw structural counts, independently audited rather than asserted by the future parser. XML namespaces include `http://www.gaeb.de/GAEB_DA_XML/200407` and `http://www.gaeb.de/GAEB_DA_XML/DA83/3.2`. Preserve hierarchy, remarks, quantities, units, item types and source locations. No XML unit prices were supplied: missing means unknown, not zero.

The D83 and same-stem 8209 X83 each contain 159 items; verify field identity before using them for cross-format assertions. `StBALV23040.D84` and `.D86` share all 249 priced identifiers and EP/GP fields. This supports import consistency tests, not automatic construction-risk labels. Full legacy details are in [legacy_gaeb_audit.md](legacy_gaeb_audit.md).

A subsequent field comparison verified all 159 D83/X83 quantities and units match by hierarchical OZ. In `[ORT_024] LV24069.D86`, 38 items have zero quantities and blank units, corroborated by their price records. They cluster in a final section that may have a legitimate unit-rate-only purpose: review candidates, not verified defects or ground-truth labels. The four XMLs have no missing/zero/negative quantity, blank-unit or duplicate full-OZ cases in the basic structural audit. An empty result for the first rules can therefore be valid; use synthetic rule fixtures rather than fabricated UI findings.

## Ground truth and test readiness

The active [ground-truth plan](ground_truth_plan.md) selects 91 existing items using source hashes and item/record pointers. The draft `data/ground_truth.json` has no approved labels and `evaluation_ready: false`. The 91-row review queue preserves unknown outcomes. Load full originals for context and score only explicitly reviewed scopes.

No explicit verified error/answer-key dataset was found after inspecting the Pages package and all 44 files, including legacy records, PDF text/annotations/attachments, DOCX parts and the XML's embedded equipment photo. `LV-Positionen.docx` is a short grouped work-item reference, with no expected findings or check assignments. The full scope and qualifications are in [ground_truth_audit.md](ground_truth_audit.md).

| Planned artifact from the brief | Current status |
| --- | --- |
| `data/demo_lv.*` in equivalent XML, Excel and PDF | Not supplied as the controlled demo; must be created or obtained. |
| `data/ground_truth.json` | Draft created for the 91-item real-data subset; 0 approved labels. The fixed 25-planted-error proposal is superseded. |
| `data/load_lv.xml`, at least 2,000 items | Not supplied; none of the four XMLs reaches 2,000 Item nodes. |
| Excel input sample | No XLS/XLSX/CSV supplied. |
| Defect-detection recall/precision | Not measured until an approved labelled set exists. |

The Pages document originally proposed a 150-item/25-error synthetic demo. The user has selected a reviewed subset of existing data as the primary ground truth instead. Keep the separate 2,000-item runtime target and optional synthetic rule fixtures. The active accuracy target is 80% recall on approved positives, with the actual denominator and reviewed scope disclosed. Semantic/risk labels need domain review, and model predictions stay separate from approved labels. No original source data needs to be sent to an API to perform the first parser/rule work.

For the four promised delivery categories, see [dataset_availability.md](dataset_availability.md): sample BoQs are available; project bid/award prices are available; no explicit historical planned/actual dataset or independent price catalogue was found; verified faulty-case labels remain unconfirmed. Legacy anomaly candidates require review and are not an answer key.

See [data_manifest.json](data_manifest.json) for all 44 filenames, hashes, formats, structural counts and PDF pricing status, and [pdf_docx_audit.md](pdf_docx_audit.md) for per-PDF pages and audit limits. Do not autoload raw BoQs or the large audit JSONs into every model request.
