# gpt-4.1-mini vs gpt-6.1-sol — paired 30-task A/B (2026-12-25)

## Sample
- 30 tasks sampled from the 229-row 209-clean baseline, covering all 11 CA types; deliberately enriched for B/C: 13 A / 10 B / 7 C (209 overall is 123/86/20).
- Includes 5 web-search-dependent regular-cash cases (DOV, MAR, MCD, MSFT, NEE).
- Same prompts, tool budget, 60k tokens/case, web-search on, exchange notices on, no offline postprocessing.
- Both models were run **fresh on the same code** in new run dirs; the 209 full run (229 rows) is also shown, but it had a warm cache and is not used as the primary control.

## Results (fresh paired run, 30 tasks)
| metric | gpt-4.1-mini | gpt-6.1-sol | 209 baseline subset |
|---|---:|---:|---:|
| passed A+B | 21/30 (70.0%) | 21/30 (70.0%) | 23/30 (76.7%) |
| A / B / C | 10 / 11 / 9 | 10 / 11 / 9 | 13 / 10 / 7 |
| event found | 26/30 | 26/30 | 27/30 |
| value accuracy | 75/92 = 81.5% | 70/92 = 76.1% | 80/92 = 87.0% |
| strict-explicit value | 62/92 | 59/92 | 64/92 |
| status accuracy | 98/124 = 79.0% | 99/124 = 79.8% | 107/124 = 86.3% |
| fabricated fields | 4 | 2 | 2 |
| calls | 113 | 103 | 850 full / 229 tasks |
| input tokens | 188,714 | 236,003 | 937,399 full / 229 tasks |
| output tokens | 19,544 | 18,368 | 142,903 full / 229 tasks |
| wall seconds (4 workers) | 283.0 | 357.0 (1 timeout) | 2242.9 full / 229 tasks |

- Both fresh controls pass 21/30; mini has higher value accuracy but more fabricated fields; status accuracy is essentially tied.
- Paired task flips: mini passes DIT (`CA-stock-dividend-01`) while sol fails it; sol passes MAR (`CA-legacy-mar-div-2026-11-19`) while mini fails it. Both fail MSFT (sol timed out at 240s; mini completed in 192.7s but C).
- The 209 baseline subset dropped (23→21) for both fresh runs: web-search-dependent MAR/MCD/MSFT A→C, ILMN C→B. This is a cold-cache/time-variance effect, not unique to mini — do not compare fresh 70% with the warm full-229 91.3%.

## Cost (list prices from data/model-prices.json, no cache discount)
- Mini: 188,714×$0.40/M + 19,544×$1.60/M ≈ **$0.107**
- Sol: 236,003×$2.00/M + 18,368×$10.00/M ≈ **$0.656**
- Mini ≈ **6.1× cheaper**, ~21% faster wall.

## Daily Watch smoke (gpt-4.1-mini, strict daily capture, `--web-search`, 2026-10-22)
- NEE / SCHW / WDC: **3/3 completed, 3/3 events, 0 suppressed**; wall 120.5s.
- Matches the earlier gpt-6.1-sol 3/3 smoke.

## Recommendation
- **Do not change the 209 benchmark baseline model**: 30 tasks are too few, fresh-run variance is large, and benchmark history is tied to gpt-6.1-sol.
- **Daily Watch**: mini is viable on this small paired sample and the 3/3 known-event smoke, but the current strict no-web daily full run costs only 2 calls / 1,508 tokens (<$0.01), so switching saves almost nothing today.
- If Daily Watch enables gated web search, revisit with a larger paired sample (80–100 tasks, repeated runs) before switching; mini looks ~6× cheaper with roughly equal pass rate here.


---

# Follow-up: full 229-task benchmark with gpt-4.1-mini (2026-12-25)

Same clean default config as the 209 gpt-6.1-sol baseline (web search on, exchange notices on, 60k tokens/case, 4 workers, no postprocessing); run `runs/ca-live-baseline-mini-4w-20261225`.

| Metric | gpt-4.1-mini | gpt-6.1-sol baseline | delta |
|---|---:|---:|---:|
| Required completeness (A+B) | **195/229 = 85.15%** | **209/229 = 91.27%** | **-14 (-6.12pp)** |
| A / B / C / D | 111 / 84 / 34 / 0 | 123 / 86 / 20 / 0 | -12 / -2 / +14 / 0 |
| Event found | 221/229 | 223/229 | -2 |
| Contract value | 691/746 = 92.63% | 713/746 = 95.58% | -2.95pp |
| Strict explicit value | 555/746 = 74.40% | 571/746 = 76.54% | -2.14pp |
| Status accuracy | 898/976 = 92.01% | 931/976 = 95.39% | -3.38pp |
| Fabricated fields | 19 | 9 | +10 |
| Wall time (4 workers) | 2010.48s (33.5 min) | 2242.88s (37.4 min) | -10.4% |
| Calls / input / output tokens | 885 / 934,557 / 157,381 | 850 / 937,399 / 142,903 | +35 calls / -3k in / +14k out |
| List-price cost | ≈ $0.63 | ≈ $3.30 | ≈ 5.3× cheaper |

## What mini loses
12 A→C, 3 B→C, 1 C→B (no B→A). Net -14 passes.

- **STOCK_OR_BONUS_DIVIDEND**: 17 A → 11 A (6 A→C; C 2→8) — biggest regression.
- **REGULAR_CASH_DIVIDEND**: 38 A → 34 A (ABBV, LOW, MCD, MSFT A→C; one event missing).
- **MERGER_AND_ACQUISITION**: 16 A → 14 A (merger-03, merger-07 A→C).
- **SPECIAL_CASH_DIVIDEND**: 13 A unchanged, but 2 B→C (special-cash-03, -15).
- **DEMERGER_OR_SPIN_OFF**: net 0 (one B→C, one C→B).
- Buyback, delisting, rights, return-of-capital and trading-suspension rows are unchanged.

The 30-task paired sample had looked equal (21/30 each); the full 229 shows the drop is real and concentrated in stock dividends, regular cash and M&A. **Do not switch the 209 benchmark to gpt-4.1-mini.** Mini is ~5× cheaper and slightly faster, but loses 14 passes and doubles fabricated fields.
