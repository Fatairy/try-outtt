# GAEB Data Handoff

## Task context

A set of nine GAEB DA files for a hackathon challenge: AI-powered cost estimation and bill of quantities (BoQ) analysis. The goal is to parse these files, detect errors, assess risk, and flag change order potential. This file summarizes what has been verified so far so the next agent can continue without re-reading everything.

## Verification status

- The phase of each file was verified from its **content header** (record 00 for D files, GAEBInfo / root namespace for X files), not from the filename or extension.
- Only the **first lines** of each file were inspected. Full parsing, line-item counts, and error detection have not been done yet.
- The two large D files and the large X files were read only at the header level because they exceed the single-read size limit.

## Verified inventory

| # | Filename | Format | Phase (from header) | Notes |
|---|----------|--------|---------------------|-------|
| 1 | `[ORT_024]LV24069.D86` | D (plain text, GAEB 90) | 86 (billing) | Header: `86L`, project `8209.003`, date 27.02.24 / 13.03.24 |
| 2 | `8209.003_Leistungsverzeichnis_leer.D83` | D (plain text) | 83 (order) | Header: `83L`, project `8209.003`, "Maschinentechnik - Anlagenbau", 27.02.24. Name says "leer" (empty) but header identifies a real project. Check for line items. |
| 3 | `8209.003_Leistungsverzeichnis_leer.X83` | X (XML, DA83 namespace, v3.2) | 83 (order) | Same project number and label as #2. Likely the XML counterpart of #2. Created 2024-02-27 with ORCA AVA 25.0.4. Compare content with #2. |
| 4 | `[NUMMER_001]_leer.X83` | X (XML, DA83 namespace, v3.2) | 83 (order) | Name says "leer". Created 2023-03-10. Check for line items. |
| 5 | `501-24-01_GAEB-XML_sas.x83` | X (XML, **2004 namespace**, v3.1) | 83 (order) | Uses the older schema `GAEB_DA_XML/200407`, which differs from the DA83 3.2 files. Parsers must handle both schema versions. Created 2025-06-27. |
| 6 | `GAEB-[PROJEKT_004].X83` | X (XML, DA83 namespace, v3.2) | 83 (order) | Created 2025-05-16 with ORCA AVA 23.2.1. Project name is anonymized. |
| 7 | `StBALV23040.D84` | D (plain text) | 84 (offer) | Header: `T0`/`T1` text records, then a `84L23A0051` record. Titled "Ergänzung der Angebotsanforderung" (supplement to request for offer). Construction site description: Immerwahrstraße, "Ringschluss Brunnenwasserleitung" section. Same LV as #9 in a different phase. |
| 8 | `Angebot_AN24-0305.D84` | D (plain text) | 84 (offer) | Header: `84K`, "WV ... FWL ..." (project and location anonymized), dated 25.11.24. Name "Angebot" (offer) matches the phase. |
| 9 | `StBALV23040.D86` | D (plain text) | 86 (billing) | Same LV as #7, billing phase. Compare with #7 to see how quantities and prices changed from offer to billing. |

## Important corrections to earlier notes

- The earlier flag on `Angebot_AN24-0305.D84` as a possible phase mismatch was **wrong**. The header says phase 84 (offer), which matches the filename.
- Phase 84 is the **offer** phase. Earlier notes called it "offer / measurement". Treat it as offer. Verify against the current GAEB specification before using it in logic.
- Files labeled "leer" (empty) may contain real data. Do not skip them.

## Paired files to compare

- **#7 and #9:** `StBALV23040` in phase 84 (offer) and 86 (billing). Same LV. Useful for detecting quantity changes, price changes, or change orders between offer and billing.
- **#2 and #3:** `8209.003` in D and X format, phase 83. Same LV in two formats. Useful for validating the parser (both should produce the same data).
- **#1 and #2/#3:** `8209.003` project, phase 86 (billing) vs phase 83 (order). Different phases of the same project.

## Format notes for parsing

- **D files (GAEB 90, fixed-width):** Records begin with a two-digit record type (`00`, `01`, `02`, `03`, `04`, `08`, `T0`, `T1`, `T9`, and item records such as `23`/`32`). Line item records carry fixed-width fields for position numbers, quantities, unit prices, and totals. Column positions must be confirmed from the GAEB 90 spec or sample inspection. Some files use a different encoding (cp437 or Windows-1252 umlauts), so detect encoding before parsing.
- **X files (XML):** Two schema families are present:
  - DA83 3.2 (`http://www.gaeb.de/GAEB_DA_XML/DA83/3.2`): files #3, #4, #6
  - 2004 schema (`http://www.gaeb.de/GAEB_DA_XML/200407`, version 3.1): file #5
  Parse with `lxml` and handle the namespace per file.

## What the next agent should do

1. Fully parse each file. Report line-item counts, position numbers, quantities, and unit prices.
2. Confirm the phase for each file from its full content, including any record that contradicts the header.
3. Compare the paired files listed above and report any differences in quantities, prices, or item descriptions.
4. Check the "leer" files for line items. Report whether they are empty templates or contain real data.
5. Run error detection on the structured data (missing items, unclear descriptions, contradictions, typos) and risk checks (imprecise scopes, unusual quantities, likely change order or dispute risks).
6. Report findings per file, and cite file name and position number for each finding.

## Known gaps

- Full contents of all files have not been parsed.
- Line-item counts and totals are not yet verified.
- Exact field layout for the D-format records has not been confirmed against the GAEB 90 specification.
- Phase 84's official definition has not been confirmed against the specification.
- The `[NUMMER_001]_leer.X83` file and the `8209.003_…leer` files have not been checked for data content.
