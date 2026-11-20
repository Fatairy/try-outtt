# Ground-truth audit and data plan

Audited: 20 November 2026. Project: `/Users/omarelfatairy/Desktop/My Computer/D/Mechatum`.

Enrichment update: external documented cases and historical/price references have since been collected; see [external_data_report.md](external_data_report.md). They are separate from labels for the original supplied BoQs and do not change the answer-key finding below.

Current user direction: use the reviewed real-data subset described in [ground_truth_plan.md](ground_truth_plan.md). A 91-item selection and unreviewed draft have now been created. This does not create approved labels or change the historical finding that no answer key was supplied.

## Finding

**No explicit, verified answer key for the 24 checks was found in the supplied dataset or the Pages package.** The 44 dataset files contain source BoQs, tender/bid/award data and an item reference. Some provide useful references for checking extraction, but none supplies an adjudicated mapping of file, item, check ID and expected finding.

This conclusion means “no labelled benchmark found in these files.” It does not mean the real BoQs contain no mistakes, or that the organizer has no separate solution file. Every PDF page was checked through its text and object structure; visual review was sampled, rather than an expert review of every construction item.

## What the Pages document actually says

Source: `../Challenge_A_Requirements_EN_AR.pages`, headings “Approach”, “Test data and acceptance”, “Briefing for Claude Code” and “Preparation before the event”. The native Pages PDF export has 11 pages. Page 7 sets out the test-data requirements; pages 8–9 contain the CLAUDE.md template.

The document proposes creating an **own demo BoQ** with approximately 150 items, exporting the same BoQ as GAEB XML, Excel and PDF, inserting 25 documented errors, and recording each error's item number and check ID in a solution file. It separately calls for a load BoQ with at least 2,000 items. The paths `data/demo_lv.*`, `data/ground_truth.json` and `data/load_lv.xml` occur in the proposed project layout. They are references to planned artifacts, not embedded files or evidence that those artifacts were supplied.

The acceptance targets are at least 20 of 25 built-in errors detected, and no more than one in five high-severity findings unjustified. These are requirements, not measured performance. The Pages document provides no download URL for an official challenge answer key.

The extracted requirements retain 26 functional requirements and all 24 check definitions in [requirements.md](requirements.md) and [check_catalouge.md](check_catalouge.md).

## Coverage and evidence

| Material | Inspection | Result |
| --- | --- | --- |
| Pages package | All 410 ZIP entries listed; all IWA streams decompressed and scanned; native Word/PDF export compared | No embedded JSON, spreadsheet, GAEB, PDF, DOCX or nested ZIP data file. Ground-truth references describe the planned demo. |
| Four X83 files | Parsed all elements, attributes and comments; searched label terms and check IDs | 753 Item nodes in total, across four files. All lack UP unit-price nodes. No expected-finding label set or check-ID mapping found. |
| Five D83/D84/D86 files | Full-byte record inspection, internal edition/phase headers, record types, terminators, container signatures and text indicators | GAEB 1990 fixed-width text, not opaque binary containers. All bytes belong to ordinary records; no trailing payload or private 70–89 record types. |
| 34 PDFs | All 836 pages extracted with pypdf and independently with PDFium; regular/compressed objects, attachments and annotations inspected | All pages have text; zero annotations and zero embedded attachments. No explicit answer key found. Six representative/indicator-bearing pages visually checked. |
| LV-Positionen.docx | Entire body and package inspected, including comments, hidden runs, revisions and embedded parts | Grouped work/measurement item list; no defect verdicts, check assignments or solution attachment. |

The Pages export's visible body is English despite the EN_AR filename. Internal calculation data contains short Arabic labels; no complete Arabic answer key or separate dataset was found there. The only non-index Pages assets are stock fill images, a bullet image, metadata and document previews.

One XML file embeds a JPEG. It was decoded and viewed: an equipment photo, not an answer sheet. Search hits for “Lösung” in XML are ordinary specification wording, without expected outcomes or check assignments. Ten PDF `R10` hits are flooring slip-resistance classes, not catalogue labels. A `Prüfbericht` reference is part of a technical specification, not a report adjudicating BoQ defects.

For per-file evidence, see [data_inventory.md](data_inventory.md), [legacy_gaeb_audit.md](legacy_gaeb_audit.md), [pdf_docx_audit.md](pdf_docx_audit.md) and [data_manifest.json](data_manifest.json). Source documents were not modified. Reports retain structure and counts rather than source prices, contact information or complete BoQ passages.

## Useful references already available

| Existing data | Practical use | Limit |
| --- | --- | --- |
| `GAEB-[PROJEKT_004].X83`, 50 items | First real-file parser/upload smoke test | No expected defect labels; unpriced. |
| Same-stem 8209 D83 and X83, 159 items each | Candidate cross-format extraction comparison | Matching item counts alone do not establish field equality. |
| `StBALV23040.D84` and `.D86` | All 249 priced item identifiers and EP/GP fields match; test identifier joins and price extraction | Source prices are not certified market prices or defect verdicts. D84 is price-only and needs BoQ context. |
| PDFs, including GAEB-related filenames | Test PDF extraction, layout handling and source navigation | Verify document identity/version and item alignment before treating files as equivalent. |
| `LV-Positionen.docx` | Domain vocabulary, grouping and possible work-chain context | Its selected items are not automatically positive error labels; intended role remains unconfirmed. |

