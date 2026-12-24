import html,re,urllib.request
from html.parser import HTMLParser
URLS={
"BHRB":"https://www.sec.gov/Archives/edgar/data/1964333/000196433325000256/exhibit993-announcementpre.htm",
"LNKB":"https://www.sec.gov/Archives/edgar/data/1756701/000119312525324855/d937303dex993.htm",
"AFBI":"https://www.sec.gov/Archives/edgar/data/1823406/000119312526134773/d138375dex992.htm",
"UNP729":"https://www.sec.gov/Archives/edgar/data/100885/000119312525168150/d51641d8k.htm",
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
  print("HEAD",t[:1100])
  n=0
  for s in re.split(r"(?<=[.!?])\s+",t):
   low=s.lower()
   if any(x in low for x in ("merger agreement","consideration","per share","exchange ratio","to acquire","will acquire")):
    print("S",s[:1100]);n+=1
    if n>=8: break
 except Exception as e: print("ERR",type(e).__name__,e)
