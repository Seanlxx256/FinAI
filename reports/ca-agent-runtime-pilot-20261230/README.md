# LLM-first agent runtime — 11-family CA replay pilot (2026-12-30)

**Status:** working prototype (current code `ca-agent-runtime-v4`) + small-n shadow pilot across **all 11 CA action families** (16 attempted runs, 16 guardrail-passed), plus repeated **equal-budget comparisons** against the clean baseline. **Current pilot model: `gpt-4.1-mini`** (per user direction; `.env.ca-evidence` default). Earlier sol runs are historical reference only.

GT is loaded only by the post-run evaluator and is never passed to the agent. Existing clean baseline (`209/229`) and production webapp are unchanged.

## What was built

- LLM-first runtime: `d2d/agent_runtime/` (`state.py`, `tools.py`, `corpus.py`, `replay_tools.py`, `guardrails.py`, `agent.py`).
- CLI: `tools/run_ca_research_agent.py` (one replay case).
- Replay capture helper: `tools/capture_agent_replay_documents.py` (one-time capture of official sources listed by a case but missing from the baseline cache, into a separate read-only supplemental cache).
- Evaluator: `tools/evaluate_ca_agent_runtime.py` (uses existing `evaluate_engine_reference`; scores every GT reference in the task and shows mini/sol baseline rows).
- Tests: `tests/test_agent_runtime.py` — **40 tests pass** (45 with field registry tests).
- Equal-budget comparison: [`equal-budget-baseline-comparison.md`](equal-budget-baseline-comparison.md) (same 8 calls / 60k combined tokens / 4 actions ceiling as the baseline).
- Design/architecture: [`docs/ca-llm-first-agent-runtime-20261230.md`](../../docs/ca-llm-first-agent-runtime-20261230.md).

## Current configuration

- **Model:** `gpt-4.1-mini` via `.env.ca-evidence` (explicit user direction).
- **Versions (current code):** runtime `ca-agent-runtime-v4`; prompt `ca-agent-prompt-v15`; guardrails `ca-agent-guardrails-v12`; contract tools `8`; replay tools `replay-v2`.
  - Default-budget pilot tables below are a collection across earlier versions (prompt v10–v12, guardrail v6–v8, contract 2–5, runtime v2); equal-budget iterations v1–v4 are documented separately. Every run envelope records its exact versions. Per-run versions are listed under "Run provenance".
- **Corpus:** offline replay of documents captured by `runs/ca-live-baseline-mini-4w-20261225` (no live source discovery). For the 10 trading-suspension cases the baseline task listed SEC 12(k) PDFs that were never cached; those 10 official PDFs were captured once into `runs/ca-agent-runtime/replay-supplemental-cache/` (manifest with SHA-256 and parser quality `ok`). The agent runtime reads that cache read-only via `--extra-cache-dir`; it never touches the network.
- **Budgets (default pilot):** 18 steps / 18 model calls / 16 tool calls / 200k input tokens / 32k output tokens / 300s; max 6k output tokens per call; `max_observation_chars=24000`. A combined `max_total_tokens` cap was added for the equal-budget profile.
- **Tools:** contract + `list_documents` / `search_documents` / `read_document`. Model chooses every call and argument.
- **Human review:** every run has `requires_human_review=true`; validation only produces `REVIEW_REQUIRED`, never publication.

## A. Core pilot — 6 cases (all 6 guardrail-passed)

Baseline rows are from the existing mini/sol clean evaluations for the same reference IDs. `A/B/C` from `evaluate_engine_reference`.

| Case | Family | Agent status | A/B/C | Value / Status / Fab | Baseline mini/sol | Guardrail | Calls (model/tool) | Input/Output tokens | Elapsed |
|---|---|---|---|---:|---|---:|---|---:|---:|---:|
| **IBCP** 2026-03-18 | M&A | REVIEW_REQUIRED | **A** | 8/8 · 9/9 · 0 | C / C | pass (1 warning) | 18 / 16 | 169,398 / 4,801 | 124.6s |
| **WBA** 2025-03-06 | M&A | REVIEW_REQUIRED | C | 4/5 · 9/9 · 0 | C / C | pass | 16 / 4 | 145,058 / 10,466 | 171.1s |
| **PAYX** 2025-01-07 | M&A | REVIEW_REQUIRED | **A** | 5/5 · 9/9 · 0 | C / C | pass | 15 / 7 | 135,354 / 9,596 | 156.7s |
| **AFBI** 2026-03-31 | M&A | REVIEW_REQUIRED | C | 4/5 · 9/9 · 0 | A / A | pass | 11 / 10 | 88,019 / 2,376 | 65.6s |
| **AAPL** 2026-11-02 | Regular cash dividend | REVIEW_REQUIRED | **A** | 4/4 · 4/4 · 0 | A / A | pass | 10 / 7 | 70,767 / 3,575 | 100.7s |
| **FTLF** 2025-02-05 | Reverse stock split | REVIEW_REQUIRED | **A** | 4/4 · 4/4 · 0 | A / A | pass (1 warning) | 5 / 3 | 23,938 / 1,965 | 34.2s |

