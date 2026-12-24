# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T07:34:50Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\r33v4\g\23_GNL_2026-02-02.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\r33v4\o\23_GNL_2026-02-02`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `3`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `3/3` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `3/3` (100.0%) | direct-evidence events: `1/1` | derived fields: `0`
- **Status Accuracy**: `5/5` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `3` (cached hits: `0`)
- **Total Input Tokens**: `2316`
- **Total Output Tokens**: `308`
- **Avg Tokens / Call**: input `772.0`, output `102.7`
- **Avg Tokens / Task**: input `2316.0`, output `308.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_return_of_capital_context` | 2 | 0 | 1538 | 261 |
| `route_ca_families` | 1 | 0 | 778 | 47 |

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
| `ca-0000` | `SEC_FILINGS` | `RETURN_OF_CAPITAL` | `deterministic+llm` | 51.77 | `RETURN_OF_CAPITAL:human_review_required` |
