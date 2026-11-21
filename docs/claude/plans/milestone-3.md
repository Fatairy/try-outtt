# Milestone 3 plan: Excel import with automatic column detection and manual mapping correction (F1.2)

Status: implemented (the user accepted all proposed defaults, see [ADR 0008](../adr/0008-excel-import-mapping.md) and [ADR 0009](../adr/0009-milestone-3-decisions.md)). Task-by-task result: [../plan.md](../plan.md)

Summary: Revised plan: the user accepted all defaults, so there are no open questions. Apart from that, the plan is unchanged.

Accepted defaults:
1. There is no real Excel sample. Column detection uses header synonyms derived from the X83 content. Tests build xlsx files in code, and the trial run uses X83-derived xlsx files in git-ignored cache/.
2. Titel/Untertitel come from dotted OZ prefixes. There is no Los.
3. Rows with text but no OZ become notes/Vorbemerkungen of the current title.
4. '1.234' without a comma is read as German thousands (1234) and gets a warning.
5. Bedarfsposition gets in_total=False and Wahlposition gets in_total=True, the same as the XML importer.
6. Only .xlsx/.xlsm are supported. .xls and CSV get a German message.
7. A re-import after a mapping correction creates a new project and keeps the old one.
8. No reviewer is named, so accuracy is not measured. Excel input is outside the reviewed subset.

Milestone 3 covers F1.2: Excel upload with automatic column detection and manual correction of the mapping. Excel files go into the existing common data model (F1.5/F1.6/F1.7) and then through the unchanged rules R01-R10 and findings UI.

Key data fact: the dataset has no Excel sample, so:
- Tests build .xlsx files in code under tmp_path. Nothing binary or NDA-derived is committed.
- For the trial run and a real-data equivalence test, the real X83 files are exported to .xlsx in git-ignored cache/. Importing that Excel must give the same items, hierarchy and rule findings as the XML import.

Design, kept stateless:
- POST /api/excel/preview returns the sheets, the detected header row, the columns with samples and a proposed mapping.
- The browser keeps the File, shows a mapping panel and re-sends the file with the confirmed mapping (form field "mapping", JSON) to POST /api/projects.
- The mapping is stored on Project, so "Spaltenzuordnung korrigieren" re-imports into a new project.

Implementation details for the defaults:
- Numeric cells use Decimal(str(value)).
- An empty cell stays unknown and is never zero.
- Formulas without a cached value become unknown and get a warning.

Tasks: T0 dependencies (openpyxl, defusedxml); T1 schemas (ExcelField, ExcelMapping, ExcelColumn, ExcelPreview, Project/BoQDocument source_format and excel_mapping); T2 xlsx test builders (no binary committed); T3 cell value parsing (German numbers, empty = unknown); T4 header and column detection with HEADER_SYNONYMS; T5 preview_excel (sheets, columns, samples, German errors); T6 parse_excel (titles, items, notes, import log, partial results); T7 real-data equivalence on the four X83 files and 2,000-item runtime test under 5 s; T8 service and API (Excel dispatch, mapping form field, preview endpoint); T9 scripts/make_excel_sample.py and `make excel-sample`; T10 frontend types and API client; T11 frontend mapping panel and upload flow; T12 docs, full test run, trial run, commit.

Requirements: F1.2, F1.5, F1.6, F1.7, F1.8, NFR-Robustness, NFR-Runtime, NFR-Usability, NFR-Data-protection, NFR-Tests

Labels: data/ground_truth.json has evaluation_ready=false and 0 approved labels, so accuracy is not measured.
