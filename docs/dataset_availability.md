# What is actually available in the Challenge A dataset

Audited on 20 November 2026 against the four delivery categories supplied by the user.

Project: `/Users/omarelfatairy/Desktop/My Computer/D/Mechatum`.
Input directory: `Challenge A Dataset/`.

**Enrichment update:** the original-delivery audit below has now been supplemented with a 720-row extracted local price catalogue, 7 public historical-cost/change observations, 5 documented faulty-BoQ case seeds and 21 public price/planning references. See [external_data_report.md](external_data_report.md) for the current added datasets, quality checks and exact paths. The table below describes what was in the original 44 files.

Active evaluation update: ground truth now uses a reviewed subset of the existing BoQs; see [ground_truth_plan.md](ground_truth_plan.md). The 91 selected items are pending annotation. External examples and synthetic fixtures are separate; unreviewed data is unknown, not negative.

## Availability against the promised categories

| Expected category | Actual availability | Evidence and practical meaning |
| --- | --- | --- |
| Anonymized sample BoQs from different trades and project sizes, GAEB preferred | **Available** | 9 GAEB files, 34 PDFs and one DOCX reference. Four structured XML BoQs have 50–296 items each; PDFs range from 1–136 pages. Files cover numerous construction trades and use anonymization placeholders in several identifiers. These are file representations, not 44 independent projects. |
| Optional historical project data: planned vs. actual costs and change-order summaries | **No explicit dataset found** | There are bid/award records and project price observations, but no identified actual-cost ledger, planned/actual comparison or historical change-order summary. General invoice and change-order clauses in a tender are not historical project outcomes. |
| Real-world examples of faulty BoQ items | **Source examples and candidate anomalies are available; verified labels are not supplied** | The files provide real BoQ content to review. The DOCX is a selected/grouped item reference, without a statement explaining which items are faulty. Candidate structural anomalies in a legacy award file are described below. No explicit solution file maps items to expected R/L/N findings. |
| Unit-price catalogues or benchmarks, if available | **Project prices available; no standalone catalogue/benchmark found** | Four D84/D86 files contain filled price records. At least two PDFs contain filled item prices. These can seed an internal reference-price collection after validation. STLB-Bau references in XML identify specifications, not monetary benchmark values. |

The useful distinction is between the **source data already delivered**, which can support the application, and a **verified evaluation answer key**, which is not present. A missing answer key does not make the BoQs unusable.

## 1. BoQ files and how they are presented

| Format | Files | What they contain | How to use/view them |
| --- | ---: | --- | --- |
| X83 XML | 4 | Hierarchy, item numbers, quantities, units, short/long descriptions, remarks and some specification references. No UP/IT price amounts. | Parse locally into a tree and item table. Start development here; a text editor can inspect the XML, while a GAEB viewer provides a construction-oriented view. |
| D83 | 1 | Unpriced tender BoQ in GAEB 1990 fixed-width records. | Use a GAEB 90 importer/viewer; it is readable text, not XML or an opaque binary. |
| D84 | 2 | Submitted bid prices; one contains price-only records that require the matching BoQ context. | Join by item identifier after confirming project/version identity. Do not expect all descriptions or quantities in every D84. |
| D86 | 2 | Award/order BoQs with item text, quantities and price records. | Parse as GAEB 1990 and retain source provenance and item flags. |
| PDF | 34 | Tender/BoQ printouts and offers; all 836 pages have text layers. | View directly; preserve page locations when extracting into the common data model. Filled and blank price columns both occur. |
| DOCX | 1 | Grouped work/measurement item list, 69 paragraphs, 45 list-format paragraphs and 36 OZ-like references. | Open as a document or extract paragraphs. Useful domain context; not currently a scored answer key. |

The XML files provide **753 Item nodes across four BoQs**:

| File | Items | Category/title nodes | Pricing |
| --- | ---: | ---: | --- |
| `GAEB-[PROJEKT_004].X83` | 50 | 4 | Unpriced |
| `8209.003_Leistungsverzeichnis_leer.X83` | 159 | 28 | Unpriced |
| `[NUMMER_001]_leer.X83` | 248 | 32 | Unpriced |
| `501-24-01_GAEB-XML_sas.x83` | 296 | 25 | Unpriced |

The category counts are raw hierarchy-node counts, not independently adjudicated numbers of commercial titles. The two XML namespaces differ; the importer must handle both. One XML includes an embedded equipment photo. It is source context, not a solution sheet.

Trade coverage is visible in the supplied PDF names and content: earthworks/structural work, precast stairs and concrete elements, painting, several floor finishes, tiling/natural stone, roofing/waterproofing, electrical work, plumbing/drainage/heating, drywall, screed, doors/gates, joinery and sanitary partitions. The collection therefore supports testing varied vocabulary, units and layouts. Full anonymization was not the subject of this availability audit.

## 2. Historical project data

There is **some project-specific commercial data**, especially offers and awards. There is no identified dataset containing what a project actually cost after execution, with corresponding planned values, dates and cost categories. There is also no identified change-order log with claim IDs, reasons, requested/approved amounts and final outcomes.

The `StBALV23040.D84` / `.D86` pair is particularly useful: all 249 price-record identifiers and EP/GP fields match. It can test cross-file consistency and source-price extraction. Because the values match and no actual-cost outcomes are supplied, it does not constitute a planned-versus-actual cost history.

