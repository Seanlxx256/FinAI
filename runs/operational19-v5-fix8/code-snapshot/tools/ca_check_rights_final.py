import html,re,urllib.request
from html.parser import HTMLParser
URLS={
"EOSE0702":"https://www.sec.gov/Archives/edgar/data/1805077/000095010326010023/dp249395_ex9907.htm",
"PRHI":"https://www.sec.gov/Archives/edgar/data/1502292/000119312526081526/prhi-ex99_1.htm",
"EP1001":"https://www.sec.gov/Archives/edgar/data/887396/000107261324000744/exh_99-1.htm",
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
  n=0
  for s in re.split(r"(?<=[.!?])\s+",t):
   low=s.lower()
   if any(x in low for x in ("rights offering","subscription","record date","exercise price","rights to purchase","expiration")):
    print("S",s[:1100]);n+=1
    if n>=10: break
 except Exception as e: print("ERR",type(e).__name__,e)
