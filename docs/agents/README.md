# Agentic BoQ analysis and price negotiation (active approach)

Status: **backend implemented on branch `last_dance`** (see section 16); frontend in progress. Adopted 22 November 2026 by user decision ([ADR 0013](../claude/adr/0013-agentic-negotiation-approach.md)).
This file replaces the earlier milestone plans (old `docs/claude/plan.md`, `docs/claude/plans/*`, including the pricing sprint plan); those remain in Git history only.
Precedence on conflict: `CLAUDE.md` fixed rules > this file > `docs/requirements.md`.

## 1 Objective and how this approach serves it

Challenge A asks for a prototype that imports long BoQs, detects errors (priority), assesses risk, detects change-order potential and optionally uses historical prices and what-if analyses.

The end goal of this approach: **for every item, title and the whole BoQ, two prices with a justification, a lower bound and an upper bound. The gap between them is the risk.** The bounds come from an adversarial negotiation between a seller agent (bidder, argues high) and a buyer agent (client, argues low). Code referees every move and computes every euro amount.

| Challenge objective | Covered by |
|---|---|
| Import long BoQs (GAEB, Excel; PDF on hold) | Existing importers, unchanged |
| Error detection: missing items, typos, unclear descriptions, contradictions | Rules R01-R10 (code), then the Skimmer (model) for what regex cannot catch |
| Risk: imprecise scope, unusual quantities | Skimmer specificity, quantity outliers (code), negotiated price gap |
| Change-order potential and disputes | Skimmer change-order findings (N checks), widest-gap items, classified per § 2 VOB/B |
| Historical prices, markups (optional) | Evidence from earlier-project prices and supplier lists; company overhead/risk/margin |
| What-if (material prices, alternatives) | Re-run the code-only price model with changed inflation, inputs or toggled alternatives, without new model calls |

## 2 What already exists and is reused

| Asset | Where | Role in this approach |
|---|---|---|
| Importers GAEB XML, GAEB 90, Excel | `backend/app/importers/` | Unchanged input |
| Rules R01-R10, registry | `backend/app/rules/` | Run first; their findings form the Skimmer's skip list |
| Content check (title batches, cache, JSON with one retry, quote verification) | `backend/app/content_check/` (**uncommitted** in the main checkout) | Becomes the Skimmer |
| Decimal price arithmetic | `backend/app/pricing/engine.py` (`future_factor`, `bid_unit_price`, `round_money`, `price_statistics`) | Referee computes all money with these |
| Evidence gates | `backend/app/pricing/matching.py` | Material evidence selection |
| SQLite price catalogue (sources, observations, index table, import, deduplication) | `backend/app/pricing/catalogue.py` | Evidence store; **not yet used by the app**, see M0 |
| Price inputs | `data/derived/price_catalogue/` (720 earlier-project rates incl. 38 hourly rates), `data/external/unit_prices/` (16 material + 5 planning), `data/external/scraped_prices/` (31 Glück Kies rows) | Evidence |
| Project details with provenance | `backend/app/project_details.py` | Project brief |

## 3 Architecture

```
Upload → parse → RULES R01-R10 (code)
   │
   ├─ BRIEF (code): project name/type, trades, title tree, Germany  ─────────────┐
   │                                                                             ▼
   ├─ SKIMMER pass A (model, Kurztext only): domain / material family / work type → GROUPS (code)
   ├─ SKIMMER pass B (model, one batch per group): findings with quotes + item cards
   │
   ├─ EVIDENCE SCOUT (code): evidence pack per group (materials, hourly rates,
   │                          earlier-project installed rates, scraped supplier rows)
   ├─ ESTIMATOR INPUTS (user, once per group): hours/unit, logistics/unit; title schedule
   │
   ├─ NEGOTIATION per group (LangGraph subgraph):
   │      SELLER (model) ⇄ REFEREE (code) ⇄ BUYER (model), Zeuthen concession, reads the LEDGER
   │      → per-component lower/upper bounds + justifications
   ├─ FOLLOWERS: other group items priced by code; flagged deviating items get 1 short round
   ├─ PORTFOLIO pass (model, 1 call per side): whole-BoQ fairness, top items by value
   │
   └─ RISK SCORER (code): item / title / BoQ risk 0-100, change-order class, report
```

