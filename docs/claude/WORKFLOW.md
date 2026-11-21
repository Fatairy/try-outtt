# Milestone workflow: how we build the app

Script: `.claude/workflows/milestone.js` (a Claude Code workflow). Decision record: [ADR 0001](adr/0001-milestone-workflow.md).

One run builds **one** milestone from `CLAUDE.md` "Order of work":

| # | Milestone |
|---|---|
| 1 | GAEB XML upload -> data model -> rules R01-R04 -> findings in browser |
| 2 | Rules R01-R10 complete with tests, evaluation against approved labels |
| 3 | Excel import with column mapping |
| 4 | LLM checks L01-L06, N01-N08 (per title, parallel, cached) |
| 5 | Risk score, aggregation, risk report (PDF, Excel), bidder questions |
| 6 | What-if scenarios |
| 7 | PDF import, price reference |

## Flow

```text
            ┌──────────────┐
 run 1 ───▶ │   PLANNER    │──▶ plan + open questions ──▶ STOP, wait for user approval
            └──────────────┘
 run 2 (approved: true, feedback: answers)   planner result reused from cache
            ┌──────────────┐
            │ PLANNER rev. │  only if feedback was given
            └──────┬───────┘
            ┌──────▼───────┐
            │  DEVELOPER   │  implements test-first; no commit
            └──────┬───────┘
         ┌─────────┴─────────┐   in parallel
   ┌─────▼─────┐       ┌─────▼─────┐
   │  TESTER   │       │ REVIEWER  │
   └─────┬─────┘       └─────┬─────┘
         └────── green + approved? ──── no ──▶ DEVELOPER fix round (max 3) ──▶ back to TESTER + REVIEWER
                       │ yes
                ┌──────▼───────┐
                │   RELEASE    │  updates docs/claude/, safety check, commit, push to main
                └──────────────┘
```

The **orchestrator is the script itself**: plain JavaScript decides who runs next, so routing costs no model tokens.

## Roles

| Role | Model / effort | Job | Edits code? |
|---|---|---|---|
| Orchestrator | none (script) | Order, approval gate, fix loop, token counting | no |
| Planner | Opus, medium | Reads `CLAUDE.md`, requirements, check catalogue, dataset docs, existing code and the real GAEB files. Plans only the missing parts. Blocks if the previous milestone has no commit. Puts construction questions in `open_questions` instead of guessing. | no |
| Developer | Sonnet, xhigh (first pass), high (fix rounds) | Implements the plan test-first; every rule gets a hit and a non-hit test | yes |
| Tester | Sonnet, medium | Runs all test commands, starts the app, uploads real dataset files and a garbage file, reports label/coverage status. Only verifies. | no |
| Reviewer | Opus, medium | Reviews the diff against the plan and the `CLAUDE.md` fixed rules. Blocking issues vs nits. On fix rounds it re-checks only the earlier blocking issues. | no |
| Release | Haiku, low | Updates `docs/claude/`, re-runs pytest, refuses to commit `.env`, data, dataset, uploads, cache or sqlite, then commits and pushes | docs only |

Why these models: Opus where judgment matters (planning, review). Sonnet for the coding work, with high effort only on the first big pass. Medium effort for the tester, because running tests is mostly mechanical. Haiku for the mechanical git step. Each role returns a small JSON result, so little context is passed between roles.

## How to run it

Ask your Claude Code session in plain words:

1. **"Plan milestone N"**. Claude runs the workflow with `{milestone: N, env: "<your OS and shell>"}`. You get the plan and the open questions. Nothing is built.
2. **Answer the questions**, e.g. "accept all defaults" or "R05: exempt hourly items". Claude resumes the same run with `{approved: true, feedback: "<your answers>"}`. The plan is reused from the cache when you stay in the same session.
3. Wait. At the end, Claude reports the commit, fix rounds, evaluation status and **token usage**.

Arguments (`args`):

| Arg | Meaning |
|---|---|
| `milestone` | 1-7 (required) |
| `approved` | `true` to build after the plan was shown |
| `feedback` | Your answers to the open questions or plan changes |
| `env` | Your machine, e.g. `"Windows 11, PowerShell, no make"` or `"macOS, zsh, make installed"`. Without it, the Windows default is used. |
| `branch` | Push target, default `main` |
| `autoApprove` | `true` when the user delegates decisions: build right after planning; the planner's proposed defaults answer the open questions and are recorded in an ADR |
| `goal`, `slug`, `title` | Custom work package on top of milestone N (e.g. gap closure): goal text, file slug for `plans/` and the ADR, commit/changelog title. The gate then requires the "Milestone N" commit. |

The workflow stops instead of building when open questions remain after your feedback. It also stops when the previous milestone is not committed, or when tests or review still fail after 3 fix rounds. In that last case nothing is committed and the failures are returned.

## Token usage

Every run returns `tokens` = **output** tokens per stage (`plan`, `build`, `verify`, `release`, `total`). They are measured in the script with `budget.spent()`. The release step writes these figures into the [CHANGELOG](CHANGELOG.md) entry. After the run, the main Claude session adds the **total** tokens (input plus output, from the run's completion report) to that entry and reports both to you.

Reference: planning milestone 2 used about 68k tokens (1 agent, about 5 minutes).

## What it writes to docs/claude/

On every successful milestone, the release step:
- writes `plans/milestone-N.md` (the approved plan) or marks it implemented;
- adds `adr/NNNN-milestone-N-decisions.md` when you answered open questions;
- prepends the milestone to `CHANGELOG.md` (changed areas, fix rounds, evaluation, tokens);
- updates "Current state" in `README.md`.

## Machine differences

- Dataset location: `Dataset/Challenge A Dataset/` or `Challenge A Dataset/`. Both are accepted.
- Optional "superpowers" skill files under `.agents/skills/superpowers/` are read if present and skipped if missing.
- Windows without make: `uv run python scripts/dev.py` and `uv run python -m pytest`.

## Troubleshooting

- **Stopped with failures:** read the returned `test.failures` and `review.blocking`. Fix them, or adjust the plan via `feedback`, and run again.
- **Resume after an edit to the script:** Claude can relaunch with `resumeFromRunId`; unchanged earlier agent calls come from the cache (same session only).
- **Watch progress:** `/workflows` in Claude Code.
