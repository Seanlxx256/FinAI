import html
import re
import time
import urllib.request
from html.parser import HTMLParser

URLS = {
    "HON-Solstice-2024-10-08": "https://www.sec.gov/Archives/edgar/data/773840/000077384024000091/exhibit991-oct8pressrelease.htm",
    "LBTYA-2024-10-29": "https://www.sec.gov/Archives/edgar/data/1570585/000157058524000309/ex991-investorcalltodiscus.htm",
    "SITC-2024-02-13": "https://www.sec.gov/Archives/edgar/data/894315/000095017024014185/sitc-ex99_1.htm",
    "GEV-2022-11-30": "https://www.sec.gov/Archives/edgar/data/40545/000119312522295436/d416221dex991.htm",
    "DD-2024-05-22": "https://www.sec.gov/Archives/edgar/data/1666700/000119312524145041/d650562dex992.htm",
    "AMRZ-2025-06-02": "https://www.sec.gov/Archives/edgar/data/2035989/000114036125020994/ny20033749x12_ex99-1.htm",
    "ADVB-2025-12-30": "https://www.sec.gov/Archives/edgar/data/1941029/000121390025126584/ea027115701ex2-1_advanced.htm",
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
        for rx in (r"spin[- ]?off|separation|demerger", r"record date|distribution date|shareholders of record"):
            m=re.search(rx,text,re.I)
            if m: print(text[max(0,m.start()-260):m.end()+450][:900])
        print("HEAD",text[:700])
    except Exception as e:
        print("ERR",type(e).__name__,e)
    time.sleep(0.2)