**Shared store ("blackboard").** Agents never see each other's conversations. They exchange small typed records in SQLite (project brief, item cards, groups, evidence packs, moves, bounds, ledger snapshots). Each prompt is assembled from these records only, which keeps every call small and makes every step replayable.

**Orchestration.** One LangGraph `StateGraph` per analysis run: `brief → rules → skim_sort → group → skim_deep → evidence → negotiate (subgraph, fan-out per group wave) → followers → portfolio → risk`. Graph state holds IDs, counts and phase progress only; content stays in SQLite.

### 3.1 Agents and skills

A **skill** is a registered unit: an ID, the roles allowed to use it, a one-line German description, an optional short instruction text and its tool functions (LangChain `@tool`). An agent's prompt contains only its role card plus the one-line descriptions of its own skills; instruction texts are loaded only when the skill is used. A role cannot call another role's skills.

| Agent | Kind | Skills | Writes |
|---|---|---|---|
| Brief | code | `read_project_info`, `trade_mix`, `title_tree` | `project_brief` |
| Skimmer | model | `sort_items` (pass A), `read_group` (pass B), `known_rule_findings`, `verify_quote` | `item_card`, findings |
| Grouper | code | `group_items`, `flag_deviation` | `item_group`, `group_member` |
| Evidence Scout | code | `material_evidence`, `labour_rates`, `installed_rates`, `supplier_prices` (allowlisted, cached, generic spec term only) | `evidence_pack` |
| Seller | model | `view_evidence`, `view_ledger`, `propose`, `challenge`, `hold` | `negotiation_move` |
| Buyer | model | same as Seller | `negotiation_move` |
| Referee | code | `validate_move`, `compute_price`, `settle` | `group_bounds` |
| Ledger | code | `similar_settled`, `running_totals`, `component_anchors` | `ledger_snapshot` |
| Portfolio | model | `top_value_groups`, `consistency_report`, `propose` | `negotiation_move` (portfolio round) |
| Risk scorer | code | `score_item`, `aggregate`, `classify_change_order` | `risk_score` |

## 4 Price model (four components, computed in code only)

Per BoQ unit and side `s` (seller = upper, buyer = lower):

```
Material   M_s = Σ_k consumption_k × (1 + waste_k) × price_k,s     × (1 + g_mat,s)^h
Manpower   L_s = hours_per_unit_s × hourly_rate_s                   × (1 + g_lab,s)^h
Logistics  T_s = (transport_s + equipment_site_s) per unit          × (1 + g_log,s)^h
EP_s       = round((M_s + L_s + T_s) × (1 + overhead) × (1 + risk) / (1 − margin), 2)
GP_s       = round(quantity × EP_s, 2)
```

- **Inflation for long projects.** `h` = years from the evidence price date to the midpoint of the title's execution period (estimator enters start and duration per title or for the whole project). Without a schedule, `h = 0` and the item shows "kein Zeitplan, keine Preissteigerung". Each component has its own rate range `[g_min, g_max]` from an imported Destatis index snapshot (`price_index` table) or from estimator input. The seller argues towards `g_max`, the buyer towards `g_min`.
- **Not a statistical regression.** The data has no labour/logistics/material split and mostly no dates, so nothing is fitted. The four components are an explicit cost breakdown (also F5.1 cost drivers).
- **Overhead, risk and margin** are company inputs, the same for both sides (existing `EstimateRequest` semantics, `0 ≤ margin < 1`).
- **Installed selling rates from earlier projects** are never a component (they already contain margin). The Referee uses them only as a plausibility check: a component sum far outside their band is flagged "Abgleich mit Vorprojekten prüfen".
- **Missing evidence stays missing.** A component without evidence or estimator input is reported as missing; the item gets a partial price, never an invented one.

## 5 Grouping: negotiate once per group of similar items

