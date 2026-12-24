import html,re,urllib.request
from html.parser import HTMLParser
URLS={
"VABK-2024":"https://www.sec.gov/Archives/edgar/data/1572334/000095017024078196/vabk-ex99_1.htm",
"VABK-2025":"https://www.sec.gov/Archives/edgar/data/1572334/000095017025098181/vabk-ex99_1.htm",
"SNFCA-2024":"https://www.sec.gov/Archives/edgar/data/318673/000149315224024911/ex99-1.htm",
"SNFCA-2025":"https://www.sec.gov/Archives/edgar/data/318673/000164117225017108/ex99-1.htm",
"SNFCA-2026":"https://www.sec.gov/Archives/edgar/data/318673/000149315226031035/form8-k.htm",
"UWHR-2025":"https://www.sec.gov/Archives/edgar/data/898171/000119312525255527/uwhr-ex99_1.htm",
"CLRO":"https://www.sec.gov/Archives/edgar/data/840715/000175392625001044/clro-20250630.htm",
"FNRN-2024":"https://www.sec.gov/Archives/edgar/data/1114927/000111492724000002/exhibit99_1.htm",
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
  print("HEAD",t[:700])
  for s in re.split(r"(?<=[.!?])\s+",t):
   low=s.lower()
   if "stock dividend" in low or ("special stock dividend" in low):
    print("S",s[:1100])
 except Exception as e: print("ERR",e)
