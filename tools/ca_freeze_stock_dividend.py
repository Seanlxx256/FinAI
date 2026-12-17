import hashlib, json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OUT_C=ROOT/"data/ca-stock-dividend-candidates-20261215.json"
OUT_G=ROOT/"data/ca-stock-dividend-groundtruth-20261215.json"
SHA=ROOT/"data/ca-stock-dividend-groundtruth-20261215.sha256"
BASE="https://www.sec.gov/Archives/edgar/data/"

# ticker, company, cik, announcement, sec_file, issuer_release, relation, accession, url,
# ratio, ratio_basis, security, record, distribution, security_issued
rows=[
("DIT","AMCON Distributing Company","0000928465","2026-02-10","2026-02-10","2026-02-10","SAME_DAY","0001104659-26-012629",BASE+"928465/000110465926012629/tm265877d1_ex99-1.htm","50%","percent_of_existing_shares","common stock","2026-03-06","2026-03-20","common stock"),
("IMNN","Imunon, Inc.","0000749647","2025-07-28","2025-07-28","2025-07-28","SAME_DAY","0001493152-25-011440",BASE+"749647/000149315225011440/ex99-1.htm","15%","percent_of_existing_shares","common stock","2025-08-07","2025-08-21","common stock"),
("CLRO","ClearOne, Inc.","0000840715","2025-06-30","2025-06-30","2025-06-30","SAME_DAY","0001753926-25-001044",BASE+"840715/000175392625001044/clro-20250630.htm","1 preferred share per 1 common share","shares_per_share","Class A Redeemable Preferred Stock","2025-07-11","2025-07-18","Class A Redeemable Preferred Stock"),
("VABK","Virginia National Bankshares Corporation","0001572334","2026-11-10","2026-11-10","2026-11-10","SAME_DAY","0001193125-26-454539",BASE+"1572334/000119312526454539/vabk-ex99_1.htm","8%","percent_of_existing_shares","common stock","2026-11-20","2026-11-30","common stock"),
("SNFCA","Security National Financial Corporation","0000318673","2024-06-24","2024-06-24","2024-06-24","SAME_DAY","0001493152-24-024911",BASE+"318673/000149315224024911/ex99-1.htm","5%","percent_of_existing_shares","Class A and Class C common stock","2024-07-05","2024-07-12","Class A and Class C common stock"),
("SNFCA","Security National Financial Corporation","0000318673","2025-06-30","2025-06-30","2025-06-30","SAME_DAY","0001641172-25-017108",BASE+"318673/000164117225017108/ex99-1.htm","5%","percent_of_existing_shares","Class A and Class C common stock","2025-07-11","2025-07-18","Class A and Class C common stock"),
("SNFCA","Security National Financial Corporation","0000318673","2026-06-29","2026-06-29","2026-06-29","SAME_DAY","0001493152-26-031035",BASE+"318673/000149315226031035/form8-k.htm","5%","percent_of_existing_shares","Class A and Class C common stock","2026-07-10","2026-07-17","Class A and Class C common stock"),
("FNRN","First Northern Community Bancorp","0001114927","2024-01-29","2024-01-30","2024-01-29","ISSUER_FIRST","0001114927-24-000002",BASE+"1114927/000111492724000002/exhibit99_1.htm","5%","percent_of_existing_shares","common stock","2024-02-29","2024-03-25","common stock"),
("FNRN","First Northern Community Bancorp","0001114927","2025-01-29","2025-01-30","2025-01-29","ISSUER_FIRST","0001114927-25-000002",BASE+"1114927/000111492725000002/exhibit99_1.htm","5%","percent_of_existing_shares","common stock","2025-02-28","2025-03-25","common stock"),
("FNRN","First Northern Community Bancorp","0001114927","2026-01-29","2026-01-30","2026-01-29","ISSUER_FIRST","0001437749-26-002447",BASE+"1114927/000143774926002447/ex_900257.htm","5%","percent_of_existing_shares","common stock","2026-02-27","2026-03-25","common stock"),
("UWHR","Uwharrie Capital Corp","0000898171","2025-10-29","2025-10-29","2025-10-29","SAME_DAY","0001193125-25-255527",BASE+"898171/000119312525255527/uwhr-ex99_1.htm","3%","percent_of_existing_shares","common stock",None,"2025-12-01","common stock"),
("UWHR","Uwharrie Capital Corp","0000898171","2026-10-21","2026-10-21","2026-10-21","SAME_DAY","0001193125-26-427399",BASE+"898171/000119312526427399/uwhr-ex99_1.htm","3%","percent_of_existing_shares","common stock","2026-11-05","2026-11-23","common stock"),
("LARK","Landmark Bancorp, Inc.","0001141688","2024-10-30","2024-10-30","2024-10-30","SAME_DAY","0001493152-24-043063",BASE+"1141688/000149315224043063/ex99-1.htm","5%","percent_of_existing_shares","common stock","2024-11-13","2024-11-27","common stock"),
("LARK","Landmark Bancorp, Inc.","0001141688","2025-10-29","2025-10-29","2025-10-29","SAME_DAY","0001493152-25-020061",BASE+"1141688/000149315225020061/ex99-1.htm","5%","percent_of_existing_shares","common stock","2025-11-12","2025-11-26","common stock"),
("LARK","Landmark Bancorp, Inc.","0001141688","2026-10-26","2026-10-26","2026-10-26","SAME_DAY","0001493152-26-048481",BASE+"1141688/000149315226048481/ex99-1.htm","5%","percent_of_existing_shares","common stock","2026-11-12","2026-11-27","common stock"),
("AROW","Arrow Financial Corporation","0000717538","2024-10-03","2024-10-03","2024-10-03","SAME_DAY","0000717538-24-000104",BASE+"717538/000071753824000104/ex99-4q2024dividenddeclara.htm","3%","percent_of_existing_shares","common stock","2024-10-15","2024-10-29","common stock"),
("SCCO","Southern Copper Corporation","0001001838","2024-07-19","2024-07-19","2024-07-19","SAME_DAY","0001558370-24-009916",BASE+"1001838/000155837024009916/scco-20240719xex99d1.htm","0.0056 shares per share","shares_per_share","common stock","2024-08-09","2024-08-26","common stock"),
("LQR","LQR House Inc.","0001843165","2024-02-01","2024-02-02","2024-02-01","ISSUER_FIRST","0001213900-24-009212",BASE+"1843165/000121390024009212/ea192685ex99-1_lqrhouse.htm","50%","percent_of_existing_shares","common stock","2024-02-12",None,"common stock"),
("METC","Ramaco Resources, Inc.","0001687187","2024-11-20","2024-11-20","2024-11-20","SAME_DAY","0001104659-24-120855",BASE+"1687187/000110465924120855/tm2428816d1_ex99-1.htm","variable (price-based; approx. 9%)","price_based_shares","Class B common stock","2024-12-02","2024-12-16","Class B common stock"),
("GREH","Green Rain Energy Holdings Inc.","0001084937","2025-10-01","2025-10-01","2025-10-01","SAME_DAY","0001683168-25-007347",BASE+"1084937/000168316825007347/greenrain_ex9901.htm","1 share per 100 shares","shares_per_share","restricted common stock","2025-11-15",None,"restricted common stock"),
]
assert len(rows)==20

