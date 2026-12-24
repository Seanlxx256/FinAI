import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT_C=ROOT/"data/ca-return-of-capital-candidates-20261215.json"
OUT_G=ROOT/"data/ca-return-of-capital-groundtruth-20261215.json"
SHA=ROOT/"data/ca-return-of-capital-groundtruth-20261215.sha256"
B="https://www.sec.gov/Archives/edgar/data/"
rows=[
("AHT","Ashford Hospitality Trust, Inc.","0001232582","2024-01-25","2024-01-25","0001232582-24-000007",B+"1232582/000123258224000007/aht2023q4-dividendtaxrepor.htm",2023),
("AHT","Ashford Hospitality Trust, Inc.","0001232582","2025-01-27","2025-01-27","0001232582-25-000013",B+"1232582/000123258225000013/aht2024q4-dividendtaxrepor.htm",2024),
("AHT","Ashford Hospitality Trust, Inc.","0001232582","2026-01-27","2026-01-27","0001232582-26-000008",B+"1232582/000123258226000008/aht2025q4-dividendtaxrepor.htm",2025),
("BHR","Braemar Hotels & Resorts Inc.","0001574085","2024-01-25","2024-01-25","0001574085-24-000006",B+"1574085/000157408524000006/bhr2023q4taxreportingpr.htm",2023),
("BHR","Braemar Hotels & Resorts Inc.","0001574085","2025-01-27","2025-01-27","0001574085-25-000008",B+"1574085/000157408525000008/bhr2024q4taxreportingpr.htm",2024),
("BHR","Braemar Hotels & Resorts Inc.","0001574085","2026-01-27","2026-01-27","0001574085-26-000009",B+"1574085/000157408526000009/bhr2025q4taxreportingpr.htm",2025),
("RWT","Redwood Trust, Inc.","0000930236","2024-01-30","2024-01-30","0001104659-24-007847",B+"930236/000110465924007847/tm244424d1_ex99-1.htm",2023),
("RWT","Redwood Trust, Inc.","0000930236","2025-01-29","2025-01-29","0001104659-25-007232",B+"930236/000110465925007232/tm254646d1_ex99-1.htm",2024),
("RWT","Redwood Trust, Inc.","0000930236","2026-01-29","2026-01-29","0001104659-26-007991",B+"930236/000110465926007991/tm264225d1_ex99-1.htm",2025),
("GNL","Global Net Lease, Inc.","0001526113","2026-02-02","2026-02-02","0001104659-26-008874",B+"1526113/000110465926008874/tm264611d1_ex99-1.htm",2025),
]
assert len(rows)==10
cands=[];refs=[]
for i,(t,c,cik,ann,sec,acc,url,year) in enumerate(rows,1):
 cid=f"roc-{i:02d}"
 cands.append({"candidate_id":cid,"action_type":"RETURN_OF_CAPITAL","subtype":"tax_character_notice",
  "ticker":t,"company":c,"cik":cik,"announcement_date":ann,"sec_filing_date":sec,
  "form":"8-K","accession":acc,"filing_url":url,"source_type":"SEC","source_tier":1,
  "discovery_method":"SEC EDGAR full-text search","discovery_query":'"return of capital" "tax reporting"',
  "verification_status":"verified"})
 fields={"distribution_nature":"return_of_capital_tax_character","amount_per_share":None,
  "currency":"USD","share_class":"multiple classes / see filing",
  "record_date":None,"distribution_date":None,"status":"reported",
  "tax_year":year}
 refs.append({"reference_id":f"CA-{cid}","action_type":"RETURN_OF_CAPITAL","subtype":"tax_character_notice",
  "ticker":t,"company":c,"cik":cik,"announcement_date":ann,"sec_filing_date":sec,
  "required_fields":fields,
  "missing_required_fields":[k for k in ("amount_per_share","record_date","distribution_date") if fields.get(k) in (None,"")],
  "field_status":{k:("present" if fields.get(k) not in (None,"") else "not_disclosed") for k in ("distribution_nature","amount_per_share","currency","share_class","record_date","distribution_date","status")},
  "source":{"url":url,"form":"8-K","accession":acc,"source_type":"SEC","source_tier":1},
  "source_policy":"SEC official filing only; no agent outputs",
  "groundtruth_status":"partial_not_disclosed",
  "freeze_version":"ca-return-of-capital-20261215-v1"})
OUT_C.write_text(json.dumps({"schema_version":"ca-return-of-capital-candidates-v1","reference_count":len(cands),"candidates":cands},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
canon=json.dumps(refs,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
digest=hashlib.sha256(canon).hexdigest()
OUT_G.write_text(json.dumps({"schema_version":"ca-return-of-capital-groundtruth-v1","dataset_status":"frozen","frozen_at":"2026-12-15","reference_count":len(refs),"content_sha256":digest,"freeze_notes":"10 return-of-capital tax-character notice events; these are not new cash distribution declarations.","references":refs},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
SHA.write_text(f"{digest}  ca-return-of-capital-groundtruth-20261215.json\n",encoding="utf-8")
print("WROTE",len(refs),digest)
