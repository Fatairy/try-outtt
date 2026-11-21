# 0007: Similarity by number-signature buckets, bounded pair generation

Status: accepted (milestone 2)

## Context
R07 (duplicates), R08 and R09 (outliers) need "similar items". Plain text similarity is too coarse for a BoQ: positions that differ only in a nominal size (DN 65 against DN 100) are about 90 % identical as text but are different services. The planner prototyped on the four real X83 files: without bucketing, 92 false near-duplicate pairs appeared in `8209.003_Leistungsverzeichnis_leer.X83` and the comparison took 2.6 s on 296 items; with number buckets it took about 0.05 s and left 0, 3, 38 and 6 candidate pairs (PROJEKT_004, 8209.003, NUMMER_001, SAS_501).

## Decision
`backend/app/rules/similarity.py`:
- `number_signature(text)`: sorted tuple of the numbers in the normalised text. `similar_candidates(items)` buckets items by the signature of Kurztext + Langtext. Only items in the same bucket are ever compared.
- `text_ratio(a, b, threshold)`: `difflib.SequenceMatcher` with cheap upper bounds first (length, then character counts) before `ratio()`.
- `canonical_unit(item)` reuses `UNIT_ALIASES` of R02 (Std and h are both "h").
- `candidate_pairs(texts)`: all pairs up to `FULL_COMPARISON_LIMIT = 300` items per bucket (exact). Larger buckets would cost quadratic time (measured: 51 s for 2,000 number-free texts in one bucket), so they use a sorted neighbourhood: sorted by text and by reversed text, each text is paired with its next `NEIGHBOURHOOD_WINDOW = 10` neighbours per sort order. This is approximate and can miss a near-duplicate whose differences sit in the middle of the text.
- `find_outliers` implements the shared R08/R09 comparison (median of the similar group including the item, factor, minimum of 2 comparison items).
- Constants (all in `similarity.py`):

  | Constant | Value | Used for |
  | --- | --- | --- |
  | `DUPLICATE_RATIO` | 0.95 | R07, similarity of the full text (Kurztext + Langtext) |
  | `SIMILAR_SHORT_TEXT_RATIO` | 0.9 | R08/R09, similarity of the Kurztext |
  | `FULL_COMPARISON_LIMIT` | 300 | bucket size up to which every pair is compared exactly |
  | `NEIGHBOURHOOD_WINDOW` | 10 | neighbours per sort order (text, reversed text) in larger buckets |

## Consequences
On the real files the largest bucket has 32 of 296 items, so every real comparison is exact. The 2,000-item synthetic runtime tests (R07 alone under 2 s, all rules under 5 s) pass with large margins. If a future BoQ has more than 300 items with the same number signature, R07 and R08/R09 become approximate for that bucket; revisit with a word-index if that happens. Positions that differ only in a number are never compared, which also means a duplicate whose only difference is a changed number is not found by R07.
