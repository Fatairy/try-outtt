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
