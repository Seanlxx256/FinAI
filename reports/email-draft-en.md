# Email draft (English)

**Subject: FinAI Corporate Actions — Point-in-Time Extraction: Results for the First 20 Cases and Interim Conclusions**

---

Hello all,

I'd like to report on the progress, results and conclusions of this round of corporate-action (CA) extraction work.

## 1. Task definition

- Input: `(ticker, announcement date)` only — 40 point-in-time tasks in total
- Output: the complete corporate-action record
- Success criterion: all 5 core fields match exactly — `ticker / announcement date / amount / record date / payment date`

## 2. Capabilities implemented in this round

**a) Multimodal reading of JS pages**
A Chrome headless renderer makes client-side dividend pages readable. Tabular pages went from "zero candidates" to fully parseable (BAC verified exact on all fields).

**b) Extraction layer**
Split-adjusted amounts, "to X from Y" increase phrasing, board-approval dates, installment (multi-tranche) dividends, and related fields.

**c) Reasoning layer (auditable)**
The LLM decides every step and records its chain of thought; a critic reviews each step. The audit trail makes it possible to reconstruct why each step was taken.

**d) Trust layer**
- The rules only provide *hints*; the LLM decides the final answer
- Grounding is normalised comparison: it tolerates formatting differences (whitespace, entities, Unicode) but rejects fabrication
- **Primary sources only** (SEC filings and the issuer's own websites); third-party sources are rejected — official data always has a primary source

## 3. Results for the first 20 cases

| Metric | Value |
|---|---|
| Strict (all 5 fields correct) | **7/20 = 35%** |
| Event-found | 8/20 = 40% |
| Total cost | **$0.0264** (about 2 US cents) |
| Total wall time | 503 s |
| Average per case | $0.0013 / ~25 s |

## 4. Comparison with v8 (important)

On the **same 20 events** and the **same strict metric**: **v8 = 7/20, current = 7/20** — a net wash.

However, *which* cases pass has changed:

- **Fixed (3)**: APH-08-06 and APH-10-28 (full-field extractor), BAC (renderer)
- **Broken (3)**: HPE and MA (the discovery layer read only 2 documents), DIS tranche 2 (the evaluation tool does not expand `competing_components`)

Please note: the earlier "42.5%" figure was the *looser* "event-found" metric. The 35% here is the *stricter* "all 5 fields" metric; the two are not directly comparable.

## 5. Key conclusion

Of the 13 failures:

| Category | Count | Nature |
|---|---|---|
| Access layer (robots denial / HTTP error / JS navigation) | 8 | Data unreachable |
| Extraction layer (document found, fields incomplete) | 4 | Capability gap |
| Evaluation boundary (DIS two tranches) | 1 | Tooling gap |

**The bottleneck is "cannot get the data", not "cannot reason".** Improving the access layer will yield far more than improving the reasoning layer.

## 6. Next steps

1. **Access layer (highest return)**: robots back-off and retry, JS navigation rendering, persistent archives
2. **Extraction layer**: HPE (only `payment_date` missing), GOOGL (`amount` / `record_date` missing)
3. **Run the remaining 20 cases and then all 40**, producing the full report with per-case cost breakdown

Attachment: the full 20-case comparison workbook (`incident-first20.xlsx`), including all ground-truth fields, agent results, token/cost/time, and failure reasons.

Comments and corrections welcome.

Best regards,

XX
2026-12-08
