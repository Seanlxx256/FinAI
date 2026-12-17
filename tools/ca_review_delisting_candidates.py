import html,re,urllib.request
from html.parser import HTMLParser
URLS={
"SSRM":"https://www.sec.gov/Archives/edgar/data/921638/000092163825000049/ssrminingtovoluntarilydeli.htm",
"INDV":"https://www.sec.gov/Archives/edgar/data/1625297/000162529725000035/ex991pressreleaseintention.htm",
"TCON":"https://www.sec.gov/Archives/edgar/data/1394319/000095017024072265/tcon-20240611.htm",
"SYRS":"https://www.sec.gov/Archives/edgar/data/1556263/000119312525042498/d926755dex991.htm",
"HYZN":"https://www.sec.gov/Archives/edgar/data/1716583/000171658325000026/a02_20x2025xexhibit991.htm",
"LASE":"https://www.sec.gov/Archives/edgar/data/1807887/000149315224033913/form8-k.htm",
"UPLD":"https://www.sec.gov/Archives/edgar/data/1505155/000150515526000089/pressreleasedecember82026-.htm",
"GLBZ":"https://www.sec.gov/Archives/edgar/data/890066/000155278125000461/e25456_ex99-1.htm",
"SANW":"https://www.sec.gov/Archives/edgar/data/1477246/000164117225019525/ex99-1.htm",
"AFIB":"https://www.sec.gov/Archives/edgar/data/1522860/000162828024024029/afib-20240517.htm",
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
   if any(x in low for x in ("delist","form 25","last day of trading","last trading","cease trading","suspend")):
    print("S",s[:1100]);n+=1
    if n>=8: break
 except Exception as e: print("ERR",type(e).__name__,e)
