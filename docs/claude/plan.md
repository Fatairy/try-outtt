# Current plan and status

Keep this file current: every milestone updates the tables below, [CHANGELOG.md](CHANGELOG.md) and the ADRs in [adr/](adr/). This file is maintained by hand; the release step of `milestone.js` updates README, CHANGELOG and `plans/` only. The detailed plan of each milestone (as approved) is archived in [plans/](plans/).

## Work order (binding, from `CLAUDE.md`)

| Step | Content | Status |
|---|---|---|
| 1 | GAEB XML upload -> data model -> rules R01-R04 -> findings in the browser | done (commit `17f8c6a`) |
| 2 | Rules R01-R10 complete, hit/non-hit tests, evaluation against approved reviewed-subset labels | done (Milestone 2 commit, see CHANGELOG) |
| 3 | Excel import with automatic column detection and manual mapping (F1.2) | done (Milestone 3 commit, see CHANGELOG) |
| 4 | Checks L01-L06 and N01-N08 by language model (title by title, parallel, cache) | **next** |
| 5 | Risk score, aggregation, risk report (PDF, Excel), bidder questions | open |
| 6 | What-if scenarios | open |
| 7 | PDF import, price reference | PDF implementation on hold on `codex/pdf-upload-wip`, unmerged into main; model structuring and price reference open |

No step starts before the previous one runs and is tested.

## F1.3 PDF package (authorized exception to the work order)

Status: on hold by user request; implementation snapshot on `codex/pdf-upload-wip`, not merged into `main`. Final backend review and merge are pending. [Package plan](plans/f1-3-pdf-import.md), [ADR 0012](adr/0012-f1-3-pdf-import.md).

- Text-layer PDF upload, conservative layout recognition, page/line evidence, German errors and partial results: done.
- PDF source, import log and every finding marked "unsicher"; backward-compatible model fields: done.
- Synthetic parser/API tests, six paired PDF/GAEB comparisons, all-34-PDF smoke sweep, frontend tests and browser trial: done.
- Resume review: preserve ungrouped German prices and negative quantities; five API regressions confirmed failing before the fix and passing after it. Remove newly copied private source total from code/docs: done.
- Verification before pause: 857 backend tests, 130 frontend tests, production build and 5 e2e tests pass. All 44 original file hashes match the manifest; price catalogue and safe summary are byte-identical after re-extraction.
- Evaluation remains 91 selected items, 0 approved labels, `evaluation_ready=false`; PDF/source equality checks import fidelity, not defect accuracy.

Milestone 4 remains next. No OCR, relative-OZ support, model fallback, risk/report/scenario or price-reference feature was added.

## Milestone 3 tasks (approved plan, [ADR 0008](adr/0008-excel-import-mapping.md))

| Task | Content | Status |
|---|---|---|
| T0 | `openpyxl` and `defusedxml` dependencies (`pyproject.toml`, `uv.lock`) | done |
| T1 | Schemas `ExcelField`, `ExcelMapping`, `ExcelColumn`, `ExcelPreview`; `Project`/`BoQDocument` get `source_format` and `excel_mapping` (old stored projects stay loadable) | done |
| T2 | `backend/tests/excel_builders.py`: xlsx built in code, `document_rows` exports a parsed GAEB document (nothing binary committed) | done |
| T3 | `cell_decimal` / `cell_text` (German numbers, empty = unknown, never 0); shared `importers/numbers.py` and `importers/common.py` | done |
| T4 | Header row and column detection (`HEADER_SYNONYMS`, exact then prefix, longest synonym first) | done |
| T5 | `preview_excel` (sheets, columns, samples, German errors for every corrupt input) | done |
| T6 | `parse_excel`: hierarchy from OZ prefixes, notes, item types, partial results, formula warning | done |
| T7 | Equivalence with the XML import on all four real X83 files; 2,000-item runtime test | done, exclusions documented in the README |
| T8 | Service and API: dispatch by extension, `mapping` form field, `POST /api/excel/preview`, German 422 for `.xls`/CSV/invalid mapping | done |
| T9 | `scripts/make_excel_sample.py`, `make excel-sample` (output in git-ignored `cache/samples/`) | done |
| T10 | Frontend types and API client (`previewExcel`, `uploadBoq(file, mapping?)`, `isExcelFile`) | done |
| T11 | `ExcelMappingPanel`, upload flow in `App`, "Spaltenzuordnung korrigieren", `formatSource` | done |
| T12 | README (German section "Excel-Import"), ADR 0008, this table, CHANGELOG | done; commit made by the release step |

