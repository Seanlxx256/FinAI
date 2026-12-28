import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"data/ca-merger-candidates-20261215.json"
B="https://www.sec.gov/Archives/edgar/data/"
rows=[
("SPR","Spirit AeroSystems Holdings, Inc.","0001364885","2024-07-01","0001104659-24-076479",B+"1364885/000110465924076479/tm2418602d1_ex99-1.htm"),
("IR","Ingersoll Rand Inc.","0001699150","2024-03-25","0001628280-24-012806",B+"1699150/000162828024012806/iri-20240325.htm"),
("UNP","Union Pacific Corporation","0000100885","2025-11-17","0000100885-25-000332",B+"100885/000010088525000332/exhibit991.htm"),
("WBA","Walgreens Boots Alliance, Inc.","0001618921","2025-07-11","0001193125-25-158216",B+"1618921/000119312525158216/d94027dex991.htm"),
("PAYX","Paychex, Inc.","0000723531","2025-04-14","0000950103-25-004790",B+"723531/000095010325004790/dp227639_8k.htm"),
("CSGP","CoStar Group, Inc.","0001057352","2025-02-28","0001193125-25-042465",B+"1057352/000119312525042465/d899523d8k.htm"),
("BY","Byline Bancorp, Inc.","0001702750","2024-10-01","0000950170-24-110474",B+"1702750/000095017024110474/by-ex99_1.htm"),
("MBWM","Mercantile Bank Corporation","0001042729","2025-07-22","0001437749-25-023156",B+"1042729/000143774925023156/ex_840358.htm"),
("IBCP","Independent Bank Corporation","0000039311","2026-03-18","0000039311-26-000020",B+"39311/000003931126000020/ibcp-20260318ex991jointpre.htm"),
("TCBX","Third Coast Bancshares, Inc.","0001781730","2025-10-22","0001193125-25-246982",B+"1781730/000119312525246982/tcbx-ex99_1.htm"),
("COLB","Columbia Banking System, Inc.","0000887343","2025-04-23","0001193125-25-091469",B+"887343/000119312525091469/d908038dex991.htm"),
("PPBI","Pacific Premier Bancorp, Inc.","0001028918","2025-04-23","0001104659-25-038084",B+"1028918/000110465925038084/tm2512834d1_ex99-1.htm"),
("EBC","Eastern Bankshares, Inc.","0001810546","2025-09-25","0001193125-25-217350",B+"1810546/000119312525217350/d911447dex991.htm"),
("HONE","HarborOne Bancorp, Inc.","0001769617","2025-10-16","0001104659-25-100115",B+"1769617/000110465925100115/tm2528838d1_ex99-1.htm"),
("NBBK","NB Bancorp, Inc.","0001979330","2025-10-08","0001104659-25-097778",B+"1979330/000110465925097778/tm2528219d1_ex99-1.htm"),
("WAFD","WaFd, Inc.","0000936528","2026-09-08","0001140361-26-035826",B+"936528/000114036126035826/ef20081702_ex99-1.htm"),
("FULT","Fulton Financial Corporation","0000700564","2025-11-24","0001193125-25-292249",B+"700564/000119312525292249/d72292dex991.htm"),
("ONB","Old National Bancorp","0000707179","2024-11-25","0001104659-24-122326",B+"707179/000110465924122326/tm2429075d4_ex99-1.htm"),
("CBSH","Commerce Bancshares, Inc.","0000022356","2025-06-16","0001104659-25-059653",B+"22356/000110465925059653/tm2517993d1_ex99-1.htm"),
("QXO","QXO, Inc.","0001236275","2025-03-20","0001140361-25-009591",B+"1236275/000114036125009591/ny20045603x1_ex99-1.htm"),
]
rows=[{"candidate_id":f"merger-{i:02d}","action_type":"MERGER_AND_ACQUISITION",
       "subtype":"definitive_agreement","ticker":t,"company":c,"cik":cik,
       "announcement_date":d,"sec_filing_date":d,"form":"8-K","accession":a,
       "filing_url":u,"source_type":"SEC","source_tier":1,
       "discovery_method":"SEC EDGAR full-text search",
       "discovery_query":'"definitive merger agreement"',
       "verification_status":"unreviewed"} for i,(t,c,cik,d,a,u) in enumerate(rows,1)]
OUT.write_text(json.dumps({"schema_version":"ca-merger-candidates-v0","reference_count":len(rows),"candidates":rows},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(OUT,len(rows))
