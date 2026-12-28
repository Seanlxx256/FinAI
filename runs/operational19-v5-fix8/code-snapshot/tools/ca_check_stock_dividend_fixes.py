import html,re,urllib.request
from html.parser import HTMLParser
URLS={
"FVCB":"https://www.sec.gov/Archives/edgar/data/1675644/000167564424000005/fvcb-2024123xexx991.htm",
"LQR":"https://www.sec.gov/Archives/edgar/data/1843165/000121390024009212/ea192685ex99-1_lqrhouse.htm",
"UWHR2025":"https://www.sec.gov/Archives/edgar/data/898171/000119312525255527/uwhr-ex99_1.htm",
"CLRO":"https://www.sec.gov/Archives/edgar/data/840715/000175392625001044/clro-20250630.htm",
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
  for m in re.finditer(r"stock dividend",t,re.I):
   seg=t[max(0,m.start()-250):m.start()+700]
   if re.search(r"record|payable|distribution|25%|50%|payment",seg,re.I): print("S",seg[:1100])
 except Exception as e: print("ERR",type(e).__name__,e)
