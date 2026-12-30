# CA LLM-first agent runtime + deterministic guardrail plane (2026-12-30)

**Status:** working prototype (current code `ca-agent-runtime-v4`), offline replay pilot covering **all 11 CA action families** (16 attempted runs, 16 guardrail-passed at default budget) and repeated baseline-ceiling comparisons (v1–v4). **Current pilot model: `gpt-4.1-mini`** (per user direction; `.env.ca-evidence` default); earlier sol runs are retained as historical reference only. The existing clean baseline (`209/229`, gpt-6.1-sol) and production webapp are unchanged. This document defines the target architecture and records the implementation; pilot numbers are in [`reports/ca-agent-runtime-pilot-20261230/README.md`](../reports/ca-agent-runtime-pilot-20261230/README.md).

## 1. Design decision

The previous mainline is **rule-orchestrated**: a deterministic capture stage runs first, rules route action families and generate a candidate menu, and the LLM mainly selects from that menu and extracts. That is auditable and useful as a **control baseline**, but it is not LLM global control.

This runtime inverts the control relationship:

- **LLM owns the research path.** It sees the task, a capability catalog (tools), the current research state, tool observations and guardrail feedback. It decides the plan, hypotheses, next tool/tool arguments, what to read, when evidence is sufficient, when to finish or escalate.
- **Deterministic code is below/around the agent, never the author of its research choices.** It provides:
  - tools that execute retrieval/reading and return observations;
  - guardrails that allow/deny claims, enforce policy/schema/evidence contracts, budget caps, and human-review/publication gates.
- **Guardrail failures return structured feedback to the LLM.** They never select the next tool, never fill a field, and never silently replace the agent with a rule pipeline.
- **No auto-publish.** A passing guardrail proposal becomes `REVIEW_REQUIRED`; a human/authorized review gate is still required.

This avoids two bad extremes:

1. a fixed rule crawler with an LLM only formatting/reading rule outputs;
2. an unconstrained "autonomous" browser that can bypass source policy, evidence grounding or review.

## 2. Runtime architecture

```
                         ┌─────────────────────────────────────────────┐
                         │             LLM Lead Agent                  │
                         │  global plan, hypotheses, tool choice,      │
                         │  reading/extraction, replan, stop/escalate  │
                         └─────────────────────────────────────────────┘
                              │                              ▲
                     call_tool / finish                structured observations
                              ▼                              │
                 ┌────────────────────────┐      ┌──────────┴──────────────┐
                 │  ToolRegistry          │      │  ResearchState          │
                 │  typed tools, schema,  │      │  plan, docs read,       │
                 │  versions, execution   │      │  observations, feedback │
                 └───────────┬────────────┘      └─────────────────────────┘
                             │
                 ┌───────────▼─────────────────────────────────────────────┐
                 │  ReplayCorpus (this milestone) / live adapters (next)  │
                 │  list / search / read tools over policy-allowed docs   │
                 └───────────┬─────────────────────────────────────────────┘
                             │ proposed claims / citations
                 ┌───────────▼─────────────────────────────────────────────┐
                 │  GuardrailEngine (deterministic)                       │
                 │  contract, applicability, evidence grounding,         │
                 │  document-read policy, format/consistency, budgets     │
                 └───────────┬─────────────────────────────────────────────┘
                             │ errors/warnings (feedback to Lead Agent)
                             ▼
                       human review / publication gate
```

### 2.1 Lead loop

Implemented in `d2d/agent_runtime/agent.py::AgentRuntime.run`:

1. Build system prompt with role, task, evidence contract, **full tool catalog** and output protocol. The catalog is capabilities, not a ranked menu of research actions.
2. Build user prompt with the current state: task, plan/hypotheses, usage/remaining budget, documents read, tool observations (untrusted source data), and last guardrail feedback.
3. Call the model. Parse a single JSON decision:
   - `call_tool` (tool + arbitrary arguments from the model);
   - `finish` (complete events proposal with claims/citations);
   - `escalate` (reason + questions for humans).
