# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T06:58:13Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\r33v2\g\15_PAYX_2025-01-07.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\r33v2\o\15_PAYX_2025-01-07`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `6`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `5/5` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `5/5` (100.0%) | direct-evidence events: `1/1` | derived fields: `0`
- **Status Accuracy**: `9/9` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `7` (cached hits: `0`)
- **Total Input Tokens**: `7018`
- **Total Output Tokens**: `876`
- **Avg Tokens / Call**: input `1002.6`, output `125.1`
- **Avg Tokens / Task**: input `7018.0`, output `876.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `choose_next_tool` | 2 | 0 | 2183 | 223 |
| `inspect_merger_context` | 4 | 0 | 3454 | 601 |
| `route_ca_families` | 1 | 0 | 1381 | 52 |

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
| `MERGER_AND_ACQUISITION` | 1 | 1/1 (100%) | 5/5 (100.0%) | 9/9 (100.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS+ISSUER_IR` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 56.59 | `MERGER_AND_ACQUISITION:human_review_required` |
