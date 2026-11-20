# Legacy GAEB ground-truth audit

**Finding:** No explicit ground-truth error catalogue, item-level expected findings, or answer key was found in the five legacy GAEB files. These files are readable GAEB 1990 fixed-width text, rather than opaque binary containers. They contain tender, bid and award information.

## File-by-file inspection

| File | Internal phase | Records | Item records (21) | Price records (23) | Interpretation |
| --- | --- | ---: | ---: | ---: | --- |
| `8209.003_Leistungsverzeichnis_leer.D83` | 83 | 4,278 | 159 | 0 | Tender / invitation to bid; unpriced |
| `Angebot AN24-0305.D84` | 84 | 1,224 | 274 | 274 | Bid submission; price data |
| `StBALV23040.D84` | 84 | 565 | 0 | 249 | Bid submission; price data |
| `StBALV23040.D86` | 86 | 4,608 | 249 | 249 | Award / order; quantities, texts and prices |
| `[ORT_024] LV24069.D86` | 86 | 4,752 | 197 | 197 | Award / order; quantities, texts and prices |

The phase and GAEB edition were read from each internal `00` header, rather than inferred only from the extension. Every header identifies edition `90`; all five phases agree with their extensions. The [official GAEB FAQ](https://www.gaeb.de/de/service/faq/gaeb-datenaustausch-faq/) explains Dxx as GAEB 1990 and phases 83/84 as invitation/bid. The author’s [GAEB book, pp.11–16](https://www.bvbs.de/wp-content/uploads/2018/07/Das-Freie-GAEB-Buch.pdf) describes phase 86 as award, 80-character records, item/price/text records and contract-text blocks.

Record counts are not item counts: a long description occupies many records. None of these files individually contains 2,000 line items. The D84 file with no record-21 rows still contains 249 priced item identifiers in record 23. Importing it requires handling price-only data, preferably with its corresponding full BoQ.

## What was checked for hidden data

- All bytes were accounted for as 80-byte records followed by CRLF. All record sequence numbers run continuously from 1.
- Each file has exactly one `99` closing record and no records or trailing payload after it.
- There are no NUL bytes, ZIP/OLE/7z/RAR/gzip/PDF signatures, or ZIP containers.
- No private record types 70–89 were present. Record-type counts are retained in the audit JSON.
- Every decoded file was scanned for ground-truth/answer-key/expected-finding markers, German label terms and the R01–R10/L01–L06/N01–N08 check IDs; all explicit marker counts were zero.
- The T0/T1/T9 blocks in the StBALV pair are contract preambles. They are identical between the two files. Such blocks carry contractual wording; words about inspection or solutions do not themselves constitute an answer key. [Producer documentation](https://pages.myfactory.com/hubfs/de/partnerloesungen/Partnerloesung_BoernerIT_GAEB_Schnittstelle.pdf) describes these blocks and distinguishes item, long-text and bid-price records.

## Useful paired data already available

`StBALV23040.D84` and `StBALV23040.D86` share all 249 record-23 item identifiers. Their unit-price and total-price fields (columns 12–36) match on all 249 rows. The award file additionally carries quantities and the full item texts. This pair is valuable for testing identifier joins and price extraction, and for comparing a bid to its award. It does **not** identify which requirements or clauses should produce R/L/N findings.

The D83 file and same-stem X83 both have 159 items according to the separate XML inventory. That matching count is a candidate for cross-format import validation, not proof that every field agrees; a full semantic comparison is still required.

## What can and cannot be called ground truth

| Data | Can support | Does not establish |
| --- | --- | --- |
| Original item identifiers, quantities and prices | Import extraction checks after manual or independent validation | Whether a clause is risky or a quantity is factually correct |
| D84/D86 matching price fields | Cross-file consistency tests | Correct market prices or an error-free contract |
| Arithmetic recomputed with exact decimals | Deterministic expected calculation results | Semantic/legal correctness of the BoQ |
| Expert-reviewed item + check ID + evidence + expected outcome | A genuine risk/error evaluation set | Universal correctness beyond the reviewed scope |

The supplied quantities/prices should remain source facts with provenance. Converting them to JSON does not create risk-detection ground truth. A labelled benchmark needs an explicit expected finding, affected item(s), check ID, evidence and reviewer decision, plus negative examples.

## Limits

This audit supports “no explicit embedded label set found.” It does not prove that the real BoQs have no mistakes or that an organizer holds no separate answer key. The contractual content may itself contain risks that require expert annotation. No source data was modified. No original prices, quantities, contact details or BoQ text are reproduced here.
