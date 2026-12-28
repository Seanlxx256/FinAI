import hashlib,json,re,sys,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"docs/_pypdf"))
from pypdf import PdfReader
OUT_C=ROOT/"data/ca-trading-suspension-candidates-20261215.json"
OUT_G=ROOT/"data/ca-trading-suspension-groundtruth-20261215.json"
SHA=ROOT/"data/ca-trading-suspension-groundtruth-20261215.sha256"
B="https://www.sec.gov/files/litigation/suspensions/"
entries=[
("Megan Holdings Limited","MGN","2026-12-14","2026/34-107167-ts.pdf"),
("TJGC Group Limited",None,"2026-10-14","2026/34-106668-ts.pdf"),
("Happy City Holdings Limited",None,"2026-06-11","2026/34-105675-ts.pdf"),
("TechCreate Group Ltd.",None,"2026-02-01","2026/34-104763-ts.pdf"),
("JM Group Limited",None,"2026-01-14","2026/34-104613-ts.pdf"),
("Magnitude International Ltd",None,"2025-12-04","2025/34-104317-ts.pdf"),
("MaxsMaking Inc.",None,"2025-11-14","2025/34-104180-ts.pdf"),
("Charming Medical Limited",None,"2025-11-11","2025/34-104176-ts.pdf"),
("Robot Consulting Co., Ltd.",None,"2025-10-22","2025/34-104169-ts.pdf"),
("Premium Catering (Holdings) Limited",None,"2025-10-16","2025/34-104168-ts.pdf"),
]
def fetch(u):
 req=urllib.request.Request(u,headers={"User-Agent":"CA-Evidence-Research/0.1 (research@finai.example)"})
 return urllib.request.urlopen(req,timeout=45).read()
rows=[];refs=[]
for i,(company,ticker,date,path) in enumerate(entries,1):
 u=B+path
 try:
  pdf=PdfReader(__import__("io").BytesIO(fetch(u)))
  text="\n".join((p.extract_text() or "") for p in pdf.pages)
 except Exception as e:
  print("ERR",company,e); continue
 if not ticker:
  m=re.search(r"securities of ([A-Z][A-Z0-9.\-]{1,10})",text)
  ticker=m.group(1) if m else None
 m=re.search(
  r"at\s+([0-9:]+(?:\.[0-9]+)?\s*[AP]\.?M\.?\s*(?:ET|Eastern Time))\s+on\s+"
  r"([A-Z][a-z]+ \d{1,2}, \d{4}).{0,220}?terminating at\s+"
  r"([0-9:]+(?:\.[0-9]+)?\s*[AP]\.?M\.?\s*(?:ET|Eastern Time))\s+on\s+"
  r"([A-Z][a-z]+ \d{1,2}, \d{4})", text, re.S)
 reason=re.search(r"because of (.*?)(?:\.\s|\.\n)",re.sub(r"\s+"," ",text),re.I|re.S)
 reason=reason.group(1).strip() if reason else None
 row={"candidate_id":f"suspension-{i:02d}","action_type":"TRADING_SUSPENSION",
      "ticker":ticker,"company":company,"announcement_date":date,
      "source_url":u,"source_type":"SEC administrative order","source_tier":1,
      "release_no":path.split("/")[-1].replace("-ts.pdf","")}
 rows.append(row)
 fields={"security":company,"market":"US securities markets","reason":reason,
         "suspension_start":m.group(2) if m else None,"suspension_end":m.group(4) if m else None,
         "status":"suspended"}
 required=("security","market","reason","suspension_start","suspension_end","status")
 missing=[f for f in required if not fields.get(f)]
 refs.append({"reference_id":f"CA-{row['candidate_id']}","action_type":"TRADING_SUSPENSION",
  "ticker":ticker,"company":company,"announcement_date":date,
  "required_fields":fields,"missing_required_fields":missing,
  "field_status":{f:("present" if fields.get(f) else "not_disclosed") for f in required},
  "source":{"url":u,"release_no":row["release_no"],"source_type":"SEC administrative order","source_tier":1},
  "source_policy":"SEC official order only; no agent outputs",
  "groundtruth_status":"partial_not_disclosed" if missing else "frozen",
  "freeze_version":"ca-trading-suspension-20261215-v1"})
 print(i,ticker,date,"start",m.group(2) if m else None,"end",m.group(4) if m else None,"reason",(reason or "")[:80],flush=True)
OUT_C.write_text(json.dumps({"schema_version":"ca-trading-suspension-candidates-v1","reference_count":len(rows),"candidates":rows},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
canon=json.dumps(refs,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
digest=hashlib.sha256(canon).hexdigest()
OUT_G.write_text(json.dumps({"schema_version":"ca-trading-suspension-groundtruth-v1","dataset_status":"frozen","frozen_at":"2026-12-15","reference_count":len(refs),"content_sha256":digest,"references":refs},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
SHA.write_text(f"{digest}  ca-trading-suspension-groundtruth-20261215.json\n",encoding="utf-8")
print("WROTE",len(refs),digest)
