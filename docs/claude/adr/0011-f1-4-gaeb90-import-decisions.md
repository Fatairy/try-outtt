# ADR 0011: F1.4 GAEB 90 import decisions

## Context
F1.4 adds GAEB 90 import (.d83, .d84, .d86) and hardens the findings list. The user delegated all open questions and asked for conservative defaults.

## Decision
- Mask level 1 = Titel, level 2 = Untertitel (matches the XML importer). A Los node comes only from record 10, which no dataset file contains.
- D84 is treated as the bid submission: Kurztext/Langtext are not transmitted; without record 21, quantity and unit are not transmitted either. Rules whose inputs are missing are skipped with a German warning (`missing_fields`, `requires` per rule). The D84 is not joined with its D86.
- LV24069 title 8 is reported as found by R01/R02/R05; no suppression. Reviewer labels decide.
- Undocumented flags (record 21 line[13], line[20]) are ignored; items stay included in the total.
- The Langtext prefix in line[2:5] of record 26 is ignored; text comes from line[5:60].
- T1 contract text becomes a document-level Vorbemerkung; note texts (20) attach to the innermost open group or the document.
- R07 reports one finding per connected cluster of near-identical texts.
- Possibly incomplete items are marked (flag, reasoning suffix, badge), not suppressed.
- Findings list paginates with 50 cards per page.
- Only .d83/.d84/.d86 are accepted. GAEB 2000 (.p8x) gets a German "nicht unterstützt" message.
- X84 is unchanged.

## Consequences
- Real priced data (D86) feeds R09/R10 and value_share; D84 findings can be artefacts of missing fields and are shown with warnings.
- Defaults are revisitable by a reviewer; changing them touches the parser mapping and the rule requirements in one place each.
- Accuracy stays "nicht gemessen" until approved labels exist.

## Edge cases (added with F1.3)
Three behaviours that follow from the decisions above and were not written down before:

- **Orphan 25/26 records.** A short text (25) or Langtext (26) record that is not inside an item (`_sink` is `None` in `gaeb90.py`, `_on_short_text` / `_on_long_text`) starts a note through `start_note`. The note belongs to the innermost open group (`_stack[-1]`) or, if no group is open, to the document, and is shown as Vorbemerkung. Consequence: text that really continues an item but follows a record that ends the item's text (every handler that calls `_Reader.end_text`: group, sum, lot and note records, T0/T9) appears as a Vorbemerkung of the group, not as Langtext of the item. No dataset file is known to do this; a reviewer should look at it if a real file does.
- **R07 clusters are transitive.** `rules/r07.py` joins items with a union-find over all pairs whose normalised texts are at least `DUPLICATE_RATIO` similar. If A is similar to B and B to C, A and C land in one finding even when A and C alone are below the ratio. This is intended (one finding and one bidder question per group of repeats instead of one per pair), but it means the reasoning can name two items that are less alike than the threshold.
- **The 99 record counts distinct raw OZ.** The item count in the closing record (columns 70-74) is compared with the number of different raw OZ read from the 21/23 records, not with the number of imported items. A raw OZ that occurs twice creates a second item with the id `oz#2` but is one number in the closing record; before this fix such a file got a false "count differs" warning. An item without a readable OZ counts on its own. The warning now reads "... eingelesen wurden N verschiedene Nummern." (`_Reader.distinct_oz_count`, tests `test_the_99_record_count_*` in `test_gaeb90.py`).