4. Execute the chosen tool or validate a finish proposal. Any error/guardrail rejection becomes state/feedback; the LLM decides what to do next.
5. Stop only on: guardrail-passed finish (`REVIEW_REQUIRED`), explicit escalation, or budget/protocol failure (`ESCALATED`). There is no rule fallback that fills fields or picks tools.
6. Persist an append-only trajectory, envelope, report, state and read documents for audit/replay.

The model controls *what to research and how*; the runtime only enforces the loop's protocol, budgets and guardrails.

### 2.2 ResearchState

`d2d/agent_runtime/state.py` stores:

- task input (`ticker`, `announcement_date`), goal, region;
- LLM-authored plan and hypotheses;
- documents actually read (URL, form, filed date, SHA-256, text, snapshot path);
- tool observations / tool call history;
- guardrail feedback and finish-attempt history;
- final events vs last proposed events (kept distinct for safety);
- budget/usage counters (steps, model calls, tool calls, tokens, elapsed, prompt characters).

The runtime never injects GT, baseline predictions or answer URLs. GT is read only by the post-run evaluator.

### 2.3 Tool layer

`ToolRegistry` (`d2d/agent_runtime/tools.py`) executes only registered typed tools. It validates arguments against each tool's JSON schema; tool failures become observations rather than crashing the loop. Tool versions are written into the run envelope.

First-milestone tools:

| Tool | Purpose |
|---|---|
| `list_action_types` | canonical CA types + contract field names (reference only) |
| `get_action_contract` | required fields, field kinds, aliases, status vocabulary, conditional notes for one action (M&A roles/consideration, T+1 ex-date, split/stock-dividend conventions, ROC classification) |
| `list_documents` | metadata of documents in the allowed replay corpus; filters by form/date/URL/title/issuer/ticker |
| `search_documents` | full-text search over allowed documents; returns ranked leads + snippets (not evidence until read) |
| `read_document` | read a text chunk (default 10k, max 16k chars; offset/max_chars) from an allowed document; full document becomes citable only after this call |

The replay corpus (`d2d/agent_runtime/corpus.py`) loads the documents already captured by a baseline run (`tasks/*.json` + its cache). Some baseline cases list official documents (for example SEC 12(k) suspension PDFs) that the rule path never fetched; `tools/capture_agent_replay_documents.py` can capture those official URLs once into a separate, read-only supplemental cache, and `ReplayCorpus` checks primary then supplemental caches in replay mode. The runtime itself never touches the network. The replay corpus is explicitly an **offline replay source**, not a claim of live discovery; `source_policy` in every report and envelope records cache dirs, supplemental document URLs, documents loaded and skipped. Live SEC/issuer/exchange/web adapters will implement the same `ToolSpec`/`ToolResult` contract behind the same registry and source policy.

### 2.3a Context management (v2 optimization)

The v1 pilot used up to 45k characters of observations per prompt, replayed duplicate reads, and did not show the model which document ranges were already covered. That produced 155k–201k input tokens per case. v2 adds:

- **Observation de-duplication:** only the newest copy of a repeated `(tool, document, offset/query)` observation is shown; older duplicates are omitted and counted in the prompt.
- **Read-range index:** DOCUMENTS READ shows `read_ranges` (for example `0-16000, 30000-46000`) plus total document characters, so the model can target gaps instead of re-reading whole exhibits.
- **Tighter context and read windows:** default observation budget 24k chars (16k was tested; it completed 3/4 cases but caused WBA to re-read chunks and escalate); `read_document` default 10k / max 16k chars; prompt guidance to prefer `search_documents` + narrow windows.
- **Pinned reference observations:** `list_documents`, `list_action_types` and `get_action_contract` observations are always included, outside the character budget for evidence observations. Without this, two large reads could push the contract out of the prompt and the model would invent field names (observed in equal-budget v2 IBCP).
- **Prompt/context telemetry:** `prompt_chars_total`, `last_prompt_chars`, per-call context sizes and tool versions are recorded; current versions are `ca-agent-runtime-v4` / `replay-v2` / prompt `ca-agent-prompt-v15` / guardrails `ca-agent-guardrails-v12` / contract tools `8`. Equal-budget runs used v1 (runtime v2 / prompt v12 / guardrail v8 / contract 5), v2 (v2 / v13 / v11 / 7), v3 (v3 / v14 / v12 / 8) and v4 targeted (v4 / v15 / v12 / 8).
- **Revision context:** after a failed finish, the next prompt includes the last proposed event structure so the model can repair the specific citation/claim instead of rebuilding a different schema. This materially helped mini on IBCP/AFBI.

