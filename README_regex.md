# Regular expressions used

Every regular expression in the current code (as of commit `dce807a`, Milestones 1 to 3), with its
file, what it is for, and examples checked against the pattern.

Most matching does **not** use regular expressions. The main cases:

- **GAEB element names:** the parser compares the local name of each element (`etree.QName(tag).localname`
  in `backend/app/importers/gaeb_xml.py`). That is why it works with both namespaces in the dataset
  (`DA83/3.2` and `200407`).
- **Units (R02, R06, R08, R09):** a lookup table (`UNIT_ALIASES`), compared case-insensitively, maps each
  spelling to one canonical unit (`m2`, `qm`, `m²` -> `m²`; `Std`, `Std.`, `h` -> `h`).
- **Excel currency suffixes:** `€` and `EUR` are removed with `str.endswith`, not a regex
  (`_clean_number_text` in `backend/app/importers/excel.py`).
- **Text similarity (R07, R08, R09):** `difflib.SequenceMatcher`, not a regex.

## Backend application code

### 1. Whitespace collapse: `\s+`

- **Files:**
  - `backend/app/importers/gaeb_xml.py:39` (`_WHITESPACE`)
  - `backend/app/rules/similarity.py:33` (`_WHITESPACE`, used in `normalize_text`)
- **Used for:**
  - GAEB import: turning the HTML-like long text (`DetailTxt/Text`) into plain text. Every run of spaces,
    tabs and newlines inside a text node becomes one space. Real line breaks come from `<p>` and `<br>`
    elements, not from whitespace in the XML.
  - Rules: `normalize_text` case-folds a text and collapses whitespace before comparing. Used by R05
    (long-text length), R06 (unit fit keywords), R07 (duplicates) and R08/R09 (comparable items).
- **Example:** `"a \n\t b"` -> `"a b"`

### 2. Plain decimal number: `^[+-]?\d+(?:[.,]\d+)?$`

- **File:** `backend/app/importers/numbers.py:6` (`PLAIN_NUMBER`, used in `parse_decimal`)
- **Used for:** the last check before a value becomes a `Decimal`. Shared by both importers:
  - GAEB XML: quantity (`Qty`), unit price (`UP`) and total (`IT`).
  - Excel: Menge, EP and GP cells given as text, after thousands separators were removed (see 3 and 4).
  A comma decimal separator is replaced with a point afterwards.
- **Matches:** `1.000`, `28`, `-1`, `12,5`
- **Rejects:** `1e3`, `NaN`, `Inf`, `.5`, `1.234,56`
- **Why so strict:** Python's `Decimal` would otherwise accept exponents, `NaN` and `Infinity`.
  A rejected value is stored as unknown (`None`) and listed as unreadable in the import log, never as 0.

### 3. Excel: German thousands separator only: `^-?[1-9]\d{0,2}(?:\.\d{3})+$`

- **File:** `backend/app/importers/excel.py:50` (`_THOUSANDS_ONLY`, used in `cell_decimal`)
- **Used for:** a text cell that contains points but no comma. If it matches, the points are read as
  thousands separators and removed, and the value is marked **ambiguous** (`mehrdeutig`) in the import
  log, because `1.000` could also mean one with three decimals.
- **Matches:** `1.000`, `1.234`, `12.345.678`, `-1.000`
- **Does not match (left to pattern 2, point = decimal point):** `1.5`, `0.123`, `1.0000`

### 4. Excel: thousands separator plus decimal comma: `^-?[1-9]\d{0,2}(?:\.\d{3})+,\d+$`

- **File:** `backend/app/importers/excel.py:51` (`_THOUSANDS_AND_DECIMAL`, used in `cell_decimal`)
- **Used for:** a text cell that contains both a point and a comma. Only the German format
  (point = thousands, comma = decimal) is accepted; the points are removed. Anything else with both
  characters is rejected as invalid (`ungültig`), never guessed.
- **Matches:** `1.234,56`, `-12.345,6`, `1.234.567,00`
- **Rejects:** `1,234.56` (English format), `12.34,5`, `1.234,`

### 5. Item number with a trailing counter: `^(?P<prefix>.*?)(?P<number>\d+)$`

- **File:** `backend/app/rules/r03.py:8` (`TERMINAL_NUMBER`)
- **Used for:** R03 (duplicate item numbers and numbering gaps). Splits an Ordnungszahl (OZ) into
  the part before the last group of digits and that last group. R03 then works out the usual step
  per Titel from these numbers (most common difference, the smaller one on a tie).
  The same split rebuilds a missing OZ in the original style, with the same prefix and zero padding,
  for the finding text.
- **Examples:**

  | OZ | prefix | number |
  |---|---|---|
  | `01.0001` | `01.` | `0001` |
  | `01.01.1` | `01.01.` | `1` |
  | `1.1.10` | `1.1.` | `10` |
  | `0010` | (empty) | `0010` |
  | `01.A` | no match, item skipped by the gap check | |

### 6. Numbers inside a text: `\d+(?:[.,]\d+)?`