- **Pass A (sort).** The model sees OZ, Kurztext, unit and title name only (about 15 tokens per item, large batches) and returns `domain` from a fixed enum (Erdarbeiten, Abbruch/Entsorgung, Beton, Bewehrung/Stahl, Mauerwerk, Asphalt, Pflaster, Entwässerung, Landschaftsbau, Baustelleneinrichtung, Ausstattung, Sonstiges), `material_family` and `work_type`. Fixed enums keep labels consistent across batches.
- **Grouping in code.** Group key = domain + material family + work type + canonical unit. Lump-sum and hourly items form their own groups.
- **Pass B (deep read).** One batch per group (title names and the relevant preliminary remarks sent once). Returns findings (L/N checks, with literal quotes) and per item a `specificity` (specific / partial / vague) and `deviation` flag (different grade, thickness, unusual quantity). Reading by group reveals contradictions across titles (same element, different concrete grade).
- **Propagation.** One full negotiation per group on the unit price. Code prices each member with its own quantity. Only items flagged `deviation` get one short follow-up round.

## 6 Negotiation protocol: Zeuthen monotonic concession

Goal: the **minimal defensible interval** `[p_B, p_S]`, the narrowest range neither side can be pushed out of without giving up an evidence-backed position. The protocol is the Monotonic Concession Protocol with the Zeuthen strategy (Zeuthen 1930; Rosenschein and Zlotkin 1994). Code runs the protocol; models only decide *which* levers to give up and *which* to hold, with evidence.

### 6.1 Levers (discrete, bounded grids)

| Component | Levers | Grid |
|---|---|---|
| Material | anchor observation; waste | accepted evidence prices, sorted; waste 0-15 % in 1 % steps |
| Manpower | hours per unit; hourly rate | estimator value ± band (default 25 %) in 5 % steps; hourly-rate evidence, sorted |
| Logistics | transport, equipment/site per unit | estimator value ± band in 5 % steps |
| Inflation | g per component | `[g_min, g_max]` in 0.25 % steps |

Grids are finite, so the protocol always terminates. Ledger consistency (section 7) narrows grids before the game starts.

### 6.2 Utilities and risk (code)

`L` = price with every lever at its lowest grid value, `H` = price with every lever at its highest (four-component model, section 4). If `H = L` the interval is a single point and no model is called. Normalised linear utilities:

```
U_S(p) = (p − L) / (H − L)        seller
U_B(p) = (H − p) / (H − L)        buyer
```

With current offers `p_S` (seller) and `p_B` (buyer), the Zeuthen willingness to risk conflict is

```
r_S = (p_S − p_B) / (p_S − L)        r_B = (p_S − p_B) / (H − p_B)
```

### 6.3 Algorithm

```
p_S ← H, p_B ← L                          # openings computed in code, no model call
loop (at most 12 steps):
    if p_B ≥ p_S: agreement at the crossing point; interval width 0; stop
    conceder ← side with smaller r; on a tie, both concede
    ask conceder's model (one call): ranked list of levers it gives up,
        plus holds [{lever, evidence_ids, quote}] for levers it will not give up
    Referee validates holds in code: a hold is valid only if the current lever value is
        attested by the cited evidence (an observation price, an estimator input,
        a g bound from the index) or by a literal BoQ quote that verify_quote locates
    code applies the minimal concession: steps on the ranked, non-held levers, one grid
        step at a time, until the risk order flips (r_conceder > r_other)
    if no non-held lever is left to move: the conceder cannot concede → stop (conflict)
final challenge (optional, one call per side): cite contrary evidence against an opposing hold;
    a sustained challenge releases that hold and the loop resumes from the current offers
result: lower bound p_B, upper bound p_S, per-lever final values, holds with evidence
```

### 6.4 Referee rules (code)

- **Monotonic:** the seller's offer never rises and the buyer's never falls. Any answer that would break this is rejected.
- **No invented numbers:** models return lever names, evidence IDs and quotes only. Grid positions and prices come from code.
- **Invalid answer:** one retry, then the side is treated as holding nothing it cannot prove: only code-verifiable holds (estimator inputs, index bounds) remain.
- **Minimal interval:** at a stop, each remaining gap is backed by a valid hold on each side. Narrowing the interval further would mean dropping evidence.

### 6.5 Fair price

