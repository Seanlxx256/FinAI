# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-23T07:10:11Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\data\ca-announcement-groundtruth-v3.5-pending-adjudicated-01.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\ca-pending-gt-retest-20261223\194_HON_2026-06-05`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `6`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `3/4` (75.0%)
- **Value Accuracy (Strict Explicit-Only)**: `3/4` (75.0%) | direct-evidence events: `1/1` | derived fields: `0`
- **Status Accuracy**: `6/6` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `5` (cached hits: `0`)
- **Total Input Tokens**: `3239`
- **Total Output Tokens**: `750`
- **Avg Tokens / Call**: input `647.8`, output `150.0`
- **Avg Tokens / Task**: input `3239.0`, output `750.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_spin_off_context` | 2 | 0 | 1234 | 367 |
| `inspect_split_context` | 2 | 0 | 1221 | 328 |
| `route_ca_families` | 1 | 0 | 784 | 55 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 0/1 (0.0%)**；D=0 不计分母。
- A=0，B=0，C=1；值与状态全通过=0；已找全但状态/误填有问题=0。
- C 中事件未检出=0；事件已检出但字段未全对=1。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| DEMERGER_OR_SPIN_OFF | 1 | 0 | 0 | 1 | 0 | 0/1 (0.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `DEMERGER_OR_SPIN_OFF` | 1 | 1/1 (100%) | 3/4 (75.0%) | 6/6 (100.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `DEMERGER_OR_SPIN_OFF, STOCK_SPLIT_REVERSE` | `deterministic+llm` | 12.96 | `DEMERGER_OR_SPIN_OFF:human_review_required, STOCK_SPLIT_REVERSE:human_review_required` |