cands=[]; refs=[]
for i,r in enumerate(rows,1):
 (ticker,company,cik,ann,sec,issuer,rel,acc,url,ratio,basis,secdesc,rec,dist,security)=r
 cid=f"stock-dividend-{i:02d}"
 cands.append({"candidate_id":cid,"action_type":"STOCK_OR_BONUS_DIVIDEND",
  "subtype":"stock_dividend","ticker":ticker,"company":company,"cik":cik,
  "announcement_date":ann,"sec_filing_date":sec,"issuer_release_date":issuer,
  "date_relation":rel,"form":"8-K","accession":acc,"filing_url":url,
  "source_type":"SEC","source_tier":1,"discovery_method":"SEC EDGAR full-text search",
  "discovery_query":'"stock dividend" "record date"'})
 fields={"ratio":ratio,"ratio_basis":basis,"security_issued":security,
         "record_date":rec,"distribution_date":dist,"status":"announced"}
 missing=[f for f in ("ratio","ratio_basis","security_issued","record_date","distribution_date") if not fields.get(f)]
 refs.append({"reference_id":f"CA-{cid}","action_type":"STOCK_OR_BONUS_DIVIDEND",
  "ticker":ticker,"company":company,"cik":cik,"announcement_date":ann,
  "sec_filing_date":sec,"issuer_release_date":issuer,"date_relation":rel,
  "required_fields":fields,"missing_required_fields":missing,
  "field_status":{f:("present" if fields.get(f) else "not_disclosed_at_announcement") for f in ("ratio","ratio_basis","security_issued","record_date","distribution_date")},
  "evidence":[{"field":"ratio","value":ratio,"source_url":url},
              {"field":"record_date","value":rec,"source_url":url},
              {"field":"distribution_date","value":dist,"source_url":url}],
  "source":{"url":url,"form":"8-K","accession":acc,"source_type":"SEC","source_tier":1},
  "source_policy":"SEC official filing only; no agent outputs",
  "groundtruth_status":"partial_not_disclosed" if missing else "frozen",
  "freeze_version":"ca-stock-dividend-20261215-v1"})
OUT_C.write_text(json.dumps({"schema_version":"ca-stock-dividend-candidates-v1","reference_count":len(cands),"candidates":cands},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
canon=json.dumps(refs,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
digest=hashlib.sha256(canon).hexdigest()
OUT_G.write_text(json.dumps({"schema_version":"ca-stock-dividend-groundtruth-v1","dataset_status":"frozen","frozen_at":"2026-12-15","reference_count":len(refs),"content_sha256":digest,"freeze_notes":"20 actual stock dividends; splits in the form of stock dividends are excluded; history-only references in annual meeting/tax filings are excluded.","references":refs},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
SHA.write_text(f"{digest}  ca-stock-dividend-groundtruth-20261215.json\n",encoding="utf-8")
print("WROTE",len(refs),digest)
