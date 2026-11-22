# 0013: Agentic analysis with seller/buyer price negotiation

Status: accepted (user decision, 22 November 2026). Supersedes [0012](0012-pricing-sprint-priority.md) and the `CLAUDE.md` order of work 1-7.

## Context
The user directed the team to focus on the Challenge A objective instead of the earlier milestone order and pricing sprint. The required end result is two justified prices per item, title and BoQ, where the gap is the risk. Existing assets (importers, rules R01-R10, uncommitted content check, Decimal pricing engine, SQLite catalogue) are reused.

## Decision
- Pipeline: rules (code) → Skimmer (model, grouped by material/domain) → evidence (code) → seller/buyer negotiation per group, refereed in code → ledger across groups and a whole-BoQ portfolio pass → risk score (code). Full plan: [docs/agents/README.md](../../agents/README.md).
- Negotiation algorithm: Zeuthen monotonic concession protocol. Code computes openings, risks and minimal concessions; models rank levers to give up and hold levers with evidence; the result is the minimal defensible interval, and the fair price is the Nash point clamped into it.
- Price per unit from four components: materials, manpower, logistics and inflation over the execution period, plus company overhead, risk and margin.
- Models choose evidence IDs and bounded lever values with literal quotes; code computes every euro amount. The `CLAUDE.md` fixed rule "the language model delivers no totals, shares or prices" stays in force.
- Orchestration with LangGraph and langchain-openai on the existing `BOQ_LLM_*` provider. Tracing local only (no LangSmith upload).
- Market lookups: allowlisted German supplier sources, generic specification terms only, offline and cached.
- Earlier-project catalogue text is never sent to a model.

## Consequences
- Old milestone plans and the pricing sprint plan were removed from the tree (Git history keeps them).
- `.claude/workflows/milestone.js` and `docs/claude/WORKFLOW.md` still number milestones 1-7 from the former order; adapt them before using the workflow for M0-M7.
- Open construction-side defaults (lever bands, inflation timing, source of hours and logistics) are listed in section 15 of the plan and must be confirmed by an estimator.
- Price bounds are scenario evidence, not validated market prices; defect accuracy remains "nicht gemessen".