The fair price is the Nash bargaining point (maximum of `U_S·U_B`, which for these utilities is `(L + H) / 2`), clamped into the final interval: `clamp((L + H)/2, p_B, p_S)`, computed in code. If Zeuthen ends in agreement, the agreement point is the result; Harsanyi (1956) showed that Zeuthen's rule leads to the Nash solution when agreement is reached. When it stops on holds, the clamped Nash point is a code-computed reference inside the interval, not a claimed equilibrium.

### 6.6 Why this is cheap

- Openings and concession sizes are computed in code.
- Only the conceding side calls the model each step, often one call per step instead of two.
- Followers (section 5) start from their group's final interval, with grids clipped to it, and usually need at most one step.

## 7 Ledger: items build on each other

- Groups are processed in waves. Wave order: by domain, then by estimated value. Within a wave groups run in parallel; the ledger is frozen between waves, so reruns are deterministic and cacheable.
- Each negotiator sees a ledger summary of about 150 tokens: the three most similar settled groups (bounds and one-line reason), the running BoQ total band, and settled component anchors (hourly rate, transport basis, material bands).
- Consistency rule (Referee): a component already settled for the same material or trade must stay within its settled band unless the move cites a quote showing the difference.
- **Portfolio pass.** After all waves, each side sees the BoQ total band and the top ten groups by value share and may propose one rebalancing round (within lever bounds). This optimises for a fair whole-BoQ price instead of independent item prices.

## 8 Risk score

Per item, 0-100, computed in code with documented weights in `backend/app/risk/config/weights.json`:
- price gap `(upper − lower) / midpoint`,
- severity of rule and Skimmer findings,
- Skimmer specificity (vague > partial > specific),
- quantity outlier within the group,
- "nicht bewertbar" (no evidence) is a separate flag, not a score of 0 or 100.

Value share uses the uploaded GP if present, otherwise the negotiated midpoint × quantity, labelled "geschätzt". Aggregation per title and BoQ is value-weighted. Change-order class per item: quantity deviation / changed work / additional work (§ 2 Abs. 3, 5, 6 VOB/B), from Skimmer findings. Weights are set by reasoning, not tuned on evaluation data.

## 9 Fixed rules this approach keeps

- **Models choose, code calculates.** Models select evidence IDs and bounded lever values with quotes; they never state euro amounts, totals or shares (`CLAUDE.md`). All model answers are Pydantic JSON, one retry, then discard and log.
- **Literal quotes** are verified against the original BoQ text; unverifiable moves and findings are discarded.
- **Privacy.** BoQ text goes only to the configured `BOQ_LLM_*` provider (existing content-check disclosure). Earlier-project catalogue text is **never** sent to a model: evidence appears as ID, unit, price, generic spec label and match score. Market collection sends only generic spec terms to allowlisted German supplier sites, offline, cached; no fetch during an analysis. Evaluation-subset projects are excluded from the evidence pool.
- **Tracing is local only.** A LangChain callback writes token counts, latency, phase and cache hits to SQLite; never BoQ content. No LangSmith upload.
- One LLM provider stack (`BOQ_LLM_*`, OpenAI-compatible). The Anthropic agent on `codex/pricing-benchmarks` is not merged.
- German UI, numbers `1.234,56 €`; unknown values stay unknown; no placeholder data in the UI.

## 10 Requirements

Priorities: Must / Should / Could. Existing IDs from `docs/requirements.md` in brackets.

