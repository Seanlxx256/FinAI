# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T07:28:06Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\r33v4\g\08_DD_2024-05-22.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\r33v4\o\08_DD_2024-05-22`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `13`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `1/1` (100.0%)
- **Value Accuracy (Strict Explicit-Only)**: `1/1` (100.0%) | direct-evidence events: `1/1` | derived fields: `0`
- **Status Accuracy**: `6/6` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `8` (cached hits: `5`)
- **Total Input Tokens**: `6468`
- **Total Output Tokens**: `827`
- **Avg Tokens / Call**: input `808.5`, output `103.4`
- **Avg Tokens / Task**: input `6468.0`, output `827.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_buyback_context` | 0 | 4 | 0 | 0 |
| `inspect_merger_context` | 4 | 0 | 3496 | 456 |
| `inspect_spin_off_context` | 3 | 1 | 1891 | 314 |
| `route_ca_families` | 1 | 0 | 1081 | 57 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 1/1 (100.0%)**；D=0 不计分母。
- A=0，B=1，C=0；值与状态全通过=1；已找全但状态/误填有问题=0。
- C 中事件未检出=0；事件已检出但字段未全对=0。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| DEMERGER_OR_SPIN_OFF | 1 | 0 | 1 | 0 | 0 | 1/1 (100.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `DEMERGER_OR_SPIN_OFF` | 1 | 1/1 (100%) | 1/1 (100.0%) | 6/6 (100.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS` | `MERGER_AND_ACQUISITION, DEMERGER_OR_SPIN_OFF, BUYBACK_OR_TENDER` | `deterministic` | 38.34 | `MERGER_AND_ACQUISITION:human_review_required, DEMERGER_OR_SPIN_OFF:human_review_required, BUYBACK_OR_TENDER:human_review_required` |