Results at hand-over: 399 backend tests (pytest, 115 of them in `test_excel_import.py`) and 76 frontend tests (vitest) green, `npm --prefix frontend run build` green, `make evaluate` prints "Genauigkeit nicht gemessen". Trial run through a real browser (Playwright, Chromium): X83 and the derived xlsx give the same 50 items, 4 titles, "nicht bepreist" and the same findings (7 x R05) for `GAEB-[PROJEKT_004]`, and 296 items, 25 titles and the same findings (6 x R07, 1 x R02) for `501-24-01_GAEB-XML_sas.x83`; mapping correction creates a new project and keeps the old one; error paths give German messages; backend log holds only IDs, counts and milliseconds.

Open points: the header synonyms are guesses until a real Excel LV is available (no Excel file in the dataset); the equivalence test covers the importer, not the habits of real spreadsheets. Excel is outside the reviewed subset, so accuracy for it is not measured.

## Milestone 2 tasks ([detailed plan](plans/milestone-2.md))

| Task | Content | Status |
|---|---|---|
| T0 | Shared test builders `backend/tests/builders.py` | done |
| T1 | `make_finding(category=...)`, `Item.lump_sum` from `<LumpSumItem>`; real-file counts 6/14/5/0 | done |
| T2 | `backend/app/rules/similarity.py` (number-signature buckets, bounded pair generation) | done, [ADR 0007](adr/0007-similarity-number-signature-buckets.md) |
| T3 | R05 Langtext fehlt oder auffällig kurz | done |
| T4 | R06 Einheit passt nicht zur Leistung (JSON keyword config) | done |
| T5 | R07 Dublette mit anderer Einheit oder Menge | done |
| T6 | R08 Mengenausreißer (Faktor 10) | done |
| T7 | R09 EP null, negativ oder Ausreißer, synthetic fixture `synthetic_r09_r10_x84.xml` | done |
| T8 | R10 Pauschale mit hohem Wertanteil (category risk) | done |
| T9 | Registry R01-R10, hit/non-hit meta-test, real-file quote test, 2,000-item runtime test | done |
| T10 | `backend/app/evaluation.py`, `scripts/evaluate.py`, `make evaluate` | done, [ADR 0004](adr/0004-evaluation-ground-truth.md) |
| T11 | Frontend: German names and texts for R01-R10 | done |
| T12 | README (German rule section), trial run, commit | done; commit made by the release step |
| T13 | This folder: README, plan, ADRs 0006 and 0007, changelog entry | done |

Results at hand-over: 261 backend tests (pytest) and 42 frontend tests (vitest) green, `npm --prefix frontend run build` green, trial run through the browser on all four real X83 files and the synthetic fixture without errors, `rules_ms` at most 118 ms on the real files.

## Open points for the next milestones

- Evaluation: no reviewer is named yet, so `data/ground_truth.json` has 0 approved labels and accuracy is "nicht gemessen". The 41 D86 items are now readable through F1.4, but remain unscored without approved labels.
- R07/R08/R09 are exact inside buckets of up to 300 items and approximate above that ([ADR 0007](adr/0007-similarity-number-signature-buckets.md)).
- R06 only knows the two catalogue examples; more trades are added in `backend/app/rules/config/r06_unit_fit.json` once the construction side names them.
- R09 and R10 are only shown on the synthetic priced fixture, because the real X83 files are unpriced.
- Not part of milestone 2: `frontend/index.html` has no favicon (the browser logs one 404 for `/favicon.ico`).
