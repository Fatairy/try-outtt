# ADR 0012: F1.3 PDF import (rule-based, marked "unsicher")

Status: accepted decisions; implementation on hold on `codex/pdf-upload-wip` at the user's request, not merged into `main`. The user explicitly asked for PDF reading to be added to milestones 1-3 and delegated every other decision ("conservative defaults, do not stop for questions"). Each open question below was resolved with the default the plan proposed.

## Context
CLAUDE.md lists PDF import under work-order step 7 (after risk report and what-if). **This package is a deliberate deviation from that order:** the user asked for PDF reading now, on top of the committed milestones 1-3 (and the F1.4 GAEB 90 import). Nothing in steps 4-7 was started; the package only adds F1.3 and the shared model fields it needs.

F1.3 (Should) asks for PDF upload with a text layer, structured into the common data model and visibly marked as uncertain. The requirements text says the structuring is done by a language model. The language-model infrastructure (JSON schema validation, retry, literal-quote check, cache) belongs to milestone 4 and does not exist yet.

The dataset has 34 PDFs, all with a text layer (836 pages, `docs/pdf_docx_audit.md`). Six of them are the same bill of quantities as a GAEB file of the dataset, which makes the reader testable against a reference.

## Decision
- **Deterministic, rule-based reader (pdfplumber), no language model.** pdfplumber is the library CLAUDE.md names. `backend/app/importers/pdf_text.py` extracts numbered lines, `backend/app/importers/pdf.py` recognises the structure. Calculation is code only; the total is summed by `build_import_log`.
- **LLM extension point, not implemented.** `PdfStructuringFallback` (a `Protocol`) names the place where milestone 4 may let a model structure the blocks the rules cannot assign, with the literal-quote check. `parse_pdf(..., fallback=...)` raises `NotImplementedError` for a non-`None` value instead of silently ignoring it; there is no placeholder output. F1.3 "structuring by the language model" is therefore only met in its interim, rule-based form.
- **Everything from a PDF is "unsicher".** `ImportLog.uncertain` is true and the first import warning says so (exact text in `pdf.py`, `UNCERTAIN_WARNING`); `Finding.uncertain` is true for every rule finding of such an import (`service.py`); the UI shows the source "PDF (unsicher)", a badge in the import log and a badge on every finding card. `Finding.confidence` is not touched: no invented numbers.
- **Upload.** `.pdf` (any case) is accepted by the API and the UI; the Excel mapping preview still rejects it. Scans without text layer, encrypted and damaged PDFs and files that are no PDF give a German 422 (`ImportError_`), never a crash. A single page that cannot be read is listed with its page number and the other pages stay.

### Layouts
Verified against the dataset files, not assumed:

| Layout | Shape | Seen in |
| --- | --- | --- |
| A | OZ line carries the Kurztext, Langtext follows, a closing line `35 m3 .... ....` / `1 psch .... ....` ends the item | LV-Ausdruck, Leistungsverzeichnis, LV-Schachtbauwerk, LV_xx with absolute OZ |
| A-bare | closing line without price columns, exactly three decimals: `1.140,000 m3` | Leistungsverzeichnis_leer |
| A-glued | quantity glued to the unit, labelled blanks: `1psch GP ....`, `200St EP.... GP ....` | HEM2301-2 |
| A-priced | `1,000 St 26.000,000 26.000,00` (three-decimal EP) | Abgabe LV |
| B | one combined line `2.1.60 550,000 m³ 28,50 15.675,00`, Kurztext on the next lines, headings `Bereich 2. ...` / `Abschnitt 2.1. ...` | Angebot AN24-0305 |
| C | relative OZ (`.2`, `1.2 .. 18`), kerned glyphs, Nur-EP lines | LV_13, LV_14a/b/c |

Layout C is **not supported**. Its lines are listed under "Nicht lesbare Stellen" with page and line. If relative-OZ lines outnumber the recognised items the whole file is refused with a German message ("überwiegend relative Ordnungszahlen"): in LV_14a/b/c what remained were numbered enumerations inside the text, not items, and showing them would feed wrong items to the rules.

