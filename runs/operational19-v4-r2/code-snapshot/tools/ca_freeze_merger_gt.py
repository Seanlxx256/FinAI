import hashlib, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT_C=ROOT/"data/ca-merger-candidates-20261215.json"
OUT_G=ROOT/"data/ca-merger-groundtruth-20261215.json"
SHA=ROOT/"data/ca-merger-groundtruth-20261215.sha256"
B="https://www.sec.gov/Archives/edgar/data/"
# ticker, company, cik, announcement, sec file, issuer release, relation, accession, url,
# acquirer, target, structure, consideration_type, cash_per_share, exchange_ratio, currency, note
rows=[
("SPR","Spirit AeroSystems Holdings, Inc.","0001364885","2024-07-01","2024-07-01","2024-07-01","SAME_DAY","0001104659-24-076479",B+"1364885/000110465924076479/tm2418602d1_ex99-1.htm","The Boeing Company","Spirit AeroSystems Holdings, Inc.","merger","stock",None,"$37.25 / Boeing 15-day VWAP; collar $149.00-$206.94","USD",""),
("IR","Ingersoll Rand Inc.","0001699150","2024-03-25","2024-03-25","2024-03-25","SAME_DAY","0001628280-24-012806",B+"1699150/000162828024012806/ir20230325ex991.htm","Ingersoll Rand Inc.","ILC Dover","acquisition","cash_and_earnout",None,None,"USD","upfront cash purchase price approximately $2.325 billion plus earnout"),
("BY","Byline Bancorp, Inc.","0001702750","2024-09-30","2024-10-01","2024-09-30","ISSUER_FIRST","0000950170-24-110474",B+"1702750/000095017024110474/by-ex99_1.htm","Byline Bancorp, Inc.","First Security Bancorp, Inc.","merger","cash_and_stock",None,"2.1794","USD",""),
("MBWM","Mercantile Bank Corporation","0001042729","2025-07-22","2025-07-22","2025-07-22","SAME_DAY","0001437749-25-023156",B+"1042729/000143774925023156/ex_840358.htm","Mercantile Bank Corporation","Eastern Michigan Financial Corporation","merger","cash_and_stock","32.32","0.7116","USD",""),
("IBCP","Independent Bank Corporation","0000039311","2026-03-18","2026-03-18","2026-03-18","SAME_DAY","0000039311-26-000020",B+"39311/000003931126000020/ibcp-20260318ex991jointpre.htm","Independent Bank Corporation","HCB Financial Corp.","merger","cash_and_stock","17.51","1.590","USD",""),
("TCBX","Third Coast Bancshares, Inc.","0001781730","2025-10-22","2025-10-22","2025-10-22","SAME_DAY","0001193125-25-246982",B+"1781730/000119312525246982/tcbx-ex99_1.htm","Third Coast Bancshares, Inc.","Keystone Bancshares, Inc.","merger","stock_or_cash",None,"0.45925","USD","cash consideration capped at $20 million"),
("COLB","Columbia Banking System, Inc.","0000887343","2025-04-23","2025-04-23","2025-04-23","SAME_DAY","0001193125-25-091469",B+"887343/000119312525091469/d908038dex991.htm","Columbia Banking System, Inc.","Pacific Premier Bancorp, Inc.","merger","stock",None,"0.9150","USD",""),
("WAFD","WaFd, Inc.","0000936528","2026-09-07","2026-09-08","2026-09-07","ISSUER_FIRST","0001140361-26-035826",B+"936528/000114036126035826/ef20081702_ex99-1.htm","EverBank Financial Corp","WaFd, Inc.","reverse_merger","stock",None,None,"USD","EverBank is accounting acquirer; issuer WaFd survives and renames to EverBank"),
("FULT","Fulton Financial Corporation","0000700564","2025-11-24","2025-11-24","2025-11-24","SAME_DAY","0001193125-25-292249",B+"700564/000119312525292249/d72292dex991.htm","Fulton Financial Corporation","Blue Foundry Bancorp","merger","stock",None,"0.6500","USD",""),
("ONB","Old National Bancorp","0000707179","2024-11-25","2024-11-25","2024-11-25","SAME_DAY","0001104659-24-122326",B+"707179/000110465924122326/tm2429075d4_ex99-1.htm","Old National Bancorp","Bremer Financial Corporation","merger","cash_and_stock","26.22","4.182","USD",""),
("CBSH","Commerce Bancshares, Inc.","0000022356","2025-06-16","2025-06-16","2025-06-16","SAME_DAY","0001104659-25-059653",B+"22356/000110465925059653/tm2517993d1_ex99-1.htm","Commerce Bancshares, Inc.","FineMark Holdings, Inc.","merger","stock",None,"0.690","USD",""),
("WBA","Walgreens Boots Alliance, Inc.","0001618921","2025-03-06","2025-03-06","2025-03-06","SAME_DAY","0001193125-25-048544",B+"1618921/000119312525048544/d907486dex991.htm","Sycamore Partners affiliate","Walgreens Boots Alliance, Inc.","take_private_merger","cash_and_cvr","11.45",None,"USD","cash $11.45 plus DAP right up to $3.00 per share"),
("PAYX","Paychex, Inc.","0000723531","2025-01-07","2025-01-07","2025-01-07","SAME_DAY","0000950103-25-000267",B+"723531/000095010325000267/dp223210_ex9901.htm","Paychex, Inc.","Paycor HCM, Inc.","merger","cash","22.50",None,"USD",""),
("CSGP","CoStar Group, Inc.","0001057352","2024-04-22","2024-04-22","2024-04-22","SAME_DAY","0001193125-24-103937",B+"1057352/000119312524103937/d828310dex991.htm","CoStar Group, Inc.","Matterport, Inc.","merger","cash_and_stock","2.75",None,"USD","initial $2.75 cash plus $2.75 in stock per share; ratio set later"),
("UNP","Union Pacific Corporation","0000100885","2025-07-28","2025-07-29","2025-07-28","ISSUER_FIRST","0000100885-25-000252",B+"100885/000010088525000252/a8-k2025x07x24991.htm","Union Pacific Corporation","Norfolk Southern Corporation","merger","cash_and_stock","88.82","1.0","USD",""),
("EBC","Eastern Bankshares, Inc.","0001810546","2025-04-24","2025-04-24","2025-04-24","SAME_DAY","0001193125-25-093671",B+"1810546/000119312525093671/d945985dex991.htm","Eastern Bankshares, Inc.","HarborOne Bancorp, Inc.","merger","stock_or_cash","12.00","0.765","USD",""),
("NBBK","NB Bancorp, Inc.","0001979330","2025-06-05","2025-06-05","2025-06-05","SAME_DAY","0001558370-25-008435",B+"1979330/000155837025008435/nbbk-20250605xex99d1.htm","NB Bancorp, Inc.","Provident Bancorp, Inc.","merger","stock_or_cash","13.00","0.691","USD",""),
("BHRB","Burke & Herbert Financial Services Corp.","0001964333","2025-12-18","2025-12-18","2025-12-18","SAME_DAY","0001964333-25-000256",B+"1964333/000196433325000256/exhibit993-announcementpre.htm","Burke & Herbert Financial Services Corp.","LINKBANCORP, Inc.","merger","stock",None,"0.1350","USD",""),
("AFBI","Affinity Bancshares, Inc.","0001823406","2026-03-30","2026-03-31","2026-03-30","ISSUER_FIRST","0001193125-26-134773",B+"1823406/000119312526134773/d138375dex992.htm","Fidelity BancShares (N.C.), Inc.","Affinity Bancshares, Inc.","merger","cash","23.00",None,"USD",""),
("QXO","QXO, Inc.","0001236275","2025-03-20","2025-03-20","2025-03-20","SAME_DAY","0001140361-25-009591",B+"1236275/000114036125009591/ny20045603x1_ex99-1.htm","QXO, Inc.","Beacon Roofing Supply, Inc.","tender_offer_merger","cash","124.35",None,"USD","first definitive merger agreement; QXO made a public proposal on 2025-01-15"),
]
assert len(rows)==20

