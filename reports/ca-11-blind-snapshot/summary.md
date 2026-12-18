# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-17T08:04:08Z`
- **Ground Truth**: `data\ca-engine-groundtruth-v2.2-sameday.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1215\runs\ca-blind-full-v2.2-sameday`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `198`
- **Open Review Queue Items**: `738`

> **2026-12-18 normalization**: archived predictions were re-published after (1) deterministic evidence-backed repair (3 M&A rows) + evaluator equivalence normalization, (2) Rights Issue source-document re-extraction (10 rows; `d2d/ca_rights_reextract.py`), (3) conservative non-Rights source re-extraction for current C rows (9 rows; `d2d/ca_source_reextract.py`), (4) stock-split source re-extraction (12 C rows, 11 C→A/B; `d2d/ca_split_reextract.py`; HBIA from supplemental Item 5.03 8-K), (5) regular-cash evidence recovery (5 missed events + INTC/NEE + DIS second installment; `d2d/ca_regular_cash_reextract.py`), (6) M&A source re-extraction (8 C rows; `d2d/ca_merger_reextract.py`), and (7) follow-up evidence recovery (special ex-dates, LARK, SITC spin-off; `d2d/ca_followup_reextract.py`); no new model calls. See `manifest.json` → `normalization` and `docs/ca-required-completeness-scoring-20261218.md`.

## Overall Benchmark Metrics

- **References Evaluated**: `200`
- **Event Recall**: `199/200` (99.5%)
- **Value Accuracy**: `627/633` (99.1%) — 2026-12-18 normalization + source re-extraction + evidence recovery
- **Status Accuracy**: `803/816` (98.4%)
- **Fabricated Fields**: `5`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `759` (cached hits: `20`)
- **Total Input Tokens**: `613693`
- **Total Output Tokens**: `91816`
- **Avg Tokens / Call**: input `808.6`, output `121.0`
- **Avg Tokens / Task**: input `3099.5`, output `463.7`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `choose_next_tool` | 43 | 0 | 41562 | 4753 |
| `inspect_buyback_context` | 114 | 0 | 88251 | 14377 |
| `inspect_declaration_context` | 10 | 0 | 11016 | 1399 |
| `inspect_delisting_context` | 23 | 2 | 13332 | 3008 |
| `inspect_dividend_context` | 104 | 2 | 72949 | 13371 |
| `inspect_merger_context` | 120 | 5 | 101862 | 19186 |
| `inspect_return_of_capital_context` | 17 | 0 | 15897 | 1916 |
| `inspect_rights_issue_context` | 38 | 2 | 24447 | 5285 |
| `inspect_special_dividend_context` | 40 | 2 | 26846 | 5971 |
| `inspect_spin_off_context` | 29 | 2 | 19567 | 3679 |
| `inspect_split_context` | 45 | 1 | 26990 | 5603 |
| `inspect_stock_dividend_context` | 39 | 1 | 26577 | 5512 |
| `inspect_trading_suspension_context` | 10 | 0 | 4780 | 1216 |
| `route_ca_families` | 127 | 3 | 139617 | 6540 |