### How the structure is recognised (and what was learned from the real files)
A first version that took every line starting with a number for an OZ gave wrong items on real files: Langtext lines such as `28 Wochen`, `40 cm bis 70 cm`, `1.4301 mit ...` split items (5-15 % of the items in four of the six paired files), and contract clauses (`3.2 Für das Angebot ...`) with the same numbers as titles named the titles. The reader therefore decides from the numbering of the whole document (`_plan_roles` in `pdf.py`):

1. **Item depth** is learned from the lines that really end in a quantity line (the deepest plain OZ since the previous quantity line) and from combined lines; a depth counts if it has at least 25 % of the dominant depth.
2. **Item chain.** Plain OZ lines of an item depth must form an ascending numbering. The chain maximises kept lines minus 3 per break of the order (`_best_chain`): one stray number inside a text would cost a break and is dropped, a section whose numbering restarts keeps its lines. Combined lines always stay. On a tie the later line wins (contract clauses come first).
3. **Headings** (titles) count only if the headings between a closed item and the next item form a chain of prefixes ending at that next item's number, and only after the previous item's closing quantity line (what lies between an item's OZ line and its quantity line is the item's text, even if a number in it is a prefix of the next OZ). Contract clauses and table-of-contents entries stay text.
4. A heading repeated within the first lines of a page (running title header) is dropped wherever it falls, also inside the text of an item that continues from the previous page.
5. A title node is created for every candidate OZ that is a strict prefix of at least one item OZ; its name comes from the last heading with text under it, else the last heading (a table-of-contents entry never wins). Depth 1 is a Titel, a node with a parent is an Untertitel (decided by the parent, as in the Excel importer, so a missing level cannot leave a Untertitel without a parent).
6. Text that is no item or title (clauses, free text between a closed item and the next OZ) becomes a Vorbemerkung of the innermost title before it, or of the document (F1.6); free text is never guessed into the next item. An OZ-shaped block that is no title and has no quantity gets the warning "Abschnitt ohne Menge/Einheit, nicht als Position übernommen." with page and line when it comes after the first item.
7. Items without a title give one counted warning; a repeated OZ gets the id `pdf-<oz>#2` and a warning (same convention as the other importers).

### Page furniture
Dropped always: `Übertrag ...`, `Seite n von m`, `Gesamtsumme/Zwischensumme/Summe ...`, `MWSt ...`, `Alle Einzelbeträge Netto`, and column headings (at least three of Menge / Einheit / Preis / Gesamt, also kerned `M enge E inheitspreis`; only short lines without digits and without a final period, so a Langtext sentence about the Einheitspreis is not dropped). Running headers and footers are lines whose digit-masked, blank-less text repeats at the **same position** (first 6 / last 3 lines) on at least 50 % of the text pages and at least 3 pages. Two refinements to the plan text, both found with tests: the **position** is part of the key (a short page has every line in the first 6, so identical-looking quantity lines would otherwise be removed), and lines that look like OZ or quantity lines are **protected** by the caller (`protect=looks_like_boq_line`).

### Smaller rules
- **Nur Einh.-Pr. / Nur Einheitspreis** (also kerned): `total_price` is unknown and `in_total` is false; the item type stays `normal` unless an explicit `*** Wahlposition` / `Alternativposition` (alternative) or `Bedarfsposition` / `Eventualposition` (contingency) marker stands at the start of one of the item's own lines.
- **Numeric review hardening.** German prices may omit thousands grouping (`1250,00`); signed quantities are preserved in closing, bare and combined lines, so negative quantities reach R01. Five synthetic API regressions cover these cases.
- **Blank price columns are unknown, never 0.** `parse_de_amount` (shared with the Excel importer, `importers/numbers.py`) returns `None` for placeholders; total status is `unpriced` / `partial` / `priced` as for the other formats.
- **Units are kept as printed** (`m3`, `m³`, `Stk.`, `to`); only the tests normalise.
- **The combined line needs a dotted OZ.** `4 8,000 m2 ....` is a quantity with a digit split by kerning (joined again by `classify_quantity_line`), not an item `4` with quantity 8. A flat-numbered layout B (`1 3,000 St 5,00 15,00`) is therefore not recognised; no dataset file has it.
- **Kerned digits and stray dots** in quantity lines (`7 0,000 m . ........ . ........`) are repaired only if the line is no quantity line as printed.
- **pdfminer logs the page content at DEBUG level.** `pdf_text.py` pins the `pdfminer` logger to WARNING so BoQ text can never reach a log (found by `test_extraction_logs_counts_only_never_text`). Only counts are logged.
- **Source tracing.** Items and nodes carry `source_page`, `source_line` and `source_quote` (the literal line), so the existing jump-to-item highlight works; the BoQ view shows "Seite N".
- **Item ids** are `pdf-<oz>`, node ids `pdf-t-<oz>`.

