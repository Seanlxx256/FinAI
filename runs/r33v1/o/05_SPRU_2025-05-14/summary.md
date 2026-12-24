# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T06:00:08Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\r33v1\g\05_SPRU_2025-05-14.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\r33v1\o\05_SPRU_2025-05-14`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `13`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `1/1` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `1/1` (100.0%) | direct-evidence events: `1/1` | derived fields: `0`
- **Status Accuracy**: `2/3` (66.7%)
- **Fabricated Fields**: `1`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `5` (cached hits: `0`)
- **Total Input Tokens**: `5037`
- **Total Output Tokens**: `568`
- **Avg Tokens / Call**: input `1007.4`, output `113.6`
- **Avg Tokens / Task**: input `5037.0`, output `568.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_buyback_context` | 4 | 0 | 3656 | 511 |
| `route_ca_families` | 1 | 0 | 1381 | 57 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 1/1 (100.0%)**；D=0 不计分母。
- A=0，B=1，C=0；值与状态全通过=0；已找全但状态/误填有问题=1。
- C 中事件未检出=0；事件已检出但字段未全对=0。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| BUYBACK_OR_TENDER | 1 | 0 | 1 | 0 | 0 | 1/1 (100.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `BUYBACK_OR_TENDER` | 1 | 1/1 (100%) | 1/1 (100.0%) | 2/3 (66.7%) | 1 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `BUYBACK_OR_TENDER` | `deterministic+llm` | 31.22 | `BUYBACK_OR_TENDER:human_review_required` |
