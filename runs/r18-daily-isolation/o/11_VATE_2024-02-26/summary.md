# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T08:22:50Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\r18-daily-isolation\g\11.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\r18-daily-isolation\o\11_VATE_2024-02-26`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `19`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `3/3` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `2/3` (66.7%) | direct-evidence events: `0/1` | derived fields: `1`
- **Status Accuracy**: `5/5` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `6` (cached hits: `8`)
- **Total Input Tokens**: `0`
- **Total Output Tokens**: `0`
- **Avg Tokens / Call**: input `0.0`, output `0.0`
- **Avg Tokens / Task**: input `0.0`, output `0.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_delisting_context` | 2 | 1 | 0 | 0 |
| `inspect_dividend_context` | 0 | 3 | 0 | 0 |
| `inspect_merger_context` | 0 | 3 | 0 | 0 |
| `inspect_rights_issue_context` | 3 | 0 | 0 | 0 |
| `route_ca_families` | 1 | 1 | 0 | 0 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 1/1 (100.0%)**；D=0 不计分母。
- A=0，B=1，C=0；值与状态全通过=1；已找全但状态/误填有问题=0。
- C 中事件未检出=0；事件已检出但字段未全对=0。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| RIGHTS_ISSUE | 1 | 0 | 1 | 0 | 0 | 1/1 (100.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `RIGHTS_ISSUE` | 1 | 1/1 (100%) | 3/3 (100.0%) | 5/5 (100.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `RIGHTS_ISSUE, DELISTING, MERGER_AND_ACQUISITION, REGULAR_CASH_DIVIDEND` | `deterministic` | 14.69 | `RIGHTS_ISSUE:human_review_required, DELISTING:human_review_required, MERGER_AND_ACQUISITION:human_review_required, REGULAR_CASH_DIVIDEND:human_review_required` |
