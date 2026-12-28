# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-23T08:25:53Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\data\ca-announcement-groundtruth-v3.5-pending-adjudicated-01.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\ca-pending-gt-retest-final-matched-20261223\198_MPTI_2025-02-27`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `0`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `0/1` (0.0%)
- **Value Accuracy (Contract)**: `0/0` (0.0%)
- **Value Accuracy (Strict Explicit-Only)**: `0/0` (0.0%) | direct-evidence events: `0/0` | derived fields: `0`
- **Status Accuracy**: `0/5` (0.0%)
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
| RIGHTS_ISSUE | 1 | 0 | 0 | 1 | 0 | 0/1 (0.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `RIGHTS_ISSUE` | 1 | 0/1 (0%) | N/A | 0/5 (0.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `NONE` | `(none)` | `none` | 39.35 | `-` |
