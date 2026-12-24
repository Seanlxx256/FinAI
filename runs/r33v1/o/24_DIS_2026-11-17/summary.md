# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T06:06:15Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\r33v1\g\24_DIS_2026-11-17.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\r33v1\o\24_DIS_2026-11-17`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `4`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `3/4` (75.0%)
- **Value Accuracy (Strict Explicit-Only)**: `2/4` (50.0%) | direct-evidence events: `0/1` | derived fields: `1`
- **Status Accuracy**: `4/4` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `5` (cached hits: `0`)
- **Total Input Tokens**: `5331`
- **Total Output Tokens**: `575`
- **Avg Tokens / Call**: input `1066.2`, output `115.0`
- **Avg Tokens / Task**: input `5331.0`, output `575.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_dividend_context` | 4 | 0 | 3724 | 514 |
| `route_ca_families` | 1 | 0 | 1607 | 61 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 0/1 (0.0%)**；D=0 不计分母。
- A=0，B=0，C=1；值与状态全通过=0；已找全但状态/误填有问题=0。
- C 中事件未检出=0；事件已检出但字段未全对=1。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| REGULAR_CASH_DIVIDEND | 1 | 0 | 0 | 1 | 0 | 0/1 (0.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `REGULAR_CASH_DIVIDEND` | 1 | 1/1 (100%) | 3/4 (75.0%) | 4/4 (100.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 41.06 | `REGULAR_CASH_DIVIDEND:human_review_required` |
