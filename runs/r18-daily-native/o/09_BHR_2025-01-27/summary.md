# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T08:30:46Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\r18-daily-native\g\09.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\r18-daily-native\o\09_BHR_2025-01-27`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `3`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `3/3` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `2/3` (66.7%) | direct-evidence events: `0/1` | derived fields: `1`
- **Status Accuracy**: `5/5` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `2` (cached hits: `0`)
- **Total Input Tokens**: `2113`
- **Total Output Tokens**: `291`
- **Avg Tokens / Call**: input `1056.5`, output `145.5`
- **Avg Tokens / Task**: input `2113.0`, output `291.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_return_of_capital_context` | 2 | 0 | 2113 | 291 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 1/1 (100.0%)**；D=0 不计分母。
- A=0，B=1，C=0；值与状态全通过=1；已找全但状态/误填有问题=0。
- C 中事件未检出=0；事件已检出但字段未全对=0。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| RETURN_OF_CAPITAL | 1 | 0 | 1 | 0 | 0 | 1/1 (100.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `RETURN_OF_CAPITAL` | 1 | 1/1 (100%) | 3/3 (100.0%) | 5/5 (100.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `RETURN_OF_CAPITAL` | `deterministic` | 11.32 | `RETURN_OF_CAPITAL:human_review_required` |
