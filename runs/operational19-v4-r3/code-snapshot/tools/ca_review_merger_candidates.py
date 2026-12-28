import html,json,re,urllib.request
from concurrent.futures import ThreadPoolExecutor,as_completed
from html.parser import HTMLParser
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
C=json.loads((ROOT/"data/ca-merger-candidates-20261215.json").read_text(encoding="utf-8"))["candidates"]
OUT=ROOT/"docs/ca-merger-review.txt"
UA="CA-Evidence-Research/0.1 (research@finai.example)"
class P(HTMLParser):
 def __init__(self): super().__init__(); self.p=[]; self.skip=0
 def handle_starttag(self,t,a):
  if t.lower() in ("script","style"): self.skip+=1
 def handle_endtag(self,t):
  if t.lower() in ("script","style") and self.skip: self.skip-=1
 def handle_data(self,d):
  if not self.skip: self.p.append(d)
def text(c):
 last=None
 for i in range(4):
  try:
   raw=urllib.request.urlopen(urllib.request.Request(c["filing_url"],headers={"User-Agent":UA}),timeout=45).read()
   p=P();p.feed(raw.decode("utf-8","replace"))
   return re.sub(r"\s+"," ",html.unescape(" ".join(p.p)))
  except Exception as e: last=e
 return "FETCH_ERROR "+str(last)
def block(c,t):
 lines=[f"===== {c['ticker']} | {c['announcement_date']} | {c['filing_url']}"]
 lines.append("HEAD: "+t[:1300])
 n=0
 for s in re.split(r"(?<=[.!?])\s+",t):
  low=s.lower()
  if any(k in low for k in ("merger agreement","definitive agreement","to acquire","acquisition of","consideration","per share","exchange ratio","merger with")):
   lines.append("S: "+s[:1200]);n+=1
   if n>=12: break
 return "\n".join(lines)
with ThreadPoolExecutor(max_workers=4) as ex:
 futs={ex.submit(text,c):c for c in C}; res={}
 for f in as_completed(futs):
  c=futs[f];res[c["ticker"]]=block(c,f.result())
OUT.write_text("\n\n".join(res[c["ticker"]] for c in C),encoding="utf-8")
print(OUT)
