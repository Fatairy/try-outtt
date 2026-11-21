# XML and Excel upload-test data

Prepared and checked on 21 November 2026 for `/Users/omarelfatairy/Desktop/My Computer/D/Mechatum`.

The pack is in **`data/upload_tests/`**: 15 `.xml` files and 5 `.xlsx` workbooks. The supplied X83 files are already XML; the four real `.xml` copies preserve the exact original bytes. No legacy D83/D84/D86 was renamed as XML. Original sources, application code and the 91-item ground truth were not modified.

## Start with these files

| Step | File under data/upload_tests/ | What to expect |
| --- | --- | --- |
| 1 | `synthetic/01_unpriced_x83.xml` | 12 items, 3 titles, unpriced, HTTP200 and no current rule findings. |
| 2 | `synthetic/02_priced_x86.xml` | 12 priced items; arithmetic reconciles; HTTP200 and no findings. |
| 3 | `synthetic/03_rule_issues_x86.xml` | Deliberate quantity, unit, numbering, arithmetic and text errors. HTTP200; R01=1, R02=1, R03=2, R04=2, R05=1, R06=1. |
| 4 | `real/real_050_unpriced.xml` | The supplied 50-item BoQ, unchanged. Current app reports 7 R05 findings; these are observed outputs, not approved gold labels. |
| 5 | `excel/02_synthetic_clean_unpriced.xlsx` | 12 items; automatic column detection; HTTP200, no findings. |
| 6 | `excel/03_synthetic_priced_formulas.xlsx` | 12 priced items; cached GP formulas; HTTP200, no formula-cache warnings or findings. |
| 7 | `excel/04_synthetic_rule_errors.xlsx` | 12 items with deliberate errors. HTTP200; R01=3, R02=1, R03=2, R04=1, R09=1. |
| 8 | `excel/05_synthetic_manual_mapping.xlsx` | Select sheet LV, header row3, and map columns A–H as described below. Automatic import intentionally returns422; mapped import succeeds. |
| 9 | `synthetic/04_load_2000_x86.xml` | Exactly 2,000 invented items in20titles; HTTP200, no current rule findings. Performance fixture, not a risk-accuracy benchmark. |
| 10 | `synthetic/05_malformed.xml` and `06_not_gaeb.xml` | Intentional rejection cases: HTTP422 with an understandable XML/document-type message. |

All four well-formed synthetic BoQs validate against the corresponding official GAEB3.3 schema, including the deliberate business-error file. XSD validity does not imply arithmetic correctness or freedom from risks. The two rejection fixtures are intentionally not valid GAEB files. Invented prices are test inputs, not market-price references.

## Real-data XML and Excel

`real/` contains four aliases with 50,159,248 and296 items. Their hashes match the original X83 files. `excel/01_real_50_items_unpriced.xlsx` derives the supported item fields from the50-item source: its OZ, short/long text, quantity and unit were checked exactly; missing prices remain blank. It imports50items/4titles and preserves the original remarks in order. It is not a lossless GAEB export for all IDs/special flags.

These four XML copies and the real-derived workbook contain private source content. They remain in the local ignored data directory and are excluded from the downloadable synthetic archive. No source was sent to an external model or modified.

## Official public GAEB examples

Downloaded from the [BVBS certification page](https://bvbs.de/zertifizierungen/); exact source URLs, original filenames and hashes are in `public_sources.json`. Phase-specific schemas were downloaded from the [official GAEB archive](https://www.gaeb.de/wp-content/uploads/2021/06/2021-05_Leistungsverzeichnis.zip) and kept in `schemas/`.

| File under public/ | Phase | Item nodes | Schema validity | Current upload |
| --- | ---: | ---: | --- | --- |
| `BAU_X83_GAEB33.xml` | 83 | 27 | Valid | HTTP200, unpriced |
| `AVA_X81_GAEB33.xml` | 81 | 68 | Valid | HTTP200, unpriced |
| `AVA_X86_GAEB33.xml` | 86 | 68 | Valid | HTTP200, priced |
| `BAU_X84_GAEB33.xml` | 84 | 27 | Valid | HTTP200; price-submission edge case |
| `AVA_X84_GAEB33.xml` | 84 | 68 | Valid | HTTP200; price-submission edge case |

These are exchange/conformance examples, not a published risk-assessment answer key. Keep their bytes intact. Public availability is recorded separately from any blanket redistribution rights.

Two current-app compatibility limitations are worth testing:

- X84 is a price submission: these examples intentionally omit quantities and units. The current importer does not join the price submission to the matching X81/X83; its missing-quantity/unit/text findings should not be treated as verified defects in those official files. Use full X86 for the straightforward priced demonstration.
- Official examples use `Item@RNoIndex` suffixes. The current parser does not preserve those suffixes in its displayed OZ, and R03 can therefore flag legitimate indexed positions as duplicates. The pack preserves the original suffixes. A successful HTTP upload does not establish complete support for every GAEB feature.

These limitations are documented here; no application code was changed to conceal them.

## Excel column mapping

All five workbooks use modern **`.xlsx`**, one LV sheet and header row3. Numbers are numeric, OZ values are text with leading zeroes, and absent prices are blank. The priced formula workbook contains12computed/cached `ROUND(Menge*EP,2)` formulas. All sheets were rendered and reviewed; saved cells/formulas were independently inspected read-only.

For the manual case, map A→OZ, B→Kurztext, C→Langtext, D→Menge, E→Einheit, F→EP, G→GP, H→Positionsart. Select LV/header3 first. `excel/manual_mapping.json` contains the equivalent API mapping.

The clean and priced Excel samples are separate invented cases from the12-item synthetic XML examples; do not assert cross-format equality between them. The real 50-item workbook and its real XML alias do support checked item-field comparisons.

## Use in the app or terminal

Start the existing app with `make dev`, then choose a file from this folder in the upload control. For a running backend, this performs a real upload into its current local cache:

```sh
cd "/Users/omarelfatairy/Desktop/My Computer/D/Mechatum"
curl --fail-with-body -F 'file=@data/upload_tests/synthetic/01_unpriced_x83.xml;type=application/xml' \
  http://127.0.0.1:8000/api/projects
```

For Excel, use the UI's preview/mapping workflow or POST the workbook to `/api/projects`; the deliberate manual-mapping case needs the JSON mapping as a multipart form field. XML schema validation can be performed locally with lxml and the included phase-specific XSDs. `rebuild_synthetic_xml.py` recreates only the six synthetic XML files and their separate manifest; it does not edit originals or ground truth.

## Verification and evaluation boundaries

`manifest.json` records hashes, item counts, schema results, observed upload status/rule counts and elapsed local route time. `excel/excel_manifest.json` and `excel_upload_verification.json` retain the workbook results. Checks used the actual FastAPI endpoints through an in-process TestClient and temporary BOQ_DATA_DIR; normal project uploads/database were not used. All intended XML uploads succeeded; rejection files returned422. Every workbook imported with its intended mapping. No LLM/API billing or browser trial was involved.

Timings are local parser/rule smoke results, not a full browser/network/model performance claim. Observed real/public findings are not independent accuracy labels. Synthetic stimuli remain outside the reviewed real-data ground truth. The existing `data/ground_truth.json` and subset manifest stay unchanged.

For independently labelled online datasets and their task limitations, read [risk_benchmarks.md](risk_benchmarks.md). Those JSON samples are for a separate language-task evaluator, not this GAEB/Excel upload endpoint.
