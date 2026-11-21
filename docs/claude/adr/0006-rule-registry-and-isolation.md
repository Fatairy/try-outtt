# 0006: Rule registry, per-rule error isolation, logs without BoQ content

Status: accepted (milestone 1, applies to all rules R01-R10)

## Context
`CLAUDE.md` requires every rule to be its own function with an ID, entered in a registry, with one hit and one non-hit test. A defect in one rule must not lose the imported data or the other findings, and BoQ text must never reach the logs.

## Decision
- A rule is a function `(BoQDocument) -> list[Finding]` decorated with `@register_rule("Rnn")` in `backend/app/rules/rnn.py`. The module must be imported in `backend/app/rules/__init__.py` (registration side effect). Duplicate IDs raise at import.
- `run_rules(document, check_ids=None, on_error=None)` runs the selected rules. With `on_error`, a failing rule is reported there and skipped; without it the exception propagates (tests). Findings are sorted by `(check_id, id)`; the ID is a hash, so the order is stable but not document order.
- `make_finding` builds every finding (full schema of `CLAUDE.md`), computes `value_share` in code and only for `priced` BoQs, and takes `category` (default `error`; R10 uses `risk`).
- `backend/app/service.py` records a failed rule as an import warning ("Die Regel Rnn konnte nicht ausgeführt werden") and logs only the check ID and the exception type. `project_analysed` logs IDs, counts and durations.
- Tests: `test_rules.py` asserts that exactly R01-R10 are registered, and a meta-test checks that every registered rule has a test named `test_rnn_hits...` and one named `test_rnn_does_not_hit...`. New rules must follow this naming.

## Consequences
Adding a rule = new module + registry import + hit and non-hit tests, nothing else. The L and N checks of milestone 4 (language model) will use the same `Finding` schema and are not part of this registry yet.
