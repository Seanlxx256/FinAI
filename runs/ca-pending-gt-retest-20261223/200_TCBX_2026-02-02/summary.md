# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-23T07:11:15Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\data\ca-announcement-groundtruth-v3.5-pending-adjudicated-01.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\ca-pending-gt-retest-20261223\200_TCBX_2026-02-02`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `5`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `6/7` (85.7%)
- **Value Accuracy (Strict Explicit-Only)**: `5/7` (71.4%) | direct-evidence events: `0/1` | derived fields: `1`
- **Status Accuracy**: `7/9` (77.8%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `5` (cached hits: `0`)
- **Total Input Tokens**: `4971`
- **Total Output Tokens**: `926`
- **Avg Tokens / Call**: input `994.2`, output `185.2`
- **Avg Tokens / Task**: input `4971.0`, output `926.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_merger_context` | 4 | 0 | 3673 | 869 |
| `route_ca_families` | 1 | 0 | 1298 | 57 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 0/1 (0.0%)**；D=0 不计分母。
- A=0，B=0，C=1；值与状态全通过=0；已找全但状态/误填有问题=0。
- C 中事件未检出=0；事件已检出但字段未全对=1。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| MERGER_AND_ACQUISITION | 1 | 0 | 0 | 1 | 0 | 0/1 (0.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `MERGER_AND_ACQUISITION` | 1 | 1/1 (100%) | 6/7 (85.7%) | 7/9 (77.8%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS+ISSUER_Q4` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 27.85 | `MERGER_AND_ACQUISITION:human_review_required` |
