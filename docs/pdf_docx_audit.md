# PDF and DOCX ground-truth audit

Source: `/Users/omarelfatairy/Desktop/My Computer/D/Mechatum/Challenge A Dataset`. Read-only audit; source files were not modified.

## Conclusion

No verified defect-label answer key was found in the 34 PDFs or the DOCX. These files supply source bills of quantities, tender/offer documents and a grouped item reference. They do not provide an adjudicated mapping of source document + OZ/item + check ID + expected finding + supporting rationale. This conclusion concerns the accessible corpus, not an assurance that the documents contain no real defects.

## What was inspected

- Every PDF: all 836 pages, extracted text with two independent engines (pypdf and PDFium). Every page has a text layer. PDFium extracted 1,603,876 characters in total.
- Every PDF: page annotations, attachment name trees, regular and compressed PDF-object dictionaries, file specifications, embedded-file structures, associated-file entries, JavaScript/RichMedia, AcroForm/XFA and optional-content markers.
- Findings: zero PDF annotations, zero embedded attachments, and no embedded-file or associated-file structures. No error-comment layer or hidden answer-key attachment was found.
- All text: explicit ground-truth/answer-key/expected-results terms in English and German, benchmark/annotation terms and R01–R10/L01–L06/N01–N08 check IDs.
- Visual samples: LV-Ausdruck-[PROJEKT_004].pdf p3; Angebot AN24-0305.pdf p3; LV_02_PVC_Fussbodenbelag.pdf p5; HEM2301-2_Gesamt-LV.pdf p71; LV_08_Fliesen_und_Natursteinarbeiten.pdf p4; LV_20_Bodenbelagsarbeiten.pdf p5. These show ordinary conditions, priced line items and technical specifications.
- DOCX: complete body, ZIP-part inventory, comments, embedded parts, tracked insertions/deletions and hidden runs. Body content was also reviewed as a compact visual text layout.

## False positives resolved

| File | PDF page(s) | Search indicator | Actual role |
| --- | --- | --- | --- |
| HEM2301-2_Gesamt-LV.pdf | 71 | Prüfbericht | Testing-report reference field within a technical specification; no BoQ defect verdict. |
| LV_02_PVC_Fussbodenbelag.pdf | 5, 8 | R10 (4 matches) | Slip-resistance classification for flooring; not check R10 from the requirements. |
| LV_08_Fliesen_und_Natursteinarbeiten.pdf | 4 | R10 (2 matches) | Slip-resistance classification for tiles. |
| LV_20_Bodenbelagsarbeiten.pdf | 5, 9 | R10 (4 matches) | Slip-resistance classification for flooring. |

No explicit ground-truth/answer-key/golden-dataset term was found. No check-ID match other than the construction-specification R10 coincidences was found.

## LV-Positionen.docx

The DOCX contains 69 paragraphs (2,160 extracted characters including paragraph separators), 45 list-format paragraphs and 36 OZ-like references. It groups short item descriptions and units into work/measurement categories and sometimes indicates alternative combinations of pipe items. It has no tables, comments, hidden text runs, embedded files, tracked insertions or tracked deletions.

This is useful domain context and may support reviewing work chains or item grouping. It is not presently a ground-truth test set: it supplies no finding verdict, check assignment, reason that an item is defective, expected correction, severity, exhaustive scope, reviewer identity or acceptance decision. Ask the organizer what the list was intended to demonstrate before treating the selected items as positive labels.

## Per-file PDF inventory

All rows have zero annotations and zero attachments. “Text characters” is pypdf body extraction, not the independent PDFium count.

