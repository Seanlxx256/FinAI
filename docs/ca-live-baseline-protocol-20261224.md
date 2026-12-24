# CA live baseline protocol (2026-12-24)

## Why this protocol exists

The 219/229 snapshot in `reports/ca-11-blind-snapshot/` is a **combined
targeted-repair snapshot**, not an autonomous agent accuracy number:

- raw 229 live baseline: 176/229;
- offline deterministic C-row repairs: 199/229 (+23);
- 8 targeted live retests: 207/229 (+8);
- 2 SEC T+1 targeted retests: 209/229 (+2);
- 10 residual offline repairs: 219/229 (+10).

Only 10 of the 43 points gained came from live retests, and those retests were
targeted at known C rows. Offline repair is useful for failure taxonomy, GT
hygiene, and building general tools, but it must not be the primary KPI or be
described as agent reliability.

## Primary KPI

**No-postprocessing live baseline**: current code, all 229 evaluation units,
blind `(ticker, announcement_date)` inputs only, one attempt per case, no
sample replacement, same standard budgets, and no offline
normalization/evidence-recovery/rule-repair layer after the run.

- Inputs come from the 229 snapshot manifest's task IDs + GT mapping. The
  snapshot's old predictions are **never read**.
- Each mini-task is run in its own subprocess through
  `tools/run_ca_blind_agent.py`; per-case groundtruth contains only that task's
  reference(s) for evaluator use and is never passed to the agent prompt.
- Outputs are merged and scored once against the candidate GT by the standard
  evaluator. The output manifest carries
  `baseline_protocol.no_offline_postprocessing = true`.
- Failures, timeouts, missing outputs, and zero-event responses stay in the
  denominator; no retry until a separately declared iteration.

`reports/ca-11-blind-snapshot/` remains a **diagnostic upper bound**. It should
not be used as the primary agent score.

## Run

```bash
# plan only (no network/model):
python tools/run_ca_live_baseline.py --dry-run

# canonical baseline (2 workers, model required):
python tools/run_ca_live_baseline.py \
  --run-dir runs/ca-live-baseline-20261224 \
  --workers 2 --model required --model-env .env.ca-evidence

# small pilot (same settings, first N tasks):
python tools/run_ca_live_baseline.py \
  --run-dir runs/ca-live-baseline-pilot --workers 4 --limit 20 \
  --model required --model-env .env.ca-evidence
```

Default budget per case is the same as the 229 run: 8 model calls, 20,000
tokens, 4 research actions, 2 research plans, 30s research budget, 8 filings,
12 docs, 11 families, 35 SEC requests, 240s process timeout. The runner writes:

- `runs/<name>/baseline-run.json` — executions, status, wall time, budgets,
  worker count, and the baseline protocol marker;
- `runs/<name>/evaluation.json`, `summary.md`, `manifest.json` — standard
  evaluator output with `baseline_protocol`;
- `runs/<name>/o/<task>/` — untouched per-case outputs and logs.

## Concurrency (validated vs not yet validated)

- **2 workers** is the canonical baseline setting.
- **4 workers** is allowed by the runner for a pilot; expected full-run wall
  time is ~25–35 min if SEC and provider limits hold, vs 45–55 min at 2. Do a
  20–30-case pilot before using 4 for a full baseline.
- **>4 workers** is refused by the runner: the per-process SEC throttle
  (0.55s per SEC host, per process) is not a global limiter; 8 workers could
  collectively exceed the SEC 10 req/s ceiling. A global limiter is required
  before considering more.
- Workers change wall time, not single-case latency or per-case budgets.
  Worker count, cache state, and budgets must be recorded with every result.

## Required reporting

Report raw live: A/B/C/D, event recall, contract/strict value, status,
fabricated fields, wall time, worker count, model calls/tokens, and
completed/failed/timeout/UNRESOLVED counts. Also report the model ID and
credential/provider, because the historical 229 baseline used
`deepseek-v4.1-flash` while the local `.env.ca-evidence` currently points at
`gpt-6.1-sol` (OpenAI). A model change is a new baseline, not a paired
comparison.

## Current status (2026-12-24)

The live baseline has **not** been run: the local OpenAI credential returned
HTTP 429 `organization_spend_limit_exceeded` on a minimal ping (also for
`gpt-4.1-mini` / `gpt-4.1`); no usable DashScope/`deepseek-v4.1-flash`
credential was found locally. The runner was smoke-tested with `--model off`:
2 tasks / 2 workers completed and assembled in 7.46s; 4 tasks / 4 workers
completed in 20.43s, with no cache or database errors. This validates the
orchestration/merge path only, not live model concurrency.

Once a working model environment is restored, run the 20–30-case 4-worker
pilot first; then the 229-task 2-worker baseline. Offline repairs stay out of
the primary score.