PDF occurrences of terms about invoices, extra costs or later work were checked in context. They describe contractual procedures or specification requirements rather than a supplied project-performance dataset. The corpus should therefore not be presented as evidence for forecasting cost overruns or validating change-order outcomes.

## 3. Faulty items and ground truth

The supplied XMLs have positive numeric quantities, nonblank units, nonempty local description fields and no duplicate full-hierarchy item identifiers in the basic audit. This is a narrow structural observation; it does not establish that the quantities, units or technical specifications are correct, or that every catalogue check passes.

In `[ORT_024] LV24069.D86`, **38 of 197 item records have quantity zero and a blank unit**, with a filled unit price and zero total price. The zero quantity was confirmed independently in each matching price record. The quantity/unit column interpretation also matches all 159 items in the separate D83/X83 pair, and all 249 quantities agree across item/price records in the StBALV D86.

These are concrete **R01/R02 review candidates**, not certified faulty items. They cluster in the final section after 159 nonzero-quantity items, so a section of additional/unit-rate-only work is a possible explanation. The item flags alone do not settle contractual intent. Review the section and its preliminary remarks before approving any defect labels. This is useful real-world test material precisely because a detector must distinguish a suspicious field from a justified finding.

`LV-Positionen.docx` groups item identifiers, brief work descriptions and units, sometimes with alternative pipe combinations. It has no defect verdicts, expected check IDs, correction rationale, severity or reviewer decision. The organizer should confirm whether these are intended to point to faulty cases or simply illustrate work chains.

All 34 PDFs were inspected for text, annotations and embedded files; all 836 pages were extracted using two engines. There are zero annotations and zero embedded attachments. Apparent `R10` labels are slip-resistance classes for flooring. The Pages package likewise contains no separate solution JSON or embedded test BoQ.

The requirements document describes a participant-created, approximately 150-item demo with 25 deliberately inserted errors and a solution file. It names `data/ground_truth.json` as a planned artifact; no such file was supplied. Detailed evidence and qualifications are in [ground_truth_audit.md](ground_truth_audit.md).

## 4. Available prices versus a price catalogue

| Source | Price records / confirmed content | Interpretation |
| --- | --- | --- |
| `Angebot AN24-0305.D84` | 274 price records | Submitted project offer prices. |
| `StBALV23040.D84` | 249 price records | Price-only bid; pair with its matching BoQ context. |
| `StBALV23040.D86` | 249 price records | Award data; the same 249 identifiers and prices as the D84. |
| `[ORT_024] LV24069.D86` | 197 price records | Award/source prices; preserve zero/blank field distinctions and item flags. |
| `Angebot AN24-0305.pdf` | Filled EP/GP confirmed, including PDF page 3 | Priced offer printout. |
| `Abgabe LV.pdf` | Filled EP/GP confirmed, including PDF page 70 | Priced BoQ/offer content. |

There are 969 legacy price records across the four files, **including the repeated 249-row bid/award pair**. This is not a count of 969 independent market observations. PDF printouts can duplicate GAEB content as well. Price records are not necessarily billable/nonzero totals for every item.

A usable internal reference table could be derived with item text, normalized unit, unit price, project/source, provenance and a reliable date where available. Keep it labelled **prices from supplied project documents**. It would still lack the breadth, independent validation and normalization required for a market-price benchmark. Specification catalogues such as STLB-Bau do not turn the unpriced XML files into priced data.

## What this supports now

The current data is sufficient for GAEB import, tree/table browsing, source-linked checks, real-file robustness testing and text/risk screening. It also contains prices that can support later priced-BoQ features once imported correctly. A controlled synthetic benchmark can exercise arithmetic and price scenarios while those import paths are developed.

It does not currently support a verified claim of detection accuracy, planned/actual historical analysis, or a market-price benchmark. Those require additional labels or data, not just another model.

The most efficient next steps are to build the first parser flow against the 50-item X83, retain the real files as regression inputs, review the legacy candidate anomalies, and obtain or create the explicitly documented evaluation set. Ask the organizer for the intended role of the DOCX, any answer key, any actual-cost/change-order history and any independent price reference. Their availability outside this supplied folder is unconfirmed.

For a public parser conformance supplement, [BVBS publishes certification files and reference PDFs](https://bvbs.de/zertifizierungen/). Those test exchange handling, rather than this challenge's defect-detection labels. The [official GAEB schema/checker resources](https://www.gaeb.de/de/service/downloads/gaeb-datenaustausch/) support format validation.

## Audit coverage and files

All 44 business files were inspected by format: complete XML elements/attributes/comments; full legacy record byte coverage and terminators; all PDF text layers/object structures with representative visual review; and the complete DOCX body/package. The Pages document was exported natively and its package/IWA data inspected. No source was modified, and no source BoQ text was sent to an external inference API by this audit.

See [data_manifest.json](data_manifest.json) for every source filename, size, SHA-256 hash and structural counts; [pdf_docx_audit.md](pdf_docx_audit.md) lists all PDF page counts; [legacy_gaeb_audit.md](legacy_gaeb_audit.md) explains legacy records. This is a thorough data-availability audit, not an exhaustive construction-expert verdict on every item.
