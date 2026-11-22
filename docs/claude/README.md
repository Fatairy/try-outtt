# Claude handover (read this first)

Fast entry point for any teammate's Claude session. Read order: `CLAUDE.md` -> this file -> **[active approach: docs/agents/README.md](../agents/README.md)** -> [adr/](adr/) -> [CHANGELOG.md](CHANGELOG.md).
Precedence on conflict: `CLAUDE.md` fixed rules > `docs/agents/README.md` > `docs/requirements.md`.

## Active approach

Agentic analysis with seller/buyer price negotiation ([ADR 0013](adr/0013-agentic-negotiation-approach.md)): rules → Skimmer (grouped by material/domain) → evidence → refereed negotiation per group → ledger and portfolio pass → risk score. Two justified prices per item, title and BoQ; the gap is the risk. Requirements AG-01 to AG-20 and milestones M0 to M7 are in [docs/agents/README.md](../agents/README.md). Nothing of it is implemented yet; next is **M0 Foundation**.

## What already works (on `main`)

| Area | State |
|---|---|
| Import | GAEB XML, GAEB 90 (D83/D84/D86), Excel with column mapping. PDF on hold on `codex/pdf-upload-wip` |
| Rules | R01-R10 with registry, per-rule isolation, findings list with review |
| Pricing (manual recipes) | Preiskalkulation tab: Decimal engine, evidence gates, saved and replayable estimates, project details with mock labels. Uses the 16-row interim catalogue until M0 switches to `SqliteCatalogue` |
| Content check (model) | Exists **uncommitted** in the main checkout (`backend/app/content_check/`, N08); committed in M0 |
| Not merged | `codex/pricing-benchmarks`: comparison prices (may be cherry-picked in M2) and an Anthropic agent (not to be merged, see ADR 0013) |

- Label status: 91 selected items, 0 approved labels, `evaluation_ready=false`. **Accuracy is "nicht gemessen"** until a reviewer approves labels in `data/ground_truth.json`.
- Shared data (private repo, user-authorized): [derived catalogue](../../data/derived/price_catalogue/README.md) (720 rows), [external unit prices](../../data/external/unit_prices/README.md) (21 references), `data/external/scraped_prices/` (31 Glück Kies rows). Catalogue text stays confidential and is never sent to a model.

## Commands

| Command | Purpose |
|---|---|
| `make dev` | Backend on :8000 and UI on http://127.0.0.1:5173 (no make: `uv run python scripts/dev.py`) |
| `make test` | `uv run python -m pytest` and `npm --prefix frontend test` |
| `npm --prefix frontend run build` | Type check and production build |
| `make excel-sample` | Trial-run xlsx derived from a real X83 into git-ignored `cache/samples/` (never commit it) |
| `make evaluate` | Rule findings against approved labels; prints "Genauigkeit nicht gemessen" while no labels are approved |
| `uv run python scripts/collect_prices.py` | Import reviewed price inputs into the SQLite catalogue |

## Where things are

| What | Where |
|---|---|
| Plan, requirements AG-xx, milestones M0-M7, code change plan | [docs/agents/README.md](../agents/README.md) |
| Source requirements F1.1-F5.4 | `docs/requirements.md` |
| Check catalogue R/L/N | `docs/check_catalouge.md` |
| Dataset facts | `docs/data_inventory.md`, `docs/dataset_availability.md` |
| Backend | `backend/app/` (`importers/`, `rules/`, `pricing/`, `content_check/` uncommitted, `project_details.py`, `service.py`, `main.py`) |
| Frontend | `frontend/src/` (`components/`, `pricing/`) |
| Agent build workflow | [WORKFLOW.md](WORKFLOW.md), `.claude/workflows/milestone.js` (still numbered 1-7; adapt before use for M0-M7) |

## Decisions (ADRs)

| ADR | Decision |
|---|---|
| [0001](adr/0001-milestone-workflow.md) | Build each milestone with the orchestrated agent workflow |
| [0002](adr/0002-stack-and-startup.md) | Stack and one-command, cross-platform start |
| [0003](adr/0003-gaeb-parsing.md) | Namespace-independent GAEB parsing; absent price = unknown |
| [0004](adr/0004-evaluation-ground-truth.md) | Evaluation only on approved labels from the real-data subset |
| [0005](adr/0005-milestone-2-decisions.md) | Thresholds and defaults for rules R05-R10 |
| [0006](adr/0006-rule-registry-and-isolation.md) | Rule registry, per-rule error isolation, logs without BoQ content |
| [0007](adr/0007-similarity-number-signature-buckets.md) | Number-signature buckets for similarity |
| [0008](adr/0008-excel-import-mapping.md) | Excel import mapping |
| [0008-gaeb90](adr/0008-gaeb90-import.md) | GAEB 90 import |
| [0009](adr/0009-milestone-3-decisions.md), [0010](adr/0010-gap-closure-m1-m3.md), [0011](adr/0011-f1-4-gaeb90-import-decisions.md) | Milestone 3, gap closure and GAEB 90 decisions |
| [0012](adr/0012-pricing-sprint-priority.md) | Pricing sprint (superseded by 0013) |
| [0013](adr/0013-agentic-negotiation-approach.md) | Agentic analysis with seller/buyer negotiation; models choose, code calculates |

## History

See [CHANGELOG.md](CHANGELOG.md), newest first. Former milestone plans (`plan.md`, `plans/*`) were removed on 22 November 2026 and remain in Git history.
