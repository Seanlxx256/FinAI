# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T16:36:32Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\operational19-v4-r3\g\04.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\operational19-v4-r3\o\04_HYZN_2025-02-20`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `1`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `0/1` (0.0%)
- **Value Accuracy (Strict Explicit-Only)**: `0/1` (0.0%) | direct-evidence events: `1/1` | derived fields: `0`
- **Status Accuracy**: `0/1` (0.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `3` (cached hits: `1`)
- **Total Input Tokens**: `2081`
- **Total Output Tokens**: `308`
- **Avg Tokens / Call**: input `693.7`, output `102.7`
- **Avg Tokens / Task**: input `2081.0`, output `308.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_delisting_context` | 2 | 1 | 1025 | 257 |
| `route_ca_families` | 1 | 0 | 1056 | 51 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 0/1 (0.0%)**；D=0 不计分母。
- A=0，B=0，C=1；值与状态全通过=0；已找全但状态/误填有问题=0。
- C 中事件未检出=0；事件已检出但字段未全对=1。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| DELISTING | 1 | 0 | 0 | 1 | 0 | 0/1 (0.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `DELISTING` | 1 | 1/1 (100%) | 0/1 (0.0%) | 0/1 (0.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `DELISTING` | `deterministic+llm` | 6.21 | `DELISTING:human_review_required` |
