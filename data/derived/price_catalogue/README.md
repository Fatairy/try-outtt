# Private project-price catalogue seed

This seed contains **720 source project-line prices** extracted from the four supplied priced GAEB 1990 files. It is usable as the starting point for an internal catalogue. It is not an expert-approved market benchmark or an error-detection ground-truth set.

The CSV and JSON contain original private item text and monetary values. On 21 November 2026, the user explicitly requested that this folder and `data/external/unit_prices/` be committed and pushed so teammates could access them in the private `Fatairy/try-outtt` repository. This is a scoped sharing exception for authorized repository collaborators; it does not authorize public publication or transmission to model/search services. The repository was verified private before sharing. Other data directories remain ignored.

The generated JSON summaries retain their original privacy warnings as provenance. This README records the later user-authorized private-repository sharing exception; the underlying price records and validation results are unchanged.

## Files

| File | Purpose |
| --- | --- |
| `price_catalogue.json` | Canonical data: exact decimal strings, descriptions, source records, hashes, raw monetary slices, nested subdescriptions/complements and review reasons. |
| `price_catalogue.csv` | The same 720 rows for spreadsheet/database import; nested provenance and description segments are JSON in cells. UTF-8 with BOM. |
| `safe_summary.json` | Counts and verification results without original descriptions or monetary amounts. |
| `scripts/extract_price_catalogue.py` | Reproducible local extractor; standard-library Python only. Prints the safe summary. |

## Availability and review

| Source family | Rows | Ready | Needs review |
| --- | ---: | ---: | ---: |
| Angebot AN24-0305 | 274 | 0 | 274 |
| StBALV23040 | 249 | 222 | 27 |
| LV24069 | 197 | 159 | 38 |
| **Total** | **720** | **381** | **339** |

`ready` means the available source fields and basic extraction checks passed. It does not mean the price is market-correct or approved for bidding.

- The AN source is a bid D84, not a full descriptive BoQ: 252 of its 274 price rows have no position description in that source; 22 have some position long text. All 274 retain a bid-only completeness warning. Link them to the matching PDF or a full original BoQ before semantic price matching. No replacement descriptions were invented.
- The 27 StBALV review rows carry subdescriptions or source text complements. These segments are retained separately rather than discarded or silently treated as the main text.
- The 38 LV24069 review rows have blank source units and zero scope, nonzero EP and zero GP. They form the final title-8 section and could be intentional supplementary unit rates. Units remain blank. These rows are not labelled as verified errors.
- All rows have an explicit EUR source currency. Price dates remain null because a trustworthy price valuation date was not supplied/extracted. Project names, file years and export timestamps were not substituted.

## How Kimi should use it

1. Load `price_catalogue.json` locally. Use `review_status == "ready"` for the initial matching pool; preserve all other rows for review.
2. Compare work scope and technical specification before comparing prices. Require a compatible nonblank unit. Use the source descriptions, subdescriptions and item type flags as context.
3. Report the source project, OZ and number of comparable observations. Keep unknown dates visible. With three source families this is a small project reference set; do not claim representative market medians.
4. Add reviewed real-project prices or licensed/public price sources as a separate ingestion step, retaining date, region, unit, net/gross basis and permissions. Deduplicate before aggregation.
5. Use exact decimal arithmetic. Do not ask a model to recompute monetary values.

## Extraction and verification

The original input contains 969 price records. All 249 StBALV bid rows were joined to their award rows by the complete raw OZ. Every EP and GP matched. They were collapsed to 249 rows with both original source references retained, yielding 720 catalogue rows. No speculative cross-project deduplication was applied.

The EP cent field and optional tenth-cent digit are parsed separately; a blank tenth-cent digit is zero. Treating the first numeric run as an integer with a fixed scale would produce incorrect values for one source. Quantities use three decimal places and totals two. Every catalogue row passes `ROUND_HALF_UP(quantity × EP, 2) == GP` against the original total; all 720 pass.

Description parsing tracks position records, global remarks and subdescriptions. Global contract/preamble text is not attached to an arbitrary item. Record 25 provides source short text and record 26 source long text; original line boundaries are retained. Record-24 subdescriptions and record-28 complements are preserved and flagged for matching review. AN uses Windows-1252 text; the other files use CP850, based on their actual character bytes. Original files are unchanged.

The [primary-author GAEB book, pp.14–16](https://www.bvbs.de/wp-content/uploads/2018/07/Das-Freie-GAEB-Buch.pdf) documents record purposes, quantity/unit field lengths and price precision. The official GAEB1990 column specification was not obtained. Extraction was independently cross-checked against all 159 quantities/units in the paired D83/X83 and all 446 D86 record-21/23 quantities. These checks validate field interpretation, not domain correctness.

## Rebuild

```sh
python3 scripts/extract_price_catalogue.py \
  --data-dir "/Users/omarelfatairy/Desktop/My Computer/D/Mechatum/Challenge A Dataset" \
  --output-dir "/path/to/private/price-catalogue"
```

The extractor reads the four configured original files, replaces its three generated data files in the chosen output directory, and prints counts only.
