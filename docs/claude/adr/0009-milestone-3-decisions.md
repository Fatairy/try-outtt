# 0009: Milestone 3 decisions (user accepted all defaults)

Status: accepted (the user accepted all proposed defaults for every open question)

## Context
Milestone 3 adds Excel import (F1.2). The dataset contains no Excel sample, and several details were open. The plan proposed defaults for each.

## Decision
The eight accepted defaults are recorded in full in [ADR 0008](0008-excel-import-mapping.md): no real Excel sample (header synonyms derived from the X83 content, xlsx built in tests, X83-derived xlsx in git-ignored cache/); titles from dotted OZ prefixes without Los; text rows without OZ become Vorbemerkungen; '1.234' is 1234 with a warning; Bedarfsposition in_total=False and Wahlposition in_total=True; only .xlsx/.xlsm; a re-import after mapping correction creates a new project; accuracy stays "nicht gemessen" because no reviewer is named.

## Consequences
- Excel results are not part of the reviewed subset and are not scored.
- Any change to these defaults needs a new ADR.
