# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T06:11:16Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\r18v1\g\15.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\r18v1\o\15_GREH_2025-10-01`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `4`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `3/3` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `3/3` (100.0%) | direct-evidence events: `1/1` | derived fields: `0`
- **Status Accuracy**: `4/4` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `3` (cached hits: `1`)
- **Total Input Tokens**: `2162`
- **Total Output Tokens**: `486`
- **Avg Tokens / Call**: input `720.7`, output `162.0`
- **Avg Tokens / Task**: input `2162.0`, output `486.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_stock_dividend_context` | 2 | 1 | 1096 | 443 |
| `route_ca_families` | 1 | 0 | 1066 | 43 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 1/1 (100.0%)**；D=0 不计分母。
- A=0，B=1，C=0；值与状态全通过=1；已找全但状态/误填有问题=0。
- C 中事件未检出=0；事件已检出但字段未全对=0。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| STOCK_OR_BONUS_DIVIDEND | 1 | 0 | 1 | 0 | 0 | 1/1 (100.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `STOCK_OR_BONUS_DIVIDEND` | 1 | 1/1 (100%) | 3/3 (100.0%) | 4/4 (100.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `STOCK_OR_BONUS_DIVIDEND` | `deterministic+llm` | 19.21 | `STOCK_OR_BONUS_DIVIDEND:human_review_required` |