Missing prices in the X83 files must remain unknown, not be converted to zero and reported as pricing errors. Prices in D84/D86 are bid/award observations. Source quantities likewise do not prove that the physical quantity is correct. These distinctions prevent false claims about “ground truth”.

The later field audit identified 38 items with zero quantity and blank unit in `[ORT_024] LV24069.D86`, corroborated by the same-OZ price records. They form a final section that may have a legitimate unit-rate-only purpose. They are R01/R02 review candidates, not supplied solution labels. See [dataset_availability.md](dataset_availability.md) for the evidence and context.

## Where to obtain the missing data

1. **For an official challenge answer key, ask the organizer or dataset owner.** Request a mapping of source file/version, OZ/item number, check ID, expected outcome, evidence and reviewer rationale; ask whether the set is exhaustive or only contains selected known issues. Also ask what `LV-Positionen.docx` is intended to represent, whether priced XML/Excel versions exist, and whether the 25-error demo and 2,000-item load case are supplied or participant-created. Their existence outside this folder remains unconfirmed.
2. **For parser conformance examples, use the public [BVBS certification files](https://bvbs.de/zertifizierungen/).** The page lists XML 3.3/3.2 test files and reference PDFs, including X83/X84 for construction execution and X81/X84/X86 for AVA. These exercise GAEB exchange handling; they do not supply the challenge's R/L/N answer key. Public download availability does not by itself establish redistribution rights; retain provenance and check the applicable terms before including files in a published repository.
3. **For schema validation, use [GAEB's official schemas and documentation](https://www.gaeb.de/de/service/downloads/gaeb-datenaustausch/).** Its checker performs schema validation; it does not establish construction-risk correctness. Obtain schemas matching the input versions, including the older namespace used by one supplied XML file.
4. **For the primary benchmark, review the existing-data subset in [ground_truth_plan.md](ground_truth_plan.md).** Preserve source items and context; annotate outcomes with evidence. Synthetic fixtures remain separate unit/load tests. Keep model-proposed candidates separate from approved labels.

No external sample data was downloaded into the supplied dataset during this audit. The existing real files remain the appropriate robustness corpus; public conformance files and synthetic benchmarks should be kept separately with provenance.

## Efficient implementation sequence

1. **Import first:** build the narrow GAEB upload-to-findings flow using the existing 50-item X83. Assert the independently counted item total, preserve hierarchy/remarks/source locations, and handle absent prices explicitly. Add focused synthetic hit/non-hit fixtures for the first rules. This work can proceed without a full semantic answer key.
2. **Review a real-data subset:** use the selected 50-item X83 plus complete priced titles 7 and 8 (41 items) from the D86. Keep full source documents as context. Record reviewed item/check and title/document scopes; do not crop context, insert faults or require 25 positive labels.
3. **Approve labels:** for each case retain dataset kind, file hash/version, case ID, check ID, affected item(s) or scope, expected outcome, evidence/source location, rationale and reviewer status. Include reviewed non-hit cases. Missing-item findings need an explicit title/work-chain scope. Draft or model-generated labels must not enter scored evaluation until approved.
4. **Evaluate independently:** match findings by file/case, check ID and affected item set or scope; deduplicate repeats. Report TP, FN, FP, recall and precision. Recall is TP/(TP+FN), with an 80% target once sufficient approved positives exist. Use the actual denominator; no positives means undefined recall. Measure high-severity precision on reviewed findings. If annotation coverage is partial, unlabelled findings require review rather than automatic false-positive classification. Until approved labels exist, report accuracy as **not measured**.
5. **Load-test separately:** generate at least 2,000 unique, valid items from synthetic templates. Measure rule runtime and full analysis separately, then confirm cached replay. Replicating real records or merely adding up items from several files is not a 2,000-item single-file benchmark. Synthetic repetitions can overstate cache performance, so use varied content and separate cold and warm runs.

Keep alternate formats and related project files in the same evaluation partition. Otherwise the same BoQ can leak between development and held-out tests. There is no need to fine-tune a model before implementing this workflow.

## Required status for Kimi

- Ground-truth answer key: **not found in supplied files**.
- Active real-data subset: **91 items selected; 0 approved labels; draft not ready for scoring**.
- Synthetic rule/load fixtures: **separate from the primary ground truth**.
- Excel sample: **not supplied**.
- Single XML load file with 2,000+ items: **not supplied**.
- Real input data for parser development: **available**.
- Current defect-detection accuracy and runtime acceptance: **not measured**.

Never invent an official answer key, mark the app's own predictions as verified labels, or claim the acceptance targets have passed without the relevant files and test results.
