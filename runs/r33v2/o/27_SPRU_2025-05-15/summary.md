# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T07:03:09Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\r33v2\g\27_SPRU_2025-05-15.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\r33v2\o\27_SPRU_2025-05-15`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `8`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `1/1` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `1/1` (100.0%) | direct-evidence events: `1/1` | derived fields: `0`
- **Status Accuracy**: `1/1` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `7` (cached hits: `0`)
- **Total Input Tokens**: `5573`
- **Total Output Tokens**: `674`
- **Avg Tokens / Call**: input `796.1`, output `96.3`
- **Avg Tokens / Task**: input `5573.0`, output `674.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_buyback_context` | 2 | 0 | 1682 | 208 |
| `inspect_dividend_context` | 2 | 0 | 1238 | 242 |
| `inspect_merger_context` | 2 | 0 | 1781 | 191 |
| `route_ca_families` | 1 | 0 | 872 | 33 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 1/1 (100.0%)**；D=0 不计分母。
- A=1，B=0，C=0；值与状态全通过=1；已找全但状态/误填有问题=0。
- C 中事件未检出=0；事件已检出但字段未全对=0。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| BUYBACK_OR_TENDER | 1 | 1 | 0 | 0 | 0 | 1/1 (100.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `BUYBACK_OR_TENDER` | 1 | 1/1 (100%) | 1/1 (100.0%) | 1/1 (100.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `BUYBACK_OR_TENDER, REGULAR_CASH_DIVIDEND, MERGER_AND_ACQUISITION` | `deterministic` | 31.04 | `BUYBACK_OR_TENDER:human_review_required, REGULAR_CASH_DIVIDEND:human_review_required, MERGER_AND_ACQUISITION:human_review_required` |
