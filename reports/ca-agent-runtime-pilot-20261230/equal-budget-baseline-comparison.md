# Equal-budget shadow comparison — LLM-first agent vs clean baseline (2026-12-30)

**Question:** when the LLM-first agent is given the *same* per-case budget ceiling as the clean baseline, how does it perform on the 16 pilot cases?

**Answer (short, latest full run v4):** at an equal call/token/action ceiling the current agent completes **15/16** cases with **6 A / 2 B / 7 C** and one escalation; the baseline completes **16/16** with **5 A / 7 B / 4 C** under the same 8-call / 60k-token / 4-action ceiling. The agent now matches baseline completion (−1 case) and has one more A, but has fewer A+B (8 vs 12), more C (7 vs 4), lower value/status accuracy (42/53 and 73/81 vs 52/56 and 82/86), and 10.1× baseline actual token use. Same-code repeat runs show large variance: v4 targeted retest gave BOC B while the v4 full run gave BOC C; the v4 targeted run escalated PAYX/AFBI/AAPL while the v4 full run validated all three. **This is a feasibility prototype that can reach near-baseline completion in a good run, but it is not yet reliable or cost-competitive at baseline budget.** Model is **`gpt-4.1-mini`** throughout (per user direction).

GT is used only by the post-run evaluator; no baseline number or GT was changed.

## 1. Budget definition

**Baseline protocol** (`runs/ca-live-baseline-mini-4w-20261225/baseline-run.json`):

- model calls per case: **8**
- model tokens per case: **60,000** (input + output; `SharedClient` reserves input + max_output before the call and reconciles actual input + output afterwards)
- research actions: **4**; research plans: **2**; research seconds: **30**
- max filings: 8; max docs: 12; max SEC requests: 35; process timeout: 240s; 4 workers
- deterministic capture, routing and rule-seed candidates run before the LLM research stage.

**Agent equal-budget profile:**