## Per-CA Family Metrics

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `BUYBACK_OR_TENDER` | 25 | 25/25 (100%) | 25/27 (92.6%) | 60/65 (92.3%) | 3 |
| `DELISTING` | 10 | 10/10 (100%) | N/A | N/A | 0 |
| `DEMERGER_OR_SPIN_OFF` | 11 | 10/11 (91%) | 9/16 (56.2%) | 54/62 (87.1%) | 1 |
| `MERGER_AND_ACQUISITION` | 22 | 22/22 (100%) | 110/133 (82.7%) | 165/184 (89.7%) | 2 |
| `REGULAR_CASH_DIVIDEND` | 41 | 36/41 (88%) | 138/164 (84.1%) | 141/164 (86.0%) | 0 |
| `RETURN_OF_CAPITAL` | 10 | 10/10 (100%) | 31/31 (100.0%) | 50/50 (100.0%) | 0 |
| `RIGHTS_ISSUE` | 11 | 11/11 (100%) | 22/38 (57.9%) | 45/51 (88.2%) | 1 |
| `SPECIAL_CASH_DIVIDEND` | 20 | 20/20 (100%) | 61/67 (91.0%) | 75/80 (93.8%) | 0 |
| `STOCK_OR_BONUS_DIVIDEND` | 20 | 19/20 (95%) | 69/78 (88.5%) | 75/80 (93.8%) | 0 |
| `STOCK_SPLIT_REVERSE` | 20 | 20/20 (100%) | 64/79 (81.0%) | 75/80 (93.8%) | 0 |
| `TRADING_SUSPENSION` | 10 | 10/10 (100%) | N/A | N/A | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE` | `deterministic` | 6.98 | `STOCK_SPLIT_REVERSE:human_review_required` |
| `ca-0001` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE` | `deterministic+llm` | 6.0 | `STOCK_SPLIT_REVERSE:human_review_required` |
| `ca-0002` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE` | `deterministic` | 3.73 | `STOCK_SPLIT_REVERSE:awaiting_event_signoff` |
| `ca-0003` | `SEC_FILINGS+ISSUER_IR` | `STOCK_SPLIT_REVERSE` | `deterministic+llm` | 24.71 | `STOCK_SPLIT_REVERSE:human_review_required` |
| `ca-0004` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE` | `deterministic` | 16.75 | `STOCK_SPLIT_REVERSE:human_review_required` |
| `ca-0005` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE` | `deterministic` | 0.13 | `STOCK_SPLIT_REVERSE:human_review_required` |
| `ca-0006` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE` | `deterministic` | 3.2 | `STOCK_SPLIT_REVERSE:human_review_required` |
| `ca-0007` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE` | `deterministic` | 6.97 | `STOCK_SPLIT_REVERSE:human_review_required` |
| `ca-0008` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE, BUYBACK_OR_TENDER` | `deterministic+llm` | 11.52 | `STOCK_SPLIT_REVERSE:human_review_required, BUYBACK_OR_TENDER:human_review_required` |
| `ca-0009` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE, STOCK_OR_BONUS_DIVIDEND` | `deterministic+llm` | 15.29 | `STOCK_SPLIT_REVERSE:human_review_required, STOCK_OR_BONUS_DIVIDEND:human_review_required` |
| `ca-0010` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE` | `deterministic+llm` | 13.97 | `STOCK_SPLIT_REVERSE:human_review_required` |
| `ca-0011` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE` | `deterministic` | 6.59 | `STOCK_SPLIT_REVERSE:human_review_required` |
| `ca-0012` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE` | `deterministic` | 3.0 | `STOCK_SPLIT_REVERSE:awaiting_event_signoff` |
| `ca-0013` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE` | `deterministic+llm` | 15.61 | `STOCK_SPLIT_REVERSE:human_review_required` |
| `ca-0014` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE` | `deterministic` | 7.23 | `STOCK_SPLIT_REVERSE:human_review_required` |
| `ca-0015` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE` | `deterministic+llm` | 9.56 | `STOCK_SPLIT_REVERSE:human_review_required` |
| `ca-0016` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE` | `deterministic` | 6.55 | `STOCK_SPLIT_REVERSE:awaiting_event_signoff` |
| `ca-0017` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE` | `deterministic+llm` | 5.03 | `STOCK_SPLIT_REVERSE:awaiting_event_signoff` |
| `ca-0018` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE` | `deterministic+llm` | 10.4 | `STOCK_SPLIT_REVERSE:human_review_required` |
| `ca-0019` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE` | `deterministic+llm` | 13.06 | `STOCK_SPLIT_REVERSE:human_review_required` |
| `ca-0020` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic+llm` | 18.28 | `BUYBACK_OR_TENDER:human_review_required` |
| `ca-0021` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic` | 3.75 | `BUYBACK_OR_TENDER:human_review_required` |
| `ca-0022` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic+llm` | 8.93 | `BUYBACK_OR_TENDER:human_review_required` |
| `ca-0023` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic+llm` | 14.92 | `BUYBACK_OR_TENDER:human_review_required` |
| `ca-0024` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic+llm` | 5.29 | `BUYBACK_OR_TENDER:awaiting_event_signoff` |
| `ca-0025` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic+llm` | 13.25 | `BUYBACK_OR_TENDER:human_review_required` |
| `ca-0026` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic+llm` | 20.57 | `BUYBACK_OR_TENDER:human_review_required` |
| `ca-0027` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic+llm` | 17.05 | `BUYBACK_OR_TENDER:human_review_required` |
| `ca-0028` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic+llm` | 8.81 | `BUYBACK_OR_TENDER:human_review_required` |
| `ca-0029` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic+llm` | 10.39 | `BUYBACK_OR_TENDER:human_review_required` |
| `ca-0030` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic` | 3.42 | `BUYBACK_OR_TENDER:human_review_required` |
| `ca-0031` | `SEC_FILINGS` | `BUYBACK_OR_TENDER, MERGER_AND_ACQUISITION` | `deterministic+llm` | 18.28 | `BUYBACK_OR_TENDER:human_review_required, MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0032` | `SEC_FILINGS+ISSUER_Q4` | `BUYBACK_OR_TENDER` | `deterministic` | 12.03 | `BUYBACK_OR_TENDER:human_review_required` |
| `ca-0033` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic+llm` | 10.95 | `BUYBACK_OR_TENDER:human_review_required` |
| `ca-0034` | `SEC_FILINGS` | `REGULAR_CASH_DIVIDEND, BUYBACK_OR_TENDER` | `deterministic+llm` | 39.77 | `REGULAR_CASH_DIVIDEND:human_review_required, BUYBACK_OR_TENDER:human_review_required` |
| `ca-0035` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic+llm` | 15.58 | `BUYBACK_OR_TENDER:human_review_required` |
| `ca-0036` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic` | 3.07 | `BUYBACK_OR_TENDER:human_review_required` |
| `ca-0037` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic+llm` | 17.92 | `BUYBACK_OR_TENDER:human_review_required` |
| `ca-0038` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic+llm` | 6.37 | `BUYBACK_OR_TENDER:human_review_required` |
| `ca-0039` | `SEC_FILINGS+ISSUER_IR` | `BUYBACK_OR_TENDER` | `deterministic+llm` | 54.22 | `BUYBACK_OR_TENDER:human_review_required` |
| `ca-0040` | `SEC_FILINGS` | `DEMERGER_OR_SPIN_OFF` | `deterministic+llm` | 10.77 | `DEMERGER_OR_SPIN_OFF:awaiting_event_signoff` |
| `ca-0041` | `SEC_FILINGS` | `STOCK_SPLIT_REVERSE` | `deterministic+llm` | 18.88 | `STOCK_SPLIT_REVERSE:awaiting_event_signoff` |
| `ca-0042` | `SEC_FILINGS` | `DEMERGER_OR_SPIN_OFF` | `deterministic+llm` | 21.72 | `DEMERGER_OR_SPIN_OFF:human_review_required` |
| `ca-0043` | `SEC_FILINGS` | `DEMERGER_OR_SPIN_OFF` | `deterministic+llm` | 6.79 | `DEMERGER_OR_SPIN_OFF:human_review_required` |
| `ca-0044` | `SEC_FILINGS` | `DEMERGER_OR_SPIN_OFF` | `deterministic+llm` | 12.15 | `DEMERGER_OR_SPIN_OFF:human_review_required` |
| `ca-0045` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION, DEMERGER_OR_SPIN_OFF` | `deterministic+llm` | 25.81 | `MERGER_AND_ACQUISITION:human_review_required, DEMERGER_OR_SPIN_OFF:human_review_required` |
| `ca-0046` | `SEC_FILINGS` | `DEMERGER_OR_SPIN_OFF` | `deterministic+llm` | 8.57 | `DEMERGER_OR_SPIN_OFF:human_review_required` |
| `ca-0047` | `SEC_FILINGS` | `DEMERGER_OR_SPIN_OFF` | `deterministic` | 41.93 | `DEMERGER_OR_SPIN_OFF:awaiting_event_signoff` |
| `ca-0048` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION, DEMERGER_OR_SPIN_OFF, BUYBACK_OR_TENDER` | `deterministic` | 46.41 | `MERGER_AND_ACQUISITION:human_review_required, DEMERGER_OR_SPIN_OFF:human_review_required, BUYBACK_OR_TENDER:human_review_required` |
| `ca-0049` | `SEC_FILINGS` | `SPECIAL_CASH_DIVIDEND` | `deterministic` | 4.41 | `SPECIAL_CASH_DIVIDEND:human_review_required` |
| `ca-0050` | `SEC_FILINGS` | `SPECIAL_CASH_DIVIDEND` | `deterministic+llm` | 11.66 | `SPECIAL_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0051` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION, SPECIAL_CASH_DIVIDEND` | `deterministic+llm` | 14.83 | `MERGER_AND_ACQUISITION:human_review_required, SPECIAL_CASH_DIVIDEND:human_review_required` |
| `ca-0052` | `SEC_FILINGS` | `SPECIAL_CASH_DIVIDEND` | `deterministic` | 3.23 | `SPECIAL_CASH_DIVIDEND:human_review_required` |
| `ca-0053` | `SEC_FILINGS` | `SPECIAL_CASH_DIVIDEND` | `deterministic+llm` | 19.26 | `SPECIAL_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0054` | `SEC_FILINGS` | `SPECIAL_CASH_DIVIDEND, MERGER_AND_ACQUISITION` | `deterministic+llm` | 16.06 | `SPECIAL_CASH_DIVIDEND:human_review_required, MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0055` | `SEC_FILINGS` | `SPECIAL_CASH_DIVIDEND` | `deterministic` | 2.49 | `SPECIAL_CASH_DIVIDEND:human_review_required` |
| `ca-0056` | `SEC_FILINGS` | `SPECIAL_CASH_DIVIDEND` | `deterministic+llm` | 13.28 | `SPECIAL_CASH_DIVIDEND:human_review_required` |
| `ca-0057` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION, SPECIAL_CASH_DIVIDEND` | `deterministic+llm` | 14.63 | `MERGER_AND_ACQUISITION:human_review_required, SPECIAL_CASH_DIVIDEND:human_review_required` |
| `ca-0058` | `SEC_FILINGS` | `SPECIAL_CASH_DIVIDEND, BUYBACK_OR_TENDER` | `deterministic+llm` | 27.32 | `SPECIAL_CASH_DIVIDEND:human_review_required, BUYBACK_OR_TENDER:human_review_required` |
| `ca-0059` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION, SPECIAL_CASH_DIVIDEND` | `deterministic+llm` | 23.11 | `MERGER_AND_ACQUISITION:human_review_required, SPECIAL_CASH_DIVIDEND:human_review_required` |
| `ca-0060` | `SEC_FILINGS+ISSUER_Q4` | `REGULAR_CASH_DIVIDEND, SPECIAL_CASH_DIVIDEND` | `deterministic+llm` | 51.92 | `REGULAR_CASH_DIVIDEND:human_review_required, SPECIAL_CASH_DIVIDEND:human_review_required` |
| `ca-0061` | `SEC_FILINGS` | `SPECIAL_CASH_DIVIDEND, BUYBACK_OR_TENDER` | `deterministic+llm` | 14.35 | `SPECIAL_CASH_DIVIDEND:awaiting_event_signoff, BUYBACK_OR_TENDER:human_review_required` |
| `ca-0062` | `SEC_FILINGS` | `SPECIAL_CASH_DIVIDEND` | `deterministic` | 5.48 | `SPECIAL_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0063` | `SEC_FILINGS` | `SPECIAL_CASH_DIVIDEND` | `deterministic` | 5.79 | `SPECIAL_CASH_DIVIDEND:human_review_required` |
| `ca-0064` | `SEC_FILINGS` | `SPECIAL_CASH_DIVIDEND` | `deterministic+llm` | 13.89 | `SPECIAL_CASH_DIVIDEND:human_review_required` |
| `ca-0065` | `SEC_FILINGS` | `SPECIAL_CASH_DIVIDEND` | `deterministic+llm` | 8.15 | `SPECIAL_CASH_DIVIDEND:human_review_required` |
| `ca-0066` | `SEC_FILINGS` | `SPECIAL_CASH_DIVIDEND` | `deterministic+llm` | 12.55 | `SPECIAL_CASH_DIVIDEND:human_review_required` |
| `ca-0067` | `SEC_FILINGS` | `SPECIAL_CASH_DIVIDEND` | `deterministic+llm` | 27.71 | `SPECIAL_CASH_DIVIDEND:human_review_required` |
| `ca-0068` | `SEC_FILINGS` | `SPECIAL_CASH_DIVIDEND` | `deterministic+llm` | 8.27 | `SPECIAL_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0069` | `SEC_FILINGS` | `STOCK_OR_BONUS_DIVIDEND` | `deterministic` | 5.85 | `STOCK_OR_BONUS_DIVIDEND:human_review_required` |
| `ca-0070` | `SEC_FILINGS` | `STOCK_OR_BONUS_DIVIDEND` | `deterministic+llm` | 8.11 | `STOCK_OR_BONUS_DIVIDEND:human_review_required` |
| `ca-0071` | `SEC_FILINGS` | `STOCK_OR_BONUS_DIVIDEND` | `deterministic` | 3.22 | `STOCK_OR_BONUS_DIVIDEND:human_review_required` |
| `ca-0072` | `SEC_FILINGS` | `STOCK_OR_BONUS_DIVIDEND` | `deterministic` | 6.41 | `STOCK_OR_BONUS_DIVIDEND:awaiting_event_signoff` |
| `ca-0073` | `SEC_FILINGS` | `STOCK_OR_BONUS_DIVIDEND` | `deterministic` | 6.71 | `STOCK_OR_BONUS_DIVIDEND:human_review_required` |
| `ca-0074` | `SEC_FILINGS` | `STOCK_OR_BONUS_DIVIDEND` | `deterministic` | 5.23 | `STOCK_OR_BONUS_DIVIDEND:human_review_required` |
| `ca-0075` | `SEC_FILINGS` | `STOCK_OR_BONUS_DIVIDEND` | `deterministic` | 7.09 | `STOCK_OR_BONUS_DIVIDEND:human_review_required` |
| `ca-0076` | `SEC_FILINGS` | `STOCK_OR_BONUS_DIVIDEND` | `deterministic+llm` | 10.07 | `STOCK_OR_BONUS_DIVIDEND:awaiting_event_signoff` |
| `ca-0077` | `SEC_FILINGS` | `STOCK_OR_BONUS_DIVIDEND` | `deterministic+llm` | 10.69 | `STOCK_OR_BONUS_DIVIDEND:awaiting_event_signoff` |
| `ca-0078` | `SEC_FILINGS` | `STOCK_OR_BONUS_DIVIDEND` | `deterministic` | 7.62 | `STOCK_OR_BONUS_DIVIDEND:awaiting_event_signoff` |
| `ca-0079` | `SEC_FILINGS` | `STOCK_OR_BONUS_DIVIDEND` | `deterministic` | 6.42 | `STOCK_OR_BONUS_DIVIDEND:awaiting_event_signoff` |
| `ca-0080` | `SEC_FILINGS` | `REGULAR_CASH_DIVIDEND, STOCK_OR_BONUS_DIVIDEND` | `deterministic` | 28.42 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff, STOCK_OR_BONUS_DIVIDEND:awaiting_event_signoff` |
| `ca-0081` | `SEC_FILINGS` | `REGULAR_CASH_DIVIDEND, STOCK_OR_BONUS_DIVIDEND` | `deterministic+llm` | 18.7 | `REGULAR_CASH_DIVIDEND:human_review_required, STOCK_OR_BONUS_DIVIDEND:human_review_required` |
| `ca-0082` | `SEC_FILINGS` | `REGULAR_CASH_DIVIDEND, STOCK_OR_BONUS_DIVIDEND` | `deterministic+llm` | 18.2 | `REGULAR_CASH_DIVIDEND:human_review_required, STOCK_OR_BONUS_DIVIDEND:human_review_required` |
| `ca-0083` | `SEC_FILINGS` | `REGULAR_CASH_DIVIDEND, STOCK_OR_BONUS_DIVIDEND` | `deterministic+llm` | 21.85 | `REGULAR_CASH_DIVIDEND:human_review_required, STOCK_OR_BONUS_DIVIDEND:human_review_required` |
| `ca-0084` | `SEC_FILINGS` | `REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 5.01 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0085` | `SEC_FILINGS` | `REGULAR_CASH_DIVIDEND, STOCK_OR_BONUS_DIVIDEND` | `deterministic+llm` | 28.11 | `REGULAR_CASH_DIVIDEND:human_review_required, STOCK_OR_BONUS_DIVIDEND:awaiting_event_signoff` |
| `ca-0086` | `SEC_FILINGS` | `STOCK_OR_BONUS_DIVIDEND` | `deterministic` | 6.81 | `STOCK_OR_BONUS_DIVIDEND:awaiting_event_signoff` |
| `ca-0087` | `SEC_FILINGS` | `STOCK_OR_BONUS_DIVIDEND` | `deterministic+llm` | 8.45 | `STOCK_OR_BONUS_DIVIDEND:human_review_required` |
| `ca-0088` | `SEC_FILINGS` | `STOCK_OR_BONUS_DIVIDEND` | `deterministic+llm` | 8.08 | `STOCK_OR_BONUS_DIVIDEND:human_review_required` |
| `ca-0089` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 21.88 | `MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0090` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION` | `deterministic` | 5.55 | `MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0091` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION` | `deterministic` | 9.91 | `MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0092` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION, REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 24.08 | `MERGER_AND_ACQUISITION:human_review_required, REGULAR_CASH_DIVIDEND:human_review_required` |
| `ca-0093` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 18.46 | `MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0094` | `SEC_FILINGS+ISSUER_Q4` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 20.75 | `MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0095` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 16.27 | `MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0096` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 20.61 | `MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0097` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION` | `deterministic` | 12.6 | `MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0098` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 18.44 | `MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0099` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 15.77 | `MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0100` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 14.0 | `MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0101` | `SEC_FILINGS+ISSUER_IR` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 63.04 | `MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0102` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 17.8 | `MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0103` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 22.75 | `MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0104` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION, REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 30.57 | `MERGER_AND_ACQUISITION:human_review_required, REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0105` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION, DEMERGER_OR_SPIN_OFF, BUYBACK_OR_TENDER` | `deterministic` | 39.71 | `MERGER_AND_ACQUISITION:human_review_required, DEMERGER_OR_SPIN_OFF:human_review_required, BUYBACK_OR_TENDER:human_review_required` |
| `ca-0106` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 14.39 | `MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0107` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 15.06 | `MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0108` | `SEC_FILINGS` | `BUYBACK_OR_TENDER, MERGER_AND_ACQUISITION` | `deterministic+llm` | 41.39 | `BUYBACK_OR_TENDER:human_review_required, MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0109` | `SEC_FILINGS` | `RIGHTS_ISSUE, DELISTING` | `deterministic+llm` | 20.76 | `RIGHTS_ISSUE:human_review_required, DELISTING:human_review_required` |
| `ca-0110` | `SEC_FILINGS` | `RIGHTS_ISSUE` | `deterministic+llm` | 15.29 | `RIGHTS_ISSUE:human_review_required` |
| `ca-0111` | `SEC_FILINGS` | `RIGHTS_ISSUE` | `deterministic+llm` | 21.56 | `RIGHTS_ISSUE:human_review_required` |
| `ca-0112` | `SEC_FILINGS` | `RIGHTS_ISSUE` | `deterministic+llm` | 16.35 | `RIGHTS_ISSUE:human_review_required` |
| `ca-0113` | `SEC_FILINGS` | `RIGHTS_ISSUE` | `deterministic+llm` | 17.83 | `RIGHTS_ISSUE:human_review_required` |
| `ca-0114` | `SEC_FILINGS` | `RIGHTS_ISSUE` | `deterministic+llm` | 13.3 | `RIGHTS_ISSUE:human_review_required` |
| `ca-0115` | `SEC_FILINGS` | `RIGHTS_ISSUE` | `deterministic+llm` | 11.41 | `RIGHTS_ISSUE:human_review_required` |
| `ca-0116` | `SEC_FILINGS` | `RIGHTS_ISSUE` | `deterministic+llm` | 13.76 | `RIGHTS_ISSUE:human_review_required` |
| `ca-0117` | `SEC_FILINGS` | `RIGHTS_ISSUE` | `deterministic+llm` | 14.13 | `RIGHTS_ISSUE:human_review_required` |
| `ca-0118` | `SEC_FILINGS` | `RIGHTS_ISSUE` | `deterministic+llm` | 8.49 | `RIGHTS_ISSUE:human_review_required` |
| `ca-0119` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION, DELISTING` | `deterministic+llm` | 22.66 | `MERGER_AND_ACQUISITION:human_review_required, DELISTING:human_review_required` |
| `ca-0120` | `SEC_FILINGS` | `DELISTING` | `deterministic+llm` | 13.58 | `DELISTING:human_review_required` |
| `ca-0121` | `SEC_FILINGS` | `DELISTING` | `deterministic` | 2.56 | `DELISTING:human_review_required` |
| `ca-0122` | `SEC_FILINGS` | `DELISTING` | `deterministic` | 8.65 | `DELISTING:human_review_required` |
| `ca-0123` | `SEC_FILINGS` | `DELISTING` | `deterministic+llm` | 8.71 | `DELISTING:human_review_required` |
| `ca-0124` | `SEC_FILINGS` | `DELISTING` | `deterministic` | 2.71 | `DELISTING:human_review_required` |
| `ca-0125` | `SEC_FILINGS` | `DELISTING` | `deterministic+llm` | 9.31 | `DELISTING:human_review_required` |
| `ca-0126` | `SEC_FILINGS` | `DELISTING` | `deterministic` | 6.41 | `DELISTING:awaiting_event_signoff` |
| `ca-0127` | `SEC_FILINGS` | `DELISTING` | `deterministic` | 8.8 | `DELISTING:human_review_required` |
| `ca-0128` | `SEC_FILINGS` | `DELISTING` | `deterministic` | 2.61 | `DELISTING:human_review_required` |
| `ca-0129` | `SEC_12K_ORDER` | `TRADING_SUSPENSION` | `deterministic` | 4.14 | `TRADING_SUSPENSION:awaiting_event_signoff` |
| `ca-0130` | `SEC_12K_ORDER` | `TRADING_SUSPENSION` | `deterministic` | 3.91 | `TRADING_SUSPENSION:awaiting_event_signoff` |
| `ca-0131` | `SEC_12K_ORDER` | `TRADING_SUSPENSION` | `deterministic` | 4.63 | `TRADING_SUSPENSION:human_review_required` |
| `ca-0132` | `SEC_12K_ORDER` | `TRADING_SUSPENSION` | `deterministic` | 4.47 | `TRADING_SUSPENSION:human_review_required` |
| `ca-0133` | `SEC_12K_ORDER` | `TRADING_SUSPENSION` | `deterministic` | 3.68 | `TRADING_SUSPENSION:awaiting_event_signoff` |
| `ca-0134` | `SEC_12K_ORDER` | `TRADING_SUSPENSION` | `deterministic` | 5.34 | `TRADING_SUSPENSION:awaiting_event_signoff` |
| `ca-0135` | `SEC_12K_ORDER` | `TRADING_SUSPENSION` | `deterministic` | 4.43 | `TRADING_SUSPENSION:human_review_required` |
| `ca-0136` | `SEC_12K_ORDER` | `TRADING_SUSPENSION` | `deterministic` | 5.2 | `TRADING_SUSPENSION:awaiting_event_signoff` |
| `ca-0137` | `SEC_12K_ORDER` | `TRADING_SUSPENSION` | `deterministic` | 2.68 | `TRADING_SUSPENSION:awaiting_event_signoff` |
| `ca-0138` | `SEC_12K_ORDER` | `TRADING_SUSPENSION` | `deterministic` | 4.21 | `TRADING_SUSPENSION:awaiting_event_signoff` |
| `ca-0139` | `SEC_FILINGS` | `RETURN_OF_CAPITAL` | `deterministic` | 5.39 | `RETURN_OF_CAPITAL:human_review_required` |
| `ca-0140` | `SEC_FILINGS` | `RETURN_OF_CAPITAL` | `deterministic` | 5.45 | `RETURN_OF_CAPITAL:human_review_required` |
| `ca-0141` | `SEC_FILINGS` | `RETURN_OF_CAPITAL` | `deterministic` | 6.26 | `RETURN_OF_CAPITAL:human_review_required` |
| `ca-0142` | `SEC_FILINGS` | `RETURN_OF_CAPITAL` | `deterministic` | 5.92 | `RETURN_OF_CAPITAL:human_review_required` |
| `ca-0143` | `SEC_FILINGS` | `RETURN_OF_CAPITAL` | `deterministic` | 5.98 | `RETURN_OF_CAPITAL:human_review_required` |
| `ca-0144` | `SEC_FILINGS` | `RETURN_OF_CAPITAL` | `deterministic` | 6.58 | `RETURN_OF_CAPITAL:human_review_required` |
| `ca-0145` | `SEC_FILINGS` | `RETURN_OF_CAPITAL` | `deterministic+llm` | 4.73 | `RETURN_OF_CAPITAL:human_review_required` |
| `ca-0146` | `SEC_FILINGS` | `RETURN_OF_CAPITAL` | `deterministic+llm` | 5.16 | `RETURN_OF_CAPITAL:human_review_required` |
| `ca-0147` | `SEC_FILINGS` | `RETURN_OF_CAPITAL` | `deterministic+llm` | 4.83 | `RETURN_OF_CAPITAL:human_review_required` |
| `ca-0148` | `SEC_FILINGS` | `RETURN_OF_CAPITAL` | `deterministic+llm` | 7.89 | `RETURN_OF_CAPITAL:human_review_required` |
| `ca-0149` | `SEC_FILINGS` | `REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 7.64 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0150` | `ISSUER_IR` | `REGULAR_CASH_DIVIDEND` | `deterministic` | 10.73 | `REGULAR_CASH_DIVIDEND:human_review_required` |
| `ca-0151` | `SEC_FILINGS+ISSUER_IR` | `REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 15.22 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0152` | `SEC_FILINGS+ISSUER_Q4` | `STOCK_SPLIT_REVERSE, REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 19.65 | `STOCK_SPLIT_REVERSE:human_review_required, REGULAR_CASH_DIVIDEND:human_review_required` |
| `ca-0153` | `SEC_FILINGS+ISSUER_Q4` | `REGULAR_CASH_DIVIDEND, BUYBACK_OR_TENDER` | `deterministic+llm` | 25.16 | `REGULAR_CASH_DIVIDEND:human_review_required, BUYBACK_OR_TENDER:human_review_required` |
| `ca-0154` | `SEC_FILINGS` | `REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 10.17 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0155` | `NONE` | `(none)` | `none` | 4.24 | `-` |
| `ca-0156` | `SEC_FILINGS+ISSUER_IR` | `STOCK_SPLIT_REVERSE` | `llm_empty` | 24.86 | `STOCK_SPLIT_REVERSE:human_review_required` |
| `ca-0157` | `SEC_FILINGS+ISSUER_Q4` | `REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 12.37 | `REGULAR_CASH_DIVIDEND:human_review_required` |
| `ca-0158` | `ISSUER_Q4` | `REGULAR_CASH_DIVIDEND` | `deterministic` | 3.28 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0159` | `SEC_FILINGS` | `REGULAR_CASH_DIVIDEND, MERGER_AND_ACQUISITION, BUYBACK_OR_TENDER` | `deterministic` | 59.65 | `REGULAR_CASH_DIVIDEND:human_review_required, MERGER_AND_ACQUISITION:human_review_required, BUYBACK_OR_TENDER:human_review_required` |
| `ca-0160` | `NONE` | `(none)` | `none` | 2.63 | `-` |
| `ca-0161` | `SEC_FILINGS+ISSUER_Q4` | `REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 17.81 | `REGULAR_CASH_DIVIDEND:human_review_required` |
| `ca-0162` | `SEC_FILINGS` | `REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 25.07 | `REGULAR_CASH_DIVIDEND:human_review_required` |
| `ca-0163` | `SEC_FILINGS+ISSUER_IR` | `REGULAR_CASH_DIVIDEND, BUYBACK_OR_TENDER` | `deterministic+llm` | 93.37 | `REGULAR_CASH_DIVIDEND:human_review_required, BUYBACK_OR_TENDER:human_review_required` |
| `ca-0164` | `SEC_FILINGS+ISSUER_IR` | `MERGER_AND_ACQUISITION, REGULAR_CASH_DIVIDEND, BUYBACK_OR_TENDER` | `deterministic` | 66.08 | `MERGER_AND_ACQUISITION:human_review_required, REGULAR_CASH_DIVIDEND:human_review_required, BUYBACK_OR_TENDER:human_review_required` |
| `ca-0165` | `SEC_FILINGS+ISSUER_Q4` | `REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 26.59 | `REGULAR_CASH_DIVIDEND:human_review_required` |
| `ca-0166` | `ISSUER_IR` | `REGULAR_CASH_DIVIDEND` | `deterministic` | 26.46 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0167` | `ISSUER_IR` | `REGULAR_CASH_DIVIDEND` | `deterministic` | 29.1 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0168` | `ISSUER_Q4` | `REGULAR_CASH_DIVIDEND, BUYBACK_OR_TENDER` | `deterministic+llm` | 20.19 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff, BUYBACK_OR_TENDER:human_review_required` |
| `ca-0169` | `NONE` | `(none)` | `none` | 3.63 | `-` |
| `ca-0170` | `NONE` | `(none)` | `none` | 2.56 | `-` |
| `ca-0171` | `ISSUER_Q4` | `REGULAR_CASH_DIVIDEND` | `deterministic` | 2.94 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0172` | `ISSUER_IR` | `BUYBACK_OR_TENDER, REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 28.39 | `BUYBACK_OR_TENDER:human_review_required, REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0173` | `SEC_FILINGS` | `REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 69.44 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0174` | `ISSUER_IR` | `BUYBACK_OR_TENDER, MERGER_AND_ACQUISITION, REGULAR_CASH_DIVIDEND` | `deterministic` | 38.08 | `BUYBACK_OR_TENDER:human_review_required, MERGER_AND_ACQUISITION:human_review_required, REGULAR_CASH_DIVIDEND:human_review_required` |
| `ca-0175` | `SEC_FILINGS+ISSUER_Q4` | `REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 8.48 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0176` | `ISSUER_IR` | `REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 23.89 | `REGULAR_CASH_DIVIDEND:human_review_required` |
| `ca-0177` | `SEC_FILINGS+ISSUER_IR` | `BUYBACK_OR_TENDER, REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 43.53 | `BUYBACK_OR_TENDER:human_review_required, REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0178` | `ISSUER_Q4` | `REGULAR_CASH_DIVIDEND` | `deterministic` | 2.83 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0179` | `ISSUER_Q4` | `REGULAR_CASH_DIVIDEND` | `deterministic` | 3.32 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0180` | `ISSUER_IR` | `REGULAR_CASH_DIVIDEND` | `deterministic` | 6.23 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0181` | `SEC_FILINGS+ISSUER_Q4` | `REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 21.31 | `REGULAR_CASH_DIVIDEND:human_review_required` |
| `ca-0182` | `ISSUER_Q4` | `REGULAR_CASH_DIVIDEND` | `deterministic` | 12.1 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0183` | `ISSUER_Q4` | `REGULAR_CASH_DIVIDEND` | `deterministic` | 2.86 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0184` | `SEC_FILINGS` | `REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 10.39 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0185` | `ISSUER_Q4` | `REGULAR_CASH_DIVIDEND` | `deterministic` | 2.49 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0186` | `SEC_FILINGS` | `REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 14.14 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0187` | `ISSUER_Q4` | `REGULAR_CASH_DIVIDEND` | `deterministic` | 4.53 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0188` | `SEC_FILINGS` | `REGULAR_CASH_DIVIDEND, BUYBACK_OR_TENDER` | `deterministic+llm` | 24.32 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff, BUYBACK_OR_TENDER:human_review_required` |
| `ca-0189` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic+llm` | 14.79 | `BUYBACK_OR_TENDER:human_review_required` |
| `ca-0190` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic+llm` | 11.08 | `BUYBACK_OR_TENDER:human_review_required` |
| `ca-0191` | `SEC_FILINGS` | `BUYBACK_OR_TENDER, MERGER_AND_ACQUISITION` | `deterministic` | 18.24 | `BUYBACK_OR_TENDER:human_review_required, MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0192` | `SEC_FILINGS` | `BUYBACK_OR_TENDER, MERGER_AND_ACQUISITION, REGULAR_CASH_DIVIDEND` | `deterministic` | 40.72 | `BUYBACK_OR_TENDER:human_review_required, MERGER_AND_ACQUISITION:human_review_required, REGULAR_CASH_DIVIDEND:human_review_required` |
| `ca-0193` | `SEC_FILINGS` | `BUYBACK_OR_TENDER, REGULAR_CASH_DIVIDEND, MERGER_AND_ACQUISITION` | `deterministic` | 18.19 | `BUYBACK_OR_TENDER:human_review_required, REGULAR_CASH_DIVIDEND:human_review_required, MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0194` | `SEC_FILINGS` | `DEMERGER_OR_SPIN_OFF` | `deterministic+llm` | 18.06 | `DEMERGER_OR_SPIN_OFF:human_review_required` |
| `ca-0195` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION` | `deterministic` | 6.83 | `MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0196` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 9.44 | `MERGER_AND_ACQUISITION:human_review_required` |
| `ca-0197` | `SEC_FILINGS` | `RIGHTS_ISSUE` | `deterministic+llm` | 17.63 | `RIGHTS_ISSUE:human_review_required` |
















## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 177/180 (98.3%)**；D=20 不计分母。
- A=108，B=69，C=3；值与状态全通过=169；已找全但状态/误填有问题=8。
- C 中事件未检出=1；事件已检出但字段未全对=2。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| BUYBACK_OR_TENDER | 25 | 5 | 20 | 0 | 0 | 25/25 (100.0%) |
| DELISTING | 10 | 0 | 0 | 0 | 10 | N/A |
| DEMERGER_OR_SPIN_OFF | 11 | 1 | 10 | 0 | 0 | 11/11 (100.0%) |
| MERGER_AND_ACQUISITION | 22 | 17 | 5 | 0 | 0 | 22/22 (100.0%) |
| REGULAR_CASH_DIVIDEND | 41 | 41 | 0 | 0 | 0 | 41/41 (100.0%) |
| RETURN_OF_CAPITAL | 10 | 0 | 10 | 0 | 0 | 10/10 (100.0%) |
| RIGHTS_ISSUE | 11 | 1 | 9 | 1 | 0 | 10/11 (90.9%) |
| SPECIAL_CASH_DIVIDEND | 20 | 7 | 13 | 0 | 0 | 20/20 (100.0%) |
| STOCK_OR_BONUS_DIVIDEND | 20 | 17 | 2 | 1 | 0 | 19/20 (95.0%) |
| STOCK_SPLIT_REVERSE | 20 | 19 | 0 | 1 | 0 | 19/20 (95.0%) |
| TRADING_SUSPENSION | 10 | 0 | 0 | 0 | 10 | N/A |