### Schema (additive, old stored projects load through the defaults)
`source_format` gains `'pdf'` (Project, BoQDocument), `BoQNode.source_page`, `Item.source_page`, `ImportIssue.page`, `ImportLog.uncertain`, `Finding.uncertain` (the last is outside the CLAUDE.md finding schema; see open questions).

## Results (counts only; produced by `make pdf-survey`)
The numbers are the reader's agreement with the GAEB file of the same bill of quantities, **not defect labels** and not an accuracy measurement of the checks.

### Agreement with the six paired GAEB files
OZ keys are compared without leading zeros (`app/oz.py`), in document order. "Einheit gleich" uses a test-only normaliser (case, ³/², trailing dot); the remaining unit differences are spellings the PDF prints differently from the GAEB file (`t` / `to`, `Jahr` / `Jahre`), not parser errors.

| PDF | GAEB-Datei desselben LV | Positionen PDF | Positionen Quelle | OZ gleich | gleiche Reihenfolge | Menge gleich | Einheit gleich | Preis gleich | Summe |
| --- | --- | ---: | ---: | ---: | --- | ---: | ---: | --- | --- |
| LV-Ausdruck-[PROJEKT_004].pdf | GAEB-[PROJEKT_004].X83 | 50 | 50 | 50 | ja | 50 | 50 | - | - |
| Angebot AN24-0305.pdf | Angebot AN24-0305.D84 | 274 | 274 | 274 | ja | 274 | 274 | 274/274 | gleich |
| Leistungsverzeichnis.pdf | Angebot AN24-0305.D84 | 274 | 274 | 274 | ja | 274 | 266 | PDF o.Pr. | - |
| HEM2301-2_Gesamt-LV.pdf | 8209.003_Leistungsverzeichnis_leer.X83 | 159 | 159 | 159 | ja | 159 | 158 | - | - |
| Leistungsverzeichnis_leer.pdf | [NUMMER_001]_leer.X83 | 248 | 248 | 248 | ja | 248 | 248 | - | - |
| Abgabe LV.pdf | [NUMMER_001]_leer.X83 | 248 | 248 | 248 | ja | 248 | 248 | - | - |

`Leistungsverzeichnis.pdf` is the unpriced printout of the same bill as the priced Angebot D84, so its prices are not compared. The priced `Abgabe LV.pdf` is compared with an unpriced X83; its prices are read from the PDF (tested to cover at least 95 % of its items). The regression floors in `test_pdf_real.py` are these values (units 0.97 / 0.99 where the spelling differs, everything else 1.0). The two exact tests (LV-Ausdruck vs X83, Angebot vs D84 including equality of the source-derived total) assert full equality.

### Survey of all 34 PDFs
Status rule (from the plan): "unterstützt" if items > 0 and unreadable lines are at most 5 % of items + unreadable lines, "teilweise" if items > 0, otherwise "nicht unterstützt" (German refusal).

