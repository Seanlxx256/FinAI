#!/usr/bin/env python3
"""Build and audit the 20-event special-dividend ground truth."""
from __future__ import annotations

import hashlib
import html
import json
import re
import time
import urllib.request
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAND = ROOT / "data/ca-special-dividend-candidates-20261215.json"
OUT_C = ROOT / "data/ca-special-dividend-candidates-20261215.json"
OUT_G = ROOT / "data/ca-special-dividend-groundtruth-20261215.json"
UA = "CA-Evidence-Research/0.1 (research@finai.example)"
DATE = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?\s+\d{1,2},\s+\d{4}"
DATE_RX = re.compile(rf"\b({DATE})", re.I)

class P(HTMLParser):
    def __init__(self): super().__init__(); self.parts=[]; self.skip=0
    def handle_starttag(self,t,a):
        if t.lower() in ("script","style"): self.skip+=1
    def handle_endtag(self,t):
        if t.lower() in ("script","style") and self.skip: self.skip-=1
    def handle_data(self,d):
        if not self.skip: self.parts.append(d)

def fetch(u):
    req=urllib.request.Request(u,headers={"User-Agent":UA,"Accept-Encoding":"identity"})
    last=None
    for n in range(3):
        try:
            with urllib.request.urlopen(req,timeout=45) as r: return r.read(10_000_000)
        except Exception as e: last=e; time.sleep(1+n)
    raise last

def text_of(raw):
    p=P(); p.feed(raw.decode("utf-8","replace"))
    return re.sub(r"\s+"," ",html.unescape(" ".join(p.parts))).strip()

def norm_date(s):
    s=re.sub(r"\s+"," ",s.replace(".","")).strip()
    for f in ("%B %d, %Y","%b %d, %Y"):
        try: return datetime.strptime(s,f).date().isoformat()
        except ValueError: continue
    return None

def first_date(text):
    m=DATE_RX.search(text)
    return norm_date(m.group(1)) if m else None

def find(text, patterns):
    for pat in patterns:
        m=re.search(pat+f".{{0,180}}?({DATE})",text,re.I|re.S)
        if m:
            return norm_date(m.group(1)), m.group(0)[:500]
    return None,None

def find_before(text, pat):
    m=re.search(rf"({DATE}).{{0,80}}?{pat}",text,re.I|re.S)
    return (norm_date(m.group(1)), m.group(0)[:500]) if m else (None,None)

def special_window(text):
    m=re.search(r"special\s+(?:cash\s+)?dividend",text,re.I)
    if not m: return text
    return text[max(0,m.start()-700):m.start()+7000]

def records(text):
    w=special_window(text)
    rec,q=find(w,[r"(?:shareholders|stockholders|holders)\s+of\s+record",r"record\s+date"])
    if not rec:
        rec,q=find_before(w,r"Record\s+Date")
    pay,qp=find(w,[r"payable",r"paid",r"payment\s+date"])
    if not pay:
        pay,qp=find(w,[r"will\s+be\s+paid",r"will\s+be\s+payable"])
    ex,qe=find(w,[r"ex-dividend\s+date",r"ex-date",r"ex\s+date"])
    if not ex:
        ex,qe=find_before(w,r"ex-dividend\s+date")
    return rec,pay,ex,(q,qp,qe)

def main():
    data=json.loads(CAND.read_text(encoding="utf-8"))
    rows=data["candidates"]
    # Add Costco; it is the 20th independent event and is present in the same
    # SEC full-text result set, but was skipped by the earlier date filter.
    if not any(r["ticker"]=="COST" for r in rows):
        rows.append({
            "candidate_id":"special-cash-20","action_type":"SPECIAL_CASH_DIVIDEND",
            "subtype":"special","ticker":"COST",
            "company":"COSTCO WHOLESALE CORP","cik":"0000909832",
            "announcement_date":"2026-11-10","sec_filing_date":"2026-11-10",
            "issuer_release_date":"2026-11-10","date_relation":"SAME_DAY",
            "form":"8-K","accession":"0000909832-26-000134",
            "filing_url":"https://www.sec.gov/Archives/edgar/data/909832/000090983226000134/costex9918-k111026.htm",
            "source_type":"SEC","source_tier":1,
            "discovery_method":"SEC EDGAR full-text search",
            "discovery_query":'"special dividend"',
        })
    rows=rows[:20]
    refs=[]
    for i,row in enumerate(rows,1):
        try:
            raw=fetch(row["filing_url"]); sha=hashlib.sha256(raw).hexdigest(); text=text_of(raw)
        except Exception as e:
            print("FETCH_ERROR",row["ticker"],e); continue
        rec,pay,ex,(recq,payq,exq)=records(text)
        amount_m=re.search(r"special\s+(?:cash\s+)?dividend[^.]{0,180}?\$\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*per\s+share",text,re.I)
        if not amount_m:
            amount_m=re.search(r"\$\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*per\s+share[^.]{0,120}?special\s+(?:cash\s+)?dividend",text,re.I)
        amount=amount_m.group(1).replace(",","") if amount_m else None
        first=first_date(text)
        file_date=row.get("sec_filing_date") or row.get("announcement_date")
        if first and file_date:
            row["issuer_release_date"]=first
            row["date_relation"]="SAME_DAY" if first==file_date else ("ISSUER_FIRST" if first<file_date else "UNKNOWN")
            if first<file_date:
                row["announcement_date"]=first
        fields={"amount_per_share":amount,"currency":"USD" if "$" in text else None,
                "is_special":True,"share_class":"COMMON" if "common stock" in text.lower() else None,
                "record_date":rec,"payment_date":pay,"status":"announced"}
        if ex: fields["ex_date"]=ex
        if rec and pay and rec>=pay:
            print("DATE_ORDER_WARNING",row["ticker"],rec,pay)
        missing=[f for f in ("amount_per_share","record_date","payment_date","ex_date") if not fields.get(f)]
        refs.append({
            "reference_id":f"CA-special-cash-{i:02d}","action_type":"SPECIAL_CASH_DIVIDEND",
            "ticker":row["ticker"],"company":row["company"],"cik":row["cik"],
            "announcement_date":row.get("announcement_date"),
            "announcement_date_basis":"earliest date found in official release; verify document header",
            "date_relation":row.get("date_relation"),"sec_filing_date":file_date,
            "issuer_release_date":row.get("issuer_release_date"),
            "required_fields":fields,"missing_required_fields":missing,
            "field_status":{f:("present" if fields.get(f) else "not_disclosed_at_announcement") for f in ("amount_per_share","record_date","payment_date","ex_date")},
            "evidence":[{"field":"amount_per_share","value":amount,"quote":amount_m.group(0) if amount_m else None,"source_url":row["filing_url"],"sha256":sha}],
            "source":{"url":row["filing_url"],"sha256":sha,"form":"8-K","accession":row.get("accession"),"source_type":"SEC","source_tier":1},
            "source_policy":"SEC official filing only; no agent outputs",
        })
        print("REF",i,row["ticker"],"amount",amount,"rec",rec,"pay",pay,"ex",ex,"first",first,"file",file_date,"rel",row.get("date_relation"),flush=True)
    OUT_C.write_text(json.dumps({"schema_version":"ca-special-cash-candidates-v0","candidates":rows},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    OUT_G.write_text(json.dumps({"schema_version":"ca-special-cash-groundtruth-v0","reference_count":len(refs),"references":refs},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("WROTE",len(refs))

if __name__=="__main__":
    main()
