import html
import json
import re
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
C = json.loads((ROOT / "data/ca-special-dividend-candidates-20261215.json").read_text(encoding="utf-8"))["candidates"]
UA = "CA-Evidence-Research/0.1 (research@finai.example)"
class P(HTMLParser):
    def __init__(self): super().__init__(); self.parts=[]; self.skip=0
    def handle_starttag(self,t,a):
        if t.lower() in ("script","style"): self.skip+=1
    def handle_endtag(self,t):
        if t.lower() in ("script","style") and self.skip: self.skip-=1
    def handle_data(self,d):
        if not self.skip: self.parts.append(d)

def get(u):
    r=urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":UA}),timeout=45).read()
    p=P(); p.feed(r.decode("utf-8","replace"))
    return re.sub(r"\s+"," ",html.unescape(" ".join(p.parts)))

for c in C:
    t=get(c["filing_url"])
    print("="*20,c["ticker"],c["announcement_date"],c["filing_url"])
    sents=re.split(r"(?<=[.!?])\s+",t)
    shown=0
    for s in sents:
        low=s.lower()
        if "special" in low and ("dividend" in low) and ("per share" in low or "record date" in low or "payable" in low or "ex-dividend" in low):
            print("S:",s[:1100])
            shown+=1
            if shown>=6: break