| PDF | Seiten | Positionen | Titel | nicht lesbar | davon relative OZ | Warnungen | Sekunden | Status |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Abgabe LV.pdf | 91 | 248 | 30 | 0 | 0 | 2 | 4.3 | unterstützt |
| Angebot AN24-0305.pdf | 27 | 274 | 21 | 0 | 0 | 1 | 0.4 | unterstützt |
| HEM2301-2_Gesamt-LV.pdf | 136 | 159 | 28 | 0 | 0 | 1 | 6.7 | unterstützt |
| LV-Ausdruck-[PROJEKT_004].pdf | 22 | 50 | 4 | 0 | 0 | 1 | 0.9 | unterstützt |
| LV-Schachtbauwerk.pdf | 14 | 28 | 2 | 1 | 0 | 1 | 0.4 | unterstützt |
| LV_00_Roh_und_Erdauarbeiten.pdf | 68 | 263 | 26 | 3 | 0 | 4 | 5.5 | unterstützt |
| LV_01_Fertigteiltreppen.pdf | 3 | 6 | 2 | 0 | 0 | 1 | 0.2 | unterstützt |
| LV_02_PVC_Fussbodenbelag.pdf | 10 | 11 | 0 | 0 | 0 | 2 | 0.7 | unterstützt |
| LV_03_Malerarbeiten.pdf | 17 | 39 | 5 | 0 | 0 | 1 | 1.3 | unterstützt |
| LV_04_Porenbetonfassade.pdf | 5 | 20 | 2 | 0 | 0 | 1 | 0.4 | unterstützt |
| LV_05_[FIRMA_096].pdf | 1 | 1 | 2 | 0 | 0 | 1 | 0.1 | unterstützt |
| LV_06_Kautschukboden.pdf | 5 | 11 | 2 | 0 | 0 | 1 | 0.4 | unterstützt |
| LV_07_Teppichboden.pdf | 5 | 10 | 2 | 0 | 0 | 1 | 0.3 | unterstützt |
| LV_08_Fliesen_und_Natursteinarbeiten.pdf | 14 | 43 | 5 | 1 | 0 | 1 | 1.0 | unterstützt |
| LV_09_Porenbetondach.pdf | 4 | 14 | 2 | 1 | 0 | 1 | 0.3 | teilweise |
| LV_10_Stahlbetonfertigeile_Stuetzen_Binder.pdf | 6 | 15 | 2 | 0 | 0 | 1 | 0.5 | unterstützt |
| LV_11_Stahlbetonfertigeile_Sandwichsockel.pdf | 4 | 9 | 2 | 0 | 0 | 1 | 0.4 | unterstützt |
| LV_12_Dachabdichtung.pdf | 11 | 33 | 5 | 0 | 0 | 1 | 0.9 | unterstützt |
| LV_13_ELT.pdf | 58 | 135 | 15 | 56 | 56 | 1 | 4.6 | teilweise |
| LV_14_Sanitaeranlage.pdf | 62 | 168 | 13 | 0 | 0 | 1 | 4.7 | unterstützt |
| LV_14a_Betonkernaktivierung.pdf | 16 | 0 | 0 | 0 | 0 | 0 | 1.2 | nicht unterstützt |
| LV_14b_Dachentwaesserung.pdf | 14 | 0 | 0 | 0 | 0 | 0 | 1.0 | nicht unterstützt |
| LV_14c_Industriebodenheizung.pdf | 7 | 0 | 0 | 0 | 0 | 0 | 0.5 | nicht unterstützt |
| LV_15_Abdichtung_Aussenwaende.pdf | 2 | 2 | 2 | 0 | 0 | 1 | 0.1 | unterstützt |
| LV_15a_Abdichtung_Bodenplatte_Buero.pdf | 2 | 3 | 2 | 0 | 0 | 1 | 0.1 | unterstützt |
| LV_17_Trockenbau.pdf | 16 | 56 | 4 | 0 | 0 | 1 | 1.3 | unterstützt |
| LV_18_Estrich.pdf | 14 | 38 | 7 | 0 | 0 | 1 | 1.0 | unterstützt |
| LV_19_Sektionaltore_Stahltueren.pdf | 8 | 11 | 5 | 0 | 0 | 1 | 0.8 | unterstützt |
| LV_20_Bodenbelagsarbeiten.pdf | 13 | 19 | 5 | 0 | 0 | 1 | 1.0 | unterstützt |
| LV_21_Natursteinarbeiten.pdf | 11 | 30 | 3 | 0 | 0 | 1 | 1.0 | unterstützt |
| LV_22_Schreinerarbeiten.pdf | 16 | 11 | 1 | 0 | 0 | 2 | 1.2 | unterstützt |
| LV_23_Sanitaertrennwaende.pdf | 5 | 8 | 2 | 0 | 0 | 1 | 0.4 | unterstützt |
| Leistungsverzeichnis.pdf | 71 | 274 | 21 | 0 | 0 | 1 | 2.2 | unterstützt |
| Leistungsverzeichnis_leer.pdf | 78 | 248 | 30 | 0 | 0 | 2 | 3.7 | unterstützt |

