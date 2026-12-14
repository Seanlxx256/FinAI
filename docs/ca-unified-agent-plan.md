# Unified CA agent plan (non-dividend parity)

## Current gap
`tools/run_other_ca.py` is a **rule-only baseline**: SEC fetch + `d2d/sources/ca_extract.py` regexes.
It never calls `d2d/research_agent.py`, so split/merger/spin-off rows have no LLM research loop,
no Q4/IR recovery and no per-case model metrics (only wall clock + SEC request counts).

## Target
One discovery + agent pipeline for every CA family, with a family-specific task spec:

1. **Discovery**: reuse `discover()`; extend `event_type_hint` and per-family field needs
   (split: ratio/announcement/record/effective/legal/market; merger: target/consideration/completion;
   spin: parent/child/completion/record).
2. **Agent task spec**: `research_agent.investigate()` currently hardcodes the five dividend
   fields in `PLAN_SYSTEM`. Add `task_profile` parameter:
   - `dividend` (existing prompts)
   - `split` / `merger` / `spin` prompts with the same evidence-first rules and output schema
   - critic prompt selects missing fields per family.
3. **Tools**: same menu (SEC filings, issuer IR/Q4, official archives, exchange identity),
   plus family-specific extractors already in `ca_extract.py`.
4. **Q4/IR fill**: reuse the Q4 adapter; for non-dividend events look for 8-K/press release with
   split/merger/spin sentences (same body → event-sentence extraction).
5. **Metrics**: reservation-based tokens/cost/latency recorded per event exactly like dividends.
6. **Harness**: `tools/run_other_ca.py --research-policy agent --model auto --review-candidates 1`
   or a shared `tools/run_ca_tasks.py` with `--families`.
7. **Acceptance**: non-dividend PASS >= dividends-era rate; per-event cost/time stored;
   webapp shows the same LLM metrics for all families.

## Estimated work
- Task-profile plumbing in research_agent + prompts: 1 day
- Discovery field needs per family + Q4 fill for non-dividend: 1 day
- Harness + metrics + regression (17 events): 0.5 day
- Webapp: already supports both metric modes (rule-based / LLM).
