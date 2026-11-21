# 0004: Evaluation only on approved labels from the real-data subset

Status: accepted (decided before milestone 2, implemented in milestone 2)

## Context
The dataset has no verified answer key. The original proposal of 25 planted errors is replaced by the user-directed plan in `docs/ground_truth_plan.md`.

## Decision
The ground truth is a reviewed subset of 91 existing items: the 50 X83 items of PROJEKT_004, plus titles 7 and 8 of the D86 file (41 items). Only approved item/check judgments are scored; unreviewed scope is excluded, not treated as negative. Synthetic fixtures are only for unit tests.

Implementation: `backend/app/evaluation.py` and `scripts/evaluate.py` (`make evaluate`).
- Only labels with `review_status = approved` and outcome `issue_present` or `issue_absent` count. Uncertain, not applicable and pending labels are counted and reported, never scored.
- Sources are checked by SHA-256 against the manifest (a mismatch means the source is not scored) and are found in `Challenge A Dataset/` or `Dataset/Challenge A Dataset/`.
- A finding matches a positive label if the check ID is equal and the item set is equal (scope item) or inside the scope (title/document). A finding is a false positive only inside an approved `issue_absent` item or an approved `exhaustive` scope; elsewhere it is "unreviewed". Duplicate findings are removed by finding ID.
- Recall and precision are `None` when the denominator is 0, never 100 %. Status is `not_measured` unless `evaluation_ready` is true and at least one approved label is scorable.
- The label shape is defined in the module docstring, because `data/ground_truth.json` has no labels yet.

## Consequences
Accuracy stays "nicht gemessen" until a construction-domain reviewer approves labels (no reviewer has been named). Current status: 91 selected items, 0 approved labels. The 41 D86 items are outside the measurable coverage until a GAEB 90 importer exists; `make evaluate` reports them as "nicht einlesbar (GAEB 90 noch nicht unterstützt)". `data/` is ignored by Git, so a checkout without it reports "Keine Labels vorhanden, Genauigkeit nicht gemessen".