| ID | Requirement | Prio |
|---|---|---|
| AG-01 | One analysis run per project orchestrated as a graph, with progress per phase in the UI (F2.2) | Must |
| AG-02 | Project brief built in code from parsed metadata and project details; no model call | Must |
| AG-03 | Skimmer pass A assigns every active item a domain from a fixed list, a material family and a work type; code forms groups | Must |
| AG-04 | Skimmer pass B per group: unclear descriptions, contradictions, typos and change-order findings with verified literal quotes; skips items already found by rules (F2.2, L/N checks) | Must |
| AG-05 | Item card per item: specificity and deviation flag | Must |
| AG-06 | Evidence pack per group from the local catalogue only; installed rates kept as plausibility check; evaluation projects excluded (F4.2) | Must |
| AG-07 | Estimator inputs once per group (hours/unit, logistics/unit) and a title schedule (start, duration) | Must |
| AG-08 | Four-component price model and inflation timing as in section 4, Decimal, code only (F5.1) | Must |
| AG-09 | Seller/buyer negotiation by the Zeuthen monotonic concession protocol of section 6, converging to the minimal defensible interval; per-component bounds with holds, evidence links and justification | Must |
| AG-10 | Follower items priced from their group; deviating items get one short round | Must |
| AG-11 | Ledger with frozen waves and consistency rule; portfolio pass on the whole BoQ | Should |
| AG-12 | Risk score 0-100 per item, aggregated per title and BoQ, value-weighted (F3.1, F3.2) | Must |
| AG-13 | Change-order class per item (F3.3) | Must |
| AG-14 | Report with the two prices, gap, top risks and per-title list; Excel and PDF export (F3.4) | Must |
| AG-15 | Bidder questions from confirmed findings and widest gaps (F3.5) | Should |
| AG-16 | What-if: change inflation, estimator inputs, overhead/risk/margin, toggle alternative/contingency items; recomputed in code without model calls (F5.2-F5.4) | Should |
| AG-17 | Cache: second run of the same BoQ uses zero model tokens | Must |
| AG-18 | Local token/latency tracing per phase and agent, shown in a developer view | Must |
| AG-19 | Skill registry: each skill has ID, allowed roles, description, tools, and one hit and one non-hit test | Must |
| AG-20 | Market collection: allowlisted German supplier sources, generic spec terms only, offline and cached | Should |

## 11 Milestones

Each milestone: short plan, approval, build, tests green, app trial from upload to result, commit. Deterministic parts come before model parts, so most logic is tested without tokens.

| # | Milestone | Content | Exit gate |
|---|---|---|---|
| M0 | Foundation | Commit the existing `content_check/` work; shared LLM layer on langchain-openai with structured output, cache and retry; local usage callback; blackboard tables; switch pricing to `SqliteCatalogue` loaded at startup | All existing tests green; content check runs through the new layer; token log written; Preiskalkulation unchanged |
| M1 | Skimmer and groups | Pass A, grouping, pass B per group, item cards, skip list (AG-02-05) | Real X83 produces groups and findings with verified quotes; rerun from cache uses 0 tokens |
| M2 | Evidence and inputs | Evidence packs, evaluation-project exclusion, estimator group inputs and title schedule API and UI (AG-06, AG-07) | Every group shows evidence or an explicit "keine Belege" |
| M3 | Referee, price model and Zeuthen engine | Lever grids, utilities, risk, minimal concession, hold validation, termination, Nash fair price, four-component computation, inflation timing; driven by scripted lever rankings (AG-08, AG-09 code part) | Synthetic fixtures reproduce intervals exactly; protocol properties tested; no model involved |
| M4 | Negotiators and graph | Seller/Buyer roles, skills, LangGraph subgraph, followers (AG-01, AG-09, AG-10, AG-19) | Fake-model tests green; one real run gives two justified bounds per group |
| M5 | Ledger and portfolio | Waves, ledger summary, consistency rule, portfolio pass (AG-11) | Determinism test (same inputs, same bounds); consistency tests |
| M6 | Risk and report | Risk score, aggregation, change-order class, report UI, Excel/PDF export, bidder questions (AG-12-15) | Report exports open; numbers match the UI |
| M7 | What-if, hardening, demo | What-if recompute, market collection extension, e2e, 2,000-item synthetic load, offline rehearsal (AG-16-18, AG-20) | Rule findings < 5 s; full analysis < 3 min; cached rerun 0 tokens; e2e green |

## 12 Code change plan

### Keep unchanged
`importers/`, `rules/` (R01-R10), `schemas.py` core models, `database.py` project/finding storage, `project_details.py`, the existing Preiskalkulation tab (`pricing/router.py` endpoints, `frontend/src/pricing/`) as the manual-recipe path.

