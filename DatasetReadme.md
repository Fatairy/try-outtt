# Challenge A dataset guide

This guide explains how the supplied files fit **Challenge A: AI-Powered Cost Estimation and BoQ Analysis** and how to navigate them when building or demonstrating a BoQ analysis tool. A BoQ is called a *Leistungsverzeichnis* (LV) in the German filenames.

## What the dataset is useful for

The original challenge dataset contains 44 files in `Dataset/Challenge A Dataset/`: 9 GAEB exchange files, 34 PDFs and one DOCX reference. They represent multiple trades and document forms, not 44 independent projects. The collection is best treated as source material for import, extraction, cross-format comparison and estimator-facing review.

| Challenge need | What these files offer | Practical use and limit |
| --- | --- | --- |
| Import and structure BoQs | Four X83 XML BoQs; one D83; two D84 bid files; two D86 award files; PDFs and a DOCX | Start with X83 for structured positions and hierarchy. Add fixed-width GAEB and PDF import after the initial flow. There is no XLS/XLSX sample in the original folder. |
| Detect errors and plausibility risks | Real item descriptions, quantities, units, hierarchy, remarks, and some priced records | Useful for parser checks and source-linked review. The supplied corpus has no verified item-level defect answer key, so it cannot by itself establish detection precision or recall. |
| Flag unclear scope and change-order potential | Technical descriptions and contractual/specification text across trades | Supports screening and demo examples, but predictions need item-level evidence and estimator review. The original BoQs do not include an execution change-order log. |
| Estimate prices and run what-if scenarios | Some submitted bid and award prices in GAEB and PDFs | Can seed a provenance-labelled project-price reference. These are sparse project observations, not a market-wide benchmark or a complete price history. |
| Learn from outcomes | Bid/award records and some project-specific commercial values | No source-level planned-versus-actual cost ledger or comprehensive change-order history was identified in the original 44 files. Supplementary outcome records are documented separately; their small size limits forecasting claims. |

## Directory layout and formats

All 44 original files are together in the flat directory `Dataset/Challenge A Dataset/`; there are no nested folders or dataset manifest alongside the source files.

| Extension | Count | Navigation cue |
| --- | ---: | --- |
| `.X83` / `.x83` | 4 | XML-based, unpriced BoQs. Parse into a hierarchy and item table; preserve item identifiers and source context. Letter case varies. |
| `.D83` | 1 | Fixed-width GAEB tender BoQ. |
| `.D84` | 2 | Fixed-width GAEB bid/price records; one is price-only and may need matching BoQ context. |
| `.D86` | 2 | Fixed-width GAEB award records, including descriptions, quantities and prices. |
| `.pdf` | 34 | Human-readable BoQ, offer or trade-document printouts. The 836 pages have text layers, useful for text extraction; keep page references for findings. |
| `.docx` | 1 | `LV-Positionen.docx`, a grouped work/measurement item reference, not an adjudicated defect list. |

### Structured GAEB starting points

The four XML files contain 753 `Item` nodes in total. These are structural counts, not labelled examples or guaranteed commercial-position counts.

| File | Item nodes | Suggested role |
| --- | ---: | --- |
| `GAEB-[PROJEKT_004].X83` | 50 | Small first import and demo candidate. `LV-Ausdruck-[PROJEKT_004].pdf` shares its placeholder stem and is a candidate print counterpart; confirm correspondence internally. |
| `8209.003_Leistungsverzeichnis_leer.X83` | 159 | Medium-size unpriced BoQ. Same-stem `.D83` is a candidate cross-format counterpart; audited quantities and units match by item identifier. |
| `[NUMMER_001]_leer.X83` | 248 | Larger unpriced BoQ and hierarchy/parser coverage. |
| `501-24-01_GAEB-XML_sas.x83` | 296 | Largest supplied XML BoQ; another namespace is used among the XML files, so test namespace handling. |

