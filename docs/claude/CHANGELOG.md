# Changelog (newest first)

The milestone workflow prepends one entry per milestone. Manual edits get a short entry too.

## Milestone 2: rules R05-R10 and evaluation against reviewed subset (`09374c9`)
- Rules R05 (Langtext), R06 (Einheit zur Leistung, JSON config `backend/app/rules/config/r06_unit_fit.json`), R07 (Dublette), R08 (Mengenausreißer), R09 (Einheitspreis), R10 (Pauschale, category risk), each in `backend/app/rules/rNN.py` with hit and non-hit tests. Registry now holds R01-R10 ([ADR 0006](adr/0006-rule-registry-and-isolation.md)).
- `backend/app/rules/similarity.py`: number-signature buckets and bounded pair generation shared by R07-R09 ([ADR 0007](adr/0007-similarity-number-signature-buckets.md)); thresholds and defaults in [ADR 0005](adr/0005-milestone-2-decisions.md).
- Parser reads `<LumpSumItem>` (`Item.lump_sum`); `make_finding` takes a `category`.
- Evaluation: `backend/app/evaluation.py`, `scripts/evaluate.py`, `make evaluate` ([ADR 0004](adr/0004-evaluation-ground-truth.md)).
- Frontend: German check names and "R01-R10" texts. README: German rule section and evaluation section.
- Tests: `backend/tests/builders.py` (shared builders), `test_rules_r05_r10.py`, `test_similarity.py`, `test_evaluation.py`, hit/non-hit meta-test, 2,000-item runtime test, synthetic fixture `synthetic_r09_r10_x84.xml`. 261 pytest and 42 vitest tests green (116 and 32 before).
- Findings on the four real X83 files (R05-R10; R06, R09 and R10 give none):

  | File | R05 | R07 | R08 |
  |---|---|---|---|
  | `GAEB-[PROJEKT_004].X83` (50 items) | 7 low | 0 | 0 |
  | `8209.003_Leistungsverzeichnis_leer.X83` (159) | 0 | 3 low | 2 medium (05.01.36, 05.01.37) |
  | `[NUMMER_001]_leer.X83` (248) | 2 low | 34 low, 4 medium (including 1.1.17 / 5.4.10, StWo against Std) | 2 medium |
  | `501-24-01_GAEB-XML_sas.x83` (296) | 0 | 6 low | 0 |

- Synthetic priced fixture: R09 high (EP 0,00) and R09 medium (outlier), R10 high with category risk and a value share of 53,05 %.
- Evaluation status: 91 selected items, 0 approved labels, 41 D86 items outside the measurable coverage, accuracy not measured ("Genauigkeit nicht gemessen").
- Tokens (total input + output, from the workflow completion reports): 527,180. Planning run 68,124 (1 agent, about 5 min). Build run 459,056 (6 agents: planner revision, developer, tester, reviewer, release; about 38 min; 0 fix rounds). Per-stage output-token tracking starts with milestone 3.
- Not changed: the original dataset and `data/`. Existing tests that assert exact finding sets were scoped to R01-R04 (or to R04), because the new rules legitimately add findings.

## Workflow and handover docs (manual)
- Added `docs/claude/` (this folder): README, ADRs 0001-0005 (0006-0007 added by milestone 2), milestone 2 plan.
- `.claude/workflows/milestone.js`: environment can be overridden with `args.env`; the dataset is accepted at `Dataset/Challenge A Dataset/` or `Challenge A Dataset/`; skill files that are missing on a machine are skipped; the release step now updates `docs/claude/` before committing; every run now reports output tokens per stage (plan/build/verify/release).
- Added `docs/claude/WORKFLOW.md`: full guide to the milestone workflow.

## Milestone 1: GAEB import, data model, rules R01-R04, findings UI (`17f8c6a`)
- Namespace-independent GAEB DA XML importer (X81/X83/X84/X86), SQLite storage, FastAPI `/api/projects`.
- Rules R01-R04 with hit/non-hit tests; synthetic fixtures clearly marked.
- Findings panel with filters and jump-to-item, BoQ tree/table, import log.
- `make dev` / `make test`, `scripts/dev.py` (no-make start), `uv.lock`.
- Checked on all four real X83 files: 50/159/248/296 items import; garbage file gives a German 422 message.

## Dataset description (`0825c3c`)
- `gaeb_data_handoff.md`: verified phases of the GAEB files.

## Initial setup (`27e7a81`)
- Docs, requirements, check catalogue, partial scaffold, first version of the milestone workflow.
