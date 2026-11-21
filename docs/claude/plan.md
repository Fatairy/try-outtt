# Current plan and status

Keep this file current: every milestone updates the tables below, [CHANGELOG.md](CHANGELOG.md) and the ADRs in [adr/](adr/). This file is maintained by hand; the release step of `milestone.js` updates README, CHANGELOG and `plans/` only. The detailed plan of each milestone (as approved) is archived in [plans/](plans/).

## Work order (binding, from `CLAUDE.md`)

| Step | Content | Status |
|---|---|---|
| 1 | GAEB XML upload -> data model -> rules R01-R04 -> findings in the browser | done (commit `17f8c6a`) |
| 2 | Rules R01-R10 complete, hit/non-hit tests, evaluation against approved reviewed-subset labels | done (Milestone 2 commit, see CHANGELOG) |
| 3 | Excel import with column mapping | **next** |
| 4 | Checks L01-L06 and N01-N08 by language model (title by title, parallel, cache) | open |
| 5 | Risk score, aggregation, risk report (PDF, Excel), bidder questions | open |
| 6 | What-if scenarios | open |
| 7 | PDF import, price reference | open |

No step starts before the previous one runs and is tested.

## Milestone 2 tasks ([detailed plan](plans/milestone-2.md))

| Task | Content | Status |
|---|---|---|
| T0 | Shared test builders `backend/tests/builders.py` | done |
| T1 | `make_finding(category=...)`, `Item.lump_sum` from `<LumpSumItem>`; real-file counts 6/14/5/0 | done |
| T2 | `backend/app/rules/similarity.py` (number-signature buckets, bounded pair generation) | done, [ADR 0007](adr/0007-similarity-number-signature-buckets.md) |
| T3 | R05 Langtext fehlt oder auffällig kurz | done |
| T4 | R06 Einheit passt nicht zur Leistung (JSON keyword config) | done |
| T5 | R07 Dublette mit anderer Einheit oder Menge | done |
| T6 | R08 Mengenausreißer (Faktor 10) | done |
| T7 | R09 EP null, negativ oder Ausreißer, synthetic fixture `synthetic_r09_r10_x84.xml` | done |
| T8 | R10 Pauschale mit hohem Wertanteil (category risk) | done |
| T9 | Registry R01-R10, hit/non-hit meta-test, real-file quote test, 2,000-item runtime test | done |
| T10 | `backend/app/evaluation.py`, `scripts/evaluate.py`, `make evaluate` | done, [ADR 0004](adr/0004-evaluation-ground-truth.md) |
| T11 | Frontend: German names and texts for R01-R10 | done |
| T12 | README (German rule section), trial run, commit | done; commit made by the release step |
| T13 | This folder: README, plan, ADRs 0006 and 0007, changelog entry | done |

Results at hand-over: 261 backend tests (pytest) and 42 frontend tests (vitest) green, `npm --prefix frontend run build` green, trial run through the browser on all four real X83 files and the synthetic fixture without errors, `rules_ms` at most 118 ms on the real files.

## Open points for the next milestones

- Evaluation: no reviewer is named yet, so `data/ground_truth.json` has 0 approved labels and accuracy is "nicht gemessen". The 41 D86 items need a GAEB 90 importer before they count.
- R07/R08/R09 are exact inside buckets of up to 300 items and approximate above that ([ADR 0007](adr/0007-similarity-number-signature-buckets.md)).
- R06 only knows the two catalogue examples; more trades are added in `backend/app/rules/config/r06_unit_fit.json` once the construction side names them.
- R09 and R10 are only shown on the synthetic priced fixture, because the real X83 files are unpriced.
- Not part of milestone 2: `frontend/index.html` has no favicon (the browser logs one 404 for `/favicon.ico`).
