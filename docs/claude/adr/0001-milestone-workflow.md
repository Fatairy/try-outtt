# 0001: Build each milestone with the orchestrated agent workflow

Status: accepted

## Context
`CLAUDE.md` requires a plan and approval before each work package, and tests plus a trial run and a commit after it. Several teammates work with Claude on different machines (macOS and Windows).

## Decision
`.claude/workflows/milestone.js` runs one milestone (CLAUDE.md "Order of work" 1-7) per run. The script itself is the orchestrator, so routing costs no model tokens.
- Planner (Opus, medium) returns a structured plan and open questions, then stops for approval.
- Developer (Sonnet, xhigh on the first pass, high on fixes) implements it test-first.
- Tester (Sonnet, medium) only verifies and runs a trial on real files; Reviewer (Opus, medium) checks the CLAUDE.md fixed rules. Both run in parallel. There are at most 3 fix rounds.
- Release (Haiku, low) updates `docs/claude/`, refuses to commit secrets or data, then commits and pushes to `main`.
- `args`: `milestone`, `approved`, `feedback` (answers to open questions), `env` (OS/shell), `branch`.

Full guide: [WORKFLOW.md](../WORKFLOW.md).

## Consequences
Nothing is built without an approved plan, and nothing is committed unless the tests pass and the review approves. If fixes still fail after 3 rounds, nothing is committed and the failures are returned.
