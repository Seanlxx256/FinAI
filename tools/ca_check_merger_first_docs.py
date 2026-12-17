import html,re,urllib.request
from html.parser import HTMLParser
URLS={
"WBA":"https://www.sec.gov/Archives/edgar/data/1618921/000119312525048544/d907486dex991.htm",
"PAYX":"https://www.sec.gov/Archives/edgar/data/723531/000095010325000267/dp223210_ex9901.htm",
"CSGP":"https://www.sec.gov/Archives/edgar/data/1057352/000119312524103937/d828310dex991.htm",
"UNP":"https://www.sec.gov/Archives/edgar/data/100885/000010088525000252/a8-k2025x07x24991.htm",
"EBC":"https://www.sec.gov/Archives/edgar/data/1810546/000119312525093671/d945985dex991.htm",
"NBBK":"https://www.sec.gov/Archives/edgar/data/1979330/000110465925056902/nbbk-20250605xex99d1.htm",
"QXO":"https://www.sec.gov/Archives/edgar/data/1236275/000095014225000128/eh250578652_ex9901.htm",
"VINC":"https://www.sec.gov/Archives/edgar/data/1796129/000119312525011457/d902530dex991.htm",
"BOTH":"https://www.sec.gov/Archives/edgar/data/894560/000155116324000028/ex991vedgar.htm",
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
   if any(x in low for x in ("merger agreement","to acquire","will acquire","consideration","per share","exchange ratio","merger with")) and "forward-looking" not in low:
    print("S",s[:1100]);n+=1
    if n>=8: break
 except Exception as e: print("ERR",type(e).__name__,e)
