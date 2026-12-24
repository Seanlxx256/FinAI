import html
import re
import time
import urllib.request
from html.parser import HTMLParser

URLS = {
    "HON-2025-02-06": "https://www.sec.gov/Archives/edgar/data/773840/000077384025000005/exhibit992-winter.htm",
    "ILMN-2024-06-03": "https://www.sec.gov/Archives/edgar/data/1110803/000119312524153239/d700243d8k.htm",
    "LBTYA-2024-11-08": "https://www.sec.gov/Archives/edgar/data/1570585/000157058524000317/ex991-libertyglobalannounc.htm",
    "FLEX-2026-05-05": "https://www.sec.gov/Archives/edgar/data/866374/000086637426000009/flexex992-3312026.htm",
    "COKE-2025-03-04": "https://www.sec.gov/Archives/edgar/data/317540/000031754025000030/cokepressrelease030425.htm",
}
UA = "CA-Evidence-Research/0.1 (research@finai.example)"
class P(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]
    def handle_data(self,d): self.parts.append(d)
for name,url in URLS.items():
    print("="*30,name)
    try:
        req=urllib.request.Request(url,headers={"User-Agent":UA})
        with urllib.request.urlopen(req,timeout=40) as r: raw=r.read()
        p=P(); p.feed(raw.decode("utf-8","replace")); text=re.sub(r"\s+"," ",html.unescape(" ".join(p.parts)))
        print("LEN",len(text))
        for rx in (r"(?:spin-off|separation|demerger)", r"(?:stock split|share repurchase|tender offer)"):
            m=re.search(rx,text,re.I)
            if m: print(text[max(0,m.start()-250):m.end()+500])
        print("HEAD",text[:900])
    except Exception as e:
        print("ERR",type(e).__name__,e)
    time.sleep(0.2)
