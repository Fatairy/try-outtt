# BoQ analysis assistant (Construction Hackathon, Challenge A)
 
## Goal
Web app that imports German bills of quantities (Leistungsverzeichnis,
LV), checks them for errors, risks and change-order potential (Nachtrag)
and outputs a risk report. The user is an estimator (Kalkulator) in a
construction company preparing a bid.
Benchmark: at the end the application runs without errors in front of
an audience.
 
## Documents and current inputs
- docs/upload_test_data.md: 15 XML and 5 XLSX upload fixtures in data/upload_tests/, with expected results and compatibility cases.
- docs/risk_benchmarks.md: verified external labelled samples and task-fit limits; these do not replace the real-data BoQ ground truth.
- docs/claude/README.md: START HERE. Team handover: current milestone state, ADRs (docs/claude/adr/), milestone plans (docs/claude/plans/), changelog. Update it when you change direction.
- docs/requirements.md: extracted requirements F1.1 to F5.4 (26 total).
- docs/check_catalouge.md: canonical check catalogue, R01-R10, L01-L06, N01-N08.
- docs/check_catalogue.md: compatibility pointer to the canonical spelling above.
- docs/data_inventory.md: actual dataset paths, counts and missing prerequisites.
- docs/dataset_availability.md: actual availability against the four promised delivery categories; read before planning data-dependent features.
- docs/external_data_report.md: collected public historical/case/price references and extracted local catalogue; read before using supplementary data.
- docs/ground_truth_plan.md: active user-directed evaluation plan; ground truth is a reviewed subset of existing data.
- docs/ground_truth_audit.md: evidence and plan for ground truth; read before evaluation work.
- docs/data_manifest.json: all 44 source filenames, hashes and structural counts; read on demand.
- Challenge A Dataset/: original local data, not data/. Keep originals unchanged.
- Challenge A Dataset/GAEB-[PROJEKT_004].X83: first real-file smoke test, 50 XML Item nodes.
- Challenge_A_Requirements_EN_AR.pages: original source requirements; Markdown is extracted from its visible English body.

## Current readiness
- This setup contains documentation, data references, a local extraction utility and OpenCode configuration; the application is not implemented yet.
- data/derived/price_catalogue/: 720 extracted project-price rows (381 ready, 339 need review). Missing valuation dates remain null.
- data/external/: 7 historical/change observations, 5 documented case seeds and 21 material/planning price references; see docs/external_data_report.md for source types and limits.
- External case-to-check mappings are provisional, not approved ground truth for the original BoQs. Public material/planning prices must not be treated as complete installed-work unit prices.
- User-authorized sharing exception (21 November 2026): the nine allowlisted files in data/derived/price_catalogue/ and data/external/unit_prices/ are shared with collaborators through this private repository. The derived catalogue remains confidential; this does not authorize public publication or external model/search uploads. Second exception (22 November 2026): the three files in data/external/scraped_prices/ (31 scraped public Glück Kies price rows, no raw HTML) are shared the same way. Other data stays ignored. Read explicit paths or use rg --files --no-ignore when inventorying it.
- No verified ground-truth answer key was found in the supplied Pages package or 44 dataset files.
- data/evaluation/subset_manifest.json selects 91 existing items: the complete 50-item X83 and complete D86 titles 7 (3 items) and 8 (38 items). Full original documents remain context.
- data/ground_truth.json is an explicitly unreviewed draft: 0 approved labels and evaluation_ready=false. Existence alone does not permit accuracy scoring.
- data/evaluation/review_queue.csv is the pending annotation queue. Comparison items are not presumed correct; candidate anomalies are not presumed defects.
- data/demo_lv.* and data/load_lv.xml remain optional demo/test or performance artifacts, separate from real-data ground truth.
- No Excel sample or single XML with 2,000+ items is supplied. Largest supplied XML has 296 items.
- The five Dxx files are readable GAEB 1990 records. D84/D86 prices are source values, not defect labels.
- The X83 inputs are unpriced. Preserve absent prices as unknown; do not report them as zero-price defects.
- First implement the narrow real-file parser flow with focused rule fixtures. The primary ground truth must use the reviewed real-data subset; synthetic unit tests and load fixtures stay separate.
- The user-directed subset plan supersedes the extracted source proposal for a 150-item/25-planted-error primary benchmark. Never mutate originals or invent 25 real defects.
- Use approved item/check or title/document-scope judgments only. Unreviewed and uncertain scopes are excluded from metrics, not treated as negative examples.
- All subset splits are unassigned until grouped by project/related formats and frozen. Exclude evaluation-project prices and duplicates from its price-reference matching pool.
- Clearly mark synthetic data; semantic/risk labels require reviewer approval. Never score model predictions against copies of the same predictions.
- Report defect accuracy as not measured until approved labels exist. Acceptance targets below remain targets.

