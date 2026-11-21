# 0008: GAEB 90 import (D83, D84, D86) and findings-list hardening

Status: accepted (the user delegated every decision; each open question below was resolved with the default the plan proposed). Numbering note: the file name `0008-gaeb90-import.md` was fixed by the work-package plan and shares the number 0008 with [0008-excel-import-mapping.md](0008-excel-import-mapping.md); the next free number would be 0011.

## Context
Requirement F1.4 (Could, requirements milestone 1) asks for the older GAEB 90 files. The dataset has five of them: one D83 (tender, unpriced), two D84 (bid) and two D86 (award). They are also the first real priced data, which gives R09, R10 and the value share of findings real input, and 41 items of the evaluation subset (titles 7 and 8 of the D86 named in `data/evaluation/subset_manifest.json`) live in a D86 that was "nicht einlesbar". The gap-closure review also left four hardening items: an XML damage message that claimed truncation for mid-file damage, findings on a possibly cut-off last item, the draft comment surviving "Zurücksetzen", and a findings list that cannot show thousands of cards (the synthetic 2,000-item file gave about 16,600 R07 findings).

## Source of the layout
"Das Freie GAEB Buch" V3.9.1, record table on pp. 14-16, and checks of every offset against the five supplied files (not assumed from memory). The GAEB 2000 format (`.p8x`) has no sample in the dataset and is not supported.

All five files have 80-character records with CRLF line endings; the record number (SATZNR, columns 75-80, `line[74:80]`) equals the physical line number. Offsets are 0-based line indices.

| Record | Content and fields used |
| --- | --- |
| `00` | header: phase `[10:12]`, OZ mask `[62:71]` (here `1122PPPPI`), edition `[71:73]` = `90`. Searched, not assumed first: in the StBALV files the T block (lines 1-275) comes before the header |
| `01`-`04`, `06`, `07`, `30`, `41`, `42` | not modelled, ignored (they do not end an item text) |
| `08` | currency `[2:8]`; anything other than EUR/EURO (any case) gives a warning, no conversion |
| `10` / `33` | Los begin / end: number `[2:4]`, name `[4:74]` (per the GAEB book; no dataset file has it) |
| `11` / `31` | group begin / end: raw OZ `[2:11]`, fallback name `[16:74]` |
| `12` | group name `[2:74]` (joined, space-separated) |
| `20` | start of a note text; the following `25`/`26` lines go to the innermost open group, else to the document |
| `21` | item: raw OZ `[2:11]`, POSART1 `[11]` (A = Wahlposition, N/G = normal), POSART2 `[12]` (E = Bedarfsposition without Gesamtbetrag, M = with, N = as POSART1), quantity `[23:34]` with 3 decimals, unit `[34:38]`. `[13]` and `[20]` (a third flag, `B`/`W`) are not documented in the public source and are ignored |
| `23` | price of the most recent item with the same raw OZ: EP sign `[11]`, ten cent digits `[12:22]`, tenth-cent digit `[22]`, GP sign `[23]`, GP cents `[24:36]`, quantity `[37:48]` (used only if the item has none) |
| `24` | sub-description; its `25`/`26` texts are appended to the item Langtext after a blank line |
| `25` / `26` | Kurztext `[2:72]` (joined with single blanks); Langtext `[5:60]` (`[2:5]` is a supplement marker such as `01B`, ignored) |
| `28` | text complement, keeps the active item |
| `32` | group sum: sign `[11]`, cents `[12:24]` (equals the item sums for every group of all files) |
| `T0`/`T1`/`T9` | contract text (the book calls it "Vertragliche Regelungen"); all `T1` lines become one document Vorbemerkung |
| `99` | total `[2:14]` (compared only if non-zero) and item count `[69:74]`; a mismatch is a warning, a missing `99` means the file was cut off |

The OZ mask must match `^[1-9]*P+I?$` (digit runs are hierarchy levels, P the position, I an index); numeric segments lose leading zeros: `' 8 1   1 '` gives `8.1.1`, `'01010001 '` gives `1.1.1`.

## Encoding
cp850 or cp1252, chosen by decoding with each and counting German letters (äöüÄÖÜß); the higher count wins, a tie goes to cp850. Verified scores (cp850 / cp1252): D83 1585/11, bid D84 0/346, StBALV D84 165/0, StBALV D86 2633/1, LV24069 D86 1611/12. Only the bid D84 is cp1252.

