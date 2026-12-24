# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T08:30:12Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\r18-daily-native\g\05.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\r18-daily-native\o\05_COLB_2025-04-23`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `2`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `6/6` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `5/6` (83.3%) | direct-evidence events: `1/1` | derived fields: `1`
- **Status Accuracy**: `9/9` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `5` (cached hits: `0`)
- **Total Input Tokens**: `5084`
- **Total Output Tokens**: `545`
- **Avg Tokens / Call**: input `1016.8`, output `109.0`
- **Avg Tokens / Task**: input `5084.0`, output `545.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_merger_context` | 4 | 0 | 3560 | 497 |
| `route_ca_families` | 1 | 0 | 1524 | 48 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 1/1 (100.0%)**；D=0 不计分母。
- A=1，B=0，C=0；值与状态全通过=1；已找全但状态/误填有问题=0。
- C 中事件未检出=0；事件已检出但字段未全对=0。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| MERGER_AND_ACQUISITION | 1 | 1 | 0 | 0 | 0 | 1/1 (100.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `MERGER_AND_ACQUISITION` | 1 | 1/1 (100%) | 6/6 (100.0%) | 9/9 (100.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 28.54 | `MERGER_AND_ACQUISITION:human_review_required` |
