# Changelog (newest first)

The milestone workflow prepends one entry per milestone. Manual edits get a short entry too.

## F1.3: PDF import (rule-based, unsicher) — on hold
- **User pause (21 November 2026):** Preserve the current PDF work on `codex/pdf-upload-wip`, push that branch, then return to unchanged `main`. No PDF merge into main. Final backend review/sign-off and any merge remain pending.
- **Deviation recorded:** PDF import is work-order step 7 in CLAUDE.md; it was added now at the user's explicit request ("for milestone 1-3 can you also make it read pdf"). Reason and decisions: [ADR 0012](adr/0012-f1-3-pdf-import.md). Out of scope and untouched: language-model checks (F2.2), risk/report (F3.x), price reference (F4), what-if (F5), DOCX.
- PDF reader (`backend/app/importers/pdf_text.py`, `pdf.py`, `parse_pdf`): pdfplumber text layer, deterministic line classifier and structure recognition from the numbering of the whole document (item depth, ascending item chain, heading prefix chain), page furniture removal, German messages for scans, encrypted, damaged and non-PDF files, single unreadable pages listed with their page number. No language model; `PdfStructuringFallback` is a named, unimplemented extension point for milestone 4.
- Everything from a PDF is marked "unsicher": `ImportLog.uncertain`, first import warning, `Finding.uncertain` on every finding, source label "PDF (unsicher)", badges in the import log and on finding cards, "Seite N" on every item (`schemas.py`, `service.py`, `UploadPanel.tsx`, `ImportLogPanel.tsx`, `FindingsPanel.tsx`, `BoqExplorer.tsx`, `format.ts`). Schema fields are additive; old stored projects load through defaults.
- Shared German amount parser `parse_de_amount` in `importers/numbers.py` (the Excel importer imports its regexes from there, behaviour unchanged). Dependency: `pdfplumber>=0.11,<0.12`.
- GAEB 90 fix: the closing record's item count (99) compares distinct raw OZ, so a repeated OZ no longer gives a false warning; the two GAEB 90 edge cases (orphan 25/26 records, transitive R07 clusters) are documented in [ADR 0011](adr/0011-f1-4-gaeb90-import-decisions.md).
- `make pdf-survey` (`scripts/pdf_survey.py`): counts per PDF and agreement with the paired GAEB files; counts and file names only.
- Real-file results (reader against the GAEB file of the same LV, not defect labels): LV-Ausdruck-[PROJEKT_004].pdf equals the X83 (50 items, OZ, quantity, unit); Angebot AN24-0305.pdf equals the D84 (274 items, every EP and GP, a matching source total); Leistungsverzeichnis.pdf, HEM2301-2, Leistungsverzeichnis_leer.pdf and Abgabe LV.pdf agree on every OZ and quantity in the same order (274, 159, 248, 248; unit spelling differs for 8 and 1 items). Survey of all 34 PDFs: 29 supported, 2 partial (LV_09, LV_13), 3 refused as layout C (LV_14a/b/c); 2,237 items in total. Only the six pairs have a reference; the other 28 are not verified against a source.
- Runtime: the 136-page HEM2301-2 PDF imports through the API in 6.8 s (limit in the test: 15 s); pdfplumber's extraction is almost all of it.
- Known limits: no OCR; layout C (relative OZ) not supported; Langtext-less printouts (Angebot) give many R05 findings (ADR 0012, open question 8); structure is a heuristic, hence "unsicher".
- Tests: pytest 857 passed (621 before), vitest 130 passed in 8 files (117 before), `npm run build` OK, e2e 5 passed (4 existing + 1 PDF). New: `test_pdf_numbers.py`, `test_pdf_builders.py`, `test_pdf_text.py`, `test_pdf_lines.py`, `test_pdf_import.py`, `test_pdf_api.py` (all on SYNTHETIC PDFs built in code, `pdf_builders.py`), `test_pdf_real.py` (dataset-gated, skips without it), two GAEB 90 tests; frontend `ImportLogPanel.test.tsx`, `BoqExplorer.test.tsx` and additions; e2e PDF case.
- Evaluation: 91 selected items, 0 approved labels, `evaluation_ready=false`, PDF items outside the measurable coverage; `make evaluate` still prints "Genauigkeit nicht gemessen: keine freigegebenen Labels".
- Resumed on 21 November 2026 after Claude stopped. Frontend review approved; backend review found two numeric PDF import bugs, which were fixed (ungrouped prices and negative quantities), with five API regressions observed failing before the fix. New source-derived total literals were removed; real-file tests compare with the original GAEB total at runtime. All 44 originals match their SHA-256 manifest, and re-extracted price catalogue/safe summary are byte-identical. Before the pause, verification passed: 857 backend tests, 130 frontend tests, production build and five e2e tests. This entry belongs to the saved PDF branch snapshot, not a release on main.
- Archived the package plan and aligned the current plan/readiness handoff. Original Claude role-token accounting was unavailable after interruption; Codex continuation usage is unavailable here, so no total is invented.

