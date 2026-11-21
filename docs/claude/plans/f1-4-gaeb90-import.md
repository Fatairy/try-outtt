# F1.4: GAEB 90 import (D83/D84/D86) and findings-list hardening

Status: implemented

F1.4: GAEB 90 import (D83/D84/D86) and findings-list hardening
Goal: Work package on top of milestones 1-3 (all committed, incl. gap closure 72136d5). The user delegated all decisions: use conservative defaults, do not stop for questions.
(1) F1.4 (Could, requirements Milestone 1): import the older GAEB 90 fixed-width files in the dataset: 1 D83, 2 D84, 2 D86 (see DatasetReadme.md, docs/legacy_gaeb_audit.md, docs/data_inventory.md, gaeb_data_handoff.md). Reuse/move the existing fixed-width reader logic in scripts/extract_price_catalogue.py instead of writing a second one. Verify record types, field offsets and the character encoding against the actual files (do not assume from memory). Map into the same common data model: Los/Titel hierarchy, OZ, Kurztext, Langtext, quantity, unit, EP, GP, item type (Bedarfs-/Wahlposition), Vorbemerkungen; import log incl. BoQ total and unreadable records; damaged lines -> German message with partial results. Upload accepts .d83/.d84/.d86 (any case) in API and UI. GAEB 2000 (.p8x) only if a sample exists; otherwise state it is not supported with a German message.
(2) Consequences: D84/D86 are the first REAL priced data: R09/R10 and value_share must work on them (report the real-file finding counts; D84/D86 prices are source values, not defect labels). The 41 D86 items of the evaluation subset (titles 7 and 8 of the D86 named in data/evaluation/subset_manifest.json) become loadable: make evaluate must count them as readable coverage, still 'nicht gemessen' while 0 labels are approved. Keep the tests for real files skipping cleanly when the dataset is absent. Add a Playwright e2e case uploading one D86.
(3) Hardening from the gap-closure review: (a) the damage message in gaeb_xml._damage_issue must not claim truncation for mid-file damage; only name the last OZ when the error is at/after the last parsed item; (b) findings from a possibly incomplete last recovered item must be marked or suppressed, with a test; (c) FindingsPanel 'Zurücksetzen' must clear an unsaved draft comment; hint that Bestätigen/Ablehnen also save the draft; (d) the findings list must stay usable with thousands of findings (the synthetic 2,000-item load file gives ~16,600 R07): paginate or virtualise the list, keep filters/jump working; also review whether R07 producing ~16,600 findings on that file is a rule-quality problem and, if so, cap or group duplicates conservatively with a test.
Out of scope: F1.3 PDF, F2.2 LLM checks, F3.x risk/report, F4/F5.

