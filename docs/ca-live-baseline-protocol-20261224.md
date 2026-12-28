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

- **4 workers** was validated on 2026-12-24: a 20-case pilot completed 20/20
  (0 failed/timeout) in 120s; the full 229 run at 4 workers completed 229/229
  in 2971.86s (49.5 min), with no cache or database errors.
- **2 workers** was the historical baseline setting; it has not been re-run
  with `gpt-6.1-sol`. Keep worker count recorded; future comparisons must use
  the same worker count.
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

## Current status (2026-12-25)

The **clean primary baseline** is now the default-config single 229-task
no-postprocessing run at **4 workers with `gpt-6.1-sol`**: **209/229 = 91.27%**
(A123/B86/C20/D0), 2242.88s (37.38 min), 850 calls, 0 failed/timeout,
937,399 input / 142,903 output tokens. Default config: pypdf present,
`exchange_notices=true`, `web_search=true` (three fallback queries, 60k
per-case token cap, 8 calls), no offline repair. See
`reports/ca-live-baseline-20261225/README.md`.

The previous clean baseline (2026-12-24) was 206/229 (A119/B87/C23/D0),
2691.15s: same model/workers with pypdf + exchange notices, no web search.
The 2026-12-25 run changes 5 C→A (DOV, MAR, MCD, MSFT, NEE), 1 A→C (IBCP) and
1 B→C (ILMN stock_rate slash-form variance), net +3. See
`reports/ca-live-baseline-20261224/README.md` for that run's history.

The first raw run (before the pypdf path fix and before exchange notices were
default-on) was 189/229 (A112/B77/C40/D0), 2971.86s, 805 calls. It exposed
those two gaps; the clean run validates the fixes with no A/B/C regressions
from the first run (17 C→A/B). This is a new model baseline and is not
comparable to the historical `deepseek-v4.1-flash` 176/229 result.

The run exposed missing local PDF dependency: 10/10 `TRADING_SUSPENSION`
cases were C because `pypdf` was not importable and the Fetcher returned
`binary_unhandled`. Installing `pypdf` into the ignored `docs/_pypdf` and
wiring it into `d2d/content/pdf.py` fixed parsing; a live 10-case suspension
retest gave 10/10 B (33.78s). After the same fix, a 7-case special-cash live
retest with `--exchange-notices` gave 6/7 A (GNTY remains C); the exchange
notice tool was previously opt-in and the raw run did not enable it.
Composites: 189 raw → 199 with suspension retest → 205 with special-cash
retest. They are **not single uninterrupted runs**; the next clean full run
must validate the fixed environment and defaulted tools. See
`reports/ca-live-baseline-20261224/README.md` and `summary.json`.

The `--review-candidates --step-critic` supervision experiment on the five M&A
regressions improved 0/5 to 1/5 at 31 calls / 241s; it is not yet a justified
default. A separate web-search feasibility probe succeeded (~12.6k input
tokens; official issuer URLs returned), but integration needs a search budget
above the normal 20k per-case cap. Offline repairs remain excluded from the
primary score.

## Post-206 web-search fallback iteration

`d2d/ca_web_fallback.py` adds an opt-in `--web-search` fallback for **empty
captures only**: OpenAI Responses search returns direct announcement URLs,
which are restricted to issuer/SEC/wire hosts, CIK-checked, date-gated, fetched
through the normal Fetcher (robots apply), then routed and extracted normally.
Final 6-case targeted gates: **3/6 A (NEE, MCD, MAR)**; DOV, GNTY, LQR remain C.

The first full 229 attempt with `--web-search`
(`runs/ca-live-baseline-4w-websearch-20261224`) is **invalid**: a local DNS
outage hit 18 tasks (17 stock-dividend captures lost network; web search also
failed with `dns_lookup_failed`), producing 189/229. It must not be reported as
a regression or baseline. After connectivity returned, 22 affected/regressed
tasks were retried: 20/22 passed, restoring all 18 A→C rows except MAR (which
also failed targeted variations because search results changed); NEE and MCD
were the only C→A gains. The resulting repaired composite 208/229 is
diagnostic only. The clean primary remains **206/229**, and the webapp points
at that clean snapshot. See
`reports/ca-live-baseline-20261224/web-search-fallback.md`.

## 2026-12-25 default web-search run

The fallback was hardened and made default-on: three queries (general →
`site:prnewswire.com` dividend → PRNewswire quarterly cash dividend), a
ticker-domain fix, an issuer-name/ticker mention gate, and a 60k token cap.
The 6-case targeted validation gave **4/6 A (NEE, MCD, DOV, MAR)**;
GNTY and LQR remain C (robots / 302 / no usable wire).

The clean 229 run `runs/ca-live-baseline-4w-websearch2-20261224` then gave
**209/229 (A123/B86/C20/D0)**, 223 event found, 713/746 contract value,
571/746 strict explicit, 931/976 status, 9 fabricated fields, 0 failed/timeout.
Web search triggered on 12 tasks and recovered 5 C→A (DOV, MAR, MCD, MSFT,
NEE); no postprocessing was applied. One A→C (IBCP M&A identity variance) and
one B→C (ILMN `stock_rate` returned as `"1/6"`, a canonicalization gap) are
recorded in the run summary; a generic slash-fraction normalizer is the next
loop fix. The webapp points at the tracked snapshot
`reports/ca-live-baseline-snapshot-20261225/`.
