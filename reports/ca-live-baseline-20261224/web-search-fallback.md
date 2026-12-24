# Web-search fallback iteration (after the clean 206 baseline)

Implemented after the clean 206/229 run, without touching that baseline or the
offline diagnostic snapshot. The new path is opt-in (`--web-search` on
`run_ca_blind_agent.py` / `run_ca_live_baseline.py`); default runs remain the
206 baseline configuration.

## What was added

- `d2d/ca_web_fallback.py`: when a blind capture has **zero documents**, ask the
  OpenAI Responses web-search model for direct announcement URLs. URLs are
  restricted to the issuer/SEC/exchange (press-release wires as fallback),
  issuer mismatched SEC CIKs are rejected, listing/search pages are rejected,
  and pages are fetched through the normal Fetcher (robots/rate limits apply).
  A page is admitted only when a publication date or the announcement date is
  confirmed in its metadata/header (periodic filings require an event-date URL).
- `tools/run_ca_blind_agent.py`: constructs a shared-budget web model only with
  `--web-search` and threads it into `_run_one_task`; added docs then go through
  the normal route → research → extraction → evidence gates.
- `tests/test_ca_web_fallback.py`: date, listing-page and metadata gates.
- No offline repair, no GT values in the loop. A web search costs ~12.6k input
  tokens against the 20k per-case budget, so it is only attempted for empty
  captures (0 prior model calls).

## Targeted live validation

| Run | Cases | Result |
|---|---|---:|
| `runs/ca-web-fallback-nee-1-20261224` | NEE | **A** (2 calls, 13,377 input tokens) |
| `runs/ca-web-fallback-gap5-20261224` | DOV, MAR, MCD, GNTY, LQR | 1/5 A (MCD) before filters |
| `runs/ca-web-fallback-6-20261224` | +NEE after tightening | 1/6 A — over-tight date gate rejected NEE/MCD |
| `runs/ca-web-fallback-6b-20261224` | after listing/host filters | 2/6 A (NEE, MCD) — wrong KLA 8-K exposed SEC CIK gap |
| **`runs/ca-web-fallback-6c-20261224`** | **final gates** | **3/6 A (NEE, MCD, MAR)**; DOV, GNTY, LQR still C |

Why the remaining three stayed C:

- **DOV**: search returned a wrong-issuer SEC 8-K (KLA) that date/header checks
  accepted before the CIK gate; after CIK filtering no usable official page
  remained (issuer hosts robots-blocked).
- **GNTY**: the OCC memo #57278 and issuer sites are robots-blocked; SEC 8-K is
  dated 9/17 vs task 9/18 and was correctly rejected by the date gate.
- **LQR**: issuer announcement URL is a password-protected 302; only 10-K
  results remained and periodic filings are rejected.

MAR was A in 6c (PRNewswire metadata date) but C in the larger runs below,
because the web-search model returned different result sets; it is not stable
yet as a general recovery for that issuer.

## Full 229 attempt — INVALID due to local DNS outage

`runs/ca-live-baseline-4w-websearch-20261224` (4 workers, `--web-search`,
`--exchange-notices` default, no postprocessing) finished 229/229 with
**189/229 (A102/B87/C40/D0)** in 7295s (2h 1m) — **invalid, not a baseline and
not used in the webapp**.

- 18 tasks recorded local DNS failures (`nodename nor servname provided` /
  `dns_lookup_failed`): all 16 stock-dividend tasks that were A became C because
  SEC capture was unavailable, and their web-search calls failed with DNS too.
- The same window produced 26 web-search attempts instead of the 8 empty
  captures expected from the 206 baseline.
- Two other A→C rows (IBCP and COST) did not have DNS diagnostics; rerunning
  them restored A (run-to-run variability / transient service issues).
- 87 B → B and 22 C → C stayed unchanged; MCD C→A. No logic change is implicated.

## Retry of affected/regressed tasks after connectivity restored

`runs/ca-websearch-retry22-20261224`: 22 tasks = 18 network-diagnosed plus
NEE, MAR, IBCP, COST. Result **20/22 passed (A19/B1/C2)**, 3m39s:

- 16 stock-dividend A rows restored to A; IBCP and COST restored to A.
- **NEE C→A**; **MCD C→A** (from the earlier full attempt).
- MAR remained C (web search again returned only robots-blocked Marriott pages).
- `CA-stock-dividend-16` remained C; `CA-special-cash-19` remained B.

Combining the 206 baseline with exactly these retried rows (no other changes)
gives a **diagnostic repaired composite 208/229 = A121/B87/C21** (event found
221/229). This is **not** a clean single uninterrupted run and is not the primary
KPI. The clean primary remains **206/229** and the webapp still points to it.

## Next steps

1. Make web-search result selection repeatable (for example a second targeted
   query / stable fallback) before making `--web-search` default-on; MAR's
   result-set variance shows one query is not enough.
2. Run one fresh full 229 with `--web-search` while the network is stable to
   validate the +2/3 vs the 206 baseline as a single clean run.
3. Continue M&A identity/date verification and leave GT/source conflicts alone.

## 2026-12-25 follow-up — default-on, clean 209/229

The fallback was further hardened: the second query became a
`site:prnewswire.com` dividend search and a third exact quarterly-cash query
was added; ticker matching now requires a domain label (not a substring) and
the page must mention the issuer ticker or all distinctive company-name
tokens. The 60k token cap makes the extra queries fit. The 6-case targeted
validation gave **4/6 A: NEE, MCD, DOV, MAR**; GNTY and LQR remain C.

The new default-config full run
`runs/ca-live-baseline-4w-websearch2-20261224` gave **209/229 = 91.27%**
(A123/B86/C20/D0, 223 event found, 713/746 contract value, 571/746 strict,
931/976 status, 9 fabricated, 0 failed/timeout, 37.38 min). Web search
triggered on 12 tasks and recovered 5 C→A (DOV, MAR, MCD, MSFT, NEE). The
clean primary baseline is now 209; see
`reports/ca-live-baseline-20261225/README.md`. The two variance regressions
(IBCP A→C, ILMN `stock_rate="1/6"` B→C) are recorded there.
