# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-24T03:20:51Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\reports\ca-final-target-retest-20261223\groundtruth-229-candidate.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\ca-sec-t1-target-retest-20261224\ABIO_2024-08-27`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `14`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `4/4` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `3/4` (75.0%) | direct-evidence events: `0/1` | derived fields: `1`
- **Status Accuracy**: `4/4` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `8` (cached hits: `5`)
- **Total Input Tokens**: `6260`
- **Total Output Tokens**: `1317`
- **Avg Tokens / Call**: input `782.5`, output `164.6`
- **Avg Tokens / Task**: input `6260.0`, output `1317.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_merger_context` | 2 | 2 | 1534 | 457 |
| `inspect_special_dividend_context` | 3 | 1 | 2195 | 566 |
| `inspect_split_context` | 2 | 2 | 1302 | 212 |
| `route_ca_families` | 1 | 0 | 1229 | 82 |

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
| `ca-0000` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION, SPECIAL_CASH_DIVIDEND, STOCK_SPLIT_REVERSE` | `deterministic+llm` | 86.48 | `MERGER_AND_ACQUISITION:human_review_required, SPECIAL_CASH_DIVIDEND:awaiting_event_signoff, STOCK_SPLIT_REVERSE:human_review_required` |
