import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT_C=ROOT/"data/ca-trading-suspension-candidates-20261215.json"
OUT_G=ROOT/"data/ca-trading-suspension-groundtruth-20261215.json"
SHA=ROOT/"data/ca-trading-suspension-groundtruth-20261215.sha256"
B="https://www.sec.gov/files/litigation/suspensions/"
rows=[
("MGN","Megan Holdings Limited","2026-12-14","2026/34-107167-ts.pdf","2026-12-14","2026-12-28"),
("TJGC","TJGC Group Limited","2026-10-14","2026/34-106668-ts.pdf","2026-10-15","2026-10-28"),
("HCHL","Happy City Holdings Limited","2026-06-11","2026/34-105675-ts.pdf","2026-06-12","2026-06-26"),
("TCGL","TechCreate Group Ltd.","2026-02-01","2026/34-104763-ts.pdf","2026-02-02","2026-02-02"),
("JMG","JM Group Limited","2026-01-14","2026/34-104613-ts.pdf","2026-01-15","2026-01-29"),
("MAGH","Magnitude International Ltd","2025-12-04","2025/34-104317-ts.pdf","2025-12-05","2025-12-18"),
("MAMK","MaxsMaking Inc.","2025-11-14","2025/34-104180-ts.pdf","2025-11-17","2025-12-01"),
("MCTA","Charming Medical Limited","2025-11-11","2025/34-104176-ts.pdf","2025-11-12","2025-11-25"),
("LAWR","Robot Consulting Co., Ltd.","2025-10-22","2025/34-104169-ts.pdf","2025-10-23","2025-11-05"),
("PC","Premium Catering (Holdings) Limited","2025-10-16","2025/34-104168-ts.pdf","2025-10-17","2025-10-30"),
]
assert len(rows)==10
cands=[];refs=[]
for i,(ticker,company,date,path,start,end) in enumerate(rows,1):
 url=B+path
 cid=f"suspension-{i:02d}"
 cands.append({"candidate_id":cid,"action_type":"TRADING_SUSPENSION","ticker":ticker,
  "company":company,"announcement_date":date,"source_url":url,
  "source_type":"SEC administrative order","source_tier":1,
  "discovery_method":"SEC Trading Suspensions directory",
  "verification_status":"verified"})
 fields={"security":company,"market":"US securities markets",
         "reason":"potential manipulation effectuated through recommendations by unknown persons via social media",
         "suspension_start":start,"suspension_end":end,"status":"suspended"}
 refs.append({"reference_id":f"CA-{cid}","action_type":"TRADING_SUSPENSION","ticker":ticker,
  "company":company,"announcement_date":date,"required_fields":fields,
  "missing_required_fields":[],
  "field_status":{k:"present" for k in fields},
  "source":{"url":url,"release_no":path.split("/")[-1].replace("-ts.pdf",""),
            "source_type":"SEC administrative order","source_tier":1},
  "source_policy":"SEC official order only; no agent outputs",
  "groundtruth_status":"frozen","freeze_version":"ca-trading-suspension-20261215-v1"})
OUT_C.write_text(json.dumps({"schema_version":"ca-trading-suspension-candidates-v1","reference_count":len(cands),"candidates":cands},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
canon=json.dumps(refs,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
digest=hashlib.sha256(canon).hexdigest()
OUT_G.write_text(json.dumps({"schema_version":"ca-trading-suspension-groundtruth-v1","dataset_status":"frozen","frozen_at":"2026-12-15","reference_count":len(refs),"content_sha256":digest,"references":refs},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
SHA.write_text(f"{digest}  ca-trading-suspension-groundtruth-20261215.json\n",encoding="utf-8")
print("WROTE",len(refs),digest)
