"""Official-only bounded SEC/RSS discovery and explicitly labelled document replay."""
from __future__ import annotations
import hashlib
import json
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin
from .ca_official_policy import approved_url, available_as_of, day


class TextParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]; self.skip=0
    def handle_starttag(self, tag, attrs):
        if tag in ("script","style"): self.skip += 1
    def handle_endtag(self, tag):
        if tag in ("script","style"): self.skip=max(0,self.skip-1)
    def handle_data(self, data):
        if not self.skip: self.parts.append(data)


def plain_text(html):
    parser=TextParser(); parser.feed(html)
    return re.sub(r"\s+"," "," ".join(parser.parts)).strip()


def make_document(*, ticker, url, raw, published_at, source_id="sec", actual_url=None,
                  form="8-K", first_seen_at=None):
    text=plain_text(raw.decode("utf-8", "replace"))
    digest=hashlib.sha256(raw).hexdigest()
    accession=re.search(r"/data/\d+/(\d{18})/",url)
    return dict(document_id=hashlib.sha256((url+digest).encode()).hexdigest(),ticker=ticker,
                announcement_group=accession.group(1) if accession else url,
                url=url,actual_url=actual_url or url,published_at=published_at,
                publication_precision="day" if len(published_at)==10 else "timestamp",
                source_id=source_id,form=form,raw_sha256=digest,
                text_sha256=hashlib.sha256(text.encode()).hexdigest(),text=text,
                parse_complete=len(text)>80 and not raw.startswith(b"%PDF") and not re.search(r"access denied|verify you are human|request rate threshold exceeded|your request originates from an undeclared automated tool",text,re.I),
                first_seen_at=first_seen_at)


def receipt(source_id, **updates):
    result=dict(source_id=source_id,success=True,window_complete=True,
                pagination_complete=True,parse_complete=True,budget_exhausted=False)
    result.update(updates)
    return result


class ReplayDiscovery:
    """A fixed official-document replay fixture, never advertised as live discovery."""
    mode="official_document_replay"
    def __init__(self, manifest_path):
        self.path=Path(manifest_path); self.manifest=json.loads(self.path.read_text(encoding="utf-8"))
    def discover(self,ticker,start,cutoff,policy):
        documents=[]
        for item in self.manifest["documents"]:
            if item["ticker"]!=ticker or not available_as_of(item,cutoff) or day(item["published_at"])<day(start): continue
            raw=(self.path.parent/item["body_path"]).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=item["raw_sha256"]: raise ValueError("Replay raw body hash mismatch")
            document=make_document(ticker=ticker,url=item["url"],raw=raw,published_at=item["published_at"],
                             source_id=item.get("source_id","sec"),actual_url=item.get("actual_url"),form=item.get("form","8-K"),first_seen_at=cutoff)
            document["capture_format"]=item.get("capture_format","http_body")
            documents.append(document)
        checks=[receipt(s) for s in policy["required_sources"]]
        # Completeness is fixture completeness, not a claim about full historical SEC/IR coverage.
        for check in checks: check["scope_basis"]="fixed_replay_fixture_only"
        return documents,checks