Core summary: **6/6 guardrail-passed; 4 A (IBCP, PAYX, AAPL, FTLF) + 2 C (WBA, AFBI)**. vs baseline mini: IBCP C→A and PAYX C→A; AFBI A→C; WBA C=C; AAPL/FTLF A=A.

Key fixes that produced this:
- **PAYX:** prompt v11 / contract note tells the model that a filing issuer/task ticker can be either target or acquirer; roles must come from document definitions. Mini previously swapped them and reported the wrong cash term; it now returns Paycor target / Paychex acquirer, cash 22.50 USD → A.
- **WBA/AAPL:** guardrail v7 adds a contiguous excerpt containing the claimed value on `quote_not_grounded`, and an explicit record-date correction on T+1 mismatch. This moved WBA from escalation to validated C and AAPL from a T+1 loop to A.
- **AFBI/WBA** still miss semantic identity/date details (see gaps below).

## B. Family sweep — 10 runs across 9 additional families

| Case | Family | Agent status | A/B/C | Value / Status / Fab | Baseline mini/sol | Guardrail | Notes |
|---|---|---|---|---:|---|---:|---|---|
| **SYRS** 2025-02-28 | Delisting | REVIEW_REQUIRED | **A** | 1/1 · 1/1 · 0 | A / A | pass | clean |
| **DIT** 2026-02-10 | Stock/bonus dividend | REVIEW_REQUIRED | C | 1/4 · 4/4 · 0 | C / A | pass (2 warnings) | ratio 0.5 vs GT "50%"; direction STOCK_DIVIDEND vs "bonus"; ex_date 3/23 (true ex-date) vs GT 3/20 (distribution date — apparent GT convention conflict) |
| **BOC** 2026-09-11 | Buyback/tender | REVIEW_REQUIRED | B | 1/1 · 3/3 · 0 | B / B | pass | price/ratio NOT_DISCLOSED; event_date matched |
| **NBY** 2025-08-26 | Special cash dividend | REVIEW_REQUIRED | **A** | 4/4 · 4/4 · 0 | A / A | pass | clean |
| **AHT** 2026-01-27 | Return of capital | REVIEW_REQUIRED | B | 3/3 · 4/5 · 1 | B / B | pass (2 warnings) | correct ROC classification; one status/fabricated difference |
| **VATE** 2024-02-26 | Rights issue | REVIEW_REQUIRED | C | 2/3 · 3/5 · 1 | B / B | pass | price/ratio NOT_DISCLOSED; two status/fabricated differences |
| **FLEX** 2026-05-05 | Demerger/spin-off | REVIEW_REQUIRED | B | 1/1 · 6/6 · 0 | B / B | pass (7 warnings) | contract v4 fixed the quote loop: all undisclosed spin-off terms now ND; status 6/6 vs baseline 5/6; previously ESCALATED |
| **MGN** 2026-12-14 | Trading suspension | REVIEW_REQUIRED | B | 3/3 · 4/4 · 0 | B / B | pass (2 warnings) | SEC 12(k) PDF loaded from supplemental cache; contract v5 fixed affected_market scope and ISO halt date; status 4/4 vs baseline 3/4 |
| **TJGC** 2026-10-14 | Trading suspension | REVIEW_REQUIRED | B | 3/3 · 4/4 · 0 | B / B | pass (1 warning) | halt starts 2026-10-15 (day after task anchor); resumption ND; status 4/4 vs baseline 3/4 |
| **SITC** 2024-07-30 | Demerger/spin-off (GT) | REVIEW_REQUIRED | C | 0/2 · 4/6 · 0 | B / B | pass | agent reported **STOCK_SPLIT_REVERSE** (one-for-four reverse split); GT expects DEMERGER_OR_SPIN_OFF for the planned CURB spin-off discussed in the same Q2 release; multi-event/GT convention conflict |

