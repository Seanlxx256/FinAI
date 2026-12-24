# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T07:00:18Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\r33v2\g\16_UNP_2025-07-29.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\r33v2\o\16_UNP_2025-07-29`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `3`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `8/8` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `6/8` (75.0%) | direct-evidence events: `0/1` | derived fields: `2`
- **Status Accuracy**: `9/9` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `7` (cached hits: `0`)
- **Total Input Tokens**: `7135`
- **Total Output Tokens**: `1025`
- **Avg Tokens / Call**: input `1019.3`, output `146.4`
- **Avg Tokens / Task**: input `7135.0`, output `1025.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `choose_next_tool` | 2 | 0 | 2480 | 265 |
| `inspect_merger_context` | 4 | 0 | 3306 | 709 |
| `route_ca_families` | 1 | 0 | 1349 | 51 |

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
| `MERGER_AND_ACQUISITION` | 1 | 1/1 (100%) | 8/8 (100.0%) | 9/9 (100.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS+ISSUER_IR` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 139.67 | `MERGER_AND_ACQUISITION:human_review_required` |
