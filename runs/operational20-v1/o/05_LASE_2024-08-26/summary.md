# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T14:36:27Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\operational20-v1\g\05.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\operational20-v1\o\05_LASE_2024-08-26`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `1`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `2/2` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `2/2` (100.0%) | direct-evidence events: `1/1` | derived fields: `0`
- **Status Accuracy**: `2/4` (50.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `1` (cached hits: `0`)
- **Total Input Tokens**: `585`
- **Total Output Tokens**: `99`
- **Avg Tokens / Call**: input `585.0`, output `99.0`
- **Avg Tokens / Task**: input `585.0`, output `99.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_delisting_context` | 1 | 0 | 585 | 99 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 1/1 (100.0%)**；D=0 不计分母。
- A=0，B=1，C=0；值与状态全通过=0；已找全但状态/误填有问题=1。
- C 中事件未检出=0；事件已检出但字段未全对=0。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| DELISTING | 1 | 0 | 1 | 0 | 0 | 1/1 (100.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `DELISTING` | 1 | 1/1 (100%) | 2/2 (100.0%) | 2/4 (50.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `DELISTING` | `deterministic` | 5.26 | `DELISTING:human_review_required` |
