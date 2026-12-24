import html, re, urllib.request
from html.parser import HTMLParser
URLS={
"FIZZ":"https://www.sec.gov/Archives/edgar/data/69891/000143774924020137/ex_687213.htm",
"CWT":"https://www.sec.gov/Archives/edgar/data/1035201/000110465925007222/tm254826d1_ex99-1.htm",
"SIGA":"https://www.sec.gov/Archives/edgar/data/1010086/000114036124012801/ef20023953_ex99-1.htm",
"EVI":"https://www.sec.gov/Archives/edgar/data/65312/000117494724001057/ex99-1.htm",
"KIM":"https://www.sec.gov/Archives/edgar/data/879101/000143774924014248/ex_664429.htm",
"SWI":"https://www.sec.gov/Archives/edgar/data/1739942/000173994224000031/swi-20240315xex991.htm",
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
  print("HEAD",t[:1200])
  for s in re.split(r"(?<=[.!?])\s+",t):
   low=s.lower()
   if "special" in low and "dividend" in low:
    print("S",s[:1200])
 except Exception as e: print("ERR",e)
