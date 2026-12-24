# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T08:22:35Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\r18-daily-isolation\g\10.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\r18-daily-isolation\o\10_LEE_2025-11-10`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `34`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `3/3` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `3/3` (100.0%) | direct-evidence events: `1/1` | derived fields: `0`
- **Status Accuracy**: `5/5` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `4` (cached hits: `19`)
- **Total Input Tokens**: `0`
- **Total Output Tokens**: `0`
- **Avg Tokens / Call**: input `0.0`, output `0.0`
- **Avg Tokens / Task**: input `0.0`, output `0.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_buyback_context` | 1 | 3 | 0 | 0 |
| `inspect_merger_context` | 0 | 4 | 0 | 0 |
| `inspect_return_of_capital_context` | 0 | 1 | 0 | 0 |
| `inspect_rights_issue_context` | 2 | 2 | 0 | 0 |
| `inspect_split_context` | 0 | 4 | 0 | 0 |
| `inspect_stock_dividend_context` | 0 | 4 | 0 | 0 |
| `route_ca_families` | 1 | 1 | 0 | 0 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 1/1 (100.0%)**；D=0 不计分母。
- A=0，B=1，C=0；值与状态全通过=1；已找全但状态/误填有问题=0。
- C 中事件未检出=0；事件已检出但字段未全对=0。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| RIGHTS_ISSUE | 1 | 0 | 1 | 0 | 0 | 1/1 (100.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `RIGHTS_ISSUE` | 1 | 1/1 (100%) | 3/3 (100.0%) | 5/5 (100.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `RIGHTS_ISSUE, BUYBACK_OR_TENDER, MERGER_AND_ACQUISITION, STOCK_OR_BONUS_DIVIDEND, STOCK_SPLIT_REVERSE, RETURN_OF_CAPITAL` | `deterministic` | 57.45 | `RIGHTS_ISSUE:human_review_required, BUYBACK_OR_TENDER:human_review_required, MERGER_AND_ACQUISITION:human_review_required, STOCK_OR_BONUS_DIVIDEND:human_review_required, STOCK_SPLIT_REVERSE:human_review_required, RETURN_OF_CAPITAL:human_review_required` |
