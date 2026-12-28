# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T06:06:35Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\r33v1\g\26_WDC_2026-10-22.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\r33v1\o\26_WDC_2026-10-22`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `1`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `3/3` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `2/3` (66.7%) | direct-evidence events: `0/1` | derived fields: `2`
- **Status Accuracy**: `3/4` (75.0%)
- **Fabricated Fields**: `1`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `3` (cached hits: `0`)
- **Total Input Tokens**: `2419`
- **Total Output Tokens**: `325`
- **Avg Tokens / Call**: input `806.3`, output `108.3`
- **Avg Tokens / Task**: input `2419.0`, output `325.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_dividend_context` | 2 | 0 | 1540 | 260 |
| `route_ca_families` | 1 | 0 | 879 | 65 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 1/1 (100.0%)**；D=0 不计分母。
- A=0，B=1，C=0；值与状态全通过=0；已找全但状态/误填有问题=1。
- C 中事件未检出=0；事件已检出但字段未全对=0。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| REGULAR_CASH_DIVIDEND | 1 | 0 | 1 | 0 | 0 | 1/1 (100.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `REGULAR_CASH_DIVIDEND` | 1 | 1/1 (100%) | 3/3 (100.0%) | 3/4 (75.0%) | 1 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `REGULAR_CASH_DIVIDEND` | `deterministic+llm` | 25.95 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
