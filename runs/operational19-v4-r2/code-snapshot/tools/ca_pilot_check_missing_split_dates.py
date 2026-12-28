import html
import json
import re
import time
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
rows = json.loads((ROOT / "data/ca-pilot-candidates-20261215.json").read_text(encoding="utf-8"))["candidates"]
UA = "CA-Evidence-Research/0.1 (research@finai.example)"
class P(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]
    def handle_data(self,d): self.parts.append(d)
for row in rows:
    if row["ticker"] not in {"GLAI","HBIA","CSPI","MFON","SGN"}:
        continue
    print("="*30, row["ticker"], row["announcement_date"], row["filing_url"])
    try:
        req=urllib.request.Request(row["filing_url"],headers={"User-Agent":UA})
        with urllib.request.urlopen(req,timeout=40) as r: raw=r.read()
        p=P(); p.feed(raw.decode("utf-8","replace")); text=re.sub(r"\s+"," ",html.unescape(" ".join(p.parts)))
        for m in re.finditer(r"effective|begin(?:s|ning)? trading|split", text, re.I):
            seg = text[max(0,m.start()-180):m.start()+450]
            if re.search(r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},\s+20\d\d", seg, re.I):
                print(seg)
    except Exception as e:
        print("ERR", type(e).__name__, e)
    time.sleep(0.2)