Summary: Gate passed: commit 560910a "Milestone 3: Excel import ..." and gap closure 72136d5 are on main. The superpowers skill files (.agents/skills/superpowers/*) are not on this machine, so they were skipped and the CLAUDE.md way of working applies.

This package covers three things.
(1) F1.4 GAEB 90 import for .d83/.d84/.d86 (any case). The fixed-width primitives in scripts/extract_price_catalogue.py move into backend/app/importers/gaeb90.py, and the script imports them from there. GAEB 2000 (.p8x) gets a German "nicht unterstützt" message because the dataset has no sample.
(2) Consequences: real priced data for R09/R10/value_share, and make evaluate loads the 41 D86 subset items as readable coverage (still "nicht gemessen" while 0 labels are approved). There is one Playwright D86 case.
(3) Hardening: an honest damage message, findings on possibly incomplete items are marked, the draft comment is cleared on Zurücksetzen, the findings list is paginated, and R07 is grouped into one finding per cluster of duplicates.

All facts below were checked against the five Dxx files and the record table in "Das Freie GAEB Buch" V3.9.1, pp.14-16, downloaded locally:

- Every file has 80-character records with CRLF line endings. The record number (SATZNR) is in line[74:80] and equals the physical line number.
- Encoding: choose by counting German letters (äöüÄÖÜß) after decoding as cp850 and as cp1252. Results: D83 1585/11, Angebot D84 0/346, StBALV D84 165/0, StBALV D86 2633/1, LV24069 D86 1611/12. Only "Angebot AN24-0305.D84" is cp1252; the other four are cp850.
- Header 00: phase in line[10:12], OZ mask "1122PPPPI" in line[62:71], edition "90" in line[71:73].
- The same-stem X83 declares mask levels 1 and 2 as BoQLevel "Titel"/"Bereich". The D83 and that X83 give identical OZ keys, quantities and units for all 159 items.

Expected import facts, and finding counts from a throwaway prototype run before applicability and R07 clustering (observed outputs, not labels):

| File | Items | Total | Prototype findings |
|---|---|---|---|
| D83 | 159, 28 group nodes | unpriced | R07 3, R08 2 |
| Angebot D84 | 274, no 11 records | 988.913,89 (99 record agrees) | R05 252, R07 88 (artefacts: no Kurztext in this bid file) |
| StBALV D84 | 249 price-only (no 21 records) | 897.305,45 | R01 249, R02 249, R05 249 (artefacts) |
| StBALV D86 | 249, 34 groups | 897.305,45 | R02 1, R03 1, R05 15, R07 33, R08 3 |
| LV24069 D86 | 197, 35 groups | 536.991,65 | R01 38, R02 38, R05 38, R07 3, R08 2 |

In LV24069, title 8 holds the 38 review-cohort items, which have quantity 0, no unit and GP 0. R04 found nothing in any priced file. Because of the D84 artefacts, the plan adds a small rule-applicability mechanism: GAEB 90 files declare fields the format does not carry, and dependent rules are skipped with a German warning.

The ~16,600 R07 findings come from the synthetic 2,000-item X83 in backend/tests/test_api.py: 100 texts x 20 repeats gives pairwise explosion. This is a rule-quality problem, and the plan changes R07 to one finding per connected cluster.

Conservative choices made without asking (also listed in open_questions):
- Mask levels map to Titel/Untertitel; a Los comes only from record 10.
- T1 contract texts become document Vorbemerkungen; 20 note texts are attached to the open group.
- 24 sub-descriptions are appended to the Langtext.
- Possibly incomplete items are marked, not suppressed.
- The findings list uses 50 per page instead of virtualisation.
- Only .d83/.d84/.d86 are accepted.
- Labels: data/ground_truth.json has evaluation_ready=false and 0 approved labels, so accuracy stays "nicht gemessen".

Requirements: F1.4, F1.5, F1.6, F1.7, F1.8, F2.1, F2.3, F2.4, F2.5, R01, R02, R03, R04, R05, R06, R07, R08, R09, R10, NFR-Robustness, NFR-Runtime, NFR-Tests, NFR-German-UI, NFR-Data-protection

Already done (do not redo): GAEB DA XML importer (backend/app/importers/gaeb_xml.py), namespace-independent, with partial recovery of damaged XML; Excel import with column mapping (backend/app/importers/excel.py), common data model in backend/app/schemas.py (BoQNode/Item/ImportLog/BoQDocument/Finding); build_import_log (backend/app/importers/common.py) with total_status priced/partial/unpriced; absent prices stay None; Rules R01-R10 with registry, isolation of failing rules and hit/non-hit meta-test (backend/tests/test_rules.py::test_every_rule_has_a_hit_and_a_non_hit_test); value_share is computed in rules/common.make_finding when total_status == 'priced'; Evaluation framework (backend/app/evaluation.py, make evaluate) reports 'Genauigkeit nicht gemessen'; D86 source is currently 'nicht einlesbar (GAEB 90 noch nicht unterstützt)' and 41 items are outside coverage; Verified fixed-width primitives already exist in scripts/extract_price_catalogue.py: unit_price (line[11] sign, [12:22] cents, [22] tenth-cent), total_price ([23] sign, [24:36] cents), fixed_number, oz_parts(raw, mask), record handling for 21/23/24/25/26/28; conftest dataset_dir/real_file fixtures skip cleanly when the dataset is absent; Playwright e2e infra (frontend/e2e/*, make e2e) with SKIP_REASON; Finding review (Bestätigen/Ablehnen/Zurücksetzen/Kommentar) in FindingsPanel; filters and jump to Textstelle; oz_key comparison ignoring leading zeros (backend/app/oz.py)

Tasks:
- [T1] Move fixed-width primitives into backend/app/importers/gaeb90.py and add encoding detection (test-first). Files: backend/app/importers/gaeb90.py, backend/tests/test_gaeb90.py, scripts/extract_price_catalogue.py. Tests for fixed_number(raw, scale), unit_price(line), total_price(line), oz_parts(raw, mask) moved unchanged in behaviour; oz_parts generalised (mask = header[62:71].rstrip(), must match ^[1-9]*P+I?$; numeric tokens lose leading zeros/spaces). detect_encoding(data) -> 'cp850'|'cp1252' by German letter count, tie -> cp850. Dataset-gated test: only 'Angebot AN24-0305.D84' is cp1252. Script output before/after byte-identical (price_catalogue.json, safe_summary.json); no second fixed-width reader in the repo.
  acceptance: test_gaeb90.py primitive tests are green. The script output is byte-identical before and after. No second fixed-width reader exists in the repo.
- [T2] Synthetic GAEB 90 builder for tests. Files: backend/tests/gaeb90_builders.py. Code-built SYNTHETIC fixtures only. record(kind, payload) pads/cuts to 72 characters, appends 6-digit SATZNR, CRLF, cp850 (option cp1252). Builders: header('86', mask='1122PPPPI'), group 11, 12, 20, 21, 23, 24, 25, 26, 28, 31, 32, T0/T1/T9, 08, 99; plus a small complete document (2 titles, 2 subtitles, 5 items incl. POSART2='E' and POSART1='A', one 20 note, one 24 sub-description, one T1 block, 32 sums and 99).
  acceptance: Builder output lines are all 80 characters with continuous SATZNR (asserted in a test). Used by T3-T5.
- [T3] parse_gaeb90: records -> common data model (happy path, test-first). Files: backend/app/importers/gaeb90.py, backend/app/importers/__init__.py, backend/app/schemas.py, backend/tests/test_gaeb90.py. Schema: 'gaeb90' in Project.source_format and BoQDocument.source_format; Item.possibly_incomplete: bool = False; BoQDocument.missing_fields list ['quantity','unit','short_text','long_text']. parse_gaeb90(data: bytes, filename: str) -> BoQDocument. Split on b'\n', strip trailing '\r'.
  Record layout: 00 phase line[10:12], mask line[62:71], edition line[71:73] must be '90'. 08 currency line[2:8]; non EUR gives warning 'Währung … ist nicht Euro; Beträge werden ohne Umrechnung angezeigt.'. 10 Los -> NodeKind.LOT. 11 group: OZ line[2:11]; depth 0 -> TITLE, deeper -> SUBTITLE; name from 12 records. 20 note text -> innermost open group or document. 21 item: POSART1 line[11] ('A' ALTERNATIVE, 'N'/'G' NORMAL); POSART2 line[12] ('E' CONTINGENCY in_total=False, 'M' CONTINGENCY in_total=True, 'N' as POSART1; other -> warning, NORMAL); line[13] and line[20] ignored; quantity fixed_number(line[23:34], 3); unit line[34:38]. 23 price: unit_price, total_price, quantity from line[37:48] only if absent; mismatch -> warning. 24 sub-description appended to Langtext. 25 Kurztext line[2:72]. 26 Langtext line[5:60]. 28 ignored. 30/04/06/07/41/42 ignored. 31 closes group. 32 node.total_price = line[12:24]. 33 closes lot. T1 -> document Vorbemerkung. 99 total cents line[2:14] and item count line[69:74] compared with warnings.
  Duplicate 21 creates a second item. Short text fallback: first line of long_text. If no 11 records but 32 records exist: create nodes from 32 OZ. missing_fields: phase '84' -> text fields; no 21 -> also quantity/unit. build_import_log for counts and total.
  acceptance: Synthetic test asserts nodes/kinds/parents, OZ '1.1.1', quantity 1,000, EP with tenth-cent, GP, contingency E excluded from total and M included, alternative item, remark placement, T1 at document level, sub-description appended, node.total_price from 32, total_status 'priced'. A price-only synthetic D84 gives items with quantity None and missing_fields ['quantity','unit','short_text','long_text'].
- [T4] Robustness: damaged lines, truncation, fatal cases (test-first). Files: backend/app/importers/gaeb90.py, backend/tests/test_gaeb90.py.
  (a) line length != 80 or non-numeric SATZNR -> ImportIssue 'Zeile N ist beschädigt (nicht 80 Zeichen bzw. Satznummer unlesbar) und wurde übersprungen.'; import continues.
  (b) malformed numeric field in 21/23 -> unreadable issue with item_number=OZ, 'Die Menge ist keine gültige Zahl und wird nicht verwendet.'; value None; item possibly_incomplete.
  (c) SATZNR gap -> one warning 'Satznummern sind ab Zeile N nicht fortlaufend; Zeilen können fehlen.'
  (d) No 99 record -> unreadable issue 'Die Datei endet ohne Abschlusssatz (99) und ist vermutlich abgeschnitten. Importiert wurden die lesbaren Teile (k Positionen); die letzte Position (OZ x) kann unvollständig sein. Bitte die Datei erneut exportieren.' and last item possibly_incomplete=True.
  (e) Unknown record kinds -> one summary warning listing kinds and counts only.
  Fatal ImportError_ (German): empty file; no 00 header ('Die Datei „…“ ist keine GAEB-90-Datei (Kopfsatz 00 fehlt).'); XML content with .d8x extension (same plus 'Bitte als .x83/.x84/.x86 hochladen.'); invalid OZ mask; no readable 21/23 record. Truncated real file in-test (dataset-gated) -> partial items plus issue (d).
  acceptance: All robustness tests green. No exception escapes parse_gaeb90 except ImportError_. Partial results returned.
- [T5] Real-file import tests (dataset-gated, skip cleanly). Files: backend/tests/test_gaeb90.py, backend/tests/conftest.py. Constants D83_8209, D84_ANGEBOT, D84_STBA, D86_STBA, D86_LV24069, REAL_GAEB90_FILES, session fixture real_gaeb90_documents. Import facts only:
  - items: D83 159, Angebot 274, StBALV D84 249, StBALV D86 249, LV24069 197.
  - nodes: D83 28, StBALV D86 34, LV24069 35, Angebot > 0.
  - total_status: D83 'unpriced' total None; others 'priced', totals 988913.89 / 897305.45 / 897305.45 / 536991.65.
  - every node with a 32 sum equals the sum of in-total item GPs below it.
  - D83 vs '8209.003_Leistungsverzeichnis_leer.X83': same oz_key set, equal quantity and unit (159/159).
  - StBALV D84 and D86: identical EP/GP per OZ for all 249.
  - No unreadable issues on the five originals. Short/long text present for D86 items.
  - missing_fields: [] for D83/D86, text fields for both D84, plus quantity/unit for StBALV D84.
  - 41 manifest locators: item with source_line == item_record_number has oz_key == oz_parts (41/41).
  acceptance: test_gaeb90.py green with dataset; renaming the dataset folder or monkeypatched missing path gives skips, not failures.
- [T6] Rule applicability for formats that do not carry a field. Files: backend/app/rules/registry.py, backend/app/rules/__init__.py, backend/app/rules/r01.py, r02.py, r05.py, r06.py, r07.py, r08.py, r09.py, r10.py, backend/tests/test_rules.py.
  register_rule(check_id, requires: frozenset[str] = frozenset()); rule_requirements() -> dict; registered_rules() unchanged. Requirements: R01 {'quantity'}, R02 {'unit'}, R05 {'long_text'}, R06 {'unit','short_text'}, R07 {'short_text','long_text'}, R08 {'quantity','short_text'}, R09 {'short_text'}, R10 {'quantity','unit'}; R03/R04 none. run_rules gains on_skipped: Callable[[str, list[str]], None] | None; skips when requires & set(missing_fields) non-empty. Empty missing_fields = unchanged behaviour.
  acceptance: Existing rule tests unchanged and green; new skip tests green.
- [T7] R07: one finding per duplicate cluster instead of per pair. Files: backend/app/rules/r07.py, backend/tests/test_rules_r05_r10.py, backend/tests/test_api.py.
  Replace test_r07_hits_one_finding_per_pair with test_r07_reports_one_finding_per_cluster: FLANSCH x3 with units St/Std/St -> exactly 1 finding, item_numbers ['01.0001','01.0002','01.0003'], severity medium, reasoning contains 'St' and 'Std'. Union-find over candidate_pairs with text_ratio >= DUPLICATE_RATIO (both texts non-empty). Component size >= 2: more than one _unit_key -> MEDIUM, 'N Positionen mit nahezu gleichem Text und abweichender Einheit („a“ / „b“ …): OZ x, y … und k weitere.'; else more than one known quantity -> LOW with quantities (up to 5, decimal_de); else none. Up to 10 OZ in reasoning; item_numbers all; quote = item_quote(first). test_r07_is_fast_on_2000_items_with_50_repeated_texts expects 50 findings. NUMMER_001 test still finds ['1.1.17','5.4.10']. 2,000-item API test asserts R07 count <= 100. Record old and new SAS_501 counts (6 R07 before).
  acceptance: R07 tests green. 2,000-item synthetic X83 yields <= 100 R07 findings, all rules < 5 s. Real-file R07 counts recorded.
- [T8] Damage message and possibly incomplete items in the XML importer (hardening a/b). Files: backend/app/importers/gaeb_xml.py, backend/app/rules/__init__.py, backend/tests/test_gaeb_xml.py, backend/tests/test_rules.py.
  (a) _damage_issue(context, error_line): if error_line >= context.items[-1].source_line, keep truncation wording, name that OZ ('… beschädigt oder abgeschnitten … die letzte Position (OZ x) kann unvollständig sein'), set possibly_incomplete=True on that item. Otherwise 'Die Datei ist ab Zeile N beschädigt. Importiert wurden die lesbaren Teile (k Positionen); Teile ab dieser Stelle können fehlen oder unvollständig sein. Bitte die GAEB-Datei erneut exportieren.' with no 'abgeschnitten' and no OZ; mark the item with greatest source_line <= error_line. Without line references: 'beschädigt', no truncation claim, no OZ, mark last item.
  Tests: truncated file -> 'abgeschnitten' and last OZ; mid-file damage with later items -> no 'abgeschnitten', no OZ.
  (b) run_rules appends ' Hinweis: Position möglicherweise unvollständig eingelesen (Datei beschädigt).' to the reasoning of every finding whose item_ids include a possibly_incomplete item. Test: truncated XML, last item lost its Qty -> its R01 finding carries the suffix; other items do not.
  acceptance: New tests green. Existing truncation tests updated only where semantics changed.
- [T9] Service/API: accept .d83/.d84/.d86, GAEB 2000 message, skipped-rule warnings. Files: backend/app/service.py, backend/app/main.py, backend/tests/test_api.py.
  GAEB90_EXTENSIONS = ('.d83','.d84','.d86') compared after .lower(). '.p81'..'.p86' and '.p8x' raise ImportError_('GAEB 2000 (.p8x) wird nicht unterstützt, da keine Beispieldatei vorliegt. Bitte als GAEB DA XML (.x83, .x84, .x86) oder GAEB 90 (.d83, .d84, .d86) exportieren.'). Update unsupported-format message to list the D-extensions. on_skipped passed to run_rules; one German warning per document: 'Die Prüfungen R01, R02, … wurden nicht ausgeführt: die Datei enthält keine Mengen/Einheiten/Positionstexte (Angebotsabgabe D84). Bitte das zugehörige LV (D83 oder D86) hochladen.' NO_FILE_MESSAGE mentions GAEB 90. Log only counts/IDs/format. API tests: LV24069.D86 (gated) -> 200, source 'gaeb90', phase '86', item_count 197, total 536991.65, value_share on findings referencing priced items; 'x.P83' -> 422 GAEB 2000 message; synthetic damaged .d86 -> 200 with unreadable issue; StBALV23040.D84 (gated) -> 200, skipped-check warning, no R01/R02/R05 findings; .D86 with XML content -> 422 German.
  acceptance: test_api.py green. Real-file finding counts per check for all 5 Dxx files printed by a script/test and recorded in the final report.
- [T10] Evaluation: GAEB 1990 sources become readable coverage. Files: backend/app/evaluation.py, backend/tests/test_evaluation.py.
  In load_sources, source format starting with 'GAEB 1990' is located, hash-checked and parsed with parse_gaeb90. Remove UNSUPPORTED_GAEB90 from _default_states; unknown formats stay unreadable. Locator kind 'gaeb90_item_record': items with source_line == item_record_number (unresolvable -> None, not scored). test_d86_items_are_outside_the_measurable_coverage rewritten: synthetic D86 in tmp_path with matching sha256 -> state 'ok', outside_coverage_items == 0; missing D86 stays 'missing'. Dataset-gated: evaluate_files on data/ground_truth.json gives status 'not_measured', reason 'keine freigegebenen Labels', SRC-LV24069-D86 'ok', outside_coverage_items == 0, selected_items 91.
  acceptance: make evaluate prints 'Quelle SRC-LV24069-D86: eingelesen, SHA-256 geprüft (41 ausgewählte Positionen)', 'Positionen außerhalb der messbaren Abdeckung: 0' and 'Genauigkeit nicht gemessen: keine freigegebenen Labels'.
- [T11] Frontend: upload accepts GAEB 90, source label, incomplete-item badge. Files: frontend/src/components/UploadPanel.tsx, frontend/src/types.ts, frontend/src/format.ts, frontend/src/components/BoqExplorer.tsx, frontend/src/__tests__/format.test.ts, frontend/src/__tests__/App.test.tsx.
  accept='.xml,.x81,.x83,.x84,.x86,.d83,.d84,.d86,.xlsx,.xlsm'. Copy: 'X81, X83, X84, X86, GAEB 90 (D83, D84, D86) oder Excel (.xlsx)'; picker label 'GAEB-, GAEB-90- oder Excel-Datei auswählen'. types.ts: source_format adds 'gaeb90'; Item.possibly_incomplete?: boolean. formatSource: gaeb90 -> 'GAEB 90 · D' + phase, no phase -> 'GAEB 90'. BoqExplorer badge 'möglicherweise unvollständig'. isExcelFile stays Excel-only.
  acceptance: Vitest green, incl. formatSource for gaeb90 and an App test uploading 'x.D86' via uploadBoq (not the Excel preview).
- [T12] FindingsPanel: Zurücksetzen clears draft, save hint, pagination (hardening c/d). Files: frontend/src/components/FindingsPanel.tsx, frontend/src/styles.css, frontend/src/__tests__/FindingsPanel.test.tsx.
  (c) Zurücksetzen onClick calls setDraft('') before save({status:'open', comment:''}); hint 'Bestätigen und Ablehnen speichern den Kommentar mit.' under the textarea.
  (d) PAGE_SIZE = 50; render visible.slice((page-1)*50, page*50). Navigation (role=navigation, aria-label 'Seiten der Befundliste'): 'Zurück'/'Weiter' (disabled at ends), 'Seite x von y'. Page resets to 1 on any filter change; clamped when visible shrinks. Status line 'n von m Befunden'. Tests with 3,000 synthetic findings (marked SYNTHETIC in syntheticResult.ts): 50 cards, 'Seite 1 von 60', Weiter -> 'Seite 2 von 60', severity filter resets to page 1, jump button on page 2 calls onJump with its item id, no navigation with 50 or fewer findings.
  acceptance: FindingsPanel tests green. Existing e2e X83 flow (7 findings, no pagination) still passes.
- [T13] Playwright e2e: upload a real D86. Files: frontend/e2e/dataset.ts, frontend/e2e/upload-flow.e2e.ts.
  export LV24069_D86 = '[ORT_024] LV24069.D86'. Test 'GAEB 90 D86: Import, LV-Summe, Befunde, Seitenwechsel', skipped with SKIP_REASON when missing. Upload; read POST /api/projects response; expect 'Positionen' 197, 'Titel und Untertitel' 35, 'LV-Summe' containing '536.991,65'; source label contains 'GAEB 90 · D86'; findings button 'Prüfungsergebnisse N' with N = response findings length; if N > 50, 'Seite 1 von …' and Weiter; 'Position und Textstelle anzeigen' on first card -> tr.focused-row visible.
  acceptance: make e2e green with dataset; with E2E_DATASET_DIR=/nonexistent tests skipped.
- [T14] Docs: README formats, ADR for the GAEB 90 layout. Files: README.md, docs/claude/adr/0008-gaeb90-import.md.
  README: supported uploads (.x81-.x86, .d83/.d84/.d86, .xlsx/.xlsm), GAEB 2000 not supported, D84 note. ADR 0008: verified record table with offsets, encoding heuristic and scores, source (Freie GAEB Buch V3.9.1 pp.14-16 plus dataset checks), decisions/defaults, R07 clustering and pagination rationale. No BoQ content, no prices beyond aggregate totals already in the docs.
  acceptance: Docs updated. No private item text or prices in committed files.

Test commands:
  uv run python -m pytest
  uv run python -m pytest backend/tests/test_gaeb90.py backend/tests/test_api.py backend/tests/test_evaluation.py backend/tests/test_rules.py backend/tests/test_rules_r05_r10.py backend/tests/test_gaeb_xml.py -q
  npm --prefix frontend test
  npm --prefix frontend run build
  make evaluate
  make e2e
  uv run python scripts/extract_price_catalogue.py --output-dir /tmp/pc_after && cmp /tmp/pc_before/price_catalogue.json /tmp/pc_after/price_catalogue.json && cmp /tmp/pc_before/safe_summary.json /tmp/pc_after/safe_summary.json

Trial run:
  - make dev (backend on 8000, frontend on 5173); open http://localhost:5173
  - Upload 'Challenge A Dataset/[ORT_024] LV24069.D86': 197 Positionen, 35 Titel und Untertitel, LV-Summe 536.991,65 €, source 'GAEB 90 · D86', no unreadable passages; titles 1-8 with German Kurztext/Langtext (umlauts correct, cp850)
  - Findings list: counts per check (R01/R02/R05 38 each in title 8, R07/R08 a few), value_share (Wertanteil) on priced findings, Weiter if more than 50, filter Titel 8 and Schwere, 'Position und Textstelle anzeigen' highlights the quote
  - Comment on one finding; new draft on another and Zurücksetzen: textarea cleared; hint visible
  - Upload 'StBALV23040.D86' (249 items, 897.305,45 €) and 'Angebot AN24-0305.D84' (274 items, 988.913,89 €; warning R05/R07/R08/R09 not run); 'StBALV23040.D84': warning about missing Mengen/Einheiten/Positionstexte, no R01/R02/R05 flood
  - Upload '8209.003_Leistungsverzeichnis_leer.D83': 159 items, 'nicht bepreist'; count matches the same-stem X83
  - Error paths: truncated LV24069.D86 (head -c 200000) -> partial result plus German message about missing Abschlusssatz 99 naming the last OZ; findings on that item carry 'möglicherweise unvollständig'; x.p83 -> German 'GAEB 2000 … nicht unterstützt'
  - Upload data/upload_tests/synthetic/04_load_2000_x86.xml and the in-test 2,000-item synthetic X83: R07 grouped (<= 100), list paginated
  - make evaluate: SRC-LV24069-D86 'eingelesen, SHA-256 geprüft (41 ausgewählte Positionen)', 'außerhalb der messbaren Abdeckung: 0', 'Genauigkeit nicht gemessen: keine freigegebenen Labels'
  - cache/dev.log: only IDs, counts and milliseconds, no BoQ text

Open questions, resolved by the user's delegation (planner defaults applied):
  - OZ mask 1122PPPPI: level 1 = Titel, level 2 = Untertitel, matching the XML importer. A Los node is created only from record type 10, which no dataset file contains.
  - D84 is the bid submission. For phase 84, Kurztext/Langtext count as not transmitted, and with no 21 records quantity and unit do too. R01/R02/R05/R06/R07/R08/R09/R10 are skipped where input fields are missing, with a German warning to upload the matching D83/D86. The D84 is not joined with its D86.
  - LV24069 title 8 (38 PRICED_TITLE8_REVIEW items, quantity 0, no unit, GP 0, EP set): report what R01/R02/R05 find; reviewer labels decide. No suppression.
  - Record 21 flags line[13] and line[20] are not documented: ignored, items treated as normal and included in the total.
  - 26 Langtext prefix line[2:5] ignored; text from line[5:60] only.
  - T0/T1/T9 blocks: T1 text as one document-level Vorbemerkung. 20 note-text blocks attached to the innermost open group (11..31), or to the document if none is open.
  - R07 groups near-duplicates: one finding per connected cluster (ratio >= DUPLICATE_RATIO) with a unit difference (medium) or a quantity difference (low). item_numbers lists all OZ; reasoning lists up to 10 OZ and 'und N weitere'.
  - Possibly incomplete items are marked: suffix ' Hinweis: Position möglicherweise unvollständig eingelesen (Datei beschädigt).' appended to reasoning, item possibly_incomplete=true, explorer badge.
  - Findings list: pagination, 50 cards per page, page reset on filter change, no new dependency.
  - .d81 and other Dxx phases: not accepted. Only .d83/.d84/.d86. .p81-.p86 get the German 'nicht unterstützt' message.
  - X84 price submissions: unchanged in this package.
