# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T06:56:22Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\r33v2\g\07_LBTYA_2024-09-09.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\r33v2\o\07_LBTYA_2024-09-09`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `10`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `1/1` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `1/1` (100.0%) | direct-evidence events: `1/1` | derived fields: `0`
- **Status Accuracy**: `6/6` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `8` (cached hits: `1`)
- **Total Input Tokens**: `7081`
- **Total Output Tokens**: `879`
- **Avg Tokens / Call**: input `885.1`, output `109.9`
- **Avg Tokens / Task**: input `7081.0`, output `879.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_merger_context` | 4 | 0 | 3306 | 489 |
| `inspect_spin_off_context` | 3 | 1 | 2579 | 325 |
| `route_ca_families` | 1 | 0 | 1196 | 65 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 1/1 (100.0%)**；D=0 不计分母。
- A=0，B=1，C=0；值与状态全通过=1；已找全但状态/误填有问题=0。
- C 中事件未检出=0；事件已检出但字段未全对=0。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| DEMERGER_OR_SPIN_OFF | 1 | 0 | 1 | 0 | 0 | 1/1 (100.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `DEMERGER_OR_SPIN_OFF` | 1 | 1/1 (100%) | 1/1 (100.0%) | 6/6 (100.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION, DEMERGER_OR_SPIN_OFF` | `deterministic+llm` | 42.06 | `MERGER_AND_ACQUISITION:human_review_required, DEMERGER_OR_SPIN_OFF:human_review_required` |
