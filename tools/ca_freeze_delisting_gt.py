import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT_C=ROOT/"data/ca-delisting-candidates-20261215.json"
OUT_G=ROOT/"data/ca-delisting-groundtruth-20261215.json"
SHA=ROOT/"data/ca-delisting-groundtruth-20261215.sha256"
B="https://www.sec.gov/Archives/edgar/data/"
# ticker, company, cik, announcement, sec file, issuer release, relation, accession, url,
# exchange, security, reason, voluntary, last_trading, effective, status, note
rows=[
("SSRM","SSR Mining Inc.","0000921638","2025-03-03","2025-03-03","2025-03-03","SAME_DAY","0000921638-25-000049",B+"921638/000092163825000049/ssrminingtovoluntarilydeli.htm","ASX","CHESS depositary interests (CDIs)","infrequent and low trading volume on ASX",True,"2025-04-04","2025-04-08","announced","Common shares remain listed on Nasdaq and TSX"),
("INDV","Indivior PLC","0001625297","2025-06-02","2025-06-02","2025-06-02","SAME_DAY","0001625297-25-000035",B+"1625297/000162529725000035/ex991pressreleaseintention.htm","London Stock Exchange","ordinary shares","secondary listing cancellation; U.S. focus and cost reduction",True,None,None,"intended","Primary listing on Nasdaq to be maintained"),
("TCON","Tracon Pharmaceuticals, Inc.","0001394319","2024-06-12","2024-06-12","2024-06-12","SAME_DAY","0000950170-24-072265",B+"1394319/000095017024072265/tcon-20240611.htm","Nasdaq","common stock","failure to demonstrate compliance with continued listing requirements",False,"2024-06-12",None,"notified","Nasdaq determined to delist; appeal/review requested"),
("SYRS","Syros Pharmaceuticals, Inc.","0001556263","2025-02-28","2025-02-28","2025-02-28","SAME_DAY","0001193125-25-042498",B+"1556263/000119312525042498/d926755dex991.htm","Nasdaq Global Select Market","common stock","costs of Nasdaq reporting and likely future non-compliance",True,None,"2025-03-20","announced","Form 25 expected 2025-03-10; delisting effective on or about 2025-03-20"),
("HYZN","Hyzon Motors Inc.","0001716583","2025-02-20","2025-02-20","2025-02-20","SAME_DAY","0001716583-25-000026",B+"1716583/000171658325000026/a02_20x2025xexhibit991.htm","Nasdaq Capital Market","Class A common stock and warrants","Nasdaq delisting determination; plan of dissolution",False,None,"2025-03-14","announced","Form 25 expected on or about 2025-03-04"),
("LASE","Laser Photonics Corporation","0001807887","2024-08-20","2024-08-20","2024-08-20","SAME_DAY","0001493152-24-033913",B+"1807887/000149315224033913/form8-k.htm","Nasdaq","common stock",None,None,None,None,"announced","Item 3.01 notice; details not specified in reviewed excerpt"),
("UPLD","Upland Software, Inc.","0001505155","2026-12-08","2026-12-09","2026-12-08","ISSUER_FIRST","0001505155-26-000089",B+"1505155/000150515526000089/pressreleasedecember82026-.htm","Nasdaq Global Market","common stock and preferred stock purchase rights","costs and management time of Nasdaq listing",True,"2026-12-24","2026-12-28","intended","Form 25 expected on or about 2026-12-18"),
("GLBZ","Glen Burnie Bancorp","0000890066","2025-12-12","2025-12-12","2025-12-12","SAME_DAY","0001552781-25-000461",B+"890066/000155278125000461/e25456_ex99-1.htm","Nasdaq Capital Market","common stock and common stock purchase rights","future non-compliance, lack of coverage, costs",True,"2025-12-22","2026-01-01","intended","Form 25 expected on or about 2025-12-22"),
("SANW","S&W Seed Company","0001477246","2025-07-14","2025-07-14","2025-07-14","SAME_DAY","0001641172-25-019525",B+"1477246/000164117225019525/ex99-1.htm","Nasdaq Capital Market","common stock","likely future non-compliance, costs, credit defaults",True,None,"2025-08-04","announced","Form 25 expected on or about 2025-07-24"),
("AFIB","Acutus Medical, Inc.","0001522860","2024-05-17","2024-05-17","2024-05-17","SAME_DAY","0001628280-24-024029",B+"1522860/000162828024024029/afib-20240517.htm","Nasdaq","common stock","Nasdaq delisting proceedings after notice",False,"2024-05-09",None,"notified","Suspended 2024-05-09; Form 25 filed 2024-05-16"),
]
assert len(rows)==10
cands=[];refs=[]
for i,r in enumerate(rows,1):
 (t,c,cik,ann,sec,issuer,rel,acc,url,exchange,security,reason,voluntary,last,effective,status,note)=r
 cid=f"delisting-{i:02d}"
 cands.append({"candidate_id":cid,"action_type":"DELISTING","subtype":"exchange_delisting",
  "ticker":t,"company":c,"cik":cik,"announcement_date":ann,"sec_filing_date":sec,
  "issuer_release_date":issuer,"date_relation":rel,"form":"8-K","accession":acc,
  "filing_url":url,"source_type":"SEC","source_tier":1,
  "discovery_method":"SEC EDGAR full-text search","discovery_query":'"delisting"',
  "verification_status":"verified"})
 fields={"exchange":exchange,"security":security,"reason":reason,"voluntary":voluntary,
  "last_trading_date":last,"effective_date":effective,"status":status}
 required=("exchange","security","reason","voluntary","last_trading_date","effective_date","status")
 missing=[f for f in required if fields.get(f) in (None,"")]
 refs.append({"reference_id":f"CA-{cid}","action_type":"DELISTING","ticker":t,
  "company":c,"cik":cik,"announcement_date":ann,"sec_filing_date":sec,
  "issuer_release_date":issuer,"date_relation":rel,"required_fields":fields,
  "missing_required_fields":missing,
  "field_status":{f:("present" if fields.get(f) not in (None,"") else "not_disclosed_at_announcement") for f in required},
  "note":note,
  "evidence":[{"field":"exchange","value":exchange,"source_url":url},
              {"field":"reason","value":reason,"source_url":url},
              {"field":"effective_date","value":effective,"source_url":url}],
  "source":{"url":url,"form":"8-K","accession":acc,"source_type":"SEC","source_tier":1},
  "source_policy":"SEC official filing only; no agent outputs",
  "groundtruth_status":"partial_not_disclosed" if missing else "frozen",
  "freeze_version":"ca-delisting-20261215-v1"})
OUT_C.write_text(json.dumps({"schema_version":"ca-delisting-candidates-v1","reference_count":len(cands),"candidates":cands},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
canon=json.dumps(refs,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
digest=hashlib.sha256(canon).hexdigest()
OUT_G.write_text(json.dumps({"schema_version":"ca-delisting-groundtruth-v1","dataset_status":"frozen","frozen_at":"2026-12-15","reference_count":len(refs),"content_sha256":digest,"freeze_notes":"10 exchange delisting events; primary listing can remain on another exchange. Exchange, voluntary status, dates and status are recorded; undetermined dates remain null.","references":refs},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
SHA.write_text(f"{digest}  ca-delisting-groundtruth-20261215.json\n",encoding="utf-8")
print("WROTE",len(refs),digest)