cands=[];refs=[]
for i,r in enumerate(rows,1):
 (ticker,company,cik,ann,sec,issuer,rel,acc,url,acquirer,target,structure,ctype,cash,ratio,currency,note)=r
 cid=f"merger-{i:02d}"
 cands.append({"candidate_id":cid,"action_type":"MERGER_AND_ACQUISITION","subtype":"definitive_agreement",
  "ticker":ticker,"company":company,"cik":cik,"announcement_date":ann,"sec_filing_date":sec,
  "issuer_release_date":issuer,"date_relation":rel,"form":"8-K","accession":acc,"filing_url":url,
  "source_type":"SEC","source_tier":1,"discovery_method":"SEC EDGAR full-text search",
  "discovery_query":'"definitive merger agreement"',"verification_status":"verified"})
 required={"acquirer":acquirer,"target":target,"transaction_structure":structure,
  "consideration_type":ctype,"cash_per_share":cash,"exchange_ratio":ratio,"currency":currency,
  "status":"announced"}
 missing=[f for f in ("acquirer","target","transaction_structure","consideration_type","status") if not required.get(f)]
 refs.append({"reference_id":f"CA-{cid}","action_type":"MERGER_AND_ACQUISITION","ticker":ticker,
  "company":company,"cik":cik,"announcement_date":ann,"sec_filing_date":sec,
  "issuer_release_date":issuer,"date_relation":rel,"required_fields":required,
  "missing_required_fields":missing,
  "field_status":{f:("present" if required.get(f) else "not_disclosed_at_announcement") for f in ("acquirer","target","transaction_structure","consideration_type","cash_per_share","exchange_ratio","currency","status")},
  "note":note,
  "evidence":[{"field":"consideration_type","value":ctype,"source_url":url},
              {"field":"acquirer","value":acquirer,"source_url":url},
              {"field":"target","value":target,"source_url":url}],
  "source":{"url":url,"form":"8-K","accession":acc,"source_type":"SEC","source_tier":1},
  "source_policy":"SEC official filing only; no agent outputs",
  "groundtruth_status":"partial_not_disclosed" if missing else "frozen",
  "freeze_version":"ca-merger-20261215-v1"})
OUT_C.write_text(json.dumps({"schema_version":"ca-merger-candidates-v1","reference_count":len(cands),"candidates":cands},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
canon=json.dumps(refs,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
digest=hashlib.sha256(canon).hexdigest()
OUT_G.write_text(json.dumps({"schema_version":"ca-merger-groundtruth-v1","dataset_status":"frozen","frozen_at":"2026-12-15","reference_count":len(refs),"content_sha256":digest,"freeze_notes":"20 unique definitive merger/acquisition events; target/acquirer and consideration from first announcement; stage-only and duplicate filings excluded.","references":refs},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
SHA.write_text(f"{digest}  ca-merger-groundtruth-20261215.json\n",encoding="utf-8")
print("WROTE",len(refs),digest)