The XMLs provide position hierarchy, identifiers, quantities, units and descriptions, with remarks/specification references in some files. They contain no unit-price amounts. An absent amount must remain **unknown**, not be treated as zero. None reaches the 2,000-item scale mentioned in the project requirements.

The two `_leer` ("empty") X83 files and the `_leer` D83 are **not** empty templates: they contain 159 and 248 items with quantities and units. Do not skip them because of the filename.

### File headers, exchange phases and origin

Each phase below was read from the file content, not from the filename: `Award/DP` and `GAEBInfo` for XML, and record `00` for GAEB 90. In GAEB, phase **83** is the invitation to tender (*Angebotsaufforderung*), **84** the bid submission (*Angebotsabgabe*) and **86** the award (*Auftragserteilung*). Billing data uses other phases, none of which occurs here.

| File | Format | Phase | Project / LV in header | Created with, date |
| --- | --- | --- | --- | --- |
| `GAEB-[PROJEKT_004].X83` | XML, `DA83/3.2` (version 3.2) | 83 | anonymised | ORCA AVA 23.2.1, 2025-05-16 |
| `8209.003_Leistungsverzeichnis_leer.X83` | XML, `DA83/3.2` (version 3.2) | 83 | 8209.003 | ORCA AVA 25.0.4, 2024-02-27 |
| `[NUMMER_001]_leer.X83` | XML, `DA83/3.2` (version 3.2) | 83 | anonymised | ARCHITEXT Pallas, 2023-03-10 |
| `501-24-01_GAEB-XML_sas.x83` | XML, `200407` (version 3.1) | 83 | 501-24-01 | CaliforniaX V24.1.06, 2025-06-27 |
| `8209.003_Leistungsverzeichnis_leer.D83` | GAEB 90 | 83 (`83L`) | 8209.003, "Maschinentechnik - Anlagenbau", 27.02.24 | – |
| `[ORT_024] LV24069.D86` | GAEB 90 | 86 (`86L`) | 8209.003, "Maschinentechnik - Anlagenbau", 27.02.24 / 13.03.24 | – |
| `StBALV23040.D84` | GAEB 90 | 84 (`84L`) | LV `23A0051`, "Ringschluss Brunnenwasser", 15.03.23 | – |
| `StBALV23040.D86` | GAEB 90 | 86 (`86L`) | LV `23A0051`, same header as the D84 | – |
| `Angebot AN24-0305.D84` | GAEB 90 | 84 (`84K`) | anonymised, 25.11.24 | – |

Full namespaces: `http://www.gaeb.de/GAEB_DA_XML/DA83/3.2` and `http://www.gaeb.de/GAEB_DA_XML/200407`. Both are declared as the default namespace, so a parser must match elements by local name.

### GAEB 90 (D83/D84/D86) parsing notes

These files are not importable by the application yet (requirement F1.4, rank Could). Facts verified for a future importer:

- **Records:** every line is exactly 80 characters. Columns 1–2 hold the record type and columns 75–80 a running line number. Record types seen: `00`–`04`, `08`, `11`, `12`, `20`, `21`, `23`, `24`, `25`, `26`, `28`, `30`, `31`, `32`, `99`. Their usual GAEB 90 meanings, consistent with the counts here but not yet checked field by field: `00`–`08` header, `11`/`12`/`31` title start/text/end, `20` remark text, `21` item with quantity and unit, `23` unit and total price, `25`/`26` short and long text, `99` end.
- **Record `21` fields (verified on the 8209.003 D83/D86):** columns 3–11 hold the item identifier with space padding, e.g. `0101   1 ` and ` 8 1   1 `. Columns 24–34 hold the quantity as 11 digits, e.g. `00000001000` next to unit `St`, which suggests three implied decimals (1,000). Columns 35–38 hold the unit. Confirm the decimal convention and the other records' field positions against the GAEB 90 specification before relying on them.
- **Free-text block:** both `StBALV23040` files start with `T0`/`T1`/`T9` text records ("Ergänzung der Angebotsanforderung") *before* record `00`. A parser must not assume record `00` is the first line.
- **Price-only bid:** `StBALV23040.D84` has no item texts (record `21`/`25`/`26`), only 249 price records (`23`). It needs the `.D86` of the same LV for texts and quantities.
- **Encoding differs per file:** none is UTF-8. Four files use DOS code page umlauts (cp437/cp850: `ä` = `0x84`, `ü` = `0x81`, `ß` = `0xE1`). `Angebot AN24-0305.D84` uses Windows-1252 (`ä` = `0xE4`, `ß` = `0xDF`, `²`/`³`). Detect the encoding per file before decoding.

