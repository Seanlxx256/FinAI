# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-23T08:24:08Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\data\ca-announcement-groundtruth-v3.5-pending-adjudicated-01.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\ca-pending-gt-retest-final-matched-20261223\191_RMBS_2024-05-02`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `5`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `0/2` (0.0%)
- **Value Accuracy (Strict Explicit-Only)**: `0/2` (0.0%) | direct-evidence events: `1/1` | derived fields: `0`
- **Status Accuracy**: `2/3` (66.7%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `8` (cached hits: `2`)
- **Total Input Tokens**: `6235`
- **Total Output Tokens**: `891`
- **Avg Tokens / Call**: input `779.4`, output `111.4`
- **Avg Tokens / Task**: input `6235.0`, output `891.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `choose_next_tool` | 5 | 1 | 3750 | 403 |
| `inspect_buyback_context` | 1 | 0 | 767 | 369 |
| `inspect_merger_context` | 1 | 0 | 1127 | 86 |
| `inspect_return_of_capital_context` | 0 | 1 | 0 | 0 |
| `route_ca_families` | 1 | 0 | 591 | 33 |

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
| `BUYBACK_OR_TENDER` | 1 | 1/1 (100%) | 0/2 (0.0%) | 2/3 (66.7%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `BUYBACK_OR_TENDER, MERGER_AND_ACQUISITION, RETURN_OF_CAPITAL` | `llm_empty` | 61.77 | `BUYBACK_OR_TENDER:human_review_required, MERGER_AND_ACQUISITION:human_review_required, RETURN_OF_CAPITAL:human_review_required` |
