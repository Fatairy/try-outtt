# 0003: Namespace-independent GAEB parsing; absent price = unknown

Status: accepted (milestone 1, extended in milestone 2)

## Context
The real X83 files use two namespaces (`.../DA83/3.2` and `.../200407` in `501-24-01_GAEB-XML_sas.x83`). The X83 files are unpriced: no `UP` or `IT` element occurs in the four supplied files.

## Decision
`backend/app/importers/gaeb_xml.py` matches local element names only. Verified against the real files: BoQCtgy, Itemlist, Item@RNoPart, Item@ID, Qty, QU, UP, IT, Description/CompleteText/DetailTxt, OutlineText, Provis (WithoutTotal/WithTotal), ALNGroupNo/ALNSerNo.

Milestone 2 adds `LumpSumItem` (`Item.lump_sum` is true for the value `Yes`, case-insensitive). Counted in the real files: 6 items in `GAEB-[PROJEKT_004].X83`, 14 in `8209.003_Leistungsverzeichnis_leer.X83`, 5 in `[NUMMER_001]_leer.X83`, 0 in `501-24-01_GAEB-XML_sas.x83`.

A missing price is stored as null ("unknown"), never 0; totals are `unpriced` / `partial` / `priced`. Rules treat null as unknown: R04 skips it, R09 skips items without EP, R10 runs only when the total status is `priced`. Faulty files return an understandable German 4xx message, and the partial results stay visible.

## Consequences
R09 and R10 give no findings on the real unpriced files and are exercised on the clearly marked synthetic fixture `backend/tests/fixtures/synthetic_r09_r10_x84.xml`. Priced real data needs the GAEB 90 (D84/D86) import (F1.4, Could).
