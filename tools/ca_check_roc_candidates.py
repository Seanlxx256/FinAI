import html,re,urllib.request
from html.parser import HTMLParser
URLS={
"SPMA-20251106":"https://www.sec.gov/Archives/edgar/data/1930147/000182912625008870/soundpoint_ex99-1.htm",
"SPMA-20260211":"https://www.sec.gov/Archives/edgar/data/1930147/000182912626001232/soundpoint_ex99-1.htm",
"OXSQ-20251104":"https://www.sec.gov/Archives/edgar/data/1259429/000121390025105636/ea026370201_ex99-1.htm",
"OXSQ-20260303":"https://www.sec.gov/Archives/edgar/data/1259429/000121390026022728/ea027961801ex99-1.htm",
"MSIF-20250813":"https://www.sec.gov/Archives/edgar/data/1535778/000153577825000119/msif-2025813xdividendpress.htm",
"BOC2-20260416":"https://www.sec.gov/Archives/edgar/data/1655887/000119312526159127/d130652dex991.htm",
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
  n=0
  for s in re.split(r"(?<=[.!?])\s+",t):
   low=s.lower()
   if "return of capital" in low or ("distribution" in low and ("record date" in low or "payable" in low or "per share" in low)):
    print("S",s[:1100]);n+=1
    if n>=8: break
 except Exception as e: print("ERR",type(e).__name__,e)
