# Claude handover (read this first)

Fast entry point for any teammate's Claude session. Read order: `CLAUDE.md` -> this file -> [plan.md](plan.md) -> [adr/](adr/) -> [CHANGELOG.md](CHANGELOG.md). Keep it short; details live in the linked files.
Precedence on conflict: `CLAUDE.md` > `docs/requirements.md` > `Challenge_A_Requirements_EN.md`.

## Current state

- RAG pricing agent (Claude Haiku 5.5, max. 1 € per file): plan and progress in [plans/rag-pricing-agent.md](plans/rag-pricing-agent.md); branch `codex/pricing-benchmarks`.

- Milestone 1 (GAEB XML upload -> data model -> rules R01-R04 -> findings in browser): done, commit `17f8c6a`.
- Milestone 2 (rules R01-R10 + evaluation against approved labels): done, see the Milestone 2 entry in [CHANGELOG.md](CHANGELOG.md) for the commit and the real-file finding counts. Plan and task status: [plan.md](plan.md).
- Milestone 3 (Excel import with automatic column detection and manual mapping): done, see the Milestone 3 entry in [CHANGELOG.md](CHANGELOG.md) and [ADR 0008](adr/0008-excel-import-mapping.md).
- Milestones 1-3: gap closure and hardening done, see the entry in [CHANGELOG.md](CHANGELOG.md) and [ADR 0010](adr/0010-gap-closure-m1-m3.md).
- F1.4: GAEB 90 import (D83/D84/D86) and findings-list hardening done, see the entry in [CHANGELOG.md](CHANGELOG.md), [ADR 0008-gaeb90](adr/0008-gaeb90-import.md) and [ADR 0011](adr/0011-f1-4-gaeb90-import-decisions.md).
- Latest requested work package: [BoQ pricing build plan](plans/pricing-build-plan.md), covering median-based lower/recommended/upper estimates, scraping/SQL, inflation, company margin/risk, project/client details and three independent team workstreams. Planning only; no pricing implementation is included in this commit.
- The original next milestone 4 (LLM checks) remains unimplemented. Record the pricing-priority exception when that implementation starts; see the new plan and [plan.md](plan.md).
- PDF upload remains on hold on `codex/pdf-upload-wip` (`fc7107b`), unmerged into `main`.
- Pricing inputs are now shared at the user's request in this private repo: [derived catalogue](../../data/derived/price_catalogue/README.md) (720 rows) and [external unit prices](../../data/external/unit_prices/README.md) (21 references). Only nine allowlisted files are shared. Original data, labels, caches and databases remain ignored; derived source text/prices remain confidential.
- Label status: 91 selected items, 0 approved labels, `evaluation_ready=false`. **Accuracy is "nicht gemessen"** until a reviewer approves labels in `data/ground_truth.json`. The 41 D86 items are readable coverage since the GAEB 90 import (F1.4, [ADR 0008-gaeb90](adr/0008-gaeb90-import.md)); they are still not scored.
- At hand-over: 399 backend tests (pytest) and 76 frontend tests (vitest) are green.

## Commands

| Command | Purpose |
|---|---|
| `make dev` | Backend on :8000 and UI on http://127.0.0.1:5173 (no make: `uv run python scripts/dev.py`) |
| `make test` | `uv run python -m pytest` and `npm --prefix frontend test` |
| `npm --prefix frontend run build` | Type check and production build |
| `make excel-sample` | Trial-run xlsx derived from a real X83 into git-ignored `cache/samples/` (never commit it) |
| `make evaluate` | Rule findings against approved labels (`uv run python scripts/evaluate.py`); prints "Genauigkeit nicht gemessen" while no labels are approved |

## Where things are

| What | Where |
|---|---|
| Milestone order (binding) | `CLAUDE.md` "Order of work" 1-7 |
| Requirements F1.1-F5.4 | `docs/requirements.md` |
| Check catalogue R/L/N | `docs/check_catalouge.md` |
| Dataset facts | `DatasetReadme.md`, `docs/data_inventory.md` |
| Backend | `backend/app/` (`importers/gaeb_xml.py`, `importers/excel.py`, `rules/rNN.py` R01-R10 + `rules/registry.py`, `rules/similarity.py`, `rules/config/r06_unit_fit.json`, `evaluation.py`, `service.py`, `main.py`) |
| Backend tests | `backend/tests/` (`builders.py` shared builders, `excel_builders.py` xlsx builders, `test_excel_import.py`, `test_rules.py` R01-R04 and registry, `test_rules_r05_r10.py`, `test_similarity.py`, `test_evaluation.py`, `fixtures/` synthetic only) |
| Frontend | `frontend/src/` (`components/FindingsPanel.tsx`, `BoqExplorer.tsx`, `ImportLogPanel.tsx`, `ExcelMappingPanel.tsx`) |
| Build workflow (planner, developer, tester, reviewer, release) | [WORKFLOW.md](WORKFLOW.md), `.claude/workflows/milestone.js` |

Upload-test addition (21 November 2026): [XML/Excel test guide](../upload_test_data.md), `data/upload_tests/` (15 XML + 5 XLSX), and [external benchmark research](../risk_benchmarks.md). Fixtures were exercised against the current local API in isolated caches. Source/ground-truth files and milestone completion state are unchanged; official indexed/X84 compatibility cases are documented, not fixed by this addition.

## Decisions (ADRs)

| ADR | Decision |
|---|---|
| [0001](adr/0001-milestone-workflow.md) | Build each milestone with the orchestrated agent workflow |
| [0002](adr/0002-stack-and-startup.md) | Stack and one-command, cross-platform start |
| [0003](adr/0003-gaeb-parsing.md) | Namespace-independent GAEB parsing; absent price = unknown |
| [0004](adr/0004-evaluation-ground-truth.md) | Evaluation only on approved labels from the real-data subset |
| [0005](adr/0005-milestone-2-decisions.md) | Thresholds and defaults for rules R05-R10 (accepted by the user, no exemptions) |
| [0006](adr/0006-rule-registry-and-isolation.md) | Rule registry, per-rule error isolation, logs without BoQ content |
| [0007](adr/0007-similarity-number-signature-buckets.md) | Number-signature buckets for similarity; bounded pair generation |
| [0008](adr/0008-excel-import-mapping.md) | Excel import: stateless preview and re-send, hierarchy from OZ prefixes, eight accepted defaults |
| [0008-gaeb90](adr/0008-gaeb90-import.md) | GAEB 90 import (D83/D84/D86): verified record layout, encoding heuristic, rule applicability for D84, R07 clusters, paginated findings list |
| [0012](adr/0012-pricing-sprint-priority.md) | Pricing sprint before milestone 4; frozen contracts and evidence rules |

## History

See [CHANGELOG.md](CHANGELOG.md), newest first. The current plan and task status is [plan.md](plan.md); the approved detailed plan of each milestone is archived in [plans/](plans/).

## How to run the next milestone

Full guide (roles, models, flow, args, token reporting): [WORKFLOW.md](WORKFLOW.md).

Ask Claude: "run milestone N". It runs `.claude/workflows/milestone.js` with `{milestone: N, env: "<your OS/shell>"}`, which first returns a plan and open questions. Then reply with your answers; Claude resumes the run with `approved: true` and `feedback`. The workflow builds, tests and reviews the milestone, updates this folder, then commits and pushes to `main`.
