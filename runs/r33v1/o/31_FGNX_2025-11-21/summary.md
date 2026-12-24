# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T06:07:36Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\r33v1\g\31_FGNX_2025-11-21.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\r33v1\o\31_FGNX_2025-11-21`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `1`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `0/2` (0.0%)
- **Value Accuracy (Strict Explicit-Only)**: `0/2` (0.0%) | direct-evidence events: `1/1` | derived fields: `0`
- **Status Accuracy**: `1/2` (50.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `2` (cached hits: `0`)
- **Total Input Tokens**: `1717`
- **Total Output Tokens**: `204`
- **Avg Tokens / Call**: input `858.5`, output `102.0`
- **Avg Tokens / Task**: input `1717.0`, output `204.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_buyback_context` | 2 | 0 | 1717 | 204 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 0/1 (0.0%)**；D=0 不计分母。
- A=0，B=0，C=1；值与状态全通过=0；已找全但状态/误填有问题=0。
- C 中事件未检出=0；事件已检出但字段未全对=1。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| BUYBACK_OR_TENDER | 1 | 0 | 0 | 1 | 0 | 0/1 (0.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `BUYBACK_OR_TENDER` | 1 | 1/1 (100%) | 0/2 (0.0%) | 1/2 (50.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic` | 36.54 | `BUYBACK_OR_TENDER:awaiting_event_signoff` |