Same four cases, v1 → v2: total input tokens 716,904 → 506,521 (−29.3%), completion 3/4 → 4/4, while A count remained 2/4. This is progress, not the end state: 112–139k input tokens per case is still ~27–34× the clean baseline average.

### 2.4 Guardrail plane

`d2d/agent_runtime/guardrails.py` (version `ca-agent-guardrails-v12`) validates each finish proposal; it does not choose research actions. Current checks:

- **Contract:** known action type; canonical field names/aliases; required fields and field kinds are canonical even when no alias entry exists (this fixed `issuer_identity` on dividend/split contracts); unknown fields are errors; required fields taken from `ca_field_registry` (region-aware); M&A conditional applicability via the existing `applicable_required_fields` contract logic.
- **Completeness:** applicable required fields must be present and resolved (`PRESENT`/`DERIVED`/`NOT_DISCLOSED_AT_ANNOUNCEMENT`/allowed `NOT_APPLICABLE`); `UNRESOLVED` required fields fail.
- **Evidence grounding:** `PRESENT`/`DERIVED` claims require a non-empty value, a contiguous verbatim quote (≥10 chars, no ellipsis), a `document_url` and a document that the agent actually read via `read_document`; the quote must be found verbatim in that document (normalized whitespace/quotes/dashes; a whitespace-insensitive fallback tolerates HTML artifacts around punctuation). Optional spans are checked when supplied.
- **Read-before-cite:** a quote in another read document produces a hint with that URL; a quote not found anywhere read produces actionable feedback. Unread or disallowed documents are errors.
- **Disclosure semantics:** `NOT_DISCLOSED_AT_ANNOUNCEMENT` requires `value=null` plus a basis/note; missing excerpt is a review warning. `NOT_APPLICABLE` requires a note/basis and is allowed for `option_election` only conditionally; other required fields marked N/A fail.
- **Format/consistency:** ISO dates/`event_dates` object, 3-letter currency codes, numeric warnings for numeric kinds, identity/quote consistency warnings; announcement-date mismatch with the task anchor is a **review warning**, not a rule forcing the anchor date (the evidence may establish a different legal announcement date).
- **Consideration consistency warning:** if cash-only M&A claims `receiving_security`/`receiving_currency`, flag for review (added after the WBA pilot observation).
- **US T+1 regular cash:** a `DERIVED` ex-date must carry a grounded `record_date` claim and must equal the record date for record dates on/after 2024-05-28; old T+2 derivations fail. Contract notes also cover split ex-date meaning and issuer identity shape.
- **Actionable grounding feedback:** a `quote_not_grounded` error includes a contiguous, sentence-aware excerpt from the cited document that contains the claimed value when it can be located, and now also emits structured `suggested_quote` / `suggested_document_url` fields (including a candidate from another document the agent already read). Date fields get a derivation hint when the value is not locatable; currency fields get a USD-from-`$` derivation hint; `event_dates` errors remind the model that the task anchor is not the announcement date. The T+1 mismatch error names the required record date. These are linter-style hints, not new values or research choices.
- **Family semantics stay in reference contracts:** `get_action_contract` notes carry the role/representation conventions for each family (M&A target/acquirer roles and cash-only applicability; US T+1 ex-date; split ex-date meaning; stock-dividend ratio/direction; ROC classification; demerger fields and when to mark undisclosed terms; trading-suspension halt date, resumption and affected-market scope; delisting effective date). They are schema/semantics reference, never a research menu or a source of answer values.
- **Budget/policy:** per-run step/model/tool/token/time caps, including an optional combined `max_total_tokens` (input+output) cap used for the baseline-equal profile. When the tool-call budget is exhausted, the first further tool request is denied in-band (no side effect) with an observation telling the LLM to finish from evidence already read or escalate; a second attempt stops with `ESCALATED tool_call_budget`. Budget exhaustion never produces a fabricated completion.
- **Human review:** even a guardrail-passed result has `status=REVIEW_REQUIRED`, `requires_human_review=true`; no publication/sign-off occurs in the runtime.

