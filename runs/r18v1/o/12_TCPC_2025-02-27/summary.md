# Blind Multi-CA Workflow B Evaluation Summary

- **Timestamp (UTC)**: `2026-12-22T06:11:56Z`
- **Ground Truth**: `E:\work\_UBS\combined-ca-1218\runs\r18v1\g\12.json`
- **Output Dir**: `E:\work\_UBS\combined-ca-1218\runs\r18v1\o\12_TCPC_2025-02-27`
- **Model**: `deepseek-v4.1-flash` (host: `dashscope.aliyuncs.com`)
- **Tasks Run**: `1`
- **Open Review Queue Items**: `12`

## Overall Benchmark Metrics

- **References Evaluated**: `1`
- **Event Recall**: `1/1` (100.0%)
- **Value Accuracy (Contract)**: `2/3` (66.7%)
- **Value Accuracy (Strict Explicit-Only)**: `1/3` (33.3%) | direct-evidence events: `0/1` | derived fields: `1`
- **Status Accuracy**: `4/4` (100.0%)
- **Fabricated Fields**: `0`

## Token & LLM Call Telemetry

- **Live LLM Calls**: `8` (cached hits: `0`)
- **Total Input Tokens**: `7158`
- **Total Output Tokens**: `1220`
- **Avg Tokens / Call**: input `894.8`, output `152.5`
- **Avg Tokens / Task**: input `7158.0`, output `1220.0`

### By Operation

| Operation | Calls | Cached | Input Tokens | Output Tokens |
|---|---:|---:|---:|---:|
| `inspect_dividend_context` | 3 | 0 | 3386 | 752 |
| `inspect_special_dividend_context` | 4 | 0 | 2161 | 399 |
| `route_ca_families` | 1 | 0 | 1611 | 69 |

## Required 字段完整性（主评分）

- 正确率 **(A+B)/(A+B+C) = 0/1 (0.0%)**；D=0 不计分母。
- A=0，B=0，C=1；值与状态全通过=0；已找全但状态/误填有问题=0。
- C 中事件未检出=0；事件已检出但字段未全对=1。
- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。

| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |
|---|---:|---:|---:|---:|---:|---:|
| SPECIAL_CASH_DIVIDEND | 1 | 0 | 0 | 1 | 0 | 0/1 (0.0%) |

## Per-CA Family Metrics (field-level diagnostics)

| CA Action Type | Events | Event Recall | Value Accuracy | Status Accuracy | Fabricated |
|---|---:|---:|---:|---:|---:|
| `SPECIAL_CASH_DIVIDEND` | 1 | 1/1 (100%) | 2/3 (66.7%) | 4/4 (100.0%) | 0 |

## Per-Task Breakdown

| Task ID | Discovery | Routed Families | Router Mode | Duration (s) | Case States |
|---|---|---|---|---:|---|
| `ca-0000` | `SEC_FILINGS+ISSUER_Q4` | `REGULAR_CASH_DIVIDEND, SPECIAL_CASH_DIVIDEND` | `deterministic+llm` | 84.92 | `REGULAR_CASH_DIVIDEND:human_review_required, SPECIAL_CASH_DIVIDEND:human_review_required` |
