# 0012: Pricing sprint takes priority over milestone 4

Status: superseded by [0013](0013-agentic-negotiation-approach.md) (22 November 2026); originally accepted 21 November 2026. The pricing plan it cites was removed from the tree and remains in Git history (commit 2f9f37d).

## Context
`CLAUDE.md` orders LLM checks (step 4) before risk/report (5), what-if (6) and price reference (7). The user reprioritised the evening sprint to BoQ price estimation (`docs/claude/plans/pricing-build-plan.md`), split across Person A (catalogue), B (contracts, engine, API, integration) and C (UI, project details). PDF upload is parked on `codex/pdf-upload-wip`.

## Decision
- Build the pricing feature (F4.1–F4.3 plus a narrow F5.1–F5.2 price scenario and the user's project/client and commercial-input requirements) on `codex/pricing-integration`; `main` stays stable until the agreed release gate.
- Not in this sprint: LLM checks, general F3 risk scoring, report exports, PDF upload.
- Contracts frozen at the M0 bootstrap in `backend/app/pricing/contracts.py` (frontend mirror `frontend/src/pricing/contracts.ts`). Calculation: Python `Decimal`, deterministic, `EP = D·(1+o)·(1+r)/(1−m)`, EP rounded `ROUND_HALF_UP` to 2 places, then `GP = round(q·EP, 2)`, summed over exactly the same item set in all three scenarios.
- Evidence rules: one comparable observation is an Einzelwert and enters only as a user-confirmed fixed assumption; observations with different dates are combined only with a published compatible index or an explicit user-confirmed common date; installed selling rates never receive another margin; missing costs stay unknown and produce a labelled partial subtotal.
- Interim catalogue: until A's `catalogue.py` lands, `backend/app/pricing/interim_catalogue.py` reads the tracked `data/external/unit_prices/` records read-only (16 supplier material observations; the 5 planning benchmarks are excluded from item rates).

## Consequences
With the supplied data every real material specification has one supplier, so real estimates are point estimates on confirmed fixed assumptions, not market ranges. The three-scenario arithmetic is proven by the synthetic regression fixture. Defect-detection accuracy remains "not measured" and is unrelated to pricing.
