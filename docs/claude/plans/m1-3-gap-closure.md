# Milestones 1-3: gap closure and hardening

Status: implemented

Goal: close the gaps found by auditing milestones 1-3 (GAEB XML slice, rules R01-R10, Excel import) against docs/requirements.md, then fix them. Conservative defaults were applied without stopping for questions (see ADR 0010).

Tasks (condensed):
- T01 Shared OZ helper (`backend/app/oz.py`) and evaluation title scope using the same split as the manifest.
- T02 R06: phrase-only exclusions for 'bewehrung' on concrete items, with hit and non-hit regression tests; lru_cache note in the docstring.
- T03 ADR 0007 names the similarity constants and values.
- T04 Do not mutate the cached parsed GAEB document; parser cache reduced to 8.
- T05 Partial import of damaged or truncated GAEB XML (recover mode), 'Import unvollständig' badge.
- T06 German message for an invalid header_row and for request validation errors.
- T07 Excel: formula check only when `<f>` elements exist, and only on mapped numeric columns.
- T08 Excel: leading-zero-insensitive title prefixes; warning for items without a title.
- T09 Excel: warning for OZ cells stored as numbers.
- T10 Excel: trailing or notes-only titles become titles, not items (segment-depth heuristic).
- T11 F2.5 backend: confirm, reject and comment per finding, stored per project in SQLite.
- T12 F2.5 frontend: review controls, rejected marking, status filter.
- T13 F1.8: Positionsart filter in the table view.
- T14 API-level 2,000-item runtime test under 5 s.
- T15 Playwright end-to-end tests and `make e2e`.
- T16 ADR 0010 and README updates.

Acceptance: pytest and vitest green, frontend build green, `make e2e` green, trial run in the browser, evaluation reported as "Genauigkeit nicht gemessen".
