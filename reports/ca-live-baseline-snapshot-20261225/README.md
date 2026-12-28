# CA live baseline snapshot — 2026-12-25 (default web-search run)

Durable webapp source for the **default-config** no-postprocessing live
baseline: `gpt-6.1-sol`, 4 workers, pypdf available, exchange-notice recovery
default-on, web-search fallback default-on (three targeted queries, 60k
per-case token cap).

- Required completeness: **209/229 = 91.27%**; A/B/C/D = 123/86/20/0.
- Event found 223/229; contract value 713/746; strict explicit 571/746;
  status 931/976; fabricated 9.
- 229/229 completed, 0 failed/timeout; wall 2242.88s (37.38 min); 850 calls
  (90 cached), 937,399 input / 142,903 output tokens.
- Supersedes the previous clean 206 baseline (2026-12-24); 219 remains the
  offline diagnostic snapshot.
- Source run (local ignored): `runs/ca-live-baseline-4w-websearch2-20261224/`.
- Report: `reports/ca-live-baseline-20261225/README.md`.
