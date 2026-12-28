# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-23T07:12:39Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\data\ca-announcement-groundtruth-v3.5-pending-adjudicated-01.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\ca-pending-gt-retest-20261223\095_TCBX_2025-10-22`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `5`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `8/8` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `6/8` (75.0%) | direct-evidence events: `1/1` | derived fields: `2`
- **Status Accuracy**: `8/9` (88.9%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `5` (cached hits: `0`)
- **Total Input Tokens**: `4700`
- **Total Output Tokens**: `651`
- **Avg Tokens / Call**: input `940.0`, output `130.2`
- **Avg Tokens / Task**: input `4700.0`, output `651.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_merger_context` | 4 | 0 | 3139 | 594 |
| `route_ca_families` | 1 | 0 | 1561 | 57 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 1/1 (100.0%)**；D=0 不计分母。
- A=1，B=0，C=0；值与状态全通过=0；已找全但状态/误填有问题=1。
- C 中事件未检出=0；事件已检出但字段未全对=0。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| MERGER_AND_ACQUISITION | 1 | 1 | 0 | 0 | 0 | 1/1 (100.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `MERGER_AND_ACQUISITION` | 1 | 1/1 (100%) | 8/8 (100.0%) | 8/9 (88.9%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS+ISSUER_Q4` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 41.93 | `MERGER_AND_ACQUISITION:human_review_required` |