### Extend
| File | Change | Why |
|---|---|---|
| `content_check/client.py` → `backend/app/llm/client.py` | Move; wrap `langchain_openai.ChatOpenAI(base_url=BOQ_LLM_BASE_URL)` with `with_structured_output(schema)`; keep the existing retry/discard semantics | One client for Skimmer and negotiators |
| `content_check/cache.py` → `backend/app/llm/cache.py` | Key = role + schema version + prompt version + payload hash (+ ledger snapshot hash for negotiation) | AG-17 across all agents |
| `content_check/schema.py` | Add `SortAnswer` (pass A) and `ItemCard`; extend `ModelAnswer` with item cards; bump `SCHEMA_VERSION` | AG-03-05 |
| `content_check/batches.py` | Add `build_group_batches` beside `build_batches` | Pass B per group |
| `content_check/prompt.py` | Brief and skip list in the prompt; pass A prompt | Fewer, smaller calls |
| `content_check/verify.py` | Expose quote verification for negotiation moves | Same literal-quote rule everywhere |
| `content_check/jobs.py` | Becomes a thin wrapper that runs the analysis graph | Single progress source (AG-01) |
| `pricing/router.py` | Import `get_catalogue` from `catalogue.py`; remove `interim_catalogue.py` | Real catalogue (31 scraped + 16 material + 720 installed rows) |
| `pricing/catalogue.py` | `evidence_for_group()`, evaluation-project exclusion, generic spec labels without source text | AG-06, privacy |
| `pricing/engine.py` | Export a `component_price()` helper; existing functions unchanged | Referee reuses tested arithmetic |
| `main.py` | Mount the analysis router; initialise blackboard and catalogue at startup | Wiring |
| `config.py`, `.env.example` | Negotiation settings (max rounds, bands, model per role), tracing switch | Configurable, no keys in code |

### New
```
backend/app/llm/            client.py, cache.py, usage.py (callback → llm_usage table)
backend/app/agents/         graph.py, state.py, blackboard.py, brief.py, grouping.py,
                            skills/registry.py, skills/<skill>/ (tools.py, instructions_de.md)
backend/app/negotiation/    levers.py, referee.py, ledger.py, roles.py (Seller/Buyer prompts), schema.py
backend/app/risk/           score.py, aggregate.py, change_order.py, config/weights.json
backend/app/report/         excel.py (openpyxl), pdf.py
backend/app/analysis_router.py   POST /api/projects/{id}/analysis, GET .../analysis (progress),
                                 GET .../groups, PUT .../groups/{gid}/inputs, PUT .../schedule,
                                 GET .../risk, GET .../report.xlsx|.pdf, GET /api/dev/usage
frontend/src/analysis/      AnalysisPanel, GroupList, NegotiationView, BandChart,
                            GroupInputsEditor, ScheduleEditor, RiskReport, UsageView
```

### New SQLite tables (all with `project_id … ON DELETE CASCADE`, money as decimal text)
`project_brief`, `item_card`, `item_group`, `group_member`, `evidence_pack`, `group_inputs`, `title_schedule`, `negotiation_move`, `group_bounds`, `ledger_snapshot`, `risk_score`, `llm_usage` (no content).

### Dependencies (added in M0)
`langgraph`, `langchain-core`, `langchain-openai`, pinned in `pyproject.toml`/`uv.lock`. No `langsmith` upload, no vector store, no LangChain agent executor.

### Retire
`pricing/interim_catalogue.py` and its tests after the switch. Do not merge the agent part of `codex/pricing-benchmarks`; its comparison-price module may be cherry-picked in M2 if it adopts evaluation-project exclusion and keeps sources separate.

## 13 Token budget (estimates, to be measured from `llm_usage`)

| Phase | Largest supplied file (296 items) |
|---|---|
| Skimmer pass A | ~6k |
| Skimmer pass B | ~35k |
| Negotiation (~40-70 groups × ~4-8 single-side calls × ~0.7k) | ~110-250k |
| Followers and portfolio | ~10-20k |
| Rerun of the same BoQ | 0 (cache) |

Savings: rules and arithmetic in code, one negotiation per group, Zeuthen openings and concession sizes in code with only the conceding side calling the model, 12-step cap, records instead of transcripts, cache, optional cheaper model for followers.

## 14 Tests