- model: `gpt-4.1-mini` via `.env.ca-evidence`
- `--max-steps 8 --max-model-calls 8 --max-tool-calls 4`
- `--max-total-tokens 60000` (combined input + output; checked after each response, so a final call can overshoot slightly)
- `--max-output-tokens-per-call 6000`
- `--max-seconds 300` (more generous than the baseline's 30s research cap; a 30-second smoke on DIT hit `time_budget` at 3 calls / 33,191 input tokens — `runs/ca-agent-runtime/equal-budget-mini-30s/dit`)
- replay corpus only; no rule seed/candidate menu: the agent starts from ticker + date and spends tool calls on `list/search/read_document` and `get_action_contract` itself.

**Version iterations covered here:**

| Iteration | Runs | Runtime | Prompt | Guardrails | Contract tools | Main change |
|---|---|---:|---:|---:|---:|---|
| v1 | 16 full | v2 | v12 | v8 | 5 | First equal-budget profile (`max_total_tokens`) |
| v2 | 16 full | v2 | v13 | v11 | 7 | Contract-first guidance, event_dates anchor hint, structured `suggested_quote`/URL, currency derivation hint |
| v3 | 16 full | v3 | v14 | v12 | 8 | Pinned contract/list observations, sentence-aware excerpts, required-fields-only guidance, stock-dividend alias note |
| v4 targeted | 4 (v3 escalations) | v4 | v15 | v12 | 8 | In-band tool-budget repair; explicit no-tools budget notice |
| v4 full | 16 full | v4 | v15 | v12 | 8 | Same current code across all 16 tasks |

## 2. v4 full run — per-case results (16 cases)

`Validated / proposed*`: `REVIEW_REQUIRED` runs are validated; `ESCALATED` runs are **proposed-only diagnostics** and are not counted as completed.

| Case | Agent status | Validated / proposed* | Baseline mini | Baseline actual tokens / wall | Agent tokens in+out / wall | Calls (model/tool) |
|---|---|---|---:|---:|---:|---:|
| IBCP | REVIEW_REQUIRED (guardrail_passed) | C (7/8, 9/9, fab 0) | C | 5,803 / 52.3s | 44,933+2,592 = 47,525 / 50.5s | 6/4 |
| WBA | REVIEW_REQUIRED (guardrail_passed) | A (5/5, 9/9, fab 0) | C | 5,455 / 23.3s | 21,391+1,353 = 22,744 / 28.4s | 4/3 |
| PAYX | REVIEW_REQUIRED (guardrail_passed) | C (3/5, 7/9, fab 0) | C | 8,120 / 107.9s | 47,297+1,992 = 49,289 / 46.5s | 6/4 |
| AFBI | REVIEW_REQUIRED (guardrail_passed) | A (5/5, 9/9, fab 0) | A | 5,963 / 27.7s | 46,492+3,266 = 49,758 / 57.1s | 6/3 |
| AAPL | REVIEW_REQUIRED (guardrail_passed) | A (4/4, 4/4, fab 0) | A | 2,882 / 37.2s | 27,653+1,700 = 29,353 / 35.4s | 5/3 |
| FTLF | REVIEW_REQUIRED (guardrail_passed) | A (4/4, 4/4, fab 0) | A | 1,317 / 11.0s | 24,486+1,715 = 26,201 / 42.6s | 5/3 |
| SYRS | REVIEW_REQUIRED (guardrail_passed) | A (1/1, 1/1, fab 0) | A | 0 / 2.3s | 24,900+1,449 = 26,349 / 33.2s | 5/3 |
| DIT | REVIEW_REQUIRED (guardrail_passed) | C (3/4, 4/4, fab 0) | C | 1,890 / 16.1s | 17,575+960 = 18,535 / 24.5s | 4/3 |
| BOC | REVIEW_REQUIRED (guardrail_passed) | C (0/1, 3/3, fab 0) | B | 3,111 / 13.9s | 25,517+1,848 = 27,365 / 36.6s | 5/3 |
| NBY | REVIEW_REQUIRED (guardrail_passed) | A (4/4, 4/4, fab 0) | A | 802 / 21.5s | 23,678+1,545 = 25,223 / 40.9s | 5/3 |
| AHT | REVIEW_REQUIRED (guardrail_passed) | C (0/3, 2/5, fab 0) | B | 2,376 / 13.4s | 37,320+1,227 = 38,547 / 31.9s | 6/4 |
| VATE | ESCALATED (model_call_budget) | C* (2/3, 3/5, fab 1) | B | 5,561 / 27.2s | 53,499+3,329 = 56,828 / 65.1s | 8/4 |
| MGN | REVIEW_REQUIRED (guardrail_passed) | B (3/3, 4/4, fab 0) | B | 734 / 4.9s | 15,446+977 = 16,423 / 27.0s | 4/3 |
| TJGC | REVIEW_REQUIRED (guardrail_passed) | C (2/3, 3/4, fab 1) | B | 658 / 4.2s | 33,627+3,053 = 36,680 / 65.2s | 7/3 |
| FLEX | REVIEW_REQUIRED (guardrail_passed) | B (1/1, 6/6, fab 0) | B | 3,328 / 13.3s | 19,880+1,180 = 21,060 / 28.6s | 4/3 |
| SITC | REVIEW_REQUIRED (guardrail_passed) | C (0/2, 4/6, fab 0) | B | 4,615 / 42.2s | 39,688+1,795 = 41,483 / 40.5s | 6/4 |

v4 full summary: **15/16 complete**, validated **A=6 (WBA, AFBI, AAPL, FTLF, SYRS, NBY), B=2 (MGN, FLEX), C=7 (IBCP, PAYX, DIT, BOC, AHT, TJGC, SITC)**; escalation 1 (VATE `model_call_budget`, proposed C*). Baseline mini: **16/16 complete, A=5 / B=7 / C=4**. Validated value 42/53 vs baseline 52/56; status 73/81 vs 82/86; fabricated 1 vs 1. Agent actual use: **533,363 combined tokens (33,335/case, 10.1× baseline actual 3,288/case), 40.9s average wall (1.56× baseline 26.2s)**, avg 5.4 model calls / 3.3 tool calls (baseline 3.3 actual calls).

## 3. Same-code repeat variance and cross-iteration comparison

**Same current code (runtime v4 / prompt v15 / guardrails v12 / contract 8) run twice on four cases:**

| Case | v4 targeted run | v4 full run |
|---|---|---|
| BOC | validated **B** (1/1, 3/3) | validated **C** (0/1, 3/3) |
| AAPL | ESCALATED (`model_call_budget`), proposed A* (4/4, 4/4) | validated **A** (4/4, 4/4) |
| AFBI | ESCALATED (`total_token_budget`), proposed C* (3/5, 7/9) | validated **A** (5/5, 9/9) |
| PAYX | ESCALATED (`total_token_budget`), proposed C* (4/5, 9/9) | validated **C** (3/5, 7/9) |

This is direct evidence of run-to-run variance at the same budget and same code; single-run counts (either direction) must be interpreted with caution.

**Full equal-budget runs:**

| Full run | Completed | Validated A / B / C | Escalated | Combined tokens (avg/case) | Avg wall | Avg model calls | Avg tool calls |
|---|---:|---:|---:|---:|---:|---:|---:|
| v1 (r2/p12/g8/c5) | 10/16 | 2 / 3 / 5 | 6 | 666,713 (41,670) | 52.2s | 6.2 | 3.4 |
| v2 (r2/p13/g11/c7) | 8/16 | 3 / 3 / 2 | 8 | 577,550 (36,097) | 42.8s | 5.7 | 3.4 |
| v3 (r3/p14/g12/c8) | 12/16 | 4 / 2 / 6 | 4 | 526,549 (32,909) | 36.8s | 5.4 | 3.6 |
| v4 full (r4/p15/g12/c8) | **15/16** | **6 / 2 / 7** | 1 | 533,363 (33,335) | 40.9s | 5.4 | 3.3 |
| Baseline mini | **16/16** | 5 / 7 / 4 | 0 | 52,615 (3,288) actual | 26.2s | 3.3 actual | — (4-action cap) |

- **Always completed in all four full runs**: FLEX, FTLF, MGN, TJGC, WBA.
- **Completed in at least one full run**: all 16 cases (VATE passed in v1/v3; PAYX/AFBI/AAPL first passed in v4 full).
- **Still escalated in v4 full**: VATE. **Validated C in v4 full**: IBCP (was A in v1/v3), PAYX (v4 full), DIT, BOC, AHT (0 events), TJGC, SITC.
- The runs differ in prompt/guardrail/contract/runtime versions as well as run noise, so the table is an iteration/variance comparison, not a controlled repeatability estimate; the same-code four-case comparison above is the cleanest current evidence of variance.
- Completion improved (10 → 8 → 12 → 15) and cost fell from 41.7k to ~33k tokens/case, but **A+B remains 8 vs baseline 12**, value/status remain lower, and token cost remains 10× baseline actual.

**What improved with v3/v4:**
- Pinning document-list and contract observations stopped schema drift when large reads filled the context (IBCP v2 escalated on unknown fields → v3 A).
- Structured `suggested_quote` / `suggested_document_url` plus sentence-aware excerpt windows made quote repair cheaper and more copyable; SYRS/DIT/NBY/AHT/VATE/SITC passed in v3 after failing in v2.
- Required-fields-only guidance reduced alias/extra-field failures (DIT's duplicate `distribution_date` in v2 → v3 C with 3/4 values).
- In-band tool-budget repair (v4) plus prompt v15 allowed the agent to finish with already-read evidence instead of terminating immediately on a tool request; v4 full validated PAYX/AFBI/AAPL and completed 15/16.

**Remaining equal-budget failures and semantic gaps:**
- VATE still exhausted model-call budget on quote repair (`model_call_budget`); BOC's event_date (0/1), AHT 0 events, SITC action-type miss, TJGC/MGN status/fabricated differences, DIT representation/GT conflict, IBCP value regression (7/8), PAYX status/value (3/5, 7/9) remain.
- Repair loops remain the dominant failure mode: PAYX/AFBI/AAPL/VATE/BOC vary between escalation, C and A across runs.

## 4. Interpretation

1. **The LLM-first loop can now reach near-baseline completion at baseline budget on a good run (v4 full: 15/16 vs 16/16) and can produce more A results (6 vs 5), including M&A WBA/AFBI and AAPL dividend.** This is a real improvement over v1 (10/16) and demonstrates the architecture is viable with the repair-loop improvements.
2. **It is not yet reliable or cost-competitive at baseline budget.** A+B is 8 vs baseline 12 (more C, 7 vs 4); value accuracy 42/53 (79%) vs 52/56 (93%); status 73/81 vs 82/86; 10.1× actual tokens; 1.56× wall time; and same-code repeat runs flip cases between A, C and ESCALATED.
3. **Baseline rule-seeded efficiency remains the contrast.** The baseline spends ~3.3 calls / 3.3k tokens per case because deterministic capture/seed routes candidates/documents; the agent must discover documents and contracts via tools and repair strict evidence/schema failures in context.
4. **Do not treat single-run or aggregate numbers as a benchmark replacement.** n=16, uneven family coverage, replay-only corpus, GT review-candidate, human review 0, and high variance. Report ranges/repeats; do not claim parity.

## 5. Artifacts and reproduce

- v4 full runs: `runs/ca-agent-runtime/equal-budget-v4-full-mini/{ibcp,wba,payx,afbi,aapl,ftlf,syrs,dit,boc,nby,aht,vate,mgn,tjgc,flex,sitc}/`; evaluation [`pilot-eval-mini-equal-budget-v4-full.md`](pilot-eval-mini-equal-budget-v4-full.md) / [`.json`](pilot-eval-mini-equal-budget-v4-full.json).
- v4 targeted runs: `runs/ca-agent-runtime/equal-budget-v4-mini/{payx,afbi,aapl,boc}/`; evaluation [`pilot-eval-mini-equal-budget-v4-targeted.md`](pilot-eval-mini-equal-budget-v4-targeted.md) / [`.json`](pilot-eval-mini-equal-budget-v4-targeted.json).
- v3 full: `runs/ca-agent-runtime/equal-budget-v3-mini/`; evaluation [`pilot-eval-mini-equal-budget-v3.md`](pilot-eval-mini-equal-budget-v3.md) / [`.json`](pilot-eval-mini-equal-budget-v3.json).
- v1/v2: `runs/ca-agent-runtime/equal-budget-mini/`, `equal-budget-v2-mini/`; v1 evaluation [`pilot-eval-mini-equal-budget.md`](pilot-eval-mini-equal-budget.md), v2 in `runs/ca-agent-runtime/pilot-eval-mini-equal-budget-v2.*`.
- Baseline protocol: `runs/ca-live-baseline-mini-4w-20261225/baseline-run.json`; baseline per-case usage from `model-usage.sqlite`; baseline wall time from `executions`.
- Default-budget pilot (16/16 complete, 6 A / 5 B / 5 C with larger budgets): [`README.md`](README.md).

```bash
cd /Users/slxx256/Desktop/QIS/runs/model-local/combined-ca

# one equal-budget run (repeat for the 16 cases)
python3 tools/run_ca_research_agent.py \
  --case-dir runs/ca-live-baseline-mini-4w-20261225/o/094_IBCP_2026-03-18 \
  --out runs/ca-agent-runtime/equal-budget-v4-full-mini/ibcp \
  --model-env .env.ca-evidence \
  --max-steps 8 --max-model-calls 8 --max-tool-calls 4 \
  --max-total-input-tokens 500000 --max-total-output-tokens 32000 \
  --max-total-tokens 60000 --max-seconds 300

# score all 16 v4 full runs
python3 tools/evaluate_ca_agent_runtime.py \
  --runs runs/ca-agent-runtime/equal-budget-v4-full-mini/ibcp runs/ca-agent-runtime/equal-budget-v4-full-mini/wba \
         runs/ca-agent-runtime/equal-budget-v4-full-mini/payx runs/ca-agent-runtime/equal-budget-v4-full-mini/afbi \
         runs/ca-agent-runtime/equal-budget-v4-full-mini/aapl runs/ca-agent-runtime/equal-budget-v4-full-mini/ftlf \
         runs/ca-agent-runtime/equal-budget-v4-full-mini/syrs runs/ca-agent-runtime/equal-budget-v4-full-mini/dit \
         runs/ca-agent-runtime/equal-budget-v4-full-mini/boc runs/ca-agent-runtime/equal-budget-v4-full-mini/nby \
         runs/ca-agent-runtime/equal-budget-v4-full-mini/aht runs/ca-agent-runtime/equal-budget-v4-full-mini/vate \
         runs/ca-agent-runtime/equal-budget-v4-full-mini/mgn runs/ca-agent-runtime/equal-budget-v4-full-mini/tjgc \
         runs/ca-agent-runtime/equal-budget-v4-full-mini/flex runs/ca-agent-runtime/equal-budget-v4-full-mini/sitc \
  --out-json runs/ca-agent-runtime/pilot-eval-mini-equal-budget-v4-full.json \
  --out-md runs/ca-agent-runtime/pilot-eval-mini-equal-budget-v4-full.md
```

## 6. Limits

- Equal *ceiling* (calls / combined tokens / actions), not equal cost or equal information: baseline has deterministic capture/routing/seed and a 30s research cap; agent starts from raw documents with a 300s wall cap. The 4 agent tool calls include contract/discovery calls, so its effective research budget is stricter than 4 baseline research actions.
- Replay corpus only; supplemental SEC 12(k) PDFs for MGN/TJGC from the recorded cache.
- Runs across v1–v4 differ in prompt/guardrail/contract/runtime versions; only the four-case v4 targeted-vs-full comparison holds code fixed, and it shows substantial variance. No full controlled repeat run set exists yet.
- GT is a review candidate; DIT and SITC convention conflicts remain flagged in the main pilot report; human review is 0.
- `gpt-4.1-mini` only; sol runs are historical.
