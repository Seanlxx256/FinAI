# Final Regression — 2026-12-16

- **25/25 checks passed**
- Scope: unit tests, webapp data/export (CSV/HTML/XLSX), freshness, snapshot, PIT (20-event composed), Canada (19/19 + ATD blocked), IR registry, ops, dividend snapshot.
- LLM provider returned HTTP 429 throughout 04:35–05:10, so no fresh LLM rerun of dividend (40) / PIT (20) / Canada runner; dividend baseline is the committed R0 `/tmp/full40_auto` snapshot (36/40), PIT is the composed R11+R12 result with per-row provenance.

| Check | Result | Detail |
|---|---|---|
| python unittest (726 tests) | PASS | {"url": "https://ir.example.org/release.html", "status": "readable_original", "reason": null, "sha256": "2d31d33db9998ef3242d8564fbcc7d63f199c72f467dada41357dd3311a0cd12", "acquisi |
| webapp export tests (CSV/HTML/XLSX) | PASS | email html + xlsx tests OK / html: 3635 / xlsx: 9633 |
| data.js == data.json | PASS | rows=80 |
| webapp 80 rows (US 60 + CA 20) | PASS | rows=80 CA=20 |
| webapp overall 67/80 | PASS | 67/80 |
| dividend 36/40 (R0 baseline; no LLM rerun due 429) | PASS | 36/40 |
| PIT non-div: family 20/20, PIT 18/18, full 12/20 | PASS | family 20/20 pit 18/18 full 12/20 |
| PIT composed provenance recorded | PASS | composed R11 full run (LLM available) + R12 deterministic EW targeted rule-based |
| Canada 19/19 evaluated + 1 blocked (ATD) | PASS | {'cases': 20, 'evaluated': 19, 'pass': 19, 'blocked': 1} |
| CSV/HTML/XLSX samples generated from 80 rows | PASS | {'rows': 80, 'bad': 0, 'mismatch': 0, 'csv': 28490, 'xlsx': 127122, 'html': 67689} |
| Field Check: 0 contradictions | PASS | match-bad=0 mismatch-but-allmatch=0 |
| webapp freshness gate | PASS | webapp data fresh (/Users/slxx256/Desktop/QIS/runs/model-local/combined-ca/reports/run-snapshot-2026-12-16) |
| snapshot sha256 + <2MB | PASS | total=600849 bad=[] |
| PIT results 20 events / 2 na / 18/18 / 12 full | PASS | ran=20 fam=20 pit=18 full=12 na=2 |
| composed manifest present (base R11 + EW + NVDA) | PASS | ok |
| Canada GT 19 verified; evidence 19 verified + ATD blocked | PASS | {'verified': 19, 'blocked': 1} |
| Canada runner 19/19 core+all pass | PASS | n=19 |
| IR health 46 entries; last_verified 46/46; review 8; WFC/USB lead-verified Q4 | PASS | review=['MCD', 'AZO', 'MS', 'DOV', 'MAR', 'BURL', 'TSLA', 'WDC'] |
| multi-market foundation: 25 markets / 28 RIC suffixes / 75 seeds / health 25 / tracker 25 / playbook 25 / deep research doc | PASS | markets=25 suffixes=28 seeds=75 health=25 tracker=25 playbook=25 |
| English pilot (AU+HK): 6 GT v2 / quotes 26+ / full 6/6 / T1-F-only 4/6 / T1-F+T1-D 6/6 / T1-F+T3 6/6 / T3-only 2/6 | PASS | gt=6 quotes=26/0 full=6/6 t1f=4/6 t1fd=6/6 t1ft3=6/6 t3=2/6 |
| T1-T3 25-market feasibility: playbook 25 rows / 25-market health / feasibility doc | PASS | rows=25 health=25 |
| US dividend GT core6: 40 events / ex_date derived T+1 / currency USD / old 36->33 rescore (URI ex-date, BMY/META currency) | PASS | incidents=40 core_ok=True audit=40 old=36 new=33 |
| US core6 fresh 40-case rules-only run: 36/40 (initial 29/40; failures DOV/LOW-08-28/MAR/MCD; URI passes via derived ex-date) | PASS | final=36/40 initial=29/40 fails=[('DOV', '2026-11-06'), ('LOW', '2026-08-28'), ('MAR', '2026-11-05'), ('MCD', '2026-09-17')] |
| ops latest reflects 80 rows / 67 pass | PASS | {'overall_cases': 80, 'overall_pass': 67, 'rows': 80, 'verified': 67, 'indicative': 9, 'blocked': 4} |
| dividend snapshot 40 cases / 36 pass / 4 expected WAF failures | PASS | fails=['DOV-2026-11-06', 'LOW-2026-08-28', 'MAR-2026-11-05', 'MCD-2026-09-17'] |