| PDF | Pages | Text characters |
| --- | ---: | ---: |
| Abgabe LV.pdf | 91 | 218,263 |
| Angebot AN24-0305.pdf | 27 | 30,533 |
| HEM2301-2_Gesamt-LV.pdf | 136 | 253,114 |
| LV-Ausdruck-[PROJEKT_004].pdf | 22 | 27,109 |
| LV-Schachtbauwerk.pdf | 14 | 29,597 |
| LV_00_Roh_und_Erdauarbeiten.pdf | 68 | 138,012 |
| LV_01_Fertigteiltreppen.pdf | 3 | 4,733 |
| LV_02_PVC_Fussbodenbelag.pdf | 10 | 21,000 |
| LV_03_Malerarbeiten.pdf | 17 | 34,186 |
| LV_04_Porenbetonfassade.pdf | 5 | 9,861 |
| LV_05_[FIRMA_096].pdf | 1 | 1,247 |
| LV_06_Kautschukboden.pdf | 5 | 9,256 |
| LV_07_Teppichboden.pdf | 5 | 7,895 |
| LV_08_Fliesen_und_Natursteinarbeiten.pdf | 14 | 25,473 |
| LV_09_Porenbetondach.pdf | 4 | 6,892 |
| LV_10_Stahlbetonfertigeile_Stuetzen_Binder.pdf | 6 | 11,897 |
| LV_11_Stahlbetonfertigeile_Sandwichsockel.pdf | 4 | 7,913 |
| LV_12_Dachabdichtung.pdf | 11 | 21,537 |
| LV_13_ELT.pdf | 58 | 114,925 |
| LV_14_Sanitaeranlage.pdf | 62 | 117,608 |
| LV_14a_Betonkernaktivierung.pdf | 16 | 32,761 |
| LV_14b_Dachentwaesserung.pdf | 14 | 24,669 |
| LV_14c_Industriebodenheizung.pdf | 7 | 12,545 |
| LV_15_Abdichtung_Aussenwaende.pdf | 2 | 2,210 |
| LV_15a_Abdichtung_Bodenplatte_Buero.pdf | 2 | 3,094 |
| LV_17_Trockenbau.pdf | 16 | 31,695 |
| LV_18_Estrich.pdf | 14 | 26,732 |
| LV_19_Sektionaltore_Stahltueren.pdf | 8 | 18,764 |
| LV_20_Bodenbelagsarbeiten.pdf | 13 | 28,042 |
| LV_21_Natursteinarbeiten.pdf | 11 | 24,356 |
| LV_22_Schreinerarbeiten.pdf | 16 | 38,984 |
| LV_23_Sanitaertrennwaende.pdf | 5 | 8,949 |
| Leistungsverzeichnis.pdf | 71 | 139,395 |
| Leistungsverzeichnis_leer.pdf | 78 | 187,874 |

## PDF/source pairs (added with the F1.3 PDF import)

Six PDFs are the same bill of quantities as a GAEB file of the dataset. They were found by matching the OZ at the start of PDF lines with the OZ of the GAEB files and confirmed by the item counts. They are reference data for the PDF reader (OZ, quantity, unit, price), not defect labels. `501-24-01_GAEB-XML_sas.x83` has no PDF pair; `LV-Schachtbauwerk.pdf` shares only 28 OZ with another project and has no full pair.

| PDF | GAEB file of the same LV | Items | Priced |
| --- | --- | ---: | --- |
| LV-Ausdruck-[PROJEKT_004].pdf | GAEB-[PROJEKT_004].X83 | 50 | no (both) |
| Angebot AN24-0305.pdf | Angebot AN24-0305.D84 | 274 | yes (both); totals match |
| Leistungsverzeichnis.pdf | Angebot AN24-0305.D84 | 274 | PDF no, D84 yes |
| HEM2301-2_Gesamt-LV.pdf | 8209.003_Leistungsverzeichnis_leer.X83 | 159 | no (both) |
| Leistungsverzeichnis_leer.pdf | [NUMMER_001]_leer.X83 | 248 | no (both) |
| Abgabe LV.pdf | [NUMMER_001]_leer.X83 | 248 | PDF yes (three-decimal EP), X83 no |

Result of the PDF import against these pairs, and the survey of all 34 PDFs (all have a text layer; three of the 34 are refused as an unsupported layout): [ADR 0012](claude/adr/0012-f1-3-pdf-import.md), `make pdf-survey`.

## Limits of the conclusion

The text/structure audit covers every PDF page; visual review is sampled, rather than a manual construction-domain assessment of every item on all 836 pages. Flattened graphical marks or implicit judgments without label language cannot be categorically ruled out by keyword searches. No such evidence appeared in the sampled pages or the complete annotation/attachment scan. A contractor price or a tender quantity is an observed source value; it does not itself establish whether the item is correct or defective. Real defects can only become ground truth after a documented reviewer decision.

For a scored benchmark, obtain an organizer-supplied answer key or have construction experts adjudicate source items. Keep generated candidate findings separate from confirmed labels. A synthetic test BoQ with deliberately injected errors can provide a controlled test set, but should be marked synthetic and not presented as annotations supplied with these documents.
