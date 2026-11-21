# F1.3: PDF import (text layer, rule-based, marked uncertain)

Status: on hold by user request; snapshot on `codex/pdf-upload-wip`, not merged into `main`.

This is a concise, sanitized archive of the approved planner result recovered from workflow `wf_5ca95ef4-27b` during the Codex continuation on 21 November 2026. It preserves the approved scope and 14 tasks. The verbatim plan remains outside Git because it contains source-derived examples; no private item text or prices are reproduced here. Final decisions, refinements and measured results are in [ADR 0012](../adr/0012-f1-3-pdf-import.md) and [CHANGELOG](../CHANGELOG.md).

## Approved scope

The user requested PDF reading on top of committed milestones 1-3, ahead of work-order step 7, and delegated conservative defaults. Add an interim deterministic pdfplumber text-layer importer, page/line evidence, German errors, partial results and visible uncertainty. Rules R01-R10 remain unchanged. Model structuring is deferred to milestone 4; there is a named extension point with no placeholder output. Do not add OCR, relative-OZ reconstruction, LLM checks, scoring/reports, scenarios, DOCX or price-reference features.

## Tasks and acceptance

| Task | Approved work | Completion evidence |
|---|---|---|
| T0 | Add the pdfplumber dependency and lockfile | Dependency loads; suite passes |
| T1 | Correct GAEB 90 closing-record counts to use distinct raw OZ | Duplicate and mismatch regression tests |
| T2 | Share German number parsing while preserving Excel behavior | Numeric and Excel tests |
| T3 | Build synthetic PDFs in code without an extra writer dependency | Round-trip, textless and damaged fixtures |
| T4 | Extract page/line text; remove page furniture; handle unreadable pages and German errors | Extraction and privacy tests |
| T5 | Classify closing, bare, glued and combined quantity/price lines | Positive and negative classification tests |
| T6 | Assemble the common BoQ model, hierarchy, remarks and unknown prices; retain source evidence | Synthetic import tests; no invented values |
| T7 | Add compatible schema fields and PDF API dispatch; mark every PDF finding uncertain | API and stored-project compatibility tests |
| T8 | Compare six paired PDF/GAEB sources and sweep all 34 PDFs | Dataset-gated equivalence and refusal tests; largest-file API limit 15 seconds |
| T9 | Survey all PDFs using counts and filenames only | Per-file support and source-agreement tables |
| T10 | Accept PDF in the UI; show uncertainty and page numbers | Frontend tests and production build |
| T11 | Exercise real PDF upload, findings and evidence navigation | Browser e2e trial plus existing format flows |
| T12 | Update README, ADRs, audit and changelog | Explicit limitations and unchanged label status |
| T13 | Verify, review, trial, commit and push | Final backend suite after documentation; frontend/build/e2e; safe staged paths; non-force push |

## Accepted defaults and limits

- PDF structuring is an interim rule-based implementation; model fallback is deferred.
- Unit-price-only items have unknown total and are excluded from totals unless source semantics state otherwise; type requires an explicit marker.
- Relative-OZ layouts may be partial or refused with page locations.
- Free text belongs to the current title/document, rather than being guessed into the next item.
- Units stay as printed; comparison normalization is test-only.
- Every PDF import and finding is marked uncertain, without invented confidence scores.
- Evaluation uses the selected real-data subset only after reviewer approval. Current state: 91 selected items, 0 approved labels, `evaluation_ready=false`; defect accuracy is not measured.

## Continuation review

Five API regressions confirmed that ungrouped German prices and negative quantities were previously dropped. The classifiers now preserve both; negative quantities reach R01. New source-price literals were removed from tests/docs; expected real-file totals are read from the source at runtime. Verification results are recorded in the changelog. Frontend review approved; final backend sign-off remains pending. Completion and merge were paused by the user. Milestone 4 remains next on main.
