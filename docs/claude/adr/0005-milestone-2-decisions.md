# 0005: Thresholds and defaults for rules R05-R10

Status: accepted (the user accepted all planner defaults on 2026-11-21, without exemptions)

## Context
The check catalogue leaves thresholds open. The planner tested heuristics on the four real X83 files before choosing the defaults below (evidence for the similarity design: [ADR 0007](0007-similarity-number-signature-buckets.md)).

## Decision
- Similar items (R07, R08, R09): same canonical unit, same set of numbers in the text, Kurztext similarity at least 0.9 (`SIMILAR_SHORT_TEXT_RATIO`), at least 2 comparison items, within the same BoQ.
- R05: missing Langtext = medium; normalised Langtext under 25 characters (`R05_MIN_LONG_TEXT_CHARS`) = low. No exemptions: hourly-wage and "wie vor" items are included.
- R06: JSON keyword-to-unit config `backend/app/rules/config/r06_unit_fit.json` with only the two catalogue examples: reinforcing steel in m³/m², in-situ concrete in m² (with the listed exclusions). No thickness exception, no extra trade pairs. One finding per item (first matching entry). Items with a missing or unknown unit are left to R02. A broken config disables only R06 (warning in the import log).
- R07: different unit = medium, quantity-only difference = low, anywhere in the BoQ; one finding per pair. The pair needs a text similarity of at least 0.95 (`DUPLICATE_RATIO`) on Kurztext plus Langtext.
- R08: factor 10 or more (`R08_FACTOR`) against the median of the similar group.
- R09: EP 0 or negative = high; outlier at factor 10 (`R09_FACTOR`) against the median of the similar group, among items with EP above zero. Items without EP are skipped (unknown, not zero). External price references wait for milestone 7.
- R10: lump sum (`LumpSumItem` = Yes, or quantity 1 with unit psch/pauschal; quantity 1 in St is not a lump sum) with at least 5 % of the BoQ total (`R10_SHARE_THRESHOLD_PERCENT`); category risk, high from 20 %; only when the total status is `priced`; items outside the total (Bedarfsposition ohne Gesamtbetrag) are skipped.

Implementation detail decided by the developer, with evidence: the reference for R08 and R09 is the median of the similar group **including the item itself**, not of the other items only. With "others only", one large outlier in a group of three made its normal neighbours look like outliers: on `8209.003_Leistungsverzeichnis_leer.X83` this gave 5 findings instead of 2 (for example OZ 05.01.47, quantity 2, against a median of 95 caused by OZ 05.01.36 with 175), and on `[NUMMER_001]_leer.X83` 5 instead of 2. The group median keeps both verified hits (05.01.36 and 05.01.37 on 8209.003).

## Consequences
All thresholds are constants in the rule modules (or the JSON config for R06) and can be tuned once an estimator reviews real findings. R05 flags 7 items of PROJEKT_004 and 2 of NUMMER_001 (all low). R09 and R10 are shown only on the synthetic priced fixture. Real-file counts are in [../CHANGELOG.md](../CHANGELOG.md).
