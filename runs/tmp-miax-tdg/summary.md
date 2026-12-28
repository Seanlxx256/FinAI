# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-23T07:47:31Z`
- **Ground Truth**: `reports\ca-full229-retest-20261223\groundtruth.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\tmp-miax-tdg`
- **Model**: `disabled` (host: `none`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `12`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `4/4` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `3/4` (75.0%) | direct-evidence events: `0/1` | derived fields: `1`
- **Status Accuracy**: `4/4` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `0` (cached hits: `0`)
- **Total Input Tokens**: `0`
- **Total Output Tokens**: `0`
- **Avg Tokens / Task**: input `0.0`, output `0.0`

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 1/1 (100.0%)**；D=0 不计分母。
- A=1，B=0，C=0；值与状态全通过=1；已找全但状态/误填有问题=0。
- C 中事件未检出=0；事件已检出但字段未全对=0。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| SPECIAL_CASH_DIVIDEND | 1 | 1 | 0 | 0 | 0 | 1/1 (100.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `SPECIAL_CASH_DIVIDEND` | 1 | 1/1 (100%) | 4/4 (100.0%) | 4/4 (100.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS+MIAX_OCC_NOTICE` | `MERGER_AND_ACQUISITION, BUYBACK_OR_TENDER, SPECIAL_CASH_DIVIDEND` | `deterministic` | 26.5 | `MERGER_AND_ACQUISITION:human_review_required, BUYBACK_OR_TENDER:human_review_required, SPECIAL_CASH_DIVIDEND:human_review_required` |