Family coverage: **all 11 action types have at least one guardrail-passed case** — M&A, regular cash dividend, reverse split, delisting, stock/bonus dividend, buyback/tender, special cash dividend, return of capital, rights issue, demerger/spin-off, trading suspension. Coverage is thin (1 case each for most families; 4 M&A, 2 demerger, 2 suspension).

Family-sweep summary: 10/10 guardrail-passed; 2 A (SYRS, NBY), 5 B (BOC, AHT, FLEX, MGN, TJGC), 3 C (DIT, VATE, SITC). vs baseline mini: SYRS A=A, DIT C=C, BOC B=B, NBY A=A, AHT B=B, VATE B→C, FLEX B=B (status improved), MGN B=B (status improved), TJGC B=B (status improved), SITC B→C.

## C. Overall mini summary (16 attempted runs)

- **16/16 guardrail-passed** (FLEX fixed; MGN/TJGC enabled by supplemental PDF cache).
- Validated: **6 A, 5 B, 5 C** (16 runs).
- Baseline mini for the same 16: **A=5, B=7, C=4**. Baseline sol: **A=6, B=7, C=3**.
- Agent A+B = 11 vs baseline mini 12 and sol 13; value hits 48/56 vs baseline mini 52/56; status 81/86; fabricated fields 2 (AHT, VATE).
- Improvements: **IBCP C→A, PAYX C→A**; MGN/TJGC/FLEX match baseline B with better field status (MGN/TJGC 4/4 vs 3/4; FLEX 6/6 vs 5/6). Regressions: **AFBI A→C, VATE B→C, SITC B→C** (SITC action-type miss). **Do not present this as an overall accuracy win or benchmark replacement.**
- Cost/latency: **16,310–169,398 input tokens, 20.5–171.1s**, 4–18 model calls and 3–16 tool calls per case; M&A and SITC are most expensive (88k–169k tokens, 66–171s). Still far above baseline; not production-cost viable for 229/Daily Watch.
- Evaluator now scores **every GT reference in a task**, including references whose action type the agent did not report (e.g. SITC); previously such a miss could be silently dropped.

## Run provenance

| Case | Prompt | Guardrails | Contract tools | Case | Prompt | Guardrails | Contract tools |
|---|---|---|---|---|---|---|---|
| IBCP | v10 | v6 | 2 | SYRS | v11 | v7 | 2 |
| WBA | v10 | v7 | 2 | DIT | v11 | v7 | 2 |
| PAYX | v11 | v7 | 2 | BOC | v11 | v7 | 2 |
| AFBI | v10 | v6 | 2 | NBY | v11 | v8 | 2 |
| AAPL | v10 | v7 | 2 | AHT | v11 | v8 | 3 |
| FTLF | v10 | v6 | 2 | VATE | v11 | v8 | 3 |
| MGN | v12 | v8 | 5 | FLEX | v12 | v8 | 4 |
| TJGC | v12 | v8 | 5 | SITC | v12 | v8 | 5 |

## D. Equal-budget comparison — 16 cases (same ceiling as baseline)

Full method, per-case table and interpretation: [`equal-budget-baseline-comparison.md`](equal-budget-baseline-comparison.md).