class OfficialDiscovery:
    mode="live_official_sources"
    def __init__(self, cache_dir, *, max_requests=80, timeout=20, user_agent=""):
        if not user_agent: raise ValueError("Provide a contact User-Agent for official source access")
        self.cache=Path(cache_dir);self.cache.mkdir(parents=True,exist_ok=True)
        self.max_requests=max_requests;self.timeout=timeout;self.user_agent=user_agent;self.requests=0
    def fetch(self,url,ticker,policy):
        if not approved_url(url,ticker,policy): raise ValueError("Unapproved source URL")
        if self.requests>=self.max_requests: raise RuntimeError("request_budget_exhausted")
        self.requests+=1;time.sleep(0.15)
        # Validate every redirect before following it, not just the final response.
        class OfficialRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,req,fp,code,msg,headers,newurl):
                if not approved_url(newurl,ticker,policy): raise ValueError("Unapproved redirect")
                return super().redirect_request(req,fp,code,msg,headers,newurl)
        opener=urllib.request.build_opener(OfficialRedirect())
        request=urllib.request.Request(url,headers={"User-Agent":self.user_agent})
        with opener.open(request,timeout=self.timeout) as response:
            raw=response.read();actual=response.url
        if not approved_url(actual,ticker,policy): raise ValueError("Unapproved response URL")
        return raw,actual
    def discover(self,ticker,start,cutoff,policy):
        self.requests=0
        issuer=policy.get("issuers",{}).get(ticker,{})
        docs=[];checks=[]
        for source in policy["required_sources"]:
            check=receipt(source)
            try:
                if source=="sec":
                    cik=str(issuer.get("cik", "")).zfill(10)
                    if not cik.isdigit() or int(cik)==0: raise ValueError("missing_registered_cik")
                    raw,_=self.fetch(f"https://data.sec.gov/submissions/CIK{cik}.json",ticker,policy)
                    submissions=json.loads(raw); recent=submissions.get("filings",{}).get("recent")
                    if not isinstance(recent,dict) or "filingDate" not in recent: raise ValueError("invalid_sec_index")
                    segments=[recent]
                    for segment in submissions.get("filings",{}).get("files",[]):
                        if segment.get("filingFrom","")<=day(cutoff) and segment.get("filingTo","9999")>=day(start):
                            name=segment.get("name","")
                            if not re.fullmatch(r"CIK\d{10}-submissions-\d+\.json",name): raise ValueError("invalid_archive_name")
                            body,_=self.fetch("https://data.sec.gov/submissions/"+name,ticker,policy)
                            segments.append(json.loads(body))
                    filings={}
                    for segment in segments:
                        for index,filed in enumerate(segment.get("filingDate",[])):
                            if day(start)<=filed<=day(cutoff):
                                acc=segment["accessionNumber"][index]; primary=segment["primaryDocument"][index]
                                filings[acc]=(filed,primary,segment["form"][index])
                    for acc,(filed,primary,form) in sorted(filings.items()):
                        base=f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-','')}/"
                        index_body,_=self.fetch(base+"index.json",ticker,policy)
                        listing=json.loads(index_body)["directory"]["item"]
                        names=[x["name"] for x in listing if re.search(r"\.html?$",x["name"],re.I) and not x["name"].endswith("-index.html")]
                        if not re.search(r"\.html?$",primary,re.I):
                            raise ValueError("unsupported_primary_document_format")
                        if primary not in names: names.insert(0,primary)
                        for name in names:
                            if "/" in name or ".." in name: raise ValueError("invalid_document_name")
                            body,actual=self.fetch(base+name,ticker,policy)
                            doc=make_document(ticker=ticker,url=base+name,actual_url=actual,raw=body,published_at=filed,form=form,first_seen_at=cutoff)
                            self._preserve(doc,body);docs.append(doc)
                            if not doc["parse_complete"]: check["parse_complete"]=False
                    check["filings_checked"]=len(filings)
                elif source=="issuer_rss":
                    feed=issuer.get("rss_url")
                    if not feed: raise ValueError("missing_configured_official_rss")
                    raw,_=self.fetch(feed,ticker,policy);root=ET.fromstring(raw)
                    items=root.findall(".//item")
                    if not items and root.tag.endswith("feed"):
                        items=root.findall("{http://www.w3.org/2005/Atom}entry")
                    # Feed has to cover the requested start. Unknown archives cannot
                    # be marked complete just because a finite RSS response ended.
                    dated=[]
                    for item in items:
                        published=item.findtext("pubDate") or item.findtext("{http://www.w3.org/2005/Atom}published")
                        if not published: raise ValueError("undated_rss_item")
                        try: stamp=parsedate_to_datetime(published).isoformat()
                        except ValueError: stamp=datetime.fromisoformat(published.replace("Z","+00:00")).isoformat()
                        link=item.findtext("link")
                        if not link:
                            atom=item.find("{http://www.w3.org/2005/Atom}link");link=atom.get("href") if atom is not None else None
                        dated.append(day(stamp))
                        if day(start)<=day(stamp)<=day(cutoff):
                            body,actual=self.fetch(link,ticker,policy)
                            doc=make_document(ticker=ticker,url=link,actual_url=actual,raw=body,published_at=stamp,source_id=source,first_seen_at=cutoff)
                            self._preserve(doc,body);docs.append(doc)
                            if not doc["parse_complete"]: check["parse_complete"]=False
                    if not dated or min(dated)>day(start): check["window_complete"]=False
                    if any(e.tag.endswith("link") and e.get("rel")=="next" for e in root.iter()): check["pagination_complete"]=False
                else:
                    raise ValueError("unsupported_required_source_adapter:"+source)
            except Exception as exc:
                check.update(success=False,window_complete=False,issues=[f"{type(exc).__name__}: {exc}"])
                if "budget" in str(exc): check["budget_exhausted"]=True
            checks.append(check)
        return docs,checks
    def _preserve(self,doc,body):
        dest=self.cache/doc["raw_sha256"]
        dest.with_suffix(".body").write_bytes(body)
        dest.with_suffix(".json").write_text(json.dumps(doc,ensure_ascii=False),encoding="utf-8")
