import hashlib, html, json, re, time, urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OUT_C=ROOT/"data/ca-stock-dividend-candidates-20261215.json"
OUT_G=ROOT/"data/ca-stock-dividend-groundtruth-20261215.json"
SHA=ROOT/"data/ca-stock-dividend-groundtruth-20261215.sha256"
UA="CA-Evidence-Research/0.1 (research@finai.example)"
BASE="https://www.sec.gov/Archives/edgar/data/"
DATE=r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?\s+\d{1,2},\s+\d{4}"

# ticker, company, cik, announcement date, sec filing date, accession, url,
# percent/ratio override, security issued override
rows=[
("DIT","AMCON Distributing Company","0000928465","2026-02-10","2026-02-10","0001104659-26-012629",BASE+"928465/000110465926012629/tm265877d1_ex99-1.htm","50%",None),
("IMNN","Imunon, Inc.","0000749647","2025-07-28","2025-07-28","0001493152-25-011440",BASE+"749647/000149315225011440/ex99-1.htm","15%",None),
("CLRO","ClearOne, Inc.","0000840715","2025-06-30","2025-06-30","0001753926-25-001044",BASE+"840715/000175392625001044/clro-20250630.htm",None,"Class A Redeemable Preferred Stock"),
("VABK","Virginia National Bankshares Corporation","0001572334","2024-06-27","2024-06-27","0000950170-24-078196",BASE+"1572334/000095017024078196/vabk-ex99_1.htm","5%",None),
("VABK","Virginia National Bankshares Corporation","0001572334","2025-07-24","2025-07-24","0000950170-25-098181",BASE+"1572334/000095017025098181/vabk-ex99_1.htm","5%",None),
("VABK","Virginia National Bankshares Corporation","0001572334","2026-11-10","2026-11-10","0001193125-26-454539",BASE+"1572334/000119312526454539/vabk-ex99_1.htm","8%",None),
("SNFCA","Security National Financial Corporation","0000318673","2024-06-24","2024-06-24","0001493152-24-024911",BASE+"318673/000149315224024911/ex99-1.htm","5%",None),
("SNFCA","Security National Financial Corporation","0000318673","2025-06-30","2025-06-30","0001641172-25-017108",BASE+"318673/000164117225017108/ex99-1.htm","5%",None),
("SNFCA","Security National Financial Corporation","0000318673","2026-06-29","2026-06-29","0001493152-26-031035",BASE+"318673/000149315226031035/form8-k.htm","5%",None),
("FNRN","First Northern Community Bancorp","0001114927","2024-01-30","2024-01-30","0001114927-24-000002",BASE+"1114927/000111492724000002/exhibit99_1.htm","5%",None),
("FNRN","First Northern Community Bancorp","0001114927","2025-01-30","2025-01-30","0001114927-25-000002",BASE+"1114927/000111492725000002/exhibit99_1.htm","5%",None),
("FNRN","First Northern Community Bancorp","0001114927","2026-01-30","2026-01-30","0001437749-26-002447",BASE+"1114927/000143774926002447/ex_900257.htm","5%",None),
("UWHR","Uwharrie Capital Corp","0000898171","2025-10-29","2025-10-29","0001193125-25-255527",BASE+"898171/000119312525255527/uwhr-ex99_1.htm","3%",None),
("UWHR","Uwharrie Capital Corp","0000898171","2026-10-21","2026-10-21","0001193125-26-427399",BASE+"898171/000119312526427399/uwhr-ex99_1.htm","3%",None),
("LARK","Landmark Bancorp, Inc.","0001141688","2024-10-30","2024-10-30","0001493152-24-043063",BASE+"1141688/000149315224043063/ex99-1.htm","5%",None),
("LARK","Landmark Bancorp, Inc.","0001141688","2025-10-29","2025-10-29","0001493152-25-020061",BASE+"1141688/000149315225020061/ex99-1.htm","5%",None),
("LARK","Landmark Bancorp, Inc.","0001141688","2026-10-26","2026-10-26","0001493152-26-048481",BASE+"1141688/000149315226048481/ex99-1.htm","5%",None),
("CBSH","Commerce Bancshares, Inc.","0000022356","2025-12-03","2025-12-03","0001104659-25-118152",BASE+"22356/000110465925118152/tm2532583d1_ex99-1.htm","5%",None),
("AROW","Arrow Financial Corporation","0000717538","2024-10-03","2024-10-03","0000717538-24-000104",BASE+"717538/000071753824000104/ex99-4q2024dividenddeclara.htm","3%",None),
("SCCO","Southern Copper Corporation","0001001838","2024-07-19","2024-07-19","0001558370-24-009916",BASE+"1001838/000155837024009916/scco-20240719xex99d1.htm","0.0056 shares per share",None),
]

