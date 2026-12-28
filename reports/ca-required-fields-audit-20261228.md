# CA required-field audit — 2026-12-28

Scope: the US 11-family CA workflow and Daily Watch's required-field contract.  
Primary sources: `d2d/ca_engine_spec.py` (`ENGINE_REQUIRED_FIELDS`), `d2d/ca_profiles.py` (extraction profile), `d2d/ca_engine_benchmark.py` (evaluator), `webapp/daily.js` (desk review gating), `reports/ca-live-baseline-snapshot-20261225/evaluation.json` (209/229 clean baseline, gpt-6.1-sol).

## Verdict

- All 8 requested US families already have a required-field contract, extraction prompts, evaluator support and Daily Watch review gating, **except `franking`, which is not in the US schema at all**.
- The field-level baseline shows the contract is actually scored, not just declared: e.g. regular-cash amount/issuer/currency 40/41, split ratio 19/20 and 19/21, rights subscription price/ratio 8/8 and 10/10, ROC official classification 10/10, M&A identities 18–19/21 and receiving fields 15/16.
- Naming in this repo is canonical US-engine naming: `amount_per_share`, `currency`, `split_ratio`, `stock_term`, `receiving_security`, `receiving_currency`, `buyback_price`, `buyback_ratio`, `event_date`. There is **no separate `amount` / `stockrate` / `acquirerCCY` adapter** in this repo.
- Daily Watch shows `required_fields` from the same contract and **blocks desk verification** when a required field is missing (it exempts `NOT_APPLICABLE`). The primary snapshot itself is still admitted by the weaker `_is_substantive_prediction` gate: incomplete events are visible but marked `Blocked · ...` in review.
- A previous 209 baseline (gpt-6.1-sol) passes 209/229 (A=123, B=86, C=20). `franking` is excluded from the evaluation contract, so it was never scored.

## Field-by-field contract comparison

| User CA | Current `ENGINE_REQUIRED_FIELDS` | Status |
|---|---|---|
| Regular cash dividend | `amount_per_share`, `currency`, `ex_date`, `issuer_identity` | fields covered; **franking missing** |
| Special cash dividend | `amount_per_share`, `currency`, `ex_date`, `issuer_identity` | fields covered; **franking missing** |
| Return of capital | `amount_per_share`, `currency`, `ex_date`, `official_capital_return_classification`, `issuer_identity` | covered (issuer also required); **franking missing** |
| Stock split / bonus | `split_ratio`, `split_direction`, `ex_date`, `issuer_identity` | covered; contract field is `split_ratio` (no `amount` field in repo) |
| Spin-off / demerger | `stock_rate`, `child_ticker`, `child_ccy`, `child_issuance`, `ex_date`, `parent_identity` | fully covered |
| Rights issue | `subscription_price`, `subscription_ratio`, `currency`, `ex_date`, `issuer_identity` | fully covered |
| Merger / acquisition | `target_identity`, `acquirer_identity`, `option_election`, `cash_term`, `cash_ccy`, `stock_term`, `event_dates`, `receiving_security`, `receiving_currency` | covered; conditional applicability implemented (cash-only skips stock/receiving fields; stock-only skips cash; option_election may be skipped if absent); contract uses `stock_term`/`receiving_*`, not `stockrate`/`acquirerCCY` |
| Buyback / tender | `buyback_price`, `buyback_ratio`, `event_date` | covered; a verification contract does exist here (`ENGINE_REQUIRED_FIELDS` + evaluator); many GT terms are NOT_DISCLOSED at announcement |

`franking` exists nowhere in the 11-family engine schema. `tools/english_market_evidence.py` has an AU-only `franking_pct` parser (ASX pilot), but it is not connected to the Daily Watch required fields or the 11-family evaluator. If franking is required for AU/global CA coverage, this is not implemented.

## 209 baseline field evidence (gpt-6.1-sol)

Completeness: A=all applicable required terms correct + present; B=same but some terms NOT_DISCLOSED; pass=A+B.

| Family | n | pass (A+B) | A | Required-field highlights |
|---|---:|---:|---:|---|
| REGULAR_CASH_DIVIDEND | 41 | 40 | 38 | amount 40/41, issuer 40/41, currency 40/41, ex_date 38/39 value (mostly T+1 derived) |
| SPECIAL_CASH_DIVIDEND | 28 | 27 | 13 | amount 27/28, currency 27/28, ex_date 13/14 present |
| RETURN_OF_CAPITAL | 10 | 10 | 0 | official classification 10/10; amount 1/1, ex_date NOT_DISCLOSED 10/10 |
| STOCK_SPLIT_REVERSE | 20 | 17 | 16 | split_ratio 19/20, direction 20/20, ex_date 16/18 present, issuer 20/20 |
| STOCK_OR_BONUS_DIVIDEND | 21 | 19 | 17 | split_ratio 19/21, ex_date 17/19 present, issuer 19/21 |
| DEMERGER_OR_SPIN_OFF | 18 | 17 | 2 | stock_rate 8/9 present; most child fields NOT_DISCLOSED at announcement |
| RIGHTS_ISSUE | 13 | 11 | 1 | subscription_price 8/8, subscription_ratio 10/10, currency 10/10 present; 2 GT unresolved |
| MERGER_AND_ACQUISITION | 23 | 17 | 16 | identities 18–19/21; stock_term 15/15, receiving_security 15/16, receiving_currency 15/16; option_election present 4/4 |
| BUYBACK_OR_TENDER | 36 | 32 | 12 | buyback_price present/hit 11/12, ratio 2/3; price NOT_DISCLOSED 22/36, ratio NOT_DISCLOSED 23/36 |
| DELISTING | 9 | 9 | 8 | delisting_effective_date 8/8 |
| TRADING_SUSPENSION | 10 | 10 | 0 | halt_start_at 10/10, affected_market 10/10, issuer 10/10; resumption NOT_DISCLOSED 10/10 |

## Daily Watch path

- `tools/build_daily_webapp.py` writes `required_fields = ENGINE_REQUIRED_FIELDS` into `webapp/daily_data.json`.
- `webapp/daily.js::reviewInfo` checks every required field, treats `NOT_APPLICABLE` as exempt, and blocks verification with `Blocked · <fields>` until all applicable fields have a value and evidence. `daily_data.json` is regenerated by the daily builder.
- `d2d/ca_profiles.py::applicable_required_fields` implements M&A conditional requirements; `missing_required_fields`/`required_fields_complete` use them during the live loop.
- Mini known-event daily smoke (2026-10-22, NEE/SCHW/WDC): 3/3 events; all four regular-cash required fields present (currency and ex_date DERIVED; amount and issuer PRESENT).

## Default model

`.env.ca-evidence` is now set to `gpt-4.1-mini` (2026-12-28, user request); previous sol configuration is saved as `.env.ca-evidence.sol.bak` (both gitignored). This makes mini the local default for daily and baseline runs. **The 209/229 baseline was measured with gpt-6.1-sol; a full 229 mini run measured 195/229 (A111/B84/C34), so switching the default changes expected completeness accordingly.**
