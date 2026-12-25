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