- Every skill and every Referee rule: one hit and one non-hit test.
- Zeuthen properties: offers are monotonic; the side with smaller risk concedes and both concede on a tie; a minimal concession flips the risk order; the protocol terminates within the cap; a stop leaves only valid holds; crossing offers give width 0; the fair price lies inside the interval; `H = L` gives a point without model calls.
- Fake model clients for Skimmer, Seller and Buyer with scripted answers; no network in tests.
- Arithmetic fixtures for the four-component model and inflation timing (synthetic, labelled).
- Determinism (same inputs and ledger snapshot give the same bounds) and cache (rerun 0 tokens).
- Privacy tests: no catalogue source text and no BoQ text in prompts sent to market collection, none in logs or `llm_usage`.
- One Playwright flow: upload → analysis progress → group inputs → bounds → negotiation view → report export.
- Evaluation of defect findings remains "nicht gemessen" until approved labels exist (`docs/ground_truth_plan.md`). Price bounds are not validated against held-out prices; do not claim accuracy.

## 15 Open decisions (defaults used until the user decides)

| Decision | Default in this plan |
|---|---|
| Models choose evidence and bounded levers; code computes euros | Assumed accepted (keeps the `CLAUDE.md` rule) |
| Source of hours per unit and logistics cost | Estimator enters once per group; negotiators argue within ± band |
| Inflation timing for long projects | Midpoint of each title's execution period; no schedule → no escalation, flagged |
| Lever bands and grid steps (waste 0-15 % in 1 %, inputs ± 25 % in 5 %, g in 0.25 %) | Construction-side values to confirm with an estimator |
| Negotiation algorithm | Zeuthen monotonic concession (user decision, 22 November 2026) |
| Model per role | Same `BOQ_LLM_MODEL` for all roles; cheaper model for followers optional |

## 16 Implementation status (branch `last_dance`)

| Part | Where | State |
|---|---|---|
| Contracts | `backend/app/agents/contracts.py` (verbatim from `CONTRACTS.md`) | done |
| Price model, Zeuthen engine, holds, sweep, final challenge | `backend/app/negotiation/price_model.py`, `zeuthen.py` | done, `tests/test_negotiation.py` |
| Seller/buyer roles, ledger (shared levers, similar groups) | `negotiation/roles.py`, `ledger.py` | done |
| Model layer (LangChain `ChatOpenAI`, structured output, retry, SQLite cache, local usage log, `NullLlm`) | `agents/llm.py` | done |
| Skimmer sort, grouping, deep read with literal quotes | `agents/skimmer.py` | done |
| Evidence from the SQL catalogue (LV24069 excluded), lever grids, inflation timing | `agents/evidence.py` | done |
| LangGraph pipeline, background job | `agents/pipeline.py` | done |
| API and Excel report | `agents/router.py` | done, `tests/test_agents_api.py` |
| Risk score and aggregation | `risk/score.py` | done |
| Frontend "Risiko & Preisband" | `frontend/src/analysis/` | built by a parallel subagent on `last_dance-frontend` |

**Runs without a model.** Without `BOQ_LLM_API_KEY`/`BOQ_LLM_MODEL` (or with `BOQ_LLM_AGENTS=off`), every model step uses its deterministic fallback:
- keyword sorting;
- phrase and quantity-outlier skim;
- negotiators that hold only code-attested values.

Tests therefore need zero model calls. With a model configured, the same code paths call the model once per sort batch, once per group skim and once per concession step, and cache every answer.

**v1 simplifications** (documented, not hidden):
- One inflation lever for all components.
- Deviating items keep their group price with a "bitte prüfen" hint instead of an extra round.
- No portfolio pass yet (AG-11, Should).
- No PDF export (Excel only).
- No waste lever, since there is no evidence for one.
- Default inputs assume 1:1 material consumption only where the material price unit equals the BoQ unit, and label it as an assumption.

## 17 Parallel development with subagents

The packages depend only on `CONTRACTS.md`, so they can be built at the same time:
- each subagent gets its own Git worktree and branch;
- its brief lists the only files it may read (contracts, plus at most 2-4 integration files);
- it commits to its own branch (`last_dance-<package>`), and the main session merges into `last_dance` after the tests pass.

Shared integration files (`backend/app/main.py`, `frontend/src/App.tsx`, `pyproject.toml`) get one owner per round to avoid conflicts. Remaining parallelisable packages:
- portfolio pass;
- PDF export;
- the Playwright flow;
- a market-collection adapter for a second allowlisted supplier.
