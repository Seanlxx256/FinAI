# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T07:30:46Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\r33v4\g\17_AFBI_2026-03-31.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\r33v4\o\17_AFBI_2026-03-31`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `5`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `5/5` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `4/5` (80.0%) | direct-evidence events: `0/1` | derived fields: `1`
- **Status Accuracy**: `9/9` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `5` (cached hits: `0`)
- **Total Input Tokens**: `5249`
- **Total Output Tokens**: `804`
- **Avg Tokens / Call**: input `1049.8`, output `160.8`
- **Avg Tokens / Task**: input `5249.0`, output `804.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_merger_context` | 4 | 0 | 3586 | 754 |
| `route_ca_families` | 1 | 0 | 1663 | 50 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 1/1 (100.0%)**；D=0 不计分母。
- A=1，B=0，C=0；值与状态全通过=1；已找全但状态/误填有问题=0。
- C 中事件未检出=0；事件已检出但字段未全对=0。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| MERGER_AND_ACQUISITION | 1 | 1 | 0 | 0 | 0 | 1/1 (100.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `MERGER_AND_ACQUISITION` | 1 | 1/1 (100%) | 5/5 (100.0%) | 9/9 (100.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION` | `deterministic+llm` | 32.94 | `MERGER_AND_ACQUISITION:human_review_required` |
