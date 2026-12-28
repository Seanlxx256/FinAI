import html
import re
import time
import urllib.request
from html.parser import HTMLParser
URLS = {
 "SGN-PR-2024-11-06": "https://www.sec.gov/Archives/edgar/data/1898474/000121390024094996/ea022018801ex99-1_signing.htm",
 "MFON-2025-08-07": "https://www.sec.gov/Archives/edgar/data/1447380/000114036125029602/ef20053503_8ka.htm",
 "CSPI-2024-05-08": "https://www.sec.gov/Archives/edgar/data/356037/000035603724000023/cspi-20240508xex99d1.htm",
}
UA="CA-Evidence-Research/0.1 (research@finai.example)"
class P(HTMLParser):
 def __init__(self): super().__init__(); self.p=[]
 def handle_data(self,d): self.p.append(d)
for k,u in URLS.items():
 print("="*30,k)
 try:
  raw=urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":UA}),timeout=40).read()
  p=P(); p.feed(raw.decode('utf-8','replace')); t=re.sub(r'\s+',' ',html.unescape(' '.join(p.p)))
  for m in re.finditer(r'effective|reverse stock split|stock split|begin trading',t,re.I):
   seg=t[max(0,m.start()-180):m.start()+380]
   if re.search(r'20\d\d',seg): print(seg)
 except Exception as e: print("ERR",type(e).__name__,e)
 time.sleep(.2)
