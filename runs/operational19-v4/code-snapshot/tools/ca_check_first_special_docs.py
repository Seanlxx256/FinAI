import html,re,time,urllib.request
from html.parser import HTMLParser
URLS={
"BGSF-2025-09-11":"https://www.sec.gov/Archives/edgar/data/1474903/000147490325000122/ex991pressreleasespecialdi.htm",
"FF-2024-03-14":"https://www.sec.gov/Archives/edgar/data/1337298/000143774924007794/ex_623201.htm",
"ABIO-2024-08-16":"https://www.sec.gov/Archives/edgar/data/907654/000121390024070263/ea021161701ex99-1_arcabio.htm",
"SIGA-2024-03-12":"https://www.sec.gov/Archives/edgar/data/1010086/000114036124012801/ef20023953_ex99-1.htm",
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
  print("HEAD",t[:1400])
  for s in re.split(r"(?<=[.!?])\s+",t):
   low=s.lower()
   if "special" in low and "dividend" in low and ("record" in low or "payable" in low or "payment" in low or "amount" in low or "per share" in low):
    print("S",s[:1100])
 except Exception as e: print("ERR",type(e).__name__,e)
 time.sleep(.2)
