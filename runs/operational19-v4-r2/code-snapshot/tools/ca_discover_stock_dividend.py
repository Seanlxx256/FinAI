#!/usr/bin/env python3
"""Concurrent SEC candidate discovery for STOCK_OR_BONUS_DIVIDEND."""
from __future__ import annotations

import hashlib
import html
import json
import re
import subprocess
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/ca-stock-dividend-candidates-20261215.json"
UA = "CA-Evidence-Research/0.1 (research@finai.example)"
BASE = "https://efts.sec.gov/LATEST/search-index"


class P(HTMLParser):
    def __init__(self): super().__init__(); self.parts=[]; self.skip=0
    def handle_starttag(self,t,a):
        if t.lower() in ("script","style"): self.skip+=1
    def handle_endtag(self,t):
        if t.lower() in ("script","style") and self.skip: self.skip-=1
    def handle_data(self,d):
        if not self.skip: self.parts.append(d)


def fetch(url):
    req=urllib.request.Request(url,headers={"User-Agent":UA,"Accept-Encoding":"identity"})
    last=None
    for n in range(3):
        try:
            with urllib.request.urlopen(req,timeout=45) as r: return r.read(10_000_000)
        except Exception as e: last=e; time.sleep(1+n)
    raise last


def text_of(raw):
    p=P(); p.feed(raw.decode("utf-8","replace"))
    return re.sub(r"\s+"," ",html.unescape(" ".join(p.parts))).strip()


def search(q, size=100):
    params=urllib.parse.urlencode({"q":q,"forms":"8-K","dateRange":"custom",
        "startdt":"2024-01-01","enddt":"2026-12-15","size":size})
    url=f"{BASE}?{params}"
    raw=subprocess.check_output(["curl.exe","-sS","-A",UA,"--retry","3","--max-time","60",url])
    return json.loads(raw).get("hits",{}).get("hits",[])


def ticker_of(src):
    names=src.get("display_names") or []
    if not names: return ""
    m=re.search(r"\(([A-Z][A-Z0-9.-]{0,11})(?:,|\s*\))",names[0])
    return m.group(1) if m else ""


def url_of(hit):
    src=hit.get("_source",{})
    cik=str((src.get("ciks") or [""])[0]).lstrip("0") or "0"
    adsh=src.get("adsh") or ""
    fn=(hit.get("_id") or "").split(":",1)[-1]
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{adsh.replace('-','')}/{fn}", src


def main():
    hits=[]
    for q in ('"stock dividend" "record date"', '"stock dividend" "payable"',
              '"stock dividend" "shareholders of record"', '"declared a stock dividend"'):
        got=search(q); print("QUERY",q,len(got),flush=True); hits.extend(got)
    by_url={}
    for h in hits:
        u,_=url_of(h); by_url.setdefault(u,h)
    print("unique urls",len(by_url),flush=True)
    texts={}
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs={ex.submit(fetch,u):u for u in by_url}
        for f in as_completed(futs):
            u=futs[f]
            try: texts[u]=text_of(f.result())
            except Exception: pass
    print("fetched",len(texts),flush=True)
    rows=[]; seen=set()
    for h in hits:
        u,src=url_of(h); ticker=ticker_of(src)
        if not ticker or ticker in seen or u not in texts: continue
        text=texts[u]; low=text.lower()
        if "stock dividend" not in low: continue
        if not re.search(r"(?:declared|approved|announced|board of directors)",low): continue
        if not re.search(r"record\s+date|date of record|shareholders of record|stockholders of record|holders of record",low): continue
        # Exclude common non-events and split-form dividends.
        if re.search(r"stock dividend equivalent|dividend equivalent|reinvestment|stock dividend plan",low): continue
        # Ratio: percent stock dividend or one share for every X shares.
        pct=re.search(
            r"(\d+(?:\.\d+)?)\s*(?:%|percent)\s+(?:common\s+stock\s+|common\s+)?stock\s+dividend",
            text,re.I)
        if not pct:
            pct=re.search(r"stock\s+dividend\s+of\s+(\d+(?:\.\d+)?)\s*(?:%|percent)",text,re.I)
        if not pct:
            pct=re.search(
                r"stock\s+dividend[^.]{0,100}?(\d+(?:\.\d+)?)\s*(?:%|percent)",
                text,re.I)
        if not pct:
            pct=re.search(
                r"(\d+(?:\.\d+)?)\s*(?:%|percent)[^.]{0,100}?stock\s+dividend",
                text,re.I)
        for_every=re.search(r"one\s+(?:additional\s+)?share[^.]{0,80}?for\s+(?:every|each)\s+(\d+)\s+shares",text,re.I)
        if not pct and not for_every: continue
        # A 100% stock dividend is usually a stock split in substance; the
        # stock-dividend pilot keeps genuine percentage/bonus distributions
        # below 100%, plus explicit one-share-for-every events.
        if pct and float(pct.group(1)) >= 100: continue
        # A high-level stock-dividend event should mention common/ordinary shares.
        if not re.search(r"common stock|ordinary shares|common shares",low): continue
        seen.add(ticker)
        rows.append({
            "candidate_id": f"stock-dividend-{len(rows)+1:02d}",
            "action_type":"STOCK_OR_BONUS_DIVIDEND","subtype":"stock_dividend",
            "ticker":ticker,"company":(src.get("display_names") or [""])[0],
            "cik":src.get("ciks",[""])[0],"announcement_date":src.get("file_date"),
            "sec_filing_date":src.get("file_date"),"form":"8-K",
            "accession":src.get("adsh"),"filing_url":u,
            "source_type":"SEC","source_tier":1,
            "discovery_method":"SEC EDGAR full-text search",
            "discovery_query":'"stock dividend" "record date"',
            "extracted":{"percent":pct.group(1) if pct else None,
                         "one_for_every":for_every.group(1) if for_every else None},
        })
        print("ADD",len(rows),ticker,src.get("file_date"),flush=True)
        if len(rows)>=20: break
    OUT.write_text(json.dumps({"schema_version":"ca-stock-dividend-candidates-v0",
        "reference_count":len(rows),"candidates":rows},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("WROTE",len(rows))

if __name__=="__main__": main()