class P(HTMLParser):
 def __init__(self): super().__init__(); self.p=[]; self.skip=0
 def handle_starttag(self,t,a):
  if t.lower() in ("script","style"): self.skip+=1
 def handle_endtag(self,t):
  if t.lower() in ("script","style") and self.skip: self.skip-=1
 def handle_data(self,d):
  if not self.skip: self.p.append(d)

def fetch(u):
 last=None
 for i in range(4):
  try:
   raw=urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":UA}),timeout=45).read()
   p=P();p.feed(raw.decode("utf-8","replace"))
   return raw,re.sub(r"\s+"," ",html.unescape(" ".join(p.p)))
  except Exception as e: last=e; time.sleep(1+i)
 raise last

def dates_after(text, label, limit=260):
 m=re.search(label,text,re.I)
 if not m: return None
 d=re.search(DATE,text[m.end():m.end()+limit],re.I)
 return d.group(0) if d else None

def main():
 cands=[]; refs=[]
 for i,row in enumerate(rows,1):
  ticker,company,cik,ann,sec,acc,url,ratio_override,sec_override=row
  cid=f"stock-dividend-{i:02d}"
  cands.append({"candidate_id":cid,"action_type":"STOCK_OR_BONUS_DIVIDEND",
   "subtype":"stock_dividend","ticker":ticker,"company":company,"cik":cik,
   "announcement_date":ann,"sec_filing_date":sec,"form":"8-K","accession":acc,
   "filing_url":url,"source_type":"SEC","source_tier":1,
   "discovery_method":"SEC EDGAR full-text search",
   "discovery_query":'"stock dividend" "record date"'})
  try:
   raw,text=fetch(url); sha=hashlib.sha256(raw).hexdigest()
  except Exception as e:
   print("FETCH_ERROR",ticker,e); continue
  ratio=ratio_override
  if not ratio:
   m=re.search(r"(\d+(?:\.\d+)?)\s*%\s+(?:common\s+stock\s+|common\s+)?stock\s+dividend",text,re.I)
   if not m: m=re.search(r"stock\s+dividend\s+of\s+(\d+(?:\.\d+)?)\s*%",text,re.I)
   ratio=m.group(1)+"%" if m else None
  record=dates_after(text,r"(?:shareholders|stockholders|holders)\s+of\s+record")
  if not record: record=dates_after(text,r"record\s+date")
  payment=dates_after(text,r"(?:payable|paid|issued|distributed|distribution\s+date|payment\s+date)")
  if ticker=="CLRO":
   security="Class A Redeemable Preferred Stock"; ratio="1 preferred share per 1 common share"
  else:
   security="common stock"
  fields={"ratio":ratio,"ratio_basis":"percent_of_existing_shares" if ratio and ratio.endswith("%") else "shares_per_share",
          "security_issued":security,"record_date":record,"distribution_date":payment,
          "status":"announced"}
  missing=[f for f in ("ratio","ratio_basis","security_issued","record_date","distribution_date") if not fields.get(f)]
  refs.append({"reference_id":f"CA-{cid}","action_type":"STOCK_OR_BONUS_DIVIDEND",
   "ticker":ticker,"company":company,"cik":cik,"announcement_date":ann,"sec_filing_date":sec,
   "required_fields":fields,"missing_required_fields":missing,
   "field_status":{f:("present" if fields.get(f) else "not_disclosed_at_announcement") for f in ("ratio","ratio_basis","security_issued","record_date","distribution_date")},
   "evidence":[{"field":"ratio","value":ratio,"source_url":url},
               {"field":"record_date","value":record,"source_url":url},
               {"field":"distribution_date","value":payment,"source_url":url}],
   "source":{"url":url,"form":"8-K","accession":acc,"sha256":sha,
             "source_type":"SEC","source_tier":1},
   "source_policy":"SEC official filing only; no agent outputs",
   "groundtruth_status":"partial_not_disclosed" if missing else "frozen",
   "freeze_version":"ca-stock-dividend-20261215-v1"})
  print("REF",i,ticker,ratio,record,payment,missing,flush=True)
 OUT_C.write_text(json.dumps({"schema_version":"ca-stock-dividend-candidates-v1","candidates":cands, "reference_count":len(cands)},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 canonical=json.dumps(refs,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
 digest=hashlib.sha256(canonical).hexdigest()
 OUT_G.write_text(json.dumps({"schema_version":"ca-stock-dividend-groundtruth-v1","dataset_status":"frozen","frozen_at":"2026-12-15","reference_count":len(refs),"content_sha256":digest,"references":refs},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 SHA.write_text(f"{digest}  ca-stock-dividend-groundtruth-20261215.json\n",encoding="utf-8")
 print("WROTE",len(refs),digest)

if __name__=="__main__": main()
