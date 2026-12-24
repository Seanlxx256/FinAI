# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T16:59:41Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\operational19-v5-fix8-final\g\01.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\operational19-v5-fix8-final\o\01_INDV_2025-06-02`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `1`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `1/1` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `1/1` (100.0%) | direct-evidence events: `1/1` | derived fields: `0`
- **Status Accuracy**: `1/1` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `2` (cached hits: `0`)
- **Total Input Tokens**: `1918`
- **Total Output Tokens**: `197`
- **Avg Tokens / Call**: input `959.0`, output `98.5`
- **Avg Tokens / Task**: input `1918.0`, output `197.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_delisting_context` | 1 | 0 | 687 | 134 |
| `route_ca_families` | 1 | 0 | 1231 | 63 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 1/1 (100.0%)**；D=0 不计分母。
- A=1，B=0，C=0；值与状态全通过=1；已找全但状态/误填有问题=0。
- C 中事件未检出=0；事件已检出但字段未全对=0。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| DELISTING | 1 | 1 | 0 | 0 | 0 | 1/1 (100.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `DELISTING` | 1 | 1/1 (100%) | 1/1 (100.0%) | 1/1 (100.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `DELISTING` | `deterministic+llm` | 9.04 | `DELISTING:awaiting_event_signoff` |