The baseline protocol is 8 model calls / 60,000 combined tokens / 4 research actions per case (plus 2 plans, 30s research cap, rule capture/seed). The agent equal-budget profile uses 8 steps, 8 model calls, 4 tool calls, 60,000 combined tokens (`max_total_tokens`), 6k output per call and a 300s wall cap (more generous than the baseline's 30s research cap; a 30s smoke on DIT is recorded in `runs/ca-agent-runtime/equal-budget-mini-30s/dit` as `time_budget`).

**Latest full run (v4: runtime v4 / prompt v15 / guardrails v12 / contract 8)**

| Metric (16 cases) | Agent equal budget v4 full | Agent default budget | Baseline mini |
|---|---:|---:|---:|
| Completed (`REVIEW_REQUIRED`) | **15/16** | 16/16 | **16/16** |
| Validated A / B / C | **6 / 2 / 7** | 6 / 5 / 5 | **5 / 7 / 4** |
| Escalated | 1/16 (VATE) | 0/16 | 0/16 |
| Avg combined tokens/case | 33,335 | 82,049 | 3,288 actual |
| Avg model calls/case | 5.4 | 10.4 | 3.3 actual |
| Avg wall time | 40.9s | 76.3s | 26.2s |

- v4 full validated: **WBA A, AFBI A, AAPL A, FTLF A, SYRS A, NBY A; MGN B, FLEX B; IBCP C, PAYX C, DIT C, BOC C, AHT C, TJGC C, SITC C**; escalation VATE (`model_call_budget`, proposed C*).
- Agent A count (6) now exceeds baseline mini (5), but A+B is 8 vs baseline 12 and C is 7 vs 4; validated value 42/53 vs 52/56 and status 73/81 vs 82/86. Cost is still **10.1×** baseline actual combined tokens and 1.56× wall time.
- **Same-code repeat variance:** v4 targeted vs v4 full on the same code — BOC **B** vs **C**; AAPL escalated A* vs validated **A**; AFBI escalated C* vs validated **A**; PAYX escalated C* vs validated **C**. This is direct evidence that single-run results are unstable.
- Across full equal-budget runs: v1 **10/16** (2 A / 3 B / 5 C), v2 **8/16** (3 A / 3 B / 2 C), v3 **12/16** (4 A / 2 B / 6 C), v4 full **15/16** (6 A / 2 B / 7 C). Always completed in all four: FLEX, FTLF, MGN, TJGC, WBA; every case has completed in at least one full run (VATE in v1/v3; PAYX/AFBI/AAPL in v4 full).
- **Conclusion:** the current prototype can reach near-baseline completion at baseline budget in a good run (15/16 vs 16/16) and produce more A results, but it is **not yet reliable or cost-competitive**: A+B 8 vs 12, lower value/status, 10× tokens, and same-code repeat runs flip cases between A, C and ESCALATED. Default-budget pilot (16/16 complete, 6 A / 5 B / 5 C) still relies on a larger envelope.

## Historical reference — `gpt-6.1-sol`, prompt v6, guardrails v2 (not current)

Four M&A cases: IBCP A, PAYX A, WBA C (2 fabricated), AFBI C; 4/4 guardrail-passed; total input 506,521. Kept in [`pilot-eval-sol-v6-24k.md`](pilot-eval-sol-v6-24k.md) / [`pilot-eval-sol-v6-24k.json`](pilot-eval-sol-v6-24k.json) and not the current model.

## What changed in this iteration

1. **Demerger contract notes (contract v4):** `stock_rate` is a distribution ratio, `child_ticker` must be a real ticker (not "SpinCo"), `child_issuance` is shares issued, `ex_date` is the distribution/ex-dividend date; plan announcements that do not disclose ratio/ticker/issuance/ex-date must use `NOT_DISCLOSED_AT_ANNOUNCEMENT` (value=null + basis/note). FLEX moved from ESCALATED to validated **B** (6/6 status).
2. **Trading-suspension contract notes (contract v5):** `halt_start_at` is an ISO calendar date (the effective time goes in basis/note), `trading_resumption_at` is not the scheduled suspension end, `affected_market` is the regulatory scope (e.g. "US securities markets"), not the listing venue. MGN moved from C to **B** (4/4 status, 3/3 values); TJGC validated **B**.
3. **Prompt v12 — no guessed values:** a required field does not require inventing a number, placeholder or unrelated date; if the disclosure does not state it, use `NOT_DISCLOSED_AT_ANNOUNCEMENT` with value=null and a basis/note. This reinforced the FLEX fix.
4. **Trading-suspension replay support:** added `extra_cache_dirs` + `supplemental` tracking to `ReplayCorpus`, `--extra-cache-dir` to the CLI, and `tools/capture_agent_replay_documents.py`. Captured 10/10 SEC 12(k) PDFs (parser quality `ok`) into a separate supplemental cache with a SHA-256 manifest. Envelope/source_policy records the extra cache and supplemental document URLs; runtime remains offline replay.
5. **Evaluator integrity:** no longer skips GT references whose action type is absent from the agent output; added `action_type_reported` and `predicted_action_types` to each row. SITC now surfaces as **C** (predicted split only) instead of disappearing.
6. **Contract/guardrail fixes earlier in the pilot:** M&A role guidance (PAYX A), guardrail v7 actionable quote/T+1 feedback (WBA/AAPL), guardrail v8 `NOT_DISCLOSED_AT_ANNOUNCEMENT` without requiring a quote (B-type candidates), contract notes for issuer identity / T+1 / split / stock dividend / ROC.
7. **Tests:** 40 runtime tests pass (45 with field registry), including supplemental-cache loading, contract-note semantics, canonical-field regression, T+1, quote suggestion, ND-without-quote, combined-token budget, pinned-observation context, in-band tool-budget repair, budget and replanning paths.
8. **Equal-budget profile v1:** added `max_total_tokens` to `Budget` / CLI (`--max-total-tokens`) and ran all 16 cases at the baseline ceiling (8 calls / 60k combined tokens / 4 tool calls). v1 result: 10/16 completed, 2 A / 3 B / 5 C.
9. **v2/v3 repair-loop improvements:** contract-first guidance, structured `suggested_quote` / `suggested_document_url` (cross-document candidates, sentence-aware excerpts), currency/date-derivation and event_dates-anchor hints, required-fields-only guidance, stock-dividend alias note, and **pinned contract/list observations** so large document reads cannot push the schema out of context. v3 result: 12/16 completed, 4 A / 2 B / 6 C, avg tokens down to 32,909/case.
10. **v4 in-band tool-budget repair:** when the tool budget is exhausted, the first further tool request is denied with an in-band observation telling the LLM to finish with evidence already read or escalate (a second attempt still escalates). v4 targeted repaired BOC; v4 full validated PAYX/AFBI/AAPL and completed **15/16** (6 A / 2 B / 7 C), with same-code repeat variance documented; see [`equal-budget-baseline-comparison.md`](equal-budget-baseline-comparison.md).

## Artifacts

- Core runs: `runs/ca-agent-runtime/pilot-mini-ma/{ibcp,wba,payx,afbi}/`, `runs/ca-agent-runtime/pilot-mini-nonma/{aapl,ftlf}/`.
- Family sweep: `runs/ca-agent-runtime/pilot-mini-extra/{syrs,dit,boc,nby,aht,vate,mgn,tjgc,flex,sitc}/`.
- Supplemental replay cache: `runs/ca-agent-runtime/replay-supplemental-cache/` (10 SEC 12(k) PDFs + `capture-manifest.json`).
- Current evaluation: [`pilot-eval-mini-final.md`](pilot-eval-mini-final.md), [`pilot-eval-mini-final.json`](pilot-eval-mini-final.json) (16 runs).
- Equal-budget runs: v1 `equal-budget-mini/`, v2 `equal-budget-v2-mini/`, v3 `equal-budget-v3-mini/`, v4 full `equal-budget-v4-full-mini/` (all 16 cases each), v4 targeted `equal-budget-v4-mini/{payx,afbi,aapl,boc}/`; report [`equal-budget-baseline-comparison.md`](equal-budget-baseline-comparison.md); v4 full evaluation [`pilot-eval-mini-equal-budget-v4-full.md`](pilot-eval-mini-equal-budget-v4-full.md) / [`.json`](pilot-eval-mini-equal-budget-v4-full.json); v3 evaluation [`pilot-eval-mini-equal-budget-v3.md`](pilot-eval-mini-equal-budget-v3.md) / [`.json`](pilot-eval-mini-equal-budget-v3.json); v4 targeted evaluation [`pilot-eval-mini-equal-budget-v4-targeted.md`](pilot-eval-mini-equal-budget-v4-targeted.md) / [`.json`](pilot-eval-mini-equal-budget-v4-targeted.json); v1 evaluation [`pilot-eval-mini-equal-budget.md`](pilot-eval-mini-equal-budget.md); 30s smoke `runs/ca-agent-runtime/equal-budget-mini-30s/dit/`.
- Historical sol: `pilot-eval-sol-v6-24k.md/.json`, `pilot-eval-sol-v5.md/.json`.
- Mini exploratory runs: `runs/ca-agent-runtime/pilot-v3/`, `pilot-nonma-mini-v*/`.

## Reproduce

```bash
cd /Users/slxx256/Desktop/QIS/runs/model-local/combined-ca

# tests (40 new-runtime tests; 45 with field registry)
python3 -m unittest tests.test_agent_runtime -v

# one M&A replay case with current mini config
python3 tools/run_ca_research_agent.py \
  --case-dir runs/ca-live-baseline-mini-4w-20261225/o/094_IBCP_2026-03-18 \
  --out runs/ca-agent-runtime/pilot-mini-ma/ibcp \
  --model-env .env.ca-evidence \
  --max-steps 18 --max-model-calls 18 --max-tool-calls 16 --max-seconds 300

# trading-suspension replay: capture missing official PDFs once, then read them offline
python3 tools/capture_agent_replay_documents.py \
  --case-dir runs/ca-live-baseline-mini-4w-20261225/o/219_MGN_2026-12-14 \
  --cache-dir runs/ca-agent-runtime/replay-supplemental-cache
python3 tools/run_ca_research_agent.py \
  --case-dir runs/ca-live-baseline-mini-4w-20261225/o/219_MGN_2026-12-14 \
  --out runs/ca-agent-runtime/pilot-mini-extra/mgn \
  --extra-cache-dir runs/ca-agent-runtime/replay-supplemental-cache \
  --model-env .env.ca-evidence \
  --max-steps 18 --max-model-calls 18 --max-tool-calls 16 --max-seconds 300

# shadow scoring (all 16 runs)
python3 tools/evaluate_ca_agent_runtime.py \
  --runs runs/ca-agent-runtime/pilot-mini-ma/ibcp runs/ca-agent-runtime/pilot-mini-ma/wba \
         runs/ca-agent-runtime/pilot-mini-ma/payx runs/ca-agent-runtime/pilot-mini-ma/afbi \
         runs/ca-agent-runtime/pilot-mini-nonma/aapl runs/ca-agent-runtime/pilot-mini-nonma/ftlf \
         runs/ca-agent-runtime/pilot-mini-extra/syrs runs/ca-agent-runtime/pilot-mini-extra/dit \
         runs/ca-agent-runtime/pilot-mini-extra/boc runs/ca-agent-runtime/pilot-mini-extra/nby \
         runs/ca-agent-runtime/pilot-mini-extra/aht runs/ca-agent-runtime/pilot-mini-extra/vate \
         runs/ca-agent-runtime/pilot-mini-extra/mgn runs/ca-agent-runtime/pilot-mini-extra/tjgc \
         runs/ca-agent-runtime/pilot-mini-extra/flex runs/ca-agent-runtime/pilot-mini-extra/sitc \
  --out-json runs/ca-agent-runtime/pilot-eval-mini-final.json \
  --out-md runs/ca-agent-runtime/pilot-eval-mini-final.md

# equal-budget profile and scoring: see equal-budget-baseline-comparison.md for the full command
```

## Limits

- Replay corpus only; the 10 SEC 12(k) PDFs were captured once from official SEC URLs into a separate supplemental cache because the baseline cache lacked them. Runtime runs remain offline replay; no live source discovery.
- n=16, uneven coverage (4 M&A, 2 demerger, 2 suspension, 1 each for eight other families). The main pilot tables use budgets larger than baseline (18 calls / 16 tools / 200k tokens vs 8 calls / 60k tokens / 4 actions); the separate equal-budget comparison gives the matched-ceiling result (v4 full: 15/16 complete, 6 A / 2 B / 7 C, 1 escalation; v1–v3: 10/8/12 complete; same-code repeat variance shown) and must not be conflated with the default-budget tables.
- GT is a review candidate (not frozen); human review remains 0; 22-item queue remains.
- GT/task convention conflicts to review, not silently patch: **DIT** (true ex-dividend date 3/23 vs GT 3/20 distribution date; ratio representation "50%" vs 0.5; direction "bonus" vs STOCK_DIVIDEND) and **SITC** (GT expects DEMERGER_OR_SPIN_OFF for a planned CURB spin-off discussed in the Q2 release, while the agent reported only the one-for-four reverse split; the spin-off was originally announced in Oct 2023).
- Warnings are review flags: MGN/TJGC `value_not_in_quote` on normalized `affected_market`; FLEX seven `not_disclosed_without_excerpt`; DIT two warnings; AHT/VATE status/fabricated differences.
- Current model is `gpt-4.1-mini`; sol numbers are historical only.

## Next steps

1. **Make equal-budget results reliable and cheaper:** v4 full reached 15/16 complete (6 A / 2 B / 7 C) in a good run, but same-code repeat runs flip cases between A, C and ESCALATED, A+B is 8 vs baseline 12, and tokens are 10× baseline actual. Freeze the current configuration, run multiple repeats per case, and reduce repair-loop/context cost; target stable baseline-level A+B and cost.
2. **Independent verifier + GT review:** semantic checks for entity roles/date/representation; work the 22-item review queue, resolve DIT/SITC conventions via review (not silent patching), and review WBA/AFBI/VATE/TJGC status mismatches.
3. **Strengthen coverage:** more cases per family (currently 1 each for 8 families); multi-action handling (SITC-style tasks may disclose/update more than one action); retest FLEX/MGN/TJGC with repeat runs.
4. **Live tools** behind the same registry/policy; then full-run comparison and Daily Watch.