Errors vs warnings: errors block a finish and are sent back to the LLM; warnings are not blocking but remain in the report for reviewers. A warning-only result is still `REVIEW_REQUIRED`.

### 2.5 Protocol

`call_tool`:
```json
{"action": "call_tool", "tool": "read_document", "arguments": {"url": "..."},
 "reason": "...", "plan": ["..."], "hypotheses": ["..."]}
```

`finish` (complete proposal each time; not incremental):
```json
{"action": "finish", "reason": "...",
 "events": [{"action_type": "MERGER_AND_ACQUISITION", "summary": "...",
   "fields": {"target_identity": {"status": "PRESENT", "value": "...",
     "quote": "...", "document_url": "..."},
     "option_election": {"status": "NOT_APPLICABLE", "value": null, "note": "..."}}}]}
```

`escalate`:
```json
{"action": "escalate", "reason": "...", "questions": ["..."]}
```

The parser tolerates fenced JSON, a tool name used in the action slot when it unambiguously names a registered tool, and a duplicated trailing block after a complete JSON object; it still rejects missing/unknown actions and malformed claim/event structures. It never extracts an answer from prose.

### 2.6 Run envelope and artifacts

`envelope.json` records: runtime version, prompt version, guardrail version, model ID, code commit, task input, region, budgets, tool versions, source policy (replay corpus, documents, skipped), and a canonical `config_hash`.

Per-run artifacts:
- `report.json` — status, stop reason, validated events, last proposed events, guardrail report, research summary, usage, artifacts;
- `trajectory.jsonl` — every model decision, tool result, finish attempt and stop;
- `documents.json` — full text of documents read (audit/replay);
- `state.json` — final state without full document text;
- `model-usage.sqlite` — provider usage/receipts (via existing AI client).

## 3. Pilot — current mini model and historical sol reference

Full results, commands and limitations: [`reports/ca-agent-runtime-pilot-20261230/README.md`](../reports/ca-agent-runtime-pilot-20261230/README.md).

### Default-budget pilot runs: `gpt-4.1-mini` (run versions span prompt v10–v12, guardrails v6–v8, runtime v2, contract tools 2–5), 24k observation context

**Core pilot — 6 cases, all 6 guardrail-passed:**

| Case | Family | Agent result | Guardrail | Key observation |
|---|---|---|---|---|
| IBCP 2026-03-18 | M&A | **A** (8/8, 9/9, 0 fabricated) | pass (1 warning) | 18 calls / 169.4k input tokens / 124.6s |
| WBA 2025-03-06 | M&A | C (4/5, 9/9, 0) | pass | acquirer identity differs from GT; moved from escalation to validated C via quote feedback |
| PAYX 2025-01-07 | M&A | **A** (5/5, 9/9, 0) | pass | role guidance fixed target/acquirer swap and cash term; 15 calls / 135.4k tokens / 156.7s |
| AFBI 2026-03-31 | M&A | C (4/5, 9/9, 0) | pass | announcement date 2026-03-31 vs GT 2026-03-30; baseline A |
| AAPL 2026-11-02 | Regular cash dividend | **A** (4/4, 4/4, 0) | pass | T+1 hint fixed ex_date=record_date=2026-11-12 |
| FTLF 2025-02-05 | Reverse split | **A** (4/4, 4/4, 0) | pass (1 warning) | 5 calls / 23.9k input tokens / 34.2s |

