# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T16:30:21Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\operational19-v4-r2\g\17.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\operational19-v4-r2\o\17_LAWR_2025-10-22`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `0`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `0/1` (0.0%)
- **Value Accuracy (Contract)**: `0/3` (0.0%)
- **Value Accuracy (Strict Explicit-Only)**: `0/3` (0.0%) | direct-evidence events: `0/0` | derived fields: `0`
- **Status Accuracy**: `1/4` (25.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `0` (cached hits: `0`)
- **Total Input Tokens**: `0`
- **Total Output Tokens**: `0`
- **Avg Tokens / Task**: input `0.0`, output `0.0`

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 0/1 (0.0%)**；D=0 不计分母。
- A=0，B=0，C=1；值与状态全通过=0；已找全但状态/误填有问题=0。
- C 中事件未检出=1；事件已检出但字段未全对=0。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| TRADING_SUSPENSION | 1 | 0 | 0 | 1 | 0 | 0/1 (0.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `TRADING_SUSPENSION` | 1 | 0/1 (0%) | 0/3 (0.0%) | 1/4 (25.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `NONE` | `(none)` | `none` | 2.42 | `-` |