## F1.4: GAEB 90 import (D83/D84/D86) and findings-list hardening
- GAEB 90 import (`backend/app/importers/gaeb90.py`, `parse_gaeb90`): .d83/.d84/.d86 (any case) into the common data model, encoding heuristic cp850/cp1252, rule applicability via `missing_fields` and `requires` (`rules/registry.py`, `run_rules(on_skipped=...)`). GAEB 2000 (.p8x) gives a German "nicht unterstützt" message.
- Fixed-width primitives moved out of `scripts/extract_price_catalogue.py` into the importer; the script imports them and keeps its output byte-identical.
- Rules: R01-R10 requirement declarations in each `rules/rNN.py`; R07 groups duplicate clusters (`rules/r07.py`).
- Damage handling (`importers/gaeb_xml.py`): honest mid-file vs. truncation wording; `Item.possibly_incomplete` and reasoning suffix on findings of incomplete items.
- Service/API: `.d83/.d84/.d86` accepted, skipped-check warnings, `source_format` 'gaeb90' (`service.py`, `main.py`, `schemas.py`).
- Evaluation: GAEB 1990 sources are readable coverage; the 41 D86 subset items count as coverage (`evaluation.py`). Still "Genauigkeit nicht gemessen".
- Frontend: upload accepts .d83/.d84/.d86, source label 'GAEB 90 · Dxx', incomplete badge (`UploadPanel.tsx`, `format.ts`, `BoqExplorer.tsx`); FindingsPanel paginates (50 per page), Zurücksetzen clears the draft, save hint (`FindingsPanel.tsx`).
- Tests: `backend/tests/test_gaeb90.py`, `gaeb90_builders.py` (synthetic), dataset-gated real-file tests, e2e D86 case in `frontend/e2e/upload-flow.e2e.ts`.
- Docs: plan `docs/claude/plans/f1-4-gaeb90-import.md`, ADR 0008-gaeb90 and [ADR 0011](adr/0011-f1-4-gaeb90-import-decisions.md).
- Evaluation: 91 selected items (50 X83 + 41 D86), 0 approved labels, `evaluation_ready=false`; "Genauigkeit nicht gemessen: keine freigegebenen Labels"; 0 items outside measurable coverage.
- Real-file results (observed, not labels): LV24069 D86 197 items, 536.991,65 €, findings R01 38, R02 38, R05 38, R07 3, R08 2. StBALV D86 249 items, 897.305,45 €, 31 findings. Angebot D84 274 items, 988.913,89 €, 2 findings with R05/R06/R07/R08/R09 skipped (warning). StBALV D84 249 price-only items, 1 finding (R03). D83 159 items unpriced.
- Test run: pytest 621 passed, frontend 117 passed in 6 files, build OK, e2e 4 passed, price catalogue cmp identical.
- Fix rounds: 0. Tokens before release: output tokens plan 54136, build 178166, verify 12568, release 0, total 244870 (the full total is added by the main session after the run).
- Commit `2827c2d`. Tokens: total 682,769 (input + output, 5 agents, about 38 min); output tokens: plan 54,136, build 178,166, verify 12,568, release 17,731, total 262,601.
- Follow-up: upload step label now names GAEB 90 (reviewer note).