Core summary: **4 A (IBCP, PAYX, AAPL, FTLF) + 2 C (WBA, AFBI)**. vs baseline mini: IBCP C→A, PAYX C→A, AFBI A→C; WBA C=C, AAPL/FTLF A=A.

**Family sweep — 10 runs across 9 additional families, all 10 guardrail-passed:**

| Case | Family | Agent result | Guardrail | Key observation |
|---|---|---|---|---|
| SYRS 2025-02-28 | Delisting | **A** (1/1, 1/1, 0) | pass | 7 calls / 44.1k tokens / 38.4s |
| DIT 2026-02-10 | Stock/bonus dividend | C (1/4, 4/4, 0) | pass (2 warnings) | ratio 0.5 vs GT "50%", direction STOCK_DIVIDEND vs "bonus", ex_date 3/23 (true ex-date) vs GT 3/20 (distribution date — apparent GT convention conflict) |
| BOC 2026-09-11 | Buyback/tender | B (1/1, 3/3, 0) | pass | price/ratio NOT_DISCLOSED; event_date matched |
| NBY 2025-08-26 | Special cash dividend | **A** (4/4, 4/4, 0) | pass | 6 calls / 32.8k tokens / 32.5s |
| AHT 2026-01-27 | Return of capital | B (3/3, 4/5, 1) | pass (2 warnings) | correct ROC classification after contract note; one status/fabricated difference |
| VATE 2024-02-26 | Rights issue | C (2/3, 3/5, 1) | pass | price/ratio NOT_DISCLOSED; two status/fabricated differences |
| FLEX 2026-05-05 | Demerger/spin-off | B (1/1, 6/6, 0) | pass (7 warnings) | contract v4 fixed the quote loop: all undisclosed spin-off terms are ND; status 6/6 vs baseline 5/6 |
| MGN 2026-12-14 | Trading suspension | B (3/3, 4/4, 0) | pass (2 warnings) | SEC 12(k) PDF loaded from supplemental replay cache; contract v5 fixed affected_market scope and ISO halt date; status 4/4 vs baseline 3/4 |
| TJGC 2026-10-14 | Trading suspension | B (3/3, 4/4, 0) | pass (1 warning) | halt starts 2026-10-15 (day after task anchor); resumption ND; status 4/4 vs baseline 3/4 |
| SITC 2024-07-30 | Demerger/spin-off (GT) | C (0/2, 4/6, 0) | pass | agent reported STOCK_SPLIT_REVERSE (one-for-four reverse split); GT expects DEMERGER_OR_SPIN_OFF for the planned CURB spin-off discussed in the same Q2 release; multi-event/GT convention conflict |

Family coverage: **all 11 action types have at least one guardrail-passed case** — M&A, regular cash dividend, reverse split, delisting, stock/bonus dividend, buyback/tender, special cash dividend, return of capital, rights issue, demerger/spin-off, trading suspension. Coverage is thin: 4 M&A, 2 demerger, 2 suspension, 1 each for the other eight families.

Overall mini summary (16 attempted runs): **16/16 guardrail-passed**; validated **6 A / 5 B / 5 C**. Baseline mini for the same 16: A=5, B=7, C=4; baseline sol: A=6, B=7, C=3. Agent A+B = 11 vs baseline mini 12 and sol 13; value hits 48/56 vs baseline mini 52/56; status 81/86; fabricated fields 2. The agent improves IBCP and PAYX C→A and matches baseline B on FLEX/MGN/TJGC with better field status, but regresses AFBI A→C, VATE B→C and SITC B→C (missing action type), so this is **not an overall accuracy win**. Cost/latency: 16.3k–169.4k input tokens and 20.5–171.1s per case (M&A and SITC most expensive: 88k–169k, 66–171s); still far above baseline token use.

Evaluator integrity: the shadow evaluator now scores **every GT reference in a task**, including references whose action type the agent did not report; a missing action type is shown as `event_found=false` / group C rather than silently dropped (SITC).

