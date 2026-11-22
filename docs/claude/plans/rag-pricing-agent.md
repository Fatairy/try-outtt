# Plan: RAG pricing agent (Claude Haiku 5.5)

Status: approved 22 November 2026; **work packages 1–6 implemented** on branch
`codex/pricing-benchmarks`. Read this first if you continue the work.

## Goal

For an uploaded BoQ (e.g. an unpriced X83), use the price database to propose prices for as many
items as possible and produce final estimates with the existing formulas. Cost cap: **1 € per
file**.

## User decisions (binding)

| Topic | Decision |
|---|---|
| Model | `claude-haiku-5-5` ($0.10 / $0.50 per 1M tokens, prompts ≤ 100K) |
| API key | In `.env` as `ANTHROPIC_API_KEY` only (git-ignored). Never in code, commits or logs. The key was pasted in chat once; rotate it after the sprint. |
| Model-proposed recipes (consumption, hours per unit) | **Proposals only.** They enter the bid only after the user confirms them in the UI (plan section 5.3: no invented productivity). |
| South Tyrol material/labour rates (2017, IT) | May be used, clearly labelled (region, year, not escalated). |
| Vector database | Not now. Retrieval = SQLite/FTS-style lexical search + existing fuzzy similarity (`benchmark.profile/similarity`). Anthropic has no embeddings API; a second provider (Voyage) would need another key. Revisit only if retrieval is measured to be too weak. |
| Cost cap | Hard stop at 1 € per file, computed from `response.usage`; partial results are kept; cost shown per run. |

## Fixed rules that shape the design (CLAUDE.md)

- The language model delivers **no prices, totals or shares**. It only judges.
- Model answers are JSON against a Pydantic schema; invalid answer: one retry, then discard and log.
- Every model finding contains a literal quote; if the quote is not in the original text, it is discarded.
- No BoQ content in logs. Cache and uploads are git-ignored.

## Pipeline

```text
items of the uploaded BoQ (in_total, with text and unit)
  -> retrieval (code): top-k candidate rows per item from price_observation
     (same canonical unit, lexical + fuzzy score; installed_selling_rate rows with status ready,
      material_supply rows for recipe proposals), same-project sources excluded
  -> Claude Haiku 5.5, batches of ~20 items, cached system prompt (JSON schema):
       per item: equivalent_row_ids (same work item despite different wording) + item_quote + row_quote
                 optional recipe_proposal: [material row id + consumption per BoQ unit], hours per unit,
                 short reason
  -> validation (code): ids must exist among the candidates, quotes must occur literally,
     units must match; else drop
  -> pricing (code): matched rows -> min/median/max (comparison prices, no margin, not escalated);
     recipe proposals stored as "KI-Vorschlag"; after user confirmation they become normal
     cost recipes -> engine (escalation, overhead, risk, margin, EP/GP, totals)
  -> cache by hash(item text, unit, candidate ids, model, prompt version): second run costs 0
```

## Cost estimate (Haiku 5.5)

296 items (501-24-01), 20 items per call, ~15 candidates per item: about 15 calls,
~225K input tokens and ~25K output tokens, about 0.03–0.05 €. Budget guard stops at 1 €.

## Work packages

1. Dependency `anthropic` (uv add), settings from `.env` (`ANTHROPIC_API_KEY`, `PRICING_AGENT_MODEL`,
   `PRICING_AGENT_MAX_EUR`), connection check with one tiny call. **(done when this file says so)**
2. `backend/app/pricing/agent.py`: retrieval, batching, Pydantic schema, quote/ID validation,
   cache table `agent_cache`, cost accounting and cap.
3. API: `POST /api/projects/{id}/agent-run` (runs the agent, returns matches, recipe proposals,
   cost, coverage); matches feed the comparison prices of the next estimate; proposals listed per item.
4. UI: "KI-Abgleich starten (max. 1 €)" in the Preiskalkulation tab, cost and coverage display,
   per item "KI-Vorschlag übernehmen" (writes a normal cost recipe after confirmation).
5. Tests with a fake client (no network, no cost): schema retry, quote rejection, ID rejection,
   cost cap stop, cache hit; one optional live smoke test gated by an env flag.
6. Real run on the 4 X83 files: report coverage and actual cost.

## Progress log

- 22.11.2026: plan written and approved; key stored in `.env` (git-ignored, file mode 600).
- WP1 done: `anthropic` 1.17 added; live check with claude-haiku-5-5 OK (23 tokens).
- WP2 done: `backend/app/pricing/agent.py` (retrieval, batches of 20, `messages.parse` with Pydantic
  `BatchDecision`, cached system prompt, effort low, quote/ID/number validation, one retry, cost from
  usage with 1 EUR cap, `agent_cache` + `agent_result` tables).
- WP3 done: `POST /api/projects/{id}/agent-run`, `GET .../agent-results`,
  `POST .../agent-proposals/{item_id}/accept` (proposal -> normal recipe; labour = hours x DB rate in
  code; rows used are marked reviewed). Agent matches feed comparison prices ("KI-Abgleich (Zitate geprüft)").
- WP5 done: `backend/tests/test_pricing_agent.py` (fake client: quotes, IDs, recipe validation, retry,
  cache, cost cap, 503 without key). Full suite green.
- WP6 live run (501-24-01, 296 items): 114 items sent (rest without candidates or already rule-matched),
  6 calls, **0.0236 EUR**, 74 s; 9 equivalence matches (quotes verified) + 3 recipe proposals;
  comparison-price coverage 1 -> 10 items. Second run: 0 calls, 0 EUR (cache).
  Quality note: matches on short texts like "Leistung wie Position vor" rely on the long text; one
  proposal used a per-tonne material for an m3 item with consumption 1.0 -> unit-mismatch note added
  (`unit_note`), proposals stay confirm-only.
- WP4 done: Preiskalkulation tab has "KI-Abgleich starten (Claude Haiku 5.5, max. 1 €)" with progress,
  matches/proposals/calls/cache/cost display; each item shows an unconfirmed "KI-Vorschlag" with unit
  notes and "KI-Vorschlag übernehmen" (then "Neu berechnen"). Frontend test added. 815 backend / 142
  frontend tests green.

## How to use (for teammates)
1. Put your own key into `.env`: `ANTHROPIC_API_KEY=...` (optional `PRICING_AGENT_MODEL`, `PRICING_AGENT_MAX_EUR`).
2. Optional: `uv run python scripts/fetch_reference_prices.py suedtirol-2017` for the CC0 reference list.
3. Upload a BoQ -> Preiskalkulation -> Preise berechnen -> KI-Abgleich starten -> Neu berechnen.
4. Open an item -> check the KI-Vorschlag (quotes, unit notes) -> übernehmen -> Neu berechnen.

## Known limits / next steps
- Matches on uninformative short texts ("Leistung wie Position vor") rely on the long text; review them.
- Recipe proposals may lack unit conversions (flagged); they never enter the bid unconfirmed.
- Retrieval is lexical/fuzzy; embeddings (e.g. Voyage) only if measured recall is too low.
- No eval set yet: build one from user-confirmed matches before claiming accuracy.
- Rotate the API key that was pasted in chat.