## Order of work (binding)
1. End-to-end slice: upload GAEB XML -> data model -> rules R01-R04
   -> list of findings in the browser
2. Rules R01-R10 complete, with focused rule tests and evaluation against approved reviewed-subset labels
3. Excel import with column mapping
4. Checks L01-L06 and N01-N08 by language model: title by title,
   in parallel, with cache
5. Risk score, aggregation, risk report (PDF, Excel), bidder questions
6. What-if scenarios
7. PDF import, price reference
No step starts before the previous one runs and is tested.
 
## Technology
- Backend: Python, FastAPI, SQLite, lxml, openpyxl, pdfplumber, Pydantic
- Frontend: React, TypeScript, Vite
- Start with one command (make dev), instructions in README.md
- Keys only via .env, never in code or in the repository
 
## Fixed rules
- No hard-coded sample findings and no placeholder data in the user
  interface. Only what comes from the uploaded file is displayed.
- Calculation happens in code only. The language model delivers no
  totals, shares or prices.
- Answers of the language model are JSON following a Pydantic schema.
  Invalid answer: one retry, then discard and log.
- Every finding from the language model contains a literal quote. If the
  quote cannot be found in the original text, the finding is discarded.
- Every rule is its own function with an ID, entered in a registry, with
  one test for a hit and one for a non-hit.
- GAEB parser independent of the namespace. Verify element names against
  the actual files in Challenge A Dataset/ and the matching published schemas; do not assume them from memory.
- Faulty files lead to an understandable message, not to a crash.
  Partial results stay visible.
- No BoQ content in logs. Cache and uploads are listed in .gitignore.
- User interface and report in German, numbers in the format 1.234,56,
  amounts in euros. The BoQ texts are German; prompts must handle that.
- German terms used in the UI: Ordnungszahl (OZ, item number), Kurztext
  (short text), Langtext (long text), Einheitspreis (EP, unit price),
  Gesamtpreis (GP, total price), Los (lot), Titel (title), Vorbemerkung
  (preliminary remark), Bedarfsposition (contingency item),
  Wahlposition (alternative item).
- If something is unclear on the construction side, ask instead of
  assuming.
 
## Finding schema
check_id, source (rule|model), category (error|risk|change_order),
severity (high|medium|low), item_numbers, quote, reasoning, value_share,
action (bidder_question|notice_of_concern|risk_markup|change_order_note|
none), confidence
 
## Way of working
- Present a short plan before every work package and wait for approval.
- After every work package: run the tests, start the application, play
  through the flow from upload to list of findings yourself, then commit.
- Done means: tests green and application checked in a trial run.
- After every package, report selected/reviewed coverage and label status.
  Score data/ground_truth.json only if evaluation_ready=true and approved
  judgments/coverage exist. Print found, missed and wrongly reported only
  within that coverage; otherwise state accuracy is not measured.
- Build nothing that is not in docs/requirements.md.
 
## Acceptance targets (not yet measured)
- Target at least 80% recall on approved positive cases in the real-data subset, once sufficient reviewed positives exist; report the actual denominator and check coverage. No fixed 25-error assumption.
- Report precision only within approved reviewed scope. Recall without positives and precision without scored findings are undefined, never 100%.
- Load BoQ: rule findings under 5 seconds, full analysis under 3 minutes
- Second run of the same BoQ completely from the cache
- Risk report exportable as PDF and Excel
