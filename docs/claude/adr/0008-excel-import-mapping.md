# 0008: Excel import with automatic column detection and manual mapping (F1.2)

Status: accepted (the user accepted all planner defaults on 2026-11-21, without exemptions)

## Context
F1.2 asks for Excel upload with automatic column detection and manual correction of the mapping. The dataset has **no Excel sample** (no Excel file among the 44 originals, no workbook with 2,000+ items), so column names cannot be verified against real files. Excel content must end up in the common data model (F1.5-F1.7) and run through the unchanged rules R01-R10.

## Decision
**Stateless preview plus re-send.** `POST /api/excel/preview` (file, optional `sheet`, optional `header_row`) returns the sheets, the detected header row, the columns with up to three samples each and a proposed mapping. It stores nothing. The browser keeps the `File`, shows the mapping panel and sends the file again with the confirmed mapping (form field `mapping`, JSON) to `POST /api/projects`. The mapping is stored on `Project.excel_mapping` (and `Project.source_format = excel`), so "Spaltenzuordnung korrigieren" can reopen the panel and re-import. No server session, no temporary upload.

**Hierarchy from the item number (OZ).** A row whose OZ (split on `.`) is a strict prefix of a later row's OZ is a title; its parent is the nearest title with a shorter prefix. Prefix depth 0 is `title`, deeper is `subtitle`. There is no Los. Items belong to the deepest title whose segments are a prefix. A title row with a total in the GP column keeps it as the title total (R04 can compare it with the sum of the items).

**Detection.** Header texts are normalized (case, `. : - _ /`, line breaks and spaces removed) and matched against `HEADER_SYNONYMS` in `backend/app/importers/excel.py`: first exact, then synonym prefixes of length >= 4 (longest synonym first, so "Mengeneinheit (ME)" is the unit and not the quantity). The header row is the row with the most matches among the first 30 rows (earliest on a tie, at least 2 matches). The sheet with the best match is chosen. The synonyms come from the wording of the X83 files and usual German LV sheets, not from a real Excel sample.

Defaults accepted by the user:
1. No real Excel sample: header synonyms are derived from the X83 content. Tests build xlsx in code; the trial run uses X83-derived xlsx in the git-ignored `cache/samples/` (`make excel-sample`).
2. Titel/Untertitel come from dotted OZ prefixes. There is no Los.
3. Rows with text but no OZ become notes (Vorbemerkungen) of the current title, before the first title of the document.
4. `1.234` without a comma is read as German thousands (1234) and reported as a warning in the import log.
5. Bedarfsposition gets `in_total = False`, Wahlposition `in_total = True`, as in the XML importer.
6. Only `.xlsx` and `.xlsm`. `.xls` and CSV get a German message.
7. A re-import after a mapping correction creates a new project and keeps the old one.
8. No reviewer is named, so accuracy is not measured. Excel input is outside the reviewed subset.

Decisions of the developer, with the reason:
- An empty cell is unknown (`None`), never zero; an explicit 0 stays 0. Numeric cells use `Decimal(str(value))`, never binary floats. Text that is no number is listed under "Nicht lesbare Stellen" with its row and the value is not used. English order (`1,234.56`) and malformed groups (`12.34,5`) are rejected instead of guessed.
- A formula without stored value (never opened in Excel) reads as empty. A second read in formula mode detects it and adds one aggregated warning per column; a failure of that check does not stop the import.
- A row without OZ but with quantity or prices (sum row) is skipped with a warning instead of becoming a note.
- Row limit 50,000 per sheet (warning when cut), unzipped size limit 400 MB, stored sheet dimensions are ignored (some exporters write a wrong one and openpyxl would drop columns).
- Every damaged workbook becomes an `ImportError_` with a German message; one failing row is recorded and the rest is imported.
- Shared helpers moved out of `gaeb_xml.py`: `importers/common.py` (`single_line`, `shorten`, `unique_id`, `build_import_log`) and `importers/numbers.py` (`parse_decimal`). XML behaviour is unchanged.

## Consequences
- Excel files give the same items, hierarchy, notes and rule findings as the XML import: verified on all four real X83 files by exporting them to xlsx in memory (`backend/tests/test_excel_import.py`). Documented exclusions: `Item.lump_sum` has no Excel column (only R10 reads it and R10 needs a fully priced BoQ), `source_*` points to sheet and row, and an Excel cell holds at most 32,767 characters (one item of the SAS file has a Langtext of 193,264 characters).
- Contingency items from Excel are always outside the total; an XML `WithTotal` contingency item (in the total) cannot be expressed in the Positionsart text.
- Synonyms are guesses until a real Excel LV is available; wrong detection is caught by the mapping panel. New synonyms are one line in `HEADER_SYNONYMS`.
- Excel OZ cells formatted as numbers lose trailing zeros (`01.10` becomes `1.1`); the OZ column should be text. Documented in the README.