## Milestones 1-3: gap closure and hardening
- Shared OZ helper `backend/app/oz.py` (`oz_parts`, `segment_key`, `oz_key`); evaluation title scope uses it, so manifest and document match the same way.
- Rules: R06 phrase-only 'bewehrung' exclusions in `backend/app/rules/config/r06_unit_fit.json`; `load_config` cache documented; ADR 0007 names the similarity constants.
- GAEB XML: recover-mode partial import for damaged or truncated files (`importers/gaeb_xml.py`), parser cache reduced to 8, cached document no longer mutated by `service.py`.
- Excel: `header_row` validation message, formula check only with `<f>` elements and on mapped columns, leading-zero-insensitive title prefixes, warnings for items without a title and for numeric OZ cells, trailing-title detection (`importers/excel.py`).
- Review (F2.5): `finding_review` table, `PUT /api/projects/{id}/findings/{fid}/review`, `ReviewStatus` schemas, FindingsPanel review controls, rejected marking and 'Bewertung' filter; reviews are per project only.
- BoQ view: 'Positionsart' filter next to search and tree; ImportLogPanel badge 'Import unvollständig' when unreadable passages exist.
- Tests: 2,000-item API runtime test; Playwright e2e suite (`frontend/e2e/`, `frontend/playwright.config.ts`, `make e2e`); vitest collects only `src/**`.
- Docs: ADR 0010, `docs/claude/plans/m1-3-gap-closure.md`, README sections for e2e, review and partial import.
- Evaluation: 91 selected items, 0 approved labels, `evaluation_ready=false`; accuracy not measured ("Genauigkeit nicht gemessen"). 41 D86 items are outside measurable coverage.
- Fix rounds: 0. Tokens before release: output tokens plan 34698, build 125621, verify 12572, release 0, total 172891 (the full total is added by the main session after the run).

- Commit `72136d5`. Tokens: total 567,657 (input + output, 5 agents, about 39 min); output tokens: plan 34,698, build 125,621, verify 12,572, release 7,177, total 180,068.

## Milestone 3: Excel import with automatic column detection and manual mapping (`560910a`)
- Excel upload (`.xlsx`, `.xlsm`) into the common data model (F1.2, F1.5-F1.7); `.xls` and CSV give a German message. Decisions and the eight accepted defaults: [ADR 0008](adr/0008-excel-import-mapping.md).
- Backend: `backend/app/importers/excel.py` (`preview_excel`, `parse_excel`, `detect_mapping`, `cell_decimal`, `HEADER_SYNONYMS`), shared helpers moved to `importers/common.py` and `importers/numbers.py` (XML behaviour unchanged), schemas `ExcelMapping`/`ExcelPreview`, `Project.source_format` and `Project.excel_mapping`, `POST /api/excel/preview`, form field `mapping` on `POST /api/projects`. New dependencies: `openpyxl`, `defusedxml`.
- Hierarchy from OZ prefixes (no Los), notes become Vorbemerkungen, title totals are kept, empty cell = unknown (never 0), `1.234` = 1234 with a warning, Bedarfsposition outside and Wahlposition inside the total, formulas without stored value are reported, one bad row never stops the import.
- Frontend: `ExcelMappingPanel` (sheet, Kopfzeile, one select per field, headers with samples, duplicate and missing-required checks), upload flow with preview, "Spaltenzuordnung korrigieren" (new project, old one stays), `formatSource`. Footer and upload texts name Excel.
- `scripts/make_excel_sample.py` and `make excel-sample`: trial-run xlsx derived from a real X83 into git-ignored `cache/samples/`.
- Tests: 399 pytest (115 in `backend/tests/test_excel_import.py`, 23 new API tests) and 76 vitest (34 new), up from 261 and 42. Equivalence with the XML import on all four real X83 files (items, hierarchy, notes, rule findings). Documented exclusions: `lump_sum`, `source_*` references and the 32,767-character cell limit (one SAS item has 193,264 characters). 2,000-item xlsx: import plus rules about 0.25 s (limit 5 s).
- Trial run in a real browser: the derived xlsx gives the same items, titles, totals and findings as the X83 for `GAEB-[PROJEKT_004]` (50 items, 4 titles, 7 x R05) and `501-24-01_GAEB-XML_sas.x83` (296 items, 25 titles, 6 x R07 and 1 x R02).
- Evaluation status: 91 selected items, 0 approved labels, `evaluation_ready=false`; accuracy not measured ("Genauigkeit nicht gemessen"). Excel input is outside the reviewed subset.
- Not changed: the original dataset and `data/`.
- Fix rounds: 0. Tokens before release: output tokens plan 12607, build 168915, verify 11571, release 0, total 193093 ; final output tokens incl. release: 200,141. Total tokens (input + output, from the completion reports): 518,292 = planning run 56,845 (1 agent, about 4 min) + build run 461,447 (6 agents, about 46 min).

