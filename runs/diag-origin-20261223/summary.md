# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-23T06:21:51Z`
- **Ground Truth**: `reports\ca-full229-retest-20261223\groundtruth.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\diag-origin-20261223`
- **Model**: `disabled` (host: `none`)
- **Tasks Run**: `6`
- **Open Review Queue Items**: `8`

## Overall Benchmark Metrics

- **References Evaluated**: `6`
- **Event Recall**: `2/6` (33.3%)
- **Value Accuracy (Contract)**: `5/23` (21.7%)
- **Value Accuracy (Strict Explicit-Only)**: `3/23` (13.0%) | direct-evidence events: `1/2` | derived fields: `2`
- **Status Accuracy**: `5/24` (20.8%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `0` (cached hits: `0`)
- **Total Input Tokens**: `0`
- **Total Output Tokens**: `0`
- **Avg Tokens / Task**: input `0.0`, output `0.0`

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 1/6 (16.7%)**；D=0 不计分母。
- A=1，B=0，C=5；值与状态全通过=1；已找全但状态/误填有问题=0。
- C 中事件未检出=4；事件已检出但字段未全对=1。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| REGULAR_CASH_DIVIDEND | 6 | 1 | 0 | 5 | 0 | 1/6 (16.7%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `REGULAR_CASH_DIVIDEND` | 6 | 2/6 (33%) | 5/23 (21.7%) | 5/24 (20.8%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `ISSUER_IR` | `REGULAR_CASH_DIVIDEND` | `deterministic` | 24.79 | `REGULAR_CASH_DIVIDEND:awaiting_event_signoff` |
| `ca-0001` | `SEC_FILINGS+ISSUER_IR` | `STOCK_SPLIT_REVERSE` | `deterministic` | 19.94 | `STOCK_SPLIT_REVERSE:human_review_required` |
| `ca-0002` | `NONE` | `(none)` | `none` | 14.75 | `-` |
| `ca-0003` | `NONE` | `(none)` | `none` | 10.35 | `-` |
| `ca-0004` | `NONE` | `(none)` | `none` | 9.92 | `-` |
| `ca-0005` | `ISSUER_IR` | `BUYBACK_OR_TENDER, MERGER_AND_ACQUISITION, REGULAR_CASH_DIVIDEND` | `deterministic` | 20.44 | `BUYBACK_OR_TENDER:human_review_required, MERGER_AND_ACQUISITION:human_review_required, REGULAR_CASH_DIVIDEND:human_review_required` |