- **File:** `backend/app/rules/similarity.py:34` (`_NUMBER`, used in `number_signature`)
- **Used for:** R07, R08 and R09. Before comparing texts pair by pair, items are put into buckets by the
  sorted set of numbers in their Kurztext and Langtext. Items with different numbers (`DN 100` vs.
  `DN 150`) are never compared, which keeps the comparison fast and avoids treating different sizes
  as duplicates.
- **Example:** `"Rohr DN 100 PN 16, 2,5 m"` -> `("100", "16", "2,5")` (sorted as strings)

## Scripts

### 7. Fixed-width integer field: `[+-]?\d+` (with `re.fullmatch`)

- **File:** `scripts/extract_price_catalogue.py:31` (`fixed_number`)
- **Used for:** reading numeric fixed-width fields of the GAEB 1990 (`Dxx`) records, for example the
  total price, when building `data/derived/price_catalogue/`. A blank or malformed field raises an
  error instead of becoming 0.
- **Matches:** `000012345`, `+42`, `-7`
- **Rejects:** empty, `12.5`, `1 2`

### 8. Runs of the same character: `(.)\1*` (with `re.finditer`)

- **File:** `scripts/extract_price_catalogue.py:63` (`oz_parts`)
- **Used for:** splitting the 9-character OZ of a GAEB 1990 record by its OZ mask. Each run of equal
  mask characters is one level of the OZ; its width tells how many characters of the raw OZ belong to it.
- **Example:** mask `11222333 ` -> runs `11`, `222`, `333`, ` ` (widths 2, 3, 3, 1)

## Frontend application code

### 9. Excel file name: `/\.(xlsx|xlsm)$/i`

- **File:** `frontend/src/api.ts:16` (`isExcelFile`)
- **Used for:** deciding after file selection whether to open the Excel column mapping first (Excel)
  or upload directly (GAEB XML). Case-insensitive.
- **Matches:** `lv.xlsx`, `LV.XLSM`
- **Does not match:** `lv.xls`, `lv.x83`, `lv.xlsx.bak`

### 10. Whole number: `/^\d+$/`

- **Files:**
  - `frontend/src/format.ts:40` (`formatExchangePhase`): the label at the top of the import log. A plain
    number from `Award/DP` gets an `X` in front. `83` -> `GAEB DA XML · X83`; `DA83` stays `GAEB DA XML · DA83`.
  - `frontend/src/components/ExcelMappingPanel.tsx:32` (`parseHeaderRow`): the header row typed by the
    user in the Excel mapping. Only digits are accepted (`3`, ` 12 `); `1.5`, `-1`, `1e2`, empty give
    no value. `0` passes the pattern but is rejected by the `>= 1` check after it.

## Tests

| File | Pattern | Purpose |
|---|---|---|
| `backend/tests/test_excel_import.py:459` | `rb'<dimension ref="[^"]*"/>'` (`re.subn`) | Rewrites the sheet's stored size to `A1` in a test workbook, to check that column detection does not trust a wrong `<dimension>` |
| `backend/tests/test_excel_import.py:428` | `r"keine lesbare Excel-Datei \(\.xlsx\)"` (`pytest.raises(match=...)`) | Error message for a file that is not a readable workbook |
| `backend/tests/test_excel_import.py:388`, `:426`, `:435`, `:441`, `:707`, `:714`, `:716`, `:735`; `backend/tests/test_rules_r05_r10.py:211`, `:218` | plain German message fragments, e.g. `"ist leer"`, `"zu groß"`, `"Spalte ZZ"`, `"R06"` (`pytest.raises(match=...)`) | Expected error messages. `match` is a regex search, but these fragments contain no special characters, so they act as plain substring checks |
| `frontend/src/__tests__/App.test.tsx:92` | `/Vorbemerkungen zum Leistungsverzeichnis \(1\)/` | Import log shows one document-level Vorbemerkung |
| `frontend/src/__tests__/App.test.tsx:97`, `:110` | `/^Leistungsverzeichnis/` | Finds the tab button whose label starts with "Leistungsverzeichnis" |
| `frontend/src/__tests__/App.test.tsx:100` | `/Aushub/` | Finds a Titel/item button in the LV tree |
| `frontend/src/__tests__/App.test.tsx:246` | `/Milestone 1/` | No development label is visible in the UI |
| `frontend/src/__tests__/App.test.tsx:351` | `/^GAEB DA XML · /` | The GAEB format label is not shown (Excel import case) |
| `frontend/src/__tests__/ExcelMappingPanel.test.tsx:94` | `/Ordnungszahl \(OZ\) und Kurztext müssen zugeordnet sein/` | Mapping error when OZ or Kurztext is not assigned |
| `frontend/src/__tests__/ExcelMappingPanel.test.tsx:176` | `/Wird importiert/` | Import button is disabled while uploading |
| `frontend/src/__tests__/FindingsPanel.test.tsx:28` | `/Begruendung (f\d)/` | Reads the finding ID from each card to check order and filtering |

## Not using regular expressions any more

- `.claude/workflows/milestone.js`: the `touchesApp()` path pattern listed in the Milestone 1 version of
  this file is no longer in the workflow.
