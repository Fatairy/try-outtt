# Ground truth from a subset of the existing data

This is the active evaluation plan, following the user's instruction on 20 November 2026: **ground truth must be a subset of the available data**. It supersedes the earlier proposal to use a separate synthetic BoQ with 25 planted errors as the primary accuracy benchmark. The original Pages document and extracted source requirement wording are preserved as source history.

## Selected first review subset

| Cohort | Existing source | Selected scope | Items |
| --- | --- | --- | ---: |
| Unpriced BoQ | `Challenge A Dataset/GAEB-[PROJEKT_004].X83` | Complete document, including its four hierarchy categories | 50 |
| Priced comparison | `Challenge A Dataset/[ORT_024] LV24069.D86` | Complete top-level title 7 | 3 |
| Quantity/unit review | Same D86 | Complete top-level title 8 | 38 |
| Total | Two existing source documents | 91 original item records | 91 |

This is a coverage-oriented starting selection, not a random sample or a claim about the proportion of faulty items in the corpus. The 38 records have observed zero quantities and blank units; their section may legitimately describe supplementary unit rates. Their defect status is still unknown. The other 53 records are comparison material, not presumed negative labels.

The selection uses source hashes, item identifiers and exact XML/GAEB record locations. No source quantities, units, descriptions or prices were changed. Do not create a cropped BoQ and lose its context: load the complete original document, including preliminary remarks, hierarchy, related items and references, then score only reviewed scopes in the selection. Cross-item and missing-work judgments must retain the context they require.

## Files

- `data/evaluation/subset_manifest.json`: canonical selection, source SHA-256 hashes, item references and context pointers.
- `data/evaluation/review_queue.csv`: the 91 selected items for review; no outcomes are prefilled.
- `data/ground_truth.json`: explicitly unreviewed draft, with zero approved labels and `evaluation_ready: false` initially.

Selection is not annotation. A file named ground_truth.json must not be treated as a verified answer key just because it exists. The original data and these local evaluation files stay in the project's ignored data directories.

## Review and annotation

Review selected scopes against applicable checks R01–R10, L01–L06 and N01–N08. Do not assume every check applies to every item. For example, missing prices in an unpriced X83 are not zero-price errors, and price-dependent checks may be not applicable.

Each judgment needs a check ID, affected item references or explicit title/document scope, outcome, evidence/source location, rationale, reviewer identity/status and version. Formal field judgments can cite exact source fields/records; text judgments need the original passage and its context. Use these outcomes:

| Outcome | Meaning | Used in defect metrics? |
| --- | --- | --- |
| `issue_present` | Review confirms the stated issue in this scope | Approved positives only |
| `issue_absent` | Review checked this scope/check and found no issue | Approved negatives only |
| `not_applicable` | The check does not apply to this input/scope | Report separately |
| `uncertain` | Evidence or domain interpretation remains unresolved | Exclude; report separately |

Pending items and unreviewed item/check pairs stay unknown. A model may propose a judgment, but its own predictions cannot automatically become its evaluation labels. Semantic/risk decisions need construction-domain review. Record approval explicitly; do not invent a reviewer or approval date.

For cross-item or missing-item checks, label the complete reviewed scope and record whether that check was reviewed exhaustively. Selecting a title does not imply that every possible issue in it has already been annotated.

## Scoring

Only evaluate approved, applicable judgments within the declared reviewed scopes. Match a finding by source/version, check, affected item set and scope; deduplicate repeated findings.

- Recall = TP / (TP + FN), using approved positive judgments.
- Precision = TP / (TP + FP), using reviewed judgments or an explicitly exhaustive reviewed scope. Findings outside that coverage are unreviewed, not automatically false positives.
- Unreviewed items are never treated as confirmed correct. Report reviewed coverage and counts of pending, uncertain and not-applicable judgments alongside the metrics.
- If there are no approved positives, recall is undefined. If no findings are scored, precision is undefined. Do not display 100% for an empty denominator.
- The active recall target is 80% of the approved positive cases in this subset, once enough reviewed positives exist. Do not manufacture 25 defects to preserve the old 20/25 example. Report actual denominators and per-check coverage; do not claim coverage of all 24 checks when some have no reviewed cases.

Current status: **91 selected items, 0 approved labels, accuracy not measured**. Mark the dataset ready only after review coverage and approved labels are recorded and validated. Until then, parser/rule tests can run, but an accuracy result cannot be claimed.

## Separation from development and other data

All selected items initially have `split: unassigned`. This is a review set, not a claimed independent holdout. After review, group all related files, alternative formats and versions of a project into the same partition before freezing a development/holdout split. With only two source documents, disclose the limits; expand with other existing projects if broader coverage is needed.

Prevent the evaluation project's own prices or duplicates from serving as reference matches for price-outlier evaluation. The derived catalogue already contains LV24069 rows; filter that source family when evaluating it against external price references. Do not use reviewed labels to tune on a supposedly held-out group.

The five external documented cases remain a separate reference collection until their mappings and scope are reviewed. They are not labels for similarly numbered items in these BoQs. Public prices and historical cost records remain references, not defect labels.

Synthetic examples may still test individual rules, import failures or a 2,000-item load case. Keep them outside this real-data ground truth and report their results separately. To expand the ground truth, review more existing items/titles with provenance; do not insert errors into originals.
