import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT_C=ROOT/"data/ca-rights-issue-candidates-20261215.json"
OUT_G=ROOT/"data/ca-rights-issue-groundtruth-20261215.json"
SHA=ROOT/"data/ca-rights-issue-groundtruth-20261215.sha256"
B="https://www.sec.gov/Archives/edgar/data/"
# ticker, company, cik, announcement, sec file, accession, url, ratio,
# price, currency, record, period, transferable, status, note
rows=[
("VATE","INNOVATE Corp.","0001006837","2024-02-26","2024-02-26","0001006837-24-000006",B+"1006837/000100683724000006/a202402268-kxexh991.htm","1 right per 1 common share",None,"USD","2024-03-06",None,True,"announced","price to be determined before commencement"),
("RMBL","RumbleOn, Inc.","0001596961","2024-11-12","2024-11-12","0001596961-24-000101",B+"1596961/000159696124000101/rmbl-20241111.htm","pro rata", "20% discount to 30-day or 10-day VWAP","USD",None,None,None,"announced","binding term sheet; expected to launch no later than 2024-12-01"),
("SEG","Seaport Entertainment Group Inc.","0002009684","2024-09-10","2024-09-10","0001628280-24-039945",B+"2009684/000162828024039945/exhibit991-8xk.htm","1 right per 1 common share; aggregate 7,000,000 shares","25.00","USD","2024-09-20","2024-09-24 to 2024-10-10",True,"launched",""),
("PLSE","Pulse Biosciences, Inc.","0001625101","2024-03-28","2024-03-28","0001437749-24-009831",B+"1625101/000143774924009831/ex_646625.htm","up to $60 million of units","lesser of $10.00/unit or 10-day VWAP","USD",None,None,False,"announced","record date and subscription period not yet set"),
("KLXE","KLX Energy Services Holdings, Inc.","0001738827","2026-08-06","2026-08-10","0001193125-26-342539",B+"1738827/000119312526342539/d286592d8k.htm","pro rata","1.49","USD","2026-08-21",None,True,"announced","$125 million rights offering; backstop agreement dated 2026-08-06"),
("LEE","Lee Enterprises, Inc.","0000058361","2025-11-10","2025-11-10","0000058361-25-000017",B+"58361/000005836125000017/exhibit991111025pressrelea.htm","one basic right plus over-subscription",None,"USD",None,None,None,"proposed","intent to pursue up to $50 million rights offering; price/ratio TBD"),
("MPTI","M-tron Industries, Inc.","0001902314","2025-02-20","2025-02-20","0001437749-25-004617",B+"1902314/000143774925004617/ex_780614.htm","5 rights per 1 common share",None,"USD","2025-03-03",None,True,"announced","price yet to be determined"),
("EOSE","Eos Energy Enterprises, Inc.","0001805077","2026-07-02","2026-07-02","0000950103-26-010023",B+"1805077/000095010326010023/dp249395_ex9907.htm","1 right per 1 share or participating warrant; 1 right = 0.071193 unit","5.481 per unit","USD","2026-07-01","expires 2026-07-21",True,"launched","rights expected to trade as EOSER"),
("EP","Empire Petroleum Corporation","0000887396","2024-10-01","2024-10-01","0001072613-24-000744",B+"887396/000107261324000744/exh_99-1.htm","1 right per 1 share; 0.063 shares per right","5.05","USD","2024-09-30","expires 2024-10-16",False,"launched",""),
("REEMF","Rare Element Resources Ltd.","0001419806","2026-01-06","2026-01-06","0001104659-26-001387",B+"1419806/000110465926001387/tm262315d1_ex99-1.htm","0.25 right per 1 share; 1 whole right = 1 share","0.24","USD","2026-01-30",None,False,"proposed","intent to launch approximately US$30.9 million rights offering; subscription period TBD"),
]
assert len(rows)==10
cands=[];refs=[]
for i,r in enumerate(rows,1):
 (t,c,cik,ann,sec,acc,url,ratio,price,currency,rec,period,transfer,status,note)=r
 cid=f"rights-{i:02d}"
 cands.append({"candidate_id":cid,"action_type":"RIGHTS_ISSUE","subtype":"subscription_rights",
  "ticker":t,"company":c,"cik":cik,"announcement_date":ann,"sec_filing_date":sec,
  "form":"8-K","accession":acc,"filing_url":url,"source_type":"SEC","source_tier":1,
  "discovery_method":"SEC EDGAR full-text search",
  "discovery_query":'"rights offering"',"verification_status":"verified"})
 fields={"subscription_ratio":ratio,"subscription_price":price,"currency":currency,
  "record_date":rec,"subscription_period":period,"transferable":transfer,"status":status}
 required=("subscription_ratio","subscription_price","currency","record_date","subscription_period","transferable","status")
 missing=[f for f in required if fields.get(f) in (None,"")]
 refs.append({"reference_id":f"CA-{cid}","action_type":"RIGHTS_ISSUE","ticker":t,
  "company":c,"cik":cik,"announcement_date":ann,"sec_filing_date":sec,
  "issuer_release_date":ann,
  "date_relation":("SAME_DAY" if ann==sec else ("ISSUER_FIRST" if ann<sec else "UNKNOWN")),
  "required_fields":fields,"missing_required_fields":missing,
  "field_status":{f:("present" if fields.get(f) not in (None,"") else "not_disclosed_at_announcement") for f in required},
  "note":note,
  "evidence":[{"field":"subscription_ratio","value":ratio,"source_url":url},
              {"field":"subscription_price","value":price,"source_url":url},
              {"field":"record_date","value":rec,"source_url":url}],
  "source":{"url":url,"form":"8-K","accession":acc,"source_type":"SEC","source_tier":1},
  "source_policy":"SEC official filing only; no agent outputs",
  "groundtruth_status":"partial_not_disclosed" if missing else "frozen",
  "freeze_version":"ca-rights-issue-20261215-v1"})
OUT_C.write_text(json.dumps({"schema_version":"ca-rights-issue-candidates-v1","reference_count":len(cands),"candidates":cands},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
canon=json.dumps(refs,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
digest=hashlib.sha256(canon).hexdigest()
OUT_G.write_text(json.dumps({"schema_version":"ca-rights-issue-groundtruth-v1","dataset_status":"frozen","frozen_at":"2026-12-15","reference_count":len(refs),"content_sha256":digest,"freeze_notes":"10 rights-issue events; first announcement vs later closing/expiration documents distinguished; fields not announced remain null with explicit status.","references":refs},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
SHA.write_text(f"{digest}  ca-rights-issue-groundtruth-20261215.json\n",encoding="utf-8")
print("WROTE",len(refs),digest)