Version note: the 16 default-budget runs span prompt v10–v12, guardrails v6–v8 and contract tools 2–5; every run envelope records its exact versions, and the pilot README records per-run provenance. Current code is runtime v4 / prompt v15 / guardrails v12 / contract tools 8.

### Equal-budget comparison (16 cases, baseline ceiling)

Full method, table and caveats: [`reports/ca-agent-runtime-pilot-20261230/equal-budget-baseline-comparison.md`](../reports/ca-agent-runtime-pilot-20261230/equal-budget-baseline-comparison.md).

Baseline protocol: 8 model calls, 60,000 combined model tokens, 4 research actions, 2 plans, 30s research cap, plus deterministic capture/routing/seed. Agent equal-budget profile: 8 steps, 8 model calls, 4 tool calls, 60,000 combined tokens (`max_total_tokens`), 6k output/call, 300s wall cap (more generous than the baseline's 30s research cap; a 30s smoke on DIT hit `time_budget` at 3 calls / 33.2k input tokens).

| Metric (16 cases) | Agent equal v1 | v2 | v3 | **v4 full (latest)** | Agent default | Baseline mini |
|---|---:|---:|---:|---:|---:|---:|
| Completed (`REVIEW_REQUIRED`) | 10/16 | 8/16 | 12/16 | **15/16** | 16/16 | **16/16** |
| Validated A / B / C | 2 / 3 / 5 | 3 / 3 / 2 | 4 / 2 / 6 | **6 / 2 / 7** | 6 / 5 / 5 | **5 / 7 / 4** |
| Escalated | 6/16 | 8/16 | 4/16 | **1/16** | 0/16 | 0/16 |
| Avg combined tokens/case | 41,670 | 36,097 | 32,909 | **33,335** | 82,049 | 3,288 actual |
| Avg model calls/case | 6.2 | 5.7 | 5.4 | **5.4** | 10.4 | 3.3 actual |
| Avg wall time | 52.2s | 42.8s | 36.8s | **40.9s** | 76.3s | 26.2s |

v4 full validated: WBA A, AFBI A, AAPL A, FTLF A, SYRS A, NBY A; MGN B, FLEX B; IBCP C, PAYX C, DIT C, BOC C, AHT C, TJGC C, SITC C; escalation VATE (`model_call_budget`, proposed C*). Same-code repeat variance (v4 targeted vs v4 full): BOC B vs C; AAPL escalated A* vs validated A; AFBI escalated C* vs validated A; PAYX escalated C* vs validated C. Agent A count (6) exceeds baseline (5), but A+B is 8 vs 12, C is 7 vs 4, validated value 42/53 vs 52/56, status 73/81 vs 82/86, and actual tokens are **10.1×** baseline (533,363 vs 52,615) and wall 1.56×.

Across full runs, always completed are FLEX, FTLF, MGN, TJGC, WBA; every case has completed in at least one full run (VATE in v1/v3; PAYX/AFBI/AAPL in v4 full). Versions differed across runs, so this includes version and run-to-run variance; controlled repeat runs are still needed.

**Conclusion:** the LLM-first prototype can reach near-baseline completion in a good v4 full run (15/16 vs 16/16) and produce more A results (6 vs 5), but it is **not yet reliable or cost-competitive at baseline budget**: A+B 8 vs 12, lower value/status, 10× actual tokens, and same-code repeat runs flip cases between A, C and ESCALATED. The default-budget pilot (16/16 complete, 6 A) is real but depends on a larger envelope. Closing the gap needs cheaper evidence repair/context and controlled repeats, not just more model calls.

### Historical reference: `gpt-6.1-sol`, prompt v6, guardrails v2 (not current)

| Case | Baselines (sol / mini) | Agent sol | Key observation |
|---|---|---|---|
| IBCP 2026-03-18 | C / C | **A** (8/8, 9/9, 0) | evidence-grounded mixed cash+stock merger; 138.7k input tokens |
| PAYX 2025-01-07 | C / C | **A** (5/5, 9/9, 0) | corrected target identity |
| WBA 2025-03-06 | C / C | C (4/5, 7/9, 2 fabricated) | guardrail pass with consideration warning; GT mismatch remains |
| AFBI 2026-03-31 | A / A | C (4/5, 9/9, 0) | acquirer identity is bank subsidiary; event date matched GT |

Sol completed 4/4 with 506,521 total input tokens after v2 context optimization. These runs are kept for reference in `pilot-eval-sol-v6-24k.md/.json`; they are **historical**, not the current pilot.

What the pilot establishes:

1. The LLM-first loop can run end-to-end on real filings with only typed tools + guardrails; global control is real, not a rule menu.
2. **Family generalization is real:** all 11 CA action types have at least one guardrail-passed case using the same loop, with family differences expressed in contracts/skills rather than separate control flows. The canonical-field fix was essential (non-M&A previously failed on `issuer_identity`).
3. **Guardrails are necessary but not sufficient for GT accuracy.** WBA, AFBI, DIT, AHT, VATE and SITC still miss semantic identity/date/representation/action-type details even when guardrails pass. Human review and stronger semantic verification remain required.
4. **Mini reliability improved but is not solved.** Role guidance fixed PAYX; quote-candidate/T+1 hints fixed WBA/AAPL; demerger and suspension contract notes fixed FLEX and MGN; supplemental 12(k) PDFs enabled MGN/TJGC. Still, SITC missed the GT demerger and semantic mismatches remain. Mini remains the current model per user direction; if reliability or cost targets fail, model routing/hybrid would be a product decision.
5. **Context/cost efficiency improved but remains high.** v2 reduced sol input tokens 29.3% and restored AFBI completion; current mini runs use 16.3k–169.4k input tokens and 4–18 calls per case. This is not yet production-cost viable for 229 or Daily Watch.
6. **Replay can be completed without faking autonomy:** official SEC 12(k) PDFs missing from the baseline cache were captured once into a separate, hash-manifested supplemental cache; the agent runtime still runs offline replay and records the supplemental sources in `source_policy`.
7. **At an equal baseline ceiling the prototype improved but is not yet reliable/competitive:** v4 full 15/16 complete vs 16/16 for the baseline, 6 A / 2 B / 7 C vs 5 A / 7 B / 4 C, 10.1× baseline actual tokens; v1–v4 completed 10/8/12/15 of 16, and same-code repeat runs flip BOC (B↔C), AAPL/AFBI/PAYX (escalated↔validated). The default-budget results use larger budgets; no baseline number or GT was changed.

## 4. Implementation map

```
d2d/agent_runtime/
  state.py         typed state, budget, document/claim/event/guardrail/report dataclasses, envelope
  tools.py         ToolSpec/ToolResult/ToolRegistry + contract reference tools
  corpus.py        ReplayCorpus + primary/supplemental cache loader (offline replay)
  replay_tools.py  list/search/read tools
  guardrails.py    GuardrailEngine (contract/evidence/policy/budget feedback)
  agent.py         LeadAgent loop, prompts, strict-ish protocol parser, trajectory/artifacts
tools/
  run_ca_research_agent.py       run one replay case with a real model
  evaluate_ca_agent_runtime.py   post-run shadow scoring with existing engine evaluator
  capture_agent_replay_documents.py  one-time capture of missing official sources into a supplemental replay cache
tests/
  test_agent_runtime.py          40 tests (pass; 45 with field registry tests)
reports/ca-agent-runtime-pilot-20261230/
  README.md, equal-budget-baseline-comparison.md, pilot-eval-mini-final.md/.json,
  pilot-eval-mini-equal-budget.md/.json, pilot-eval-mini-equal-budget-v3.md/.json,
  pilot-eval-mini-equal-budget-v4-full.md/.json, pilot-eval-mini-equal-budget-v4-targeted.md/.json,
  pilot-eval-sol-v6-24k.md/.json, pilot-eval-sol-v5.md/.json
```

Commands to run tests and reproduce the pilot are in the pilot report.

## 5. What remains (next phases)

**P0 — make the LLM-first loop affordable and evaluable**

1. **Make equal-budget results reliable and cheaper:** v4 full reached 15/16 complete (6 A / 2 B / 7 C) after pinned reference observations, structured `suggested_quote`/URL feedback, sentence-aware excerpts, required-fields-only guidance and in-band tool-budget repair. But same-code repeat runs flip BOC (B↔C) and AAPL/AFBI/PAYX (escalated↔validated); A+B is 8 vs baseline 12; tokens are 10.1× baseline actual. Remaining failures/semantic gaps: VATE escalation; IBCP/PAYX/DIT/BOC/AHT/TJGC/SITC C; 0 events for AHT; SITC action-type miss. Add repeat-failure backoff/evidence notebook, run controlled repeats, target stable baseline-level A+B within 8 calls / 60k combined tokens.
2. **Native tool calling / schema-constrained outputs** where the provider supports it; keep the strict guardrail parser as a fallback. This should reduce mini's malformed JSON and action-slot errors.
3. **Controlled repeat-run and broader equal-budget evaluation** across the 23 M&A references and all 11 families vs the clean baseline; measure completion, A/B/C/D, strict explicit values, fabricated fields, token cost, latency, guardrail rejection/catch, and flips across repeated runs. v1–v4 full runs completed 10/8/12/15 of 16 and a same-code four-case comparison already shows BOC B↔C and AAPL/AFBI/PAYX escalated↔validated; full fixed-config repeats are required.
4. **Stronger verification:** independent verifier pass or second model for high-risk cases; semantic checks (consideration structure, entity roles) and explicit GT-review flags. Do not let the same model self-approve.

**P1 — real autonomy beyond replay**

5. **Live tool adapters** behind the same registry/source policy: SEC submissions/full-text, issuer IR, exchange notices, PDF/OCR, archive, web search; all snapshots/hashes/policy at the tool layer. Replace the replay corpus; keep replay as deterministic evaluation mode.
6. **Proactive Daily Watch mode:** LLM receives watchlist + window, prioritizes signals, decides which issuers/leads to investigate, produces review candidates; quality/precision gates and human review.
7. **Deepen family coverage:** all 11 families now have at least one guardrail-passed run, but 8 have only one case. Add N≥3–5 per family, test multi-action announcements (SITC-style), and retest FLEX/MGN/TJGC across repeat runs.
8. **Human review & GT freeze:** work the 22-item review queue; freeze the benchmark; resolve DIT's ex-date/ratio/direction convention and SITC's multi-event/GT expectation via review (not silent patching); add first genuine human sign-offs before any production claim.

**P2 — productization**

9. Multi-role research (lead + retriever + analyst + independent verifier + supervisor) only where measured ROI; skills/memory from approved playbooks; no event answers stored as skills.
10. Research trace/evidence UI, review workbench, API/ACQA-style downstream handoff; chat as an evidence-graph query interface, not a separate ungrounded LLM.

## 6. Guardrails on claims

- Replay corpus is used; 10 SEC 12(k) PDFs were captured once from official SEC URLs into a separate hash-manifested supplemental cache, and runtime runs remain offline replay. No live discovery claim.
- Small n (16 attempted; 11/11 families, uneven coverage: 8 families have one case). Default-budget and equal-budget results are reported separately: equal-budget v4 full is 15/16 complete (6 A / 2 B / 7 C, 10.1× baseline actual tokens; v1–v4 full completed 10/8/12/15 of 16 with same-code variance), default-budget is 16/16 complete (6 A / 5 B / 5 C) with a larger envelope. Do not compare either to 209/229 as an overall score.
- GT is review-candidate, not frozen; human review is still 0.
- GT/task convention conflicts (DIT, SITC) are flagged for review, not silently patched.
- The LLM-first runtime is new and uncommitted; existing baseline/pipeline remains the reference until equal-budget pilots with repeat runs justify migration. The current equal-budget result does not yet justify it.
