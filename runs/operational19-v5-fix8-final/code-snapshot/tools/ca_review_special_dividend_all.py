import html
import json
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
C = json.loads((ROOT / "data/ca-special-dividend-candidates-20261215.json").read_text(encoding="utf-8"))["candidates"]
UA = "CA-Evidence-Research/0.1 (research@finai.example)"
OUT = ROOT / "docs/ca-special-dividend-review.txt"

class P(HTMLParser):
    def __init__(self): super().__init__(); self.parts=[]; self.skip=0
    def handle_starttag(self,t,a):
        if t.lower() in ("script","style"): self.skip+=1
    def handle_endtag(self,t):
        if t.lower() in ("script","style") and self.skip: self.skip-=1
    def handle_data(self,d):
        if not self.skip: self.parts.append(d)

def fetch_text(c):
    last=None
    for i in range(5):
        try:
            raw=urllib.request.urlopen(urllib.request.Request(c["filing_url"],headers={"User-Agent":UA}),timeout=45).read()
            p=P(); p.feed(raw.decode("utf-8","replace"))
            return re.sub(r"\s+"," ",html.unescape(" ".join(p.parts)))
        except Exception as e:
            last=e; time.sleep(1+i)
    return f"FETCH_ERROR {type(last).__name__}: {last}"

def block(c,text):
    lines=[f"===== {c['ticker']} | {c['announcement_date']} | {c['filing_url']}"]
    lines.append("HEAD: "+text[:650])
    sents=re.split(r"(?<=[.!?])\s+",text)
    shown=0
    for s in sents:
        low=s.lower()
        if ("special" in low and "dividend" in low) or ("record date" in low) or ("payable" in low) or ("ex-dividend" in low):
            lines.append("S: "+s[:1200])
            shown+=1
            if shown>=12: break
    return "\n".join(lines)

with ThreadPoolExecutor(max_workers=4) as ex:
    futs={ex.submit(fetch_text,c):c for c in C}
    results={}
    for f in as_completed(futs):
        c=futs[f]; results[c["ticker"]]=block(c,f.result())
OUT.write_text("\n\n".join(results[c["ticker"]] for c in C),encoding="utf-8")
print(OUT)
