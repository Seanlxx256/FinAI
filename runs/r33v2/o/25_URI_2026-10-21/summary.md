# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T07:02:37Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\r33v2\g\25_URI_2026-10-21.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\r33v2\o\25_URI_2026-10-21`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `2`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `4/4` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `2/4` (50.0%) | direct-evidence events: `0/1` | derived fields: `2`
- **Status Accuracy**: `4/4` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `5` (cached hits: `0`)
- **Total Input Tokens**: `4518`
- **Total Output Tokens**: `645`
- **Avg Tokens / Call**: input `903.6`, output `129.0`
- **Avg Tokens / Task**: input `4518.0`, output `645.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_dividend_context` | 4 | 0 | 3131 | 590 |
| `route_ca_families` | 1 | 0 | 1387 | 55 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 1/1 (100.0%)**；D=0 不计分母。
- A=1，B=0，C=0；值与状态全通过=1；已找全但状态/误填有问题=0。
- C 中事件未检出=0；事件已检出但字段未全对=0。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| REGULAR_CASH_DIVIDEND | 1 | 1 | 0 | 0 | 0 | 1/1 (100.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `REGULAR_CASH_DIVIDEND` | 1 | 1/1 (100%) | 4/4 (100.0%) | 4/4 (100.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS+ISSUER_Q4` | `REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 60.23 | `REGULAR_CASH_DIVIDEND:human_review_required` |
