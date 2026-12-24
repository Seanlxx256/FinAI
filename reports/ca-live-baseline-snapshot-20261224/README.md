# CA live baseline snapshot — 2026-12-24 (clean 229 run)

This is the durable webapp source for the **no-postprocessing live baseline**
on `gpt-6.1-sol`, four workers, pypdf available and exchange-notice recovery
default-on.

- Required completeness: **206/229 = 89.96%**; A/B/C/D = 119/87/23/0.
- Event found 219/229; contract value 701/746; strict explicit 564/746;
  status 917/976; fabricated 9.
- 229/229 completed, 0 failed/timeout; wall 2691.15s; 818 calls
  (76 cached), 656,412 input / 138,942 output tokens.
- This snapshot is a **single uninterrupted no-postprocessing run**, unlike the
  offline-repaired 219/229 diagnostic snapshot in
  `reports/ca-11-blind-snapshot/`.
- Source run (local ignored): `runs/ca-live-baseline-4w-exnotices-20261224/`.
- Method and history: `reports/ca-live-baseline-20261224/README.md`.
- Machine-readable summary: `reports/ca-live-baseline-20261224/summary.json`.
