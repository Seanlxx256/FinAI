import html,re,urllib.request
from html.parser import HTMLParser
URLS={
"MNSB":"https://www.sec.gov/Archives/edgar/data/1693577/000143774924017296/main20240513_8k.htm",
"SNEX":"https://www.sec.gov/Archives/edgar/data/913760/000091376026000034/pressrelease-may2026_stock.htm",
"USPH":"https://www.sec.gov/Archives/edgar/data/885978/000088597826000014/ex99-1htm.htm",
"SFBS":"https://www.sec.gov/Archives/edgar/data/1430723/000117184326004777/exh_991.htm",
"SEZL":"https://www.sec.gov/Archives/edgar/data/1662991/000166299125000045/szl-20250310.htm",
"DHX":"https://www.sec.gov/Archives/edgar/data/1393883/000110465925006710/tm254615d1_8k.htm",
"SCCO":"https://www.sec.gov/Archives/edgar/data/1001838/000155837024009916/scco-20240719xex99d1.htm",
"ODC":"https://www.sec.gov/Archives/edgar/data/74046/000007404624000063/odcf24q4ex992-dividendrele.htm",
"USLM":"https://www.sec.gov/Archives/edgar/data/82020/000155837024006804/uslm-20240502xex99d1.htm",
"TPL":"https://www.sec.gov/Archives/edgar/data/1811074/000110465924031960/tm248254d1_ex99-1.htm",
"BBSI":"https://www.sec.gov/Archives/edgar/data/902791/000095017024069322/bbsi-ex99_1.htm",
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
  print("HEAD",t[:1000])
  for s in re.split(r"(?<=[.!?])\s+",t):
   low=s.lower()
   if "stock dividend" in low:
    print("S",s[:1000])
 except Exception as e: print("ERR",type(e).__name__,e)