## Decision
- **One fixed-width reader.** The primitives (`fixed_number`, `unit_price`, `total_price`, `oz_parts`) moved from `scripts/extract_price_catalogue.py` to `backend/app/importers/gaeb90.py`; the script imports them (`sys.path` pattern of `scripts/evaluate.py`) and finds the dataset in the repository-relative locations. Its price catalogue and safe summary are byte-identical before and after.
- **Mask levels are Titel and Untertitel**, as in the XML importer. A Los node is created only from record 10. The same-stem X83 declares both levels as `Titel`/`Bereich`; D83 and X83 agree on the OZ keys, quantities and units of all 159 items. (Construction-side open question: the GAEB book says "zwei Stellen für das Los, zwei für den Titel", the XML says Titel.)
- **Items belong to a group by OZ prefix**, then by the group that was open when the item was read, then by the first `32` after it. The StBALV files contain one item with a free-form OZ (letters), which only the open group resolves; without this its group sum (R04) would differ.
- **Duplicate `21` for one raw OZ creates a second item** (id `…#2`) so that R03 can report it.
- **D84 does not carry every field.** Phase 84 counts Kurztext and Langtext as not transmitted; a file without `21` records also lacks quantity and unit. `BoQDocument.missing_fields` records this. Rules declare the fields they need (`register_rule(check_id, requires=...)`: R01 quantity, R02 unit, R05 long text, R06 unit and short text, R07 both texts, R08 quantity and short text, R09 short text, R10 quantity and unit; R03 and R04 need nothing) and `run_rules` skips a rule when a required field is missing and reports it. The service adds one German warning per document, asking for the matching D83/D86. Without this the prototype gave about 250 findings each for R01, R02 and R05 on the price-only D84: artefacts of a missing field, not defects. XML and Excel documents have empty `missing_fields`, so their behaviour is unchanged. X84 (XML) is not covered (documented limitation, unchanged). A D84 is not joined with its D86.
- **Title 8 of `[ORT_024] LV24069.D86`** (38 items with quantity 0, no unit, GP 0 and no Langtext but an EP) is reported as the rules find it; there is no suppression. Whether these are unit-rate-only items is a question for the reviewers (labels), not for the importer.
- **Damaged files.** A line that is not 80 characters long, or whose record number is unreadable, is skipped with its line number; a gap in the record numbers gives one warning; a malformed number in a `21`/`23` stays unknown (never 0) and marks the item; no `99` means "vermutlich abgeschnitten", names the last item and marks it; unknown record kinds give one summary warning with kinds and counts only. Fatal (German `ImportError_`): empty file, XML content under a `.d8x` extension, no header `00`, an invalid OZ mask, no readable `21`/`23`. No exception other than `ImportError_` escapes `parse_gaeb90`.
- **Possibly incomplete items are marked, not suppressed.** `Item.possibly_incomplete` is set for the item at the damage (the last item for a truncated file, the item at or before the error line for mid-file damage in XML). `run_rules` appends " Hinweis: Position möglicherweise unvollständig eingelesen (Datei beschädigt)." to the reasoning of every finding on such an item and keeps the finding id, so reviews stay stable and the evaluation shares the behaviour. The explorer shows a badge "möglicherweise unvollständig". No schema change on `Finding`.
- **XML damage message.** Truncation is only claimed when the error line is at or after the last parsed item (then that OZ is named). Damage before the last item says the file is damaged from line N and that parts from there may be missing; without line references (single-line files) only "beschädigt" is said and no OZ is named.
- **R07 reports one finding per cluster.** Texts at least `DUPLICATE_RATIO` similar (within a number-signature bucket) are joined (union-find over the candidate pairs); a cluster with more than one unit is medium, one with more than one known quantity is low, else nothing. `item_numbers` holds all OZ in document order, the reasoning names up to 10 and "und k weitere". Reason: 100 texts repeated 20 times gave about 16,600 pairwise findings on the synthetic 2,000-item X83 for what is one bidder question per text; it now gives 100. This is a rule-quality fix, not a threshold change (the real X83 files: `[NUMMER_001]_leer.X83` 38 to 31 findings, the others unchanged).
- **The findings list is paginated, 50 cards per page**, not virtualised: no new dependency, filters and the jump to the Textstelle keep working, the page returns to 1 on any filter change and is clamped when the list shrinks. "Zurücksetzen" clears an unsaved draft comment; a hint says that Bestätigen and Ablehnen save the comment too.
- **Only `.d83`, `.d84` and `.d86` are accepted** (no sample of other phases). `.p81`-`.p86` and `.p8x` are refused with a German message that GAEB 2000 is not supported because no sample exists.
- **Evaluation.** A source whose format starts with "GAEB 1990" is located, hash-checked and parsed with `parse_gaeb90`; items are resolved by the locator `gaeb90_item_record` (the record number of the `21` record equals `Item.source_line`; all 41 manifest locators resolve). The 41 D86 items count as readable coverage. With 0 approved labels and `evaluation_ready=false` accuracy is still "nicht gemessen".

## Consequences
- Observed import facts of the five originals (structure, not labels): items 159 / 274 / 249 / 249 / 197; groups 28 / 21 (from the `32` records) / 34 / 34 / 35; the total of the bid D84 agrees with its `99` record (the `99` totals of the other priced files are zero and are not compared); every `32` sum equals the item sums below its group; no unreadable passage in any original; StBALV D84 and D86 carry identical EP/GP for all 249 items.
- Observed finding counts after applicability and clustering (outputs, not labels; D84/D86 prices are source values, not defect labels): D83 R07 3, R08 2; bid D84 R02 1, R10 1 (R05-R09 skipped); StBALV D84 R03 1 (R01, R02, R05-R10 skipped); StBALV D86 R02 1, R03 1, R05 3, R07 24, R08 2; LV24069 D86 R01 38, R02 38, R05 38, R07 3, R08 2. R04 and R09 find nothing in any priced file. All findings on the priced files carry a value share.
- The findings list stays responsive with thousands of findings, at the price of paging.
- A change to these defaults (for example treating level 1 as a Los) needs a new ADR.
