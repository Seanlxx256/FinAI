import html,re,urllib.request
from html.parser import HTMLParser
URLS={
"STK-2024-12-06":"https://www.sec.gov/Archives/edgar/data/1471420/000119312524272166/d907771dex991.htm",
"STK-2025-11-07":"https://www.sec.gov/Archives/edgar/data/1471420/000119312525272149/d12923dex991.htm",
"STK-2026-11-20":"https://www.sec.gov/Archives/edgar/data/1471420/000119312526470322/d136114dex991.htm",
"PAVM-2024-02-09":"https://www.sec.gov/Archives/edgar/data/1624326/000149315224005714/ex99-1.htm",
"DMA-2026-10-13":"https://www.sec.gov/Archives/edgar/data/1523289/000182912626011068/destramultialter_ex99-1.htm",
"IGR-2026-09-08":"https://www.sec.gov/Archives/edgar/data/1268884/000119312526385219/d157984dex992.htm",
"BNOX-2024-11-08":"https://www.sec.gov/Archives/edgar/data/1191070/000121390024095926/ea021875001ex99-2_bionomics.htm",
"PRMB-2025-02-12":"https://www.sec.gov/Archives/edgar/data/2042694/000119312525025172/d893847dex41.htm",
"AHT-2025-01-27":"https://www.sec.gov/Archives/edgar/data/1232582/000123258225000013/aht2024q4-dividendtaxrepor.htm",
}
UA="CA-Evidence-Research/0.1 (research@finai.example)"
class P(HTMLParser):
 def __init__(self): super().__init__(); self.p=[]; self.skip=0
 def handle_starttag(self,t,a):
  if t.lower() in ("script","style"): self.skip+=1
 def handle_endtag(self,t):
  if t.lower() in ("script","style") and self.skip: self.skip-=1
 def handle_data(self,d):
  if not self.skip: self.p.append(d)
for k,u in URLS.items():
 print("="*30,k)
 try:
  raw=urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":UA}),timeout=45).read()
  p=P();p.feed(raw.decode("utf-8","replace"));t=re.sub(r"\s+"," ",html.unescape(" ".join(p.p)))
  print("HEAD",t[:900])
  n=0
  for s in re.split(r"(?<=[.!?])\s+",t):
   low=s.lower()
   if "return of capital" in low or ("distribution" in low and ("record date" in low or "payable" in low or "per share" in low)):
    print("S",s[:1000]);n+=1
    if n>=8: break
 except Exception as e: print("ERR",type(e).__name__,e)
