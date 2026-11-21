# BoQ price estimation and delivery plan

Prepared 21 November 2026 for three people working with coding agents. Deadline: midnight at the end of 21 November, Europe/Berlin. The requested planning budget is five hours. At the final clock check, 20:48 CET, approximately three hours and twelve minutes remained. **Use the compressed schedule below for tonight; the five-hour schedule in section 10 is the fuller reference plan.** Reserve the last 45 minutes for the demo and fixes.

Build a traceable price-estimation feature on the existing Mechatum application. For each supported BoQ item, calculate a lower, median-based recommended and upper price from comparable observations, then apply explicit cost assumptions, future escalation, company risk allowance and profit margin. Show the project description and client, using editable, visibly marked mock names when actual information is absent.

The deliverable tonight is a working estimate for a declared scope, with sources and coverage. It is feasible to demonstrate a small number of material families and manually completed cost recipes. It is not feasible to establish representative market prices for every trade in five hours.

## Tonight compressed delivery schedule

Start by choosing the demo scope and publishing the contract/bootstrap. With roughly three hours remaining, prioritize one complete sourced calculation over catalogue breadth.

| Time CET | Work and gate |
|---|---|
| Before 21:05 | B publishes contracts and a synthetic arithmetic fixture. A/C branch from that commit; choose one material family and one supported BoQ |
| 21:05–22:00 | A imports reviewed material rows, one HTML source and the minimum needed date basis. B implements formulas, API and saved estimates. C implements project details and the pricing panel against fixtures |
| 22:00–22:40 | Integrate one real sourced estimate for a declared item scope. Add margin/risk/years, evidence, unresolved-item labels and reload. Stop source expansion |
| 22:40–23:15 | Run focused arithmetic/API/UI checks, existing regression checks and one browser trial. Fix blockers |
| 23:15–00:00 | Freeze the catalogue and build; rehearse twice, including offline replay; save/push the working branch and handoff |

For this compressed version, import the existing public material subset first; the 720-row installed-rate comparison screen is optional. No new supplier-PDF parser, vector search or live index API. Store reviewed recipes inside each estimate's frozen inputs initially if a separate recipe table would delay integration. Add the dedicated recipe table later. One carefully reviewed family is enough for the first demo; three comparable suppliers remain a coverage target, never a fabricated input. If source evidence only supports a point price, show that honestly and exercise the three-scenario arithmetic separately with clearly synthetic test fixtures.

Keep the formulas, source/cost-basis rules, same-item-set totals, mock labels and missing-coverage behavior below. Those remain acceptance requirements even when scope is reduced. If no real source/date basis is ready at integration time, demonstrate the verified source-import and arithmetic paths separately rather than presenting synthetic prices as observed market values.

## 1 Agreed decisions and repository boundary

| Decision | Plan |
|---|---|
| Team | Three people, each directing a coding agent within an assigned file area |
| Optimal price | Median-based estimate; no claim of mathematically optimal procurement or bidding |
| Company inputs | User supplies risk allowance and company margin; the interface defines their calculation bases |
| Source collection | A small allowlist of supplier HTML/PDF sources, cached locally; manual reviewed imports are an accepted fallback |
| Database | Extend the existing SQLite database; no PostgreSQL deployment or ORM migration tonight |
| Calculations | Python `Decimal`, deterministic functions, explicit rounding; no model-generated totals or prices |
| Missing information | Unknown prices stay unknown. Mock names are permitted for presentation and labelled as mock; prices and technical assumptions are not silently invented |
| PDF upload | Remains on hold on `codex/pdf-upload-wip`; do not merge or cherry-pick it |
| Existing behavior | Preserve GAEB XML, GAEB 90, Excel import, rule findings and reviews |
| Plan status | Proposed implementation plan. This document does not itself change the application or start coding |

**Working directory:** `/Users/omarelfatairy/Desktop/My Computer/D/Mechatum`

**Inspected base:** `main`, commit `fea4701`