Honest reading of the survey:
- Only the six paired files have a reference. For the other 28 files "unterstützt" means "the plan's status rule holds", not "the item count is verified". Items per page hint at more doubt: `LV_22_Schreinerarbeiten` (11 items on 16 pages) and `LV_05` (1 item on 1 page) look like technical specifications or cover letters rather than item lists, and nobody has checked the other small files against the original.
- `LV_13_ELT` is partial: 135 items recognised, 56 relative-OZ lines unreadable. `LV_09` has one quantity line without a recognisable position.
- `LV_14a/b/c` are refused (layout C, nearly no absolute OZ).
- Runtime is dominated by pdfplumber's text extraction. The 136-page `HEM2301-2_Gesamt-LV.pdf` took **6.8 s through the API** (parse 6,781 ms, rules 13 ms, 159 items, 6 findings), measured in `test_the_136_page_hem_pdf_imports_through_the_api_in_time`; the test limit is 15 s.

### Label status
`data/ground_truth.json`: `evaluation_ready=false`, 0 approved labels, 91 selected items. PDF items are outside the 91-item subset, so they are outside measurable coverage. Defect accuracy is **not measured** ("Genauigkeit nicht gemessen: keine freigegebenen Labels"); `make evaluate` still says so.

## Open questions and the defaults used
1. F1.3 says "structuring by the language model". Default: the rule-based reader is accepted as the interim F1.3, the model fallback is milestone 4.
2. Is a `Nur Einh.-Pr.` item a Bedarfsposition, a Wahlposition or just a unit-price-only item? Default: total unknown, not in the total, type `normal` unless an explicit marker is printed. A construction-side answer would settle it.
3. Is support for layout C (relative OZ, LV_13 / LV_14a-c and the other kerned AVA printouts) needed before the demo? Default: no; refused or partial with page numbers.
4. Free text between a closed item and the next OZ: attached to the innermost title (or the document), never to the next item.
5. Is 7-10 s acceptable for the 136-page PDF ("a few seconds")? Default: yes, the limit is 15 s with the measured value recorded; a faster engine (pypdfium2) was not used because CLAUDE.md names pdfplumber.
6. Marking findings as uncertain needs a field outside the CLAUDE.md finding schema. Default: `Finding.uncertain` (additive, default false) plus `ImportLog.uncertain`.
7. Units are shown as printed; only the tests normalise.
8. A layout-B printout (Angebot) shows the Kurztext only: 203 of the 274 items of `Angebot AN24-0305.pdf` have no Langtext, so R05 reports "Der Langtext fehlt" 250 times for this file (all marked unsicher). A PDF cannot tell a printout that omits the Langtext from a bill that has none, and the plan fixes `missing_fields=[]` for PDF, so the findings are shown. The alternative would be to treat the Langtext as not transmitted when no item of the PDF has one (as for a D84, with the German "nicht ausgeführt" warning). Decision for the reviewer; no change made.

## Consequences
- A PDF import can be wrong in ways a GAEB import cannot (wrong item boundaries, merged texts). The marking in the log, the project strip and every finding card, the first import warning and the page numbers on every item are how the estimator is told to compare with the original.
- Rules R01-R10 run unchanged on PDF items; their findings are marked uncertain. A PDF item always has a quantity and a unit (it is only created from a closing quantity line), so R01 can flag a printed zero or negative quantity; a missing quantity cannot be recovered as an item.
- There is no cap on the number of "Nicht lesbare Stellen" entries; a mostly layout-C file is refused before that matters, a partial one lists every line.
- Nothing in the dataset is modified; the tests that read it skip cleanly without it, and no BoQ text is printed by the tests, the survey script or the logs.
