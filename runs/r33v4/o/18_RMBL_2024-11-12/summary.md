# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T07:31:44Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\r33v4\g\18_RMBL_2024-11-12.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\r33v4\o\18_RMBL_2024-11-12`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `7`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `4/4` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `4/4` (100.0%) | direct-evidence events: `1/1` | derived fields: `0`
- **Status Accuracy**: `5/5` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `5` (cached hits: `0`)
- **Total Input Tokens**: `4099`
- **Total Output Tokens**: `807`
- **Avg Tokens / Call**: input `819.8`, output `161.4`
- **Avg Tokens / Task**: input `4099.0`, output `807.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_rights_issue_context` | 4 | 0 | 2684 | 761 |
| `route_ca_families` | 1 | 0 | 1415 | 46 |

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
| `RIGHTS_ISSUE` | 1 | 1/1 (100%) | 4/4 (100.0%) | 5/5 (100.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `RIGHTS_ISSUE` | `deterministic+llm` | 57.59 | `RIGHTS_ISSUE:human_review_required` |