## How to navigate the rest of the files

- **Trade coverage:** `LV_00_...pdf` through `LV_23_...pdf` are trade/section documents spanning earthworks, concrete and precast work, painting, floor finishes, roofing/waterproofing, electrical, plumbing/heating, drywall, screed, doors/gates, joinery and sanitary partitions. Numbering has gaps and lettered sections; it is not a completeness guarantee.
- **Likely related files:** matching stems suggest useful comparison candidates: `Angebot AN24-0305.D84` with its PDF, `StBALV23040.D84` with `.D86`, and the 8209.003 D83/X83 pair. Confirm internal project and item identifiers before joining. Filename similarity alone does not prove equivalent versions.
- **Verified pairs by header:**
  - `StBALV23040.D84` (bid) and `.D86` (award) carry the same LV number `23A0051` and title. Use them to compare the bid with the award.
  - `[ORT_024] LV24069.D86` is the **award of project 8209.003**, the same project as the 8209.003 D83/X83 tender, even though the filenames share nothing. All 159 tender items reappear in the award with an identical quantity/unit field. The award adds 38 items, all under title 8. These are the 38 zero-quantity review candidates below. The three files cover one project from tender to award in two formats.
- **Priced source records:** the StBALV D84/D86 pair has 249 matching price-record identifiers and EP/GP fields, useful for import consistency checks. This repeated bid/award pair is not 498 independent market observations. Other offer/award records and some PDFs also contain prices.
- **Review candidates:** `[ORT_024] LV24069.D86` contains 38 records with zero quantity and blank unit, corroborated in the price records. They cluster in a section that may have a legitimate unit-rate-only purpose. Treat them as review candidates, not confirmed defects.
- **DOCX reference:** `LV-Positionen.docx` groups item identifiers, descriptions and units. It has no expected findings, check IDs, correction rationale or reviewer verdict.

## Recommended challenge workflow

1. Parse `GAEB-[PROJEKT_004].X83` first and retain the original file, hierarchical position ID, item text, quantity, unit and source location with every extracted row.
2. Show findings against evidence from the source (position and text; page for PDFs), so an estimator can verify them quickly.
3. Add fixed-width GAEB and PDF inputs using the same normalized item model; use candidate pairs above for controlled consistency checks.
4. Keep deterministic checks (such as required fields, arithmetic and duplicate identifiers) distinct from model-assisted judgments about scope ambiguity, contradictions or change-order potential.
5. Treat unreviewed items and suspicious fields as unknown/review-needed. Do not present them as labelled defects or claim measured accuracy without approved labels.

## Data gaps and supplementary material

The original directory does not contain an Excel sample, a verified faulty-item answer key, or a comprehensive actual-cost/change-order dataset. It does contain project bid/award prices that may support a limited internal reference-price feature after validation. Avoid presenting those prices as market benchmarks or as actual execution costs.

The repository has separate supporting data and audits: [`docs/dataset_availability.md`](docs/dataset_availability.md) gives the detailed availability assessment; [`docs/data_inventory.md`](docs/data_inventory.md) lists parser starting points and evaluation status; [`docs/ground_truth_audit.md`](docs/ground_truth_audit.md) covers label gaps and review candidates; [`docs/external_data_report.md`](docs/external_data_report.md) describes supplementary historical-cost examples, documented faulty-case seeds, public price references and the derived project-price catalogue. These supplements are distinct from the original 44 files and have their own provenance and limitations.