**Actual configured repository:** [Fatairy/try-outtt](https://github.com/Fatairy/try-outtt)

Read `CLAUDE.md`, `docs/claude/README.md`, `docs/requirements.md`, `docs/check_catalouge.md`, `docs/external_data_report.md` and this plan before implementation. Existing `docs/claude/plan.md` describes LLM checks as the next work package. The new pricing direction changes that order: record the exception in a new ADR when implementation is authorized. Do not expand this sprint into the unfinished LLM checks, general risk scoring, risk-report exports or PDF upload.

This feature mainly implements F4.1–F4.3 and a narrow price scenario related to F5.1–F5.2. Project/client details, cost recipes, future escalation and company commercial inputs are additional user requirements. The existing F3 risk score is different from the user-entered commercial risk allowance.

## 2 What can be reused now

| Available asset | What it provides | How to use it tonight |
|---|---|---|
| Existing application | FastAPI, React/TypeScript, native `sqlite3`, upload/parse/rules/review flow | Add a pricing tab and endpoints around the current project ID |
| `data/derived/price_catalogue/price_catalogue.json` | 720 deduplicated local project-price rows; 381 ready for initial matching, 339 needing review | Load as a separate installed-selling-rate reference set. Ready means extraction checks passed, not approved market pricing |
| Local catalogue date fields | Reliable valuation dates are missing | Do not automatically inflate these rows or pretend the filename/export date is a valuation date |
| `data/external/unit_prices/` | 21 records: 16 material-price observations and five planning benchmarks | Use the 16 material observations as a reviewed starter; keep planning benchmarks separate |
| Four X83 files | Structured unpriced BoQs; the smallest has 50 items | Use one full document as context and declare which items have estimate coverage |
| Existing persistence | Project, item, finding and review tables; project deletion cascades | Add independent tables rather than rewriting existing project JSON records |

The 16 material rows are different products, not necessarily repeated observations of the same product. Eight concrete grades do not establish eight comparable prices for one concrete grade. The 720 local rows also do not represent 720 independent suppliers or projects.

The local bid/award catalogue contains **selling prices**. These may already contain overhead, risk and profit. A material supply quote is an input cost. Keep these two bases separate throughout the database, engine and UI.

## 3 What the user will do

1. Upload the BoQ using an existing supported format. The current findings flow continues to work.
2. Open **Preiskalkulation**, review the project/client details and select the pricing assumptions.
3. Review suggested material matches and cost recipes. Enter missing labour, equipment, transport or direct costs where needed.
4. Click **Preise berechnen**. See lower, median-based recommended and upper amounts, together with the priced scope and unresolved items.
5. Open an item to inspect the contributing sources, dates, units, conversions, cost components and commercial adjustments. Change the assumptions and calculate a new saved estimate.

Scraping happens through a separate collection command. Upload and estimate endpoints use the local catalogue and never wait for a live internet search.

### Results to display

- Three net-price cards: **Unterer Preis**, **Empfohlener Preis auf Medianbasis**, **Oberer Preis**.
- The same three values per item and title where available.
- A clear **Vollständige Kalkulation** or **Teilsumme** label.
- Active-item count, priced-item count, unresolved-item count and item-count coverage.
- Company risk and margin inputs, base/target dates, future horizon and escalation assumption.
- Source count and distinct supplier count for each material group.
- Evidence quality and missing assumptions, without invented accuracy percentages.

The lower and upper figures are observed-price scenarios within the selected comparison set. They are not guaranteed market limits or a statistical confidence interval. The sum of all item minima is a scenario, not proof that every cheapest supplier combination is practically purchasable.

## 4 Price collection and normalization

### Start with these sources

| Source | Role and verified scope | Collection priority |
|---|---|---|
| [Glück Kies public HTML table](https://www.glueck-kies.de/kies-sand-hartsteinsplitt/preise.php) | Dated April 2026; aggregate specifications and net €/t ex-works terms | First new adapter: static HTML, compatible with the existing `lxml` dependency |
| [Heidelberg Materials Grenzland April 2026 list](https://www.heidelbergmaterials.de/system/files/2026-03/Preisliste%20Heidelberg%20Materials%20Grenzland_01.04.2026.pdf) | Concrete material supply, net €/m³, local delivered basis with additional charge conditions | Reuse existing curated rows first. Freight is already included in the stated delivery basis; do not add it twice |
| [LAV Erdenwerke 2026 list](https://www.lav-erdenwerk.de/wp-content/uploads/2026/06/Preisliste-2026.pdf) | Aggregates and soils, different units and net/gross columns; separate disposal sections | Reuse curated rows first; distinguish material purchase from disposal fees |
| [Heinz Kies und Sand 2026 list](https://www.heinz-baustoffe.de/images/heinz-preisliste-kies-sand-2026.pdf) | Sand/gravel material prices, net €/t ex works; transport charged separately | Optional additional supplier after the first complete pricing flow |

These sources cover different supply regions. They must not automatically become one local delivered-price median. If location and freight cannot be reconciled, label a broad ex-works survey accordingly, or keep the observations out of the project-specific calculation.

**Tonight's collection target:** two or three material families relevant to the selected BoQ, seeking three independent comparable supplier observations per family. This is a target, not an assumption that the sources will contain them. If only one or two survive the comparison rules, show the actual evidence level. Do not add incompatible variants merely to reach a count.

### One collection workflow

```text
Allowlisted public URL
  -> cached file and retrieval record
  -> source-specific HTML/PDF parser
  -> candidate observations
  -> review of specification, units, tax, date and delivery terms
  -> accepted normalized observations in SQLite
  -> local matching and price calculation
```

Use generic public material specifications for discovery. Do not send private BoQ paragraphs, client names or project identifiers to a search provider. A search result snippet is a discovery aid, not a price source.

For the first scraper, use standard-library HTTP fetching and `lxml` if sufficient. Use explicit timeouts, a small bounded retry, a descriptive user agent, a maximum response size and an allowlist. Respect source access conditions; do not add account/login, CAPTCHA or paywall bypasses. Cache responses by URL and content hash. A failed refresh must preserve the last accepted catalogue and its original retrieval date.

`main` does not include the parked PDF work's `pdfplumber` dependency. If public supplier-PDF extraction is required, add that dependency explicitly through Person B. Reusing an existing reviewed CSV/JSON is faster and does not require restoring PDF upload.

### Required fields on an observation

Store a stable observation ID, source URL, publisher/supplier identity, source hash and page/table locator; product/SKU and technical specification; raw price/unit; currency and tax basis; normalized net EUR price and canonical unit; effective date and retrieval date separately; supply region and delivery basis; quantity tier/minimum-order terms; cost basis; review status and exclusion reasons.

Use these cost bases:

```text
material_supply        Purchased material input
direct_cost            Explicitly established contractor cost
installed_selling_rate Comparable completed-work selling price
planning_benchmark     Broad planning context, not an item rate
unknown                Not eligible for automatic pricing
```

### Comparison rules

Matching the unit alone is insufficient: `m³` can describe concrete, excavation, disposal or transport. First identify the material/work scope and technical requirements, then apply these gates:

1. Compatible cost basis and material family.
2. Matching mandatory specification and variant: grade, dimensions, grain size, exposure or other relevant attributes.
3. Compatible unit, or a documented conversion.
4. Known tax basis and compatible delivery/quantity terms.
5. A compatible region, or an explicit user-approved geographic assumption.
6. A known price date, or a separately confirmed date assumption.
7. Accepted review status and a resolvable source.

Keep different variants in separate comparison groups. A looser family match is a suggestion requiring confirmation, not an automatic substitute for a specified product. Use a small reviewed keyword/alias dictionary tonight; embeddings, a vector database and an autonomous purchasing agent are unnecessary.

Examples of valid conversions:

- €/100 kg to €/t: multiply the price by ten.
- Gross to net: divide by `1 + recorded_vat_rate` when that basis/rate is known.
- €/t to €/m³: multiply by a material-specific documented density in t/m³.
- €/m³ to €/m²: multiply by the specified layer thickness in metres.

Never assume a universal density or layer thickness. Unknown VAT, transport inclusion or specification does not become zero or a guessed default.

Deduplicate repeated retrievals, mirrored listings and the same supplier/SKU/date/tier. The same source quote in a PDF and HTML page counts once. Retain independent observations and supplier counts separately; additional rows from one publisher do not establish additional independent suppliers.

## 5 Calculation method

### 5.1 Normalize to a common date before taking statistics

For accepted observation `j` of material `k`:

```text
p_base[k,j] = p_normalized[k,j] × I_k(base_period) / I_k(observation_period)
```

`p_normalized` is net EUR per canonical unit on a consistent scope/delivery basis. Both index values must belong to the same compatible series, tax basis and revision/base convention. The baseline period is the latest chosen published period common to the comparison, not an invented observation for today.

Map source dates to the selected series' reporting periods explicitly. Do not silently interpolate unavailable periods. To keep the first integration unblocked, import a minimal reviewed index snapshot during M1, or select an actually compatible same-period subset. A user-confirmed common-date assumption is a labelled fallback, never a fabricated official index value.

For each material comparison group, calculate:

```text
p_lower[k]   = minimum(accepted base-date prices)
p_optimal[k] = median(accepted base-date prices)
p_upper[k]   = maximum(accepted base-date prices)
```

With an even number of prices, use the arithmetic mean of the middle two values. Preserve observed min/max in the catalogue. Do not silently trim inconvenient extremes; suspicious entries are held for review with an exclusion reason. Percentile ranges can be added later when the sample supports them.

One comparable observation gives a point price, not meaningful evidence of a market range. The UI should show **Einzelwert**, not a reassuring zero-width market band. Two observations permit an indicative min/median/max with an explicit small-sample label. Three or more independent comparable suppliers improve evidence breadth but do not establish predictive accuracy.

For tonight's engine, a user-confirmed singleton or manual point cost is a **fixed assumption**: it contributes the same cost to all three scenarios, with that status visible. An unconfirmed singleton does not enter the automatic bid calculation. Show fixed-assumption coverage separately from items supported by multiple comparable observations. If every included input is fixed, display a point estimate rather than a purported market band.

### 5.2 Separate historical adjustment from future assumptions

For `h` future years and user-selected annual escalation `g_k`:

```text
p_scenario[k,s,h] = p_base_stat[k,s] × (1 + g_k)^h
s = lower, optimal, upper
```

Keep `g_k` the same across the three price scenarios tonight so the band reflects reference-price variation. A single clearly labelled annual rate is the simplest UI; category-specific material/labour rates are optional only after the full flow works.

The user's number of years is the forward period from the displayed base date. It is not automatically the age of an old quote. Historical normalization happens once, followed by future escalation once. Two years at 3% gives 6.09%, not 6%.

Use suitable construction/input indices rather than silently substituting consumer inflation. Destatis distinguishes construction input costs from contractor selling prices. [Destatis methodology and index overview](https://www.destatis.de/DE/Themen/Wirtschaft/Preise/Baupreise-Immobilienpreisindex/_inhalt.html)

Candidate series are [61261-0014 for construction input costs](https://genesis.destatis.de/datenbank/online/statistic/61261/table/61261-0014) and [61261-0010 for construction-work price comparisons](https://genesis.destatis.de/datenbank/online/statistic/61261/table/61261-0010). Select the actual category, period, geographic scope and net/gross basis during import. A national residential series is a proxy for another project type and must be marked as such. These interactive pages may need a reviewed CSV export; a live GENESIS API integration is not on the critical path tonight.

Official historical indices do not provide future facts. Label the user's future rate **Annahme zur jährlichen Preissteigerung**, not an official forecast. If an index/date is unavailable, request a confirmed base assumption or leave the observation out of automatic date adjustment. A clearly labelled unadjusted historical reference may remain visible separately.

### 5.3 Convert materials into a BoQ work rate

A supplier's material price is not the complete installed BoQ price. A cost recipe is required per supported item or reviewed item group:

```text
D[i,s] = sum over materials k of:
           consumption[i,k] × (1 + waste[i,k]) × p_scenario[k,s,h]
         + labour[i] + equipment[i] + transport[i] + other_direct_cost[i]
```

`D` is the direct cost per BoQ unit. A consumption factor specifies material units per BoQ unit; it is not the BoQ quantity. Labour can be entered as hours per BoQ unit times a fully costed hourly rate. Equipment can use the same pattern. These other cost inputs must be at the target date, or must undergo their own documented date adjustment once.

Record whether delivery is already included in each quote. Do not add delivery, waste, subcontract scope or any other component twice. A material-only subtotal remains material-only until the other required costs are explicitly supplied or confirmed as included. Do not invent productivity or labour rates to make the total look complete.

For tonight, prefer a small number of reviewed reusable recipes plus a manual direct-cost entry for unmatched work. Manual entries retain their author/source and date; they are not counted as scraped market observations.

### 5.4 Apply company overhead, risk and margin

Let `o` be optional overhead as a fraction of direct cost; `r` the user-entered risk allowance on cost including overhead; and `m` the company's desired gross margin as a fraction of selling revenue:

```text
C[i,s]  = D[i,s] × (1 + o)
R[i,s]  = C[i,s] × r
EP[i,s] = (C[i,s] + R[i,s]) / (1 - m)
```

Use the same company inputs for lower, optimal and upper scenarios. Require `0 ≤ m < 1`, `r ≥ 0`, `o ≥ 0`, nonnegative future years, finite numeric inputs and `g > -1`. UI percentages are divided by 100 at the boundary; API fractions are decimal strings.

For this MVP, constrain the horizon to integer years from 0 to 50 and bound numeric input length/precision. Reject excessive values with a German validation message rather than attempting an unbounded exponent calculation.

**Margin and markup are different.** If the company actually means markup on cost, use `EP = C × (1 + r) × (1 + markup)` and label it **Gewinnaufschlag auf Kosten**. Tonight's default contract uses gross margin; the UI should say **Gewinnmarge vom Netto-Angebot**. Do not implement both modes unless time remains.

If overhead is not supplied, show the explicit assumption `0%`; do not imply that overhead has been fully covered. The risk allowance is an estimator input, not an output of the unfinished F3 risk-score feature.

### 5.5 Keep installed selling-rate benchmarks separate

Comparable installed-work selling rates can provide a separate market min/median/max. Use those rates directly in that benchmark. Do not put them into `D` and then add company profit again.

Where no cost recipe exists, show the market benchmark and **Kostenbasis für Angebotskalkulation fehlt**. Converting a historical selling rate back into direct cost would require reliable historical cost/margin information; it is outside tonight's scope. A model cannot resolve that missing commercial information by guessing.

### 5.6 Aggregate and round

Use `Decimal` throughout. For the bid scenario, round EP to two decimal places using `ROUND_HALF_UP`, calculate `GP = round(quantity × quoted_EP, 2)`, then sum the displayed GP values by title and BoQ. Preserve extra precision for source unit prices and intermediate calculations. Keep original uploaded prices unchanged.

```text
BoQ_scenario[s] = sum(GP[i,s] for active, fully priced items i)
```

Only label this a complete BoQ total when every required active item is covered. Otherwise show a priced subtotal and the missing scope. Do not scale a partial result up to 100% or fill missing costs with zero. Item-count coverage is measurable; value coverage is unknown if the missing items' values are unknown.

All three totals must use **exactly the same item set**. Confirmed fixed-cost assumptions contribute equally to the three scenarios; unresolved items are omitted from all three and remain in the unresolved count. Report `fixed_assumption_items` and `range_evidence_items` alongside ordinary coverage. The three-card band is conditional on those fixed assumptions, not an uncertainty model for them. Never compare a lower subtotal for ten items with an optimal subtotal for twelve.

Respect source inclusion flags for alternatives/contingencies. Handle zero quantities visibly without inventing a zero EP. Missing/negative quantities require review; automatic credit/reversal pricing is outside this MVP. Any unresolved active quantity prevents a complete-total claim.

### Synthetic calculation example

All figures here are invented test inputs, not observed market prices. One work item has quantity ten, material supply observations of €100/€120/€150 per work unit, other target-date direct cost of €40 per unit, two future years at 3%, overhead 0%, risk 5% and gross margin 10%.

| Scenario | Future material cost | Direct cost per unit | Quoted EP | GP for ten units |
|---|---:|---:|---:|---:|
| Lower | 106.090 | 146.090 | 170.44 | 1,704.40 |
| Optimal median | 127.308 | 167.308 | 195.19 | 1,951.90 |
| Upper | 159.135 | 199.135 | 232.32 | 2,323.20 |

These exact results should be a shared arithmetic acceptance fixture.

## 6 SQL and backend structure

Use the existing configured database path, normally `cache/mechatum.sqlite3`, through `get_settings().database_path`. Respect `BOQ_DATA_DIR` in tests and alternate environments. The user has now authorized the nine files in `data/derived/price_catalogue/` and `data/external/unit_prices/` to be tracked for collaborators in this private repository. This is a narrow sharing exception: original datasets, additional collections, uploads, caches and SQLite files remain ignored. Commit no further private data without explicit authorization.

### Proposed tables

| Table | Essential contents | Owner |
|---|---|---|
| `price_source` | ID, supplier/publisher, URL, locator, retrieval/effective dates, content hash, region and terms | A |
| `price_observation` | ID, source ID, canonical material/specification key, unit, cost basis, currency/tax/delivery basis, price decimal text, date, quantity tier, review status, deduplication fingerprint | A |
| `price_index` | Series/category, period, decimal value, base/revision, tax basis, source and retrieval date | A |
| `item_cost_recipe` | Project/item foreign key, reviewed component/consumption assumptions and dates as JSON | B |
| `price_estimate` | ID, project foreign key, input hash, calculation/catalogue/index versions, complete frozen inputs, evidence and result JSON, creation time | B |
| `project_details` | Project foreign key, project name, description, client, per-field provenance and update time | C |

Store monetary values and rates as exact decimal strings, not SQLite `REAL`. SQL filters candidates; Python calculates statistics and totals. Index observations on material key, unit, cost basis and review status. A stable observation fingerprint prevents refreshes from duplicating the same quote. Do not sort numeric text lexicographically to compute a median.

Every connection enables foreign keys. Project-specific recipes, estimates and details cascade on project deletion; shared supplier observations remain. Use short transactions, parameterized queries and idempotent table initialization. Each owner implements their table setup in their own module; Person B alone wires initialization and routes into the shared application. Do not hold a database write transaction open during a network fetch.

Each saved estimate is immutable and replayable from its frozen input prices, quantities, assumptions and source/index versions. A version hash alone is insufficient if old source values are overwritten. Recalculation creates a new estimate rather than changing an earlier result.

### Proposed file ownership

Paths below are relative to the Mechatum root.

```text
backend/app/pricing/
  contracts.py          B   Canonical Pydantic contracts
  catalogue.py          A   Catalogue/index tables, import and queries
  matching.py           B   Eligibility and candidate selection
  engine.py             B   Decimal formulas and totals
  storage.py            B   Recipes and immutable estimates
  router.py             B   Pricing endpoints
backend/app/project_details.py  C   Metadata storage, extraction and routes
scripts/collect_prices.py       A   Allowlisted cached collection command
scripts/price_sources/          A   Small source adapters/configuration
frontend/src/pricing/           C   Types, client, pricing and details UI
backend/tests/test_price_catalogue.py   A
backend/tests/test_price_engine.py      B
backend/tests/test_pricing_api.py       B
backend/tests/test_project_details.py   C
frontend/src/__tests__/PricingPanel.test.tsx   C
frontend/e2e/pricing.e2e.ts              C
```

Person B is the sole editor of `backend/app/main.py`, dependency manifests/lockfiles and shared backend files. Person C is the sole editor of the frontend app integration. Do not have multiple agents edit the same integration file concurrently.

## 7 Freeze these contracts in the first 20 minutes

### Catalogue interface from A to B

```python
list_candidates(material_key, normalized_unit, region) -> list[PriceObservation]
get_index(series_id, period) -> IndexPoint | None
catalogue_version() -> str
```

`PriceObservation` must carry the fields described in section 4, including cost basis and date. A returns candidates; B applies the final pricing eligibility rules. Supply small synthetic observations immediately so B is independent of scraping progress.

### API from B and C to the frontend

| Route | Owner | Purpose |
|---|---|---|
| `GET /api/projects/{id}/details` | C | Return source/user/mock project details and provenance |
| `PATCH /api/projects/{id}/details` | C | Save edited name, description and client |
| `PUT /api/projects/{id}/cost-recipes` | B | Save validated reviewed/manual cost recipes |
| `POST /api/projects/{id}/estimates` | B | Calculate and save a price scenario using the local catalogue |
| `GET /api/projects/{id}/estimates/{estimate_id}` | B | Reload the exact saved assumptions, result and evidence |

Avoid changes to the existing upload response contract. C's details router is mounted by B. Backend schema names, JSON field names, enum values, routes and decimal-string conventions are frozen after the contract checkpoint.

Example estimate request, with all values explicitly illustrative:

```json
{
  "base_period": "2026-Q3",
  "future_years": 2,
  "annual_escalation": "0.03",
  "company_margin": "0.10",
  "risk_allowance": "0.05",
  "overhead": "0.00",
  "region": null,
  "recipe_version": "reviewed-recipe-version"
}
```

This sample does not assert that a particular index/category value has been imported. If the selected period or recipe does not exist, return a German validation error or explicit incomplete result, rather than substituting a value.

The response needs `estimate_id`, monetary decimal strings, per-item status and method, lower/optimal/upper values where supported, evidence IDs/URLs, assumptions and versions, and coverage, including `fixed_assumption_items` and `range_evidence_items`. Include a total kind of `complete_total` or `partial_subtotal`; distinguish a point-only estimate from a supported observed range. `null` means unavailable, not zero.

Essential item states: `estimated`, `manual_cost`, `benchmark_only`, `needs_review`, `not_priced`, `excluded`. A source failure is a catalogue-refresh issue; it must not crash an existing BoQ's findings view.

## 8 Project description and client in the UI

The current `Project` object only exposes file/format/import information. Add a **Projektinformationen** card around the existing project strip and a **Preiskalkulation** tab beside the current views.

Use this precedence for each metadata field:

1. An explicit saved user edit.
2. A clearly identified source field.
3. A stable generated mock fallback when no real value is available.

The supplied XML structurally contains paths including `GAEB/PrjInfo/NamePrj`, `GAEB/PrjInfo/LblPrj` and `GAEB/Award/BoQ/BoQInfo/Name`; owner-address name fields also occur under `GAEB/Award/OWN/Address`. Verify their meanings and source context before mapping an owner name to the client. Parse namespaces independently as the existing importer does. Do not invent or assume equivalent metadata offsets for GAEB 90 or Excel tonight.

Suggested fallbacks:

```text
Projektname: Demo-Bauvorhaben 001
Auftraggeber: Musterauftraggeber 001
Beschreibung: Demobeschreibung — Projektumfang vom Nutzer zu ergänzen.
```

Show **Demodaten** beside every mock field, preserve the values on reload and allow editing. Store field provenance as `source`, `user` or `mock`, plus a source locator when available. Treat mock names as display information only: they cannot set the real project location, technical scope or pricing assumptions. A source placeholder remains source data with its anonymized nature visible; do not silently replace it with a supposed real organization.

The pricing panel should expose future years, annual escalation, margin, risk and optional overhead. Use German labels and number formatting. Keep the cost recipe and source evidence behind an item details expander so the main screen stays usable.

## 9 Three independent team workstreams

Use Person A/B/C until actual names are assigned. Each person owns their branch, tests and coding-agent session. B is also integration captain. Agents must stay within the assigned files; shared-contract changes go through B.

| Person | Main work | Can start immediately with | Must hand over |
|---|---|---|---|
| A | SQL catalogue, reviewed existing imports and one new scraper | Existing CSV/JSON, cached public source and synthetic observation contract | Real repository methods, provenance-rich rows, catalogue version and collection command |
| B | Contracts, deterministic pricing, eligibility, recipe storage, API and integration | Synthetic prices and the arithmetic example | Stable endpoints, correct partial totals, replayable estimates and integration branch |
| C | Pricing UI, project/client details, metadata persistence and browser flow | Frozen request/response fixtures | Pricing tab, editable source/mock details, evidence view and frontend/browser tests |

**Dependency reduction:** A does not wait for B's engine; B does not wait for the internet; C does not wait for working endpoints. The contract and synthetic fixtures are the only shared starting dependency. Live integration begins at minute 80 at the latest.

Prefer a single human owner with focused coding-agent tasks over a large autonomous agent swarm. Review each agent's diff and test results before merging it. Runtime scraping and arithmetic do not need an LLM provider or a Tesseract gateway.

### Branch setup to execute when implementation starts

All work starts from the current main, not the PDF branch. Verify a clean checkout and remote state first. B creates the integration branch and publishes an M0 bootstrap commit containing `pricing/__init__.py`, canonical contracts, shared synthetic observation/recipe/estimate fixtures and the plan/ADR. A and C create their branches from that main-based bootstrap commit. This ensures their imports and fixtures exist from the start. B alone owns shared plan, ADR and handoff updates. Suggested branches:

```text
codex/pricing-integration   B
codex/pricing-data          A
codex/pricing-ui            C
```

For simultaneous local sessions, separate Git worktrees are safer than switching branches in one shared directory. Worktree folders can be siblings of `Mechatum`, with no copies of private data committed. The two allowlisted pricing-input folders are now tracked and will be present in new checkouts. Worktrees still do not automatically contain original ignored datasets or installed dependencies.

Set up each checkout explicitly:

- Install its dependencies with `uv sync`; C/the integration checkout also uses `npm --prefix frontend ci` with the committed lockfile.
- Give each checkout its own `BOQ_DATA_DIR` under its local ignored `cache/` folder. Never share a writable application database between simultaneous test sessions.
- Use the checkout's tracked `data/derived/price_catalogue/` and `data/external/unit_prices/` as explicit input paths to A's import command. Treat the supplied records as read-only input; generated databases and newly fetched files go to the worktree's ignored cache.
- Backend dataset tests discover `Challenge A Dataset/` or `Dataset/Challenge A Dataset/` inside the checkout. Make a local filesystem link to the original dataset at one of these paths if needed; do not assume `E2E_DATASET_DIR` configures backend tests. Register the exact link path as a local Git exclusion and verify `git check-ignore` succeeds before proceeding. A directory-only ignore pattern may not cover a symlink.
- Set `E2E_DATASET_DIR` to the original dataset when running Playwright. Run only one integration e2e session at a time because the existing backend/frontend test ports are fixed at 8100 and 5174.
- If a dataset is unavailable in a checkout, report skipped real-file tests as skipped. Synthetic tests alone do not verify the real-file integration.

B integrates A's and C's small commits into the integration branch at the scheduled gates. Keep `main` stable until the final agreed release gate. Push the feature branches as checkpoints; use no force push. PDF stays on hold throughout.

## 10 Milestones and five hour schedule

The following clock times assume an approximately 19:00 start. Use the elapsed checkpoints if starting at another time, while retaining a hard midnight cutoff.

| Milestone | Elapsed / example clock | A | B | C | Exit gate |
|---|---|---|---|---|---|
| M0 Contract and demo scope | 0:00–0:20 / 19:00–19:20 | Inspect source fields; choose families | Freeze schemas/formulas; publish shared bootstrap commit | Freeze UI/metadata fields; choose a fixture | A/C branch from the bootstrap; assumptions are explicit |
| M1 Independent foundations | 0:20–1:20 / 19:20–20:20 | SQL import/deduplication, first adapter and minimal index snapshot | Pure engine and recipe/estimate persistence using synthetic observations | Pricing/detail components with clearly synthetic test fixtures; metadata endpoints | Arithmetic example passes; UI renders; real rows and date basis are available |
| M2 First integrated estimate | 1:20–2:20 / 20:20–21:20 | Supply actual SQL methods and source evidence | Connect catalogue → engine → API; mount details router | Connect UI, save/reload details, show coverage/evidence | One uploaded BoQ produces a real sourced estimate for an explicit scope |
| M3 Complete required behavior | 2:20–3:20 / 21:20–22:20 | Review normalization and extend the index/source snapshot if needed | Escalation, company inputs, inclusion flags and error paths | Recalculation, source/mock badges and unresolved-items view | Three scenarios, assumptions and partial/full labels work end to end |
| M4 Verification and fixes | 3:20–4:15 / 22:20–23:15 | Check provenance and refresh failures | Backend/full regression tests; final integration | Frontend/build/browser checks and German formatting | Critical acceptance checks pass; freeze new features |
| M5 Demo and release | 4:15–5:00 / 23:15–00:00 | Freeze catalogue snapshot and source manifest | Safe release/checkpoint, startup verification | Rehearse demo twice, including offline replay | Demonstrable, repeatable final build before midnight |

If fewer than five hours remain, shorten source expansion and optional benchmark UI first. Do not remove arithmetic validation, source visibility, coverage labels or the final rehearsal. If a sixth hour is genuinely available before the deadline, use it for additional reviewed source coverage and testing, not a new architecture.

### Stop rules

- **Minute 20:** unresolved contract details use this plan's defaults and are recorded. Do not redesign the stack.
- **Minute 80:** if scraping is blocked, use reviewed existing imports and one manually captured, source-linked observation. Keep the source adapter small.
- **Minute 140:** if a full BoQ cannot be costed, demonstrate a declared partial scope and show unresolved items; never manufacture the missing costs.
- **Before the first real estimate:** if compatible index data are unavailable, restrict to a confirmed same-period subset or obtain an explicit common-date assumption. Show whether historical adjustment was applied, unnecessary or assumed. Do not block all integration on a new index API.
- **Minute 200:** stop adding suppliers/material families. Stabilize the complete flow.
- **Final 45 minutes:** no new features. Fix blockers, freeze data and rehearse.

## 11 Acceptance criteria

### Pricing and evidence

1. The synthetic example in section 5 reproduces all three EP/GP values exactly.
2. Zero future years causes no future escalation. Two years at 3% gives factor `1.0609`.
3. Zero overhead, risk and margin returns the underlying direct-cost rate.
4. Margin of 100%, non-finite numbers, negative horizon and escalation ≤ −100% are rejected.
5. Minimum ≤ median ≤ maximum and corresponding nonnegative-quantity totals preserve that order.
6. Different specifications, units, tax bases and material/installed scopes cannot enter one automatic median.
7. Duplicate refreshes and bid/award duplicates do not increase independent comparison counts.
8. Unknown price/date/density/delivery basis is visible and cannot silently become zero or a valid assumption.
9. Every automatically included reference has a source locator and recorded normalization/date treatment.
10. Installed selling-rate benchmarks do not receive another cost-based margin by accident.
11. Missing active items produce a labelled partial subtotal; a complete total requires complete declared cost coverage.
12. The same frozen inputs/catalogue/index versions produce the same output; a saved estimate survives reload unchanged.

Additionally, all three aggregate scenarios use the same item IDs; confirmed fixed assumptions contribute equally and are counted separately from range-supported evidence.

### Application and data

13. Existing GAEB XML/90 and Excel uploads, findings and reviews continue to work.
14. Source details and user edits take precedence over generated mock values; mock names/description are stable, editable and visibly labelled.
15. Project deletion removes its estimates, recipes and details while preserving the shared catalogue.
16. Source timeout or changed HTML does not destroy accepted rows or stop existing project analysis.
17. A cached catalogue supports the complete demo without internet; no network call is required in the estimate endpoint.
18. No original dataset changes, private BoQ content in logs, credentials or SQLite files in Git. Only the nine explicitly user-authorized pricing-input files are shared through this private repo; additional real data remains ignored.
19. The new pricing endpoints meet a sprint target of under five seconds for a cached synthetic 2,000-item calculation on the demo machine. Measure calculation time separately from collection; do not claim a result before testing it.

Use focused backend tests for normalization, eligibility, arithmetic, persistence and failure paths; frontend tests for input handling and labels; and one browser flow covering upload → details → estimate → evidence → changed assumptions → saved-result reload. Then run the existing backend/frontend/build/e2e checks appropriate to the actual main-based branch. Do not reuse the PDF branch's test totals as this branch's baseline.

### What can be claimed in the pitch

Show observed supplier references, a deterministic median-based calculation, explicit commercial assumptions, the actual priced-item coverage and successful tests. This is evidence of a working estimation workflow. It is not evidence of a calibrated forecasting model, guaranteed optimal tender price or validated market-wide range.

The existing defect evaluation remains 91 selected items, zero approved labels and `evaluation_ready=false`. Pricing arithmetic/source validation is separate from defect-detection accuracy. A later pricing evaluation needs genuinely held-out, comparable, dated costs or quotes, with related projects kept together; comparing estimates with the same references used to construct them is not independent validation.

## 12 Copy paste briefs for the coding agents

These briefs are implementation handoffs for the team to use after starting the sprint. Replace the branch/worktree path with the person's actual checkout. Read this whole plan first; do not run all three agents against one shared working directory.

### Person A catalogue and source collection

```text
Work on codex/pricing-data from B's main-based M0 bootstrap commit for this sprint.
Read CLAUDE.md, docs/claude/README.md, docs/requirements.md,
docs/external_data_report.md and the agreed pricing plan.
The user has reprioritized this sprint to pricing; PDF upload stays on hold.

Own backend/app/pricing/catalogue.py, scripts/collect_prices.py,
scripts/price_sources/ and catalogue tests. Do not edit shared backend files,
dependency manifests or frontend files; request dependency changes through B.

Implement idempotent SQLite source/observation/index tables and the frozen
list_candidates/get_index/catalogue_version interface. Reuse existing reviewed
JSON/CSV first. Preserve cost basis, specifications, dates, tax, region,
delivery terms, units, source URLs and review status. Local bid/award rates
are installed selling references with unknown dates, not automatic direct costs.
Deduplicate observations and preserve old accepted data on refresh failure.

Build one finite allowlisted public HTML collector first. Prepare the minimal
reviewed index/date basis in M1 so the first real estimate is not blocked.
Use generic material
specifications, no private BoQ text in external requests. Target a few relevant
families; never mix variants/units to inflate comparison counts. Only the nine user-authorized pricing-input files may be shared through this
private repo; keep other real data and cached source files ignored. Commit
clearly synthetic tests, and never add original datasets or credentials.
Hand B a working SQL repository and fixture-compatible real candidates by
minute 80. Report source counts, independent supplier counts, missing fields,
tests and exact commit; do not promise all-BoQ coverage.
```

### Person B pricing engine and integration

```text
Work on codex/pricing-integration from main in the Mechatum pricing sprint.
Read repository instructions, requirements, check catalogue and the agreed plan.
Record the user's pricing-priority exception in an ADR. Do not merge PDF work,
implement LLM checks, general risk scoring or report exports in this sprint.

Own pricing/contracts.py, matching.py, engine.py, storage.py, router.py,
their tests and shared backend integration/dependency files. Freeze contracts
in 20 minutes. Commit and publish package initialization, canonical contracts,
shared synthetic fixtures and the plan/ADR; A and C branch from this bootstrap.
Own all shared plan/ADR/handoff edits. Mount C's details router without changing the
existing upload/findings response shape.

Implement Decimal min/median/max on accepted comparable normalized inputs.
Normalize historical dates once with compatible published index values;
apply an explicit future annual scenario once for the user-entered years.
Build installed-work costs from reviewed recipes/material consumption plus
target-date labour/equipment/transport. Apply risk and gross margin using
EP = direct_cost*(1+overhead)*(1+risk)/(1-margin).
Keep installed selling-rate market benchmarks separate from direct costs.
Round EP then GP as the plan specifies; never overwrite uploaded source prices.

Persist immutable estimates and all calculation evidence. Missing costs remain
unknown; return partial subtotals and coverage, not invented full totals.
Implement the plan's arithmetic example as a meaningful regression test.
Integrate A/C small commits early; run backend/full regression checks and the
shared browser trial. Keep main stable until the final agreed release gate.
Report actual coverage, test results, remaining limits and safe branch commits.
```

### Person C interface and project details

```text
Work on codex/pricing-ui from B's main-based M0 bootstrap commit for this sprint.
Read repo instructions, requirements and the agreed pricing plan. PDF stays on hold.

Own frontend/src/pricing/, App.tsx/frontend integration, pricing frontend/e2e
tests, backend/app/project_details.py and its tests. Do not edit B's main.py,
canonical pricing contracts or existing shared backend persistence files.
Supply your router/setup function for B to mount.

Start with explicitly synthetic contract fixtures; connect real endpoints at
the first integration checkpoint. Add editable project name, description and
client. User values override verified source fields; absent information gets
stable mock names labelled Demodaten. Store per-field provenance. Do not infer
real location or scope from mock information.

Add a Preiskalkulation tab with years, annual escalation assumption, company
gross margin, risk and optional overhead. Show lower/median-based/upper net
values, a full-total or partial-subtotal label, item coverage and unresolved
items. Distinguish material costs, installed selling benchmarks and calculated
bid prices. Show evidence, dates, supplier counts and assumptions in item
details. Preserve existing import/findings/review flows and German formatting.

Test metadata precedence/mock labels, validation, recalculation, partial scope,
evidence and saved-result reload. Join B for one real browser flow and an
offline rehearsal. Do not ship synthetic placeholders as real UI results.
```

## 13 Midnight demo and handoff

Prepare one reliable sequence: upload a supported BoQ; show editable client/project details; calculate the three prices for the declared scope; inspect one real source; change the future years or margin; show the arithmetic change; open unresolved items; reload the saved estimate; repeat from the cached catalogue offline.

The final handoff records the branch/commit, startup command, catalogue/index snapshot versions, actual coverage, remaining review items and tests. Keep the pricing feature on its integration branch if a critical gate fails; do not destabilize main to meet the clock. PDF upload remains on hold independently of this sprint.