## Milestone 2: rules R05-R10 and evaluation against reviewed subset (`09374c9`)
- Rules R05 (Langtext), R06 (Einheit zur Leistung, JSON config `backend/app/rules/config/r06_unit_fit.json`), R07 (Dublette), R08 (Mengenausreißer), R09 (Einheitspreis), R10 (Pauschale, category risk), each in `backend/app/rules/rNN.py` with hit and non-hit tests. Registry now holds R01-R10 ([ADR 0006](adr/0006-rule-registry-and-isolation.md)).
- `backend/app/rules/similarity.py`: number-signature buckets and bounded pair generation shared by R07-R09 ([ADR 0007](adr/0007-similarity-number-signature-buckets.md)); thresholds and defaults in [ADR 0005](adr/0005-milestone-2-decisions.md).
- Parser reads `<LumpSumItem>` (`Item.lump_sum`); `make_finding` takes a `category`.
- Evaluation: `backend/app/evaluation.py`, `scripts/evaluate.py`, `make evaluate` ([ADR 0004](adr/0004-evaluation-ground-truth.md)).
- Frontend: German check names and "R01-R10" texts. README: German rule section and evaluation section.
- Tests: `backend/tests/builders.py` (shared builders), `test_rules_r05_r10.py`, `test_similarity.py`, `test_evaluation.py`, hit/non-hit meta-test, 2,000-item runtime test, synthetic fixture `synthetic_r09_r10_x84.xml`. 261 pytest and 42 vitest tests green (116 and 32 before).
- Findings on the four real X83 files (R05-R10; R06, R09 and R10 give none):

  | File | R05 | R07 | R08 |
  |---|---|---|---|
  | `GAEB-[PROJEKT_004].X83` (50 items) | 7 low | 0 | 0 |
  | `8209.003_Leistungsverzeichnis_leer.X83` (159) | 0 | 3 low | 2 medium (05.01.36, 05.01.37) |
  | `[NUMMER_001]_leer.X83` (248) | 2 low | 34 low, 4 medium (including 1.1.17 / 5.4.10, StWo against Std) | 2 medium |
  | `501-24-01_GAEB-XML_sas.x83` (296) | 0 | 6 low | 0 |

- Synthetic priced fixture: R09 high (EP 0,00) and R09 medium (outlier), R10 high with category risk and a value share of 53,05 %.
- Evaluation status: 91 selected items, 0 approved labels, 41 D86 items outside the measurable coverage, accuracy not measured ("Genauigkeit nicht gemessen").
- Tokens (total input + output, from the workflow completion reports): 527,180. Planning run 68,124 (1 agent, about 5 min). Build run 459,056 (6 agents: planner revision, developer, tester, reviewer, release; about 38 min; 0 fix rounds). Per-stage output-token tracking starts with milestone 3.
- Not changed: the original dataset and `data/`. Existing tests that assert exact finding sets were scoped to R01-R04 (or to R04), because the new rules legitimately add findings.

## Workflow and handover docs (manual)
- Added `docs/claude/` (this folder): README, ADRs 0001-0005 (0006-0007 added by milestone 2), milestone 2 plan.
- `.claude/workflows/milestone.js`: environment can be overridden with `args.env`; the dataset is accepted at `Dataset/Challenge A Dataset/` or `Challenge A Dataset/`; skill files that are missing on a machine are skipped; the release step now updates `docs/claude/` before committing; every run now reports output tokens per stage (plan/build/verify/release).
- Added `docs/claude/WORKFLOW.md`: full guide to the milestone workflow.

## Milestone 1: GAEB import, data model, rules R01-R04, findings UI (`17f8c6a`)
- Namespace-independent GAEB DA XML importer (X81/X83/X84/X86), SQLite storage, FastAPI `/api/projects`.
- Rules R01-R04 with hit/non-hit tests; synthetic fixtures clearly marked.
- Findings panel with filters and jump-to-item, BoQ tree/table, import log.
- `make dev` / `make test`, `scripts/dev.py` (no-make start), `uv.lock`.
- Checked on all four real X83 files: 50/159/248/296 items import; garbage file gives a German 422 message.

## Dataset description (`0825c3c`)
- `gaeb_data_handoff.md`: verified phases of the GAEB files.

## Initial setup (`27e7a81`)
- Docs, requirements, check catalogue, partial scaffold, first version of the milestone workflow.
