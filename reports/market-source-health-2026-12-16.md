# Market source probe (foundation) — 2026-12-16

- probes: 67 · status: {'http_error': 6, 'ok': 36, 'robots_blocked': 23, 'pilot_verified': 2}
- T1 status: {'http_error': 6, 'ok': 36, 'robots_blocked': 23}
- markets with ≥1 reachable T1: 21/25; without: ['DK', 'FI', 'GB', 'TW']
- policy: robots-respecting GET only; no bypass/JS rendering; `pilot_verified` = existing Canada/US pilot artifacts or T2 GraphQL POST validated earlier.

| Market | Country | Wave | T1 reachable | T1 sources | All sources |
|---|---|---|---|---|---|
| AU | Australia | 1 | ✅ | ASX company announcements: http_error (404); ASIC: ok (200) |  |
| AT | Austria | 2 | ✅ | Wiener Börse: robots_blocked; Wiener Börse company disclosures: robots_blocked; FMA: ok (200) |  |
| BE | Belgium | 2 | ✅ | Euronext Brussels: ok (200); FSMA: robots_blocked |  |
| CA | Canada | 0 | ✅ | SEC EDGAR full-text/submissions: ok (200); SEDAR+: robots_blocked | TMX GraphQL quote: pilot_verified; Issuer IR/Q4 + official leads: pilot_verified |
| DK | Denmark | 2 | ❌ | Nasdaq Nordic: robots_blocked; Finanstilsynet: robots_blocked |  |
| FI | Finland | 2 | ❌ | Nasdaq Nordic: robots_blocked; FIN-FSA: robots_blocked |  |
| FR | France | 2 | ✅ | Euronext Paris: ok (200); AMF: ok (200) |  |
| DE | Germany | 2 | ✅ | Deutsche Börse: ok (200); Börse Frankfurt: robots_blocked; Bundesanzeiger: http_error (302); BaFin: ok (200) |  |
| HK | Hong Kong | 1 | ✅ | HKEXnews: ok (200); HKEX: http_error (302); SFC: ok (200) |  |
| IE | Ireland | 1 | ✅ | Euronext Dublin: ok (200); Central Bank of Ireland: ok (200) |  |
| IT | Italy | 2 | ✅ | Borsa Italiana: ok (200); CONSOB: ok (200); 1info regulated information: ok (200) |  |
| JP | Japan | 3 | ✅ | JPX: ok (200); TDnet timely disclosures: robots_blocked; EDINET: ok (200); FSA: ok (200) |  |
| NL | Netherlands | 2 | ✅ | Euronext Amsterdam: ok (200); AFM: robots_blocked |  |
| NZ | New Zealand | 1 | ✅ | NZX: ok (200); NZX announcements: ok (200); FMA: http_error (403) |  |
| NO | Norway | 2 | ✅ | Oslo Børs: robots_blocked; Euronext Oslo: ok (200); Finanstilsynet: ok (200) |  |
| PT | Portugal | 2 | ✅ | Euronext Lisbon: ok (200); CMVM: ok (200) |  |
| SG | Singapore | 1 | ✅ | SGX: robots_blocked; SGX company announcements: robots_blocked; MAS: ok (200) |  |
| ZA | South Africa | 1 | ✅ | JSE: http_error (403); FSCA: ok (200) |  |
| KR | South Korea | 3 | ✅ | KRX: robots_blocked; DART: ok (200); FSC: ok (200) |  |
| ES | Spain | 2 | ✅ | BME: ok (200); CNMV: http_error (302) |  |
| SE | Sweden | 2 | ✅ | Nasdaq Nordic: robots_blocked; Finansinspektionen: ok (200) |  |
| CH | Switzerland | 2 | ✅ | SIX: ok (200); FINMA: ok (200) |  |
| TW | Taiwan | 3 | ❌ | TWSE: robots_blocked; MOPS: robots_blocked; FSC: robots_blocked |  |
| GB | United Kingdom | 1 | ❌ | LSE: robots_blocked; LSE RNS news: robots_blocked; FCA: robots_blocked |  |
| US | United States | 0 | ✅ | SEC EDGAR full-text/submissions: ok (200); NYSE: ok (200); Nasdaq: robots_blocked; OTC Markets: ok (200) |  |

## Next actions
- For markets with reachable T1 portals: build per-market filing-list adapter (HTML/JSON/PDF) and test 3 seed issuers.
- For robots_blocked/unreachable portals: look for official alternative (issuer IR/Q4, regulator alternative host, exchange API) within robots policy; otherwise mark blocked in market plan.
- T2 exchange quote/amount cross-check: only TMX (Canada) validated; other markets need exchange/licensed data or T1/T3-only extraction.
