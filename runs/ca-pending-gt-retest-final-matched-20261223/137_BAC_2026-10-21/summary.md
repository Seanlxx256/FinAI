# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-23T08:24:21Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\data\ca-announcement-groundtruth-v3.5-pending-adjudicated-01.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\ca-pending-gt-retest-final-matched-20261223\137_BAC_2026-10-21`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `4`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `0/1` (0.0%)
- **Value Accuracy (Contract)**: `0/4` (0.0%)
- **Value Accuracy (Strict Explicit-Only)**: `0/4` (0.0%) | direct-evidence events: `0/0` | derived fields: `0`
- **Status Accuracy**: `0/4` (0.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `7` (cached hits: `0`)
- **Total Input Tokens**: `5651`
- **Total Output Tokens**: `657`
- **Avg Tokens / Call**: input `807.3`, output `93.9`
- **Avg Tokens / Task**: input `5651.0`, output `657.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `choose_next_tool` | 2 | 0 | 1495 | 164 |
| `inspect_split_context` | 4 | 0 | 2873 | 447 |
| `route_ca_families` | 1 | 0 | 1283 | 46 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 0/1 (0.0%)**；D=0 不计分母。
- A=0，B=0，C=1；值与状态全通过=0；已找全但状态/误填有问题=0。
- C 中事件未检出=1；事件已检出但字段未全对=0。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| REGULAR_CASH_DIVIDEND | 1 | 0 | 0 | 1 | 0 | 0/1 (0.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `REGULAR_CASH_DIVIDEND` | 1 | 0/1 (0%) | 0/4 (0.0%) | 0/4 (0.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS+ISSUER_IR` | `STOCK_SPLIT_REVERSE` | `llm_empty` | 114.85 | `STOCK_SPLIT_REVERSE:human_review_required` |
