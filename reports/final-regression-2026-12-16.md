# Final Regression — 2026-12-16

- **31/31 checks passed**
- Scope: unit tests, merged webapp all suites (324 rows: CA11 200 + legacy 80 + Canada-expanded 18 + English pilot 6 + US holdout-20), export (CSV/HTML/XLSX), freshness, snapshots, PIT (20-event composed), Canada (19/19 + ATD blocked), IR registry, ops, dividend snapshot, unseen-issuer holdout: registry-off 5/20 and auto-IR/Q4 14/20 (CAT/LMT/MDT/UNP fixed 2026-12-18; BLK/SO transient Q4 host robots 403); currency/ex-date provenance + confidence cap (derived fields <=4/5).
- LLM provider returned HTTP 429 throughout the day; the US dividend 40-case snapshot is the **core6 rules-only run (2026-12-16, 36/40; ex-date via US T+1 rule, currency USD/evidence-derived; failures DOV/LOW-2026-08-28/MAR/MCD)**, while the historical LLM agent run (2026-12-15, core4 36/40, core6 rescore 33/40) remains in git history and `reports/full40-auto-results.json`. PIT is the composed R11+R12 result; Canada is the 19/19 + ATD-blocked pilot.

| Check | Result | Detail |
|---|---|---|
| python unittest (full suite) | PASS | {"url": "https://ir.example.org/release.html", "status": "readable_original", "reason": null, "sha256": "2d31d33db9998ef3242d8564fbcc7d63f199c72f467dada41357dd3311a0cd12", "acquisi |
| webapp export tests (CSV/HTML/XLSX) | PASS | email html + xlsx tests OK / html: 3766 / xlsx: 10261 |
| data.js == data.json | PASS | rows=324 |
| webapp 324 rows = CA11 200 + legacy 80 + CA-expanded 18 + English 6 + holdout 20; default all | PASS | rows=324 suites={'ca11_blind': 200, 'legacy': 80, 'canada_expanded': 18, 'english_pilot': 6, 'holdout': 20} default=all |
| webapp overall 67/80 | PASS | 67/80 |
| dividend 36/40 (core6 rules-only 2026-12-16; ex-date T+1 + currency USD; LLM 429) | PASS | 36/40 |
| PIT non-div: family 20/20, PIT 18/18, full 12/20 | PASS | family 20/20 pit 18/18 full 12/20 |
| PIT composed provenance recorded | PASS | composed R11 full run (LLM available) + R12 deterministic EW targeted rule-based |
| Canada 19/19 evaluated + 1 blocked (ATD) | PASS | {'cases': 20, 'evaluated': 19, 'pass': 19, 'blocked': 1} |
| webapp US dividend core6: 40 rows with ex_date+currency; table exposes Ex-date/Currency; snapshot=rules-only 36/40 | PASS | rows=40 ex=40 cur=40 snap=36/40 |
| CSV/HTML/XLSX samples generated from 324 rows (all suites) | PASS | {'rows': 324, 'blind': 200, 'bad': 0, 'mismatch': 0, 'csv': 153765, 'xlsx': 571544, 'html': 296962} |
| Field Check on non-blind rows: 0 contradictions (CA11 blind suite has separate dual metrics) | PASS | match-bad=0 mismatch-but-allmatch=0 |
| webapp freshness gate | PASS | webapp data fresh (div=reports/run-snapshot-2026-12-16, blind=reports/ca-11-blind-snapshot) |
| snapshot sha256 + <2MB | PASS | total=599955 bad=[] |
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
| US holdout-20 no-registry rules-only: 5/20 core6 (announcement/amount/currency 20/20; record/pay/ex 5/20; all 15 failures missing date trio; disjoint from JGLO) | PASS | pass=5/20 fails_date_trio=True |
| US holdout-20 auto-IR/Q4 rules-only: 14/20 core6 (recovered 9 vs registry-off 5/20; CAT/LMT/MDT/UNP fixed 2026-12-18; BLK/SO transient robots 403; Q4=9 discovered; no manual leads) | PASS | pass=14/20 fails_date_trio=True |
| webapp confidence rigor: only BAC/NEE 5/5 (explicit ex-date+currency); 34 passes capped at 4; explicit-only core6 2/40 vs contract 36/40; derived fields tagged | PASS | five=[('BAC', '2026-10-21'), ('NEE', '2026-10-22')] explicit=2 avg=3.75 |
| webapp CA11 required-field completeness: A/B/C/D 108/69/3/20, 177/180 = 98.3%; event recall 199/200; M&A 22/22; Regular Cash 41/41; Spin 11/11; Special 20/20; all suites 297 verified | PASS | groups={'B': 69, 'A': 108, 'D': 20, 'C': 3} comp=177/180 verified=297 |
| all event-level suites present: Canada-expanded 18/18 + English pilot 6/6 + holdout-20 auto 14/20 / registry-off 5/20 + AU/HK regions | PASS | cx=18/18 en=6/6 ho=14/20/5 |
| ops latest reflects 324 rows (all suites) / 67 of 80 legacy pass | PASS | {'overall_cases': 80, 'overall_pass': 67, 'rows': 324, 'verified': 292, 'indicative': 25, 'blocked': 7} |
| dividend snapshot 40 cases / 36 pass / 4 expected failures (core6 rules-only run) | PASS | fails=['DOV-2026-11-06', 'LOW-2026-08-28', 'MAR-2026-11-05', 'MCD-2026-09-17'] |
