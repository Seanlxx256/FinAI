import html,re,urllib.request
from pathlib import Path
from html.parser import HTMLParser
URLS={
"VATE":"https://www.sec.gov/Archives/edgar/data/1006837/000100683724000006/a202402268-kxexh991.htm",
"RMBL":"https://www.sec.gov/Archives/edgar/data/1596961/000159696124000101/rmbl-20241111.htm",
"SEG":"https://www.sec.gov/Archives/edgar/data/2009684/000162828024039945/exhibit991-8xk.htm",
"DIRTT":"https://www.sec.gov/Archives/edgar/data/1340476/000095017024003417/drttf-ex99_1.htm",
"ITRM":"https://www.sec.gov/Archives/edgar/data/1659323/000095017024077963/itrm-20240626.htm",
"PLSE":"https://www.sec.gov/Archives/edgar/data/1625101/000143774924009831/ex_646625.htm",
"EOSE":"https://www.sec.gov/Archives/edgar/data/1805077/000162828026049296/eos-rightsofferingpressr.htm",
"KLXE":"https://www.sec.gov/Archives/edgar/data/1738827/000119312526342539/d286592d8k.htm",
"LEE":"https://www.sec.gov/Archives/edgar/data/58361/000005836125000017/exhibit991111025pressrelea.htm",
"MPTI":"https://www.sec.gov/Archives/edgar/data/1902314/000143774925004617/ex_780614.htm",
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
OUT=Path(__file__).resolve().parents[1]/"docs/ca-rights-review.txt"
lines=[]
for k,u in URLS.items():
 lines.append("="*30+" "+k)
 try:
  raw=urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":UA}),timeout=45).read()
  p=P();p.feed(raw.decode("utf-8","replace"));t=re.sub(r"\s+"," ",html.unescape(" ".join(p.p)))
  lines.append("HEAD "+t[:1000])
  n=0
  for s in re.split(r"(?<=[.!?])\s+",t):
   low=s.lower()
   if any(x in low for x in ("rights offering","subscription","record date","exercise price","rights to purchase","expiration")):
    lines.append("S "+s[:1100]);n+=1
    if n>=10: break
 except Exception as e: lines.append("ERR "+type(e).__name__+" "+str(e))
OUT.write_text("\n".join(lines),encoding="utf-8")
print(OUT)
