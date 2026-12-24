"""Recover a research lead from an issuer-attributed Nasdaq press release."""
import json
import re
from urllib.parse import urljoin
from urllib.parse import urlsplit

from .ai.chunks import select_chunks
from .ai.references import ReferenceInput, build_reference_prompt, rule_reference_reviews
from .content.parse import parse_document
from .model import SourceDocument, SourceType
from .snapshots import pinned_pair, url_base
from .textutil import parse_date
from .research_tools import Links, action, classified, ranked
from .content.decode import decode_text, inflate

_RELEASE = re.compile(r"/press-release/[a-z0-9-]+/?")
_PUBLISHED = re.compile(r"\bPublished\s+([A-Za-z]{3,9}\s+\d{1,2},\s+\d{4})\s+\d{1,2}:\d{2}\s*(?:a|p)m\s+E[SD]T\b", re.I)
_WIRE = re.compile(r"https://www\.businesswire\.com/news/home/\d{10,20}/en/?(?=\s|$)")
_EXCHANGE = r"(?:NYSE|Nasdaq|NYSE American|NYSE Arca|Cboe)"
_AUTHORS = re.compile(r"\bSource:\s*([\w ,.'’&()-]{2,180}?)\s+The views and opinions expressed herein", re.I)


def _name_key(name):
    normalized = " ".join(re.findall(r"\w+",name.casefold()))
    return re.sub(r"\bcorp(?:oration)?$", "corp", normalized)


def release_url(url):
    try:
        parts = urlsplit(url)
    except (ValueError,TypeError):
        return False
    return (parts.scheme == "https" and parts.netloc == "www.nasdaq.com"
            and not parts.query and not parts.fragment and bool(_RELEASE.fullmatch(parts.path)))


def publisher_index(ticker):
    if not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,11}",ticker):
        raise ValueError("invalid listing symbol")
    symbol=ticker.lower().replace(".","-")
    return f"https://www.nasdaq.com/market-activity/stocks/{symbol}/press-releases"


def publisher_options(raw,url,sha,start,end):
    markup=decode_text(inflate(raw,max_bytes=5_000_000)[0],"")["text"]
    parser=Links()
    parser.feed(markup)
    options=[]
    for href,label in parser.items:
        try:
            target=urljoin(url,href)
        except ValueError:
            continue
        if release_url(target):
            hints=classified(target,label,sha,start,end)
            if hints:
                options.append(action("read_attributed_release",target,label,sha,hints["rank"]))
    return ranked(options)[:12]


def execute_publisher_action(fetcher,spec,row,start,end):
    """Fetch only a scoped directory or the exact release returned by a search action."""
    ticker,kind,url=row["ticker"],spec["tool"],spec["url"]
    index=kind=="search_publisher_archive"
    if not (index and url==publisher_index(ticker) or kind=="read_attributed_release" and release_url(url)):
        raise ValueError("unapproved publisher URL")
    doc=fetcher.fetch(url,source_type=SourceType.VENDOR,step=kind)
    out=dict(url=url,sha256=doc.sha256 or None,outcome=doc.error or doc.content_quality or "unavailable",
             options=[],candidate=None,lead=None)
    if not doc.ok or not doc.sha256:
        return out
    if index:
        raw,_,_=pinned_pair(fetcher.cache_dir,url,doc.sha256)
        out["options"]=publisher_options(raw,url,doc.sha256,start,end)
        out["outcome"]="publisher_release_links" if out["options"] else "publisher_directory_unavailable_or_empty"
        return out
    try:
        cik=int(row["sec"]["cik"])
        sec_url=f"https://data.sec.gov/submissions/CIK{cik:010d}.json"
        identity_sha=json.loads(url_base(fetcher.cache_dir,sec_url).with_suffix(".json").read_bytes())["sha256"]
        lead=inspect_release(fetcher.cache_dir,url,doc.sha256,ticker=ticker,cik=cik,
                             submissions_cache=fetcher.cache_dir,submissions_sha=identity_sha,start=start,end=end)
    except (OSError,ValueError,KeyError,TypeError):
        out["outcome"]="attribution_or_scope_unresolved"
        return out
    out["outcome"]="attributed_release_lead" if lead["events"] else "attributed_release_without_bound_event"
    if lead["events"]:
        out["attributed_lead"]=lead
    return out


def inspect_release(cache, url, sha, *, ticker, cik, submissions_cache, submissions_sha, start, end):
    """Check publisher attribution and the official SEC registrant before grounding terms."""
    if not release_url(url):
        raise ValueError("expected a public Nasdaq press release URL")
    sec_url = f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json"
    identity_raw, _, _ = pinned_pair(submissions_cache, sec_url, submissions_sha)
    identity = json.loads(identity_raw)
    name = identity.get("name", "").strip()
    if (not name or str(identity.get("cik","")).lstrip("0") != str(int(cik))
        or ticker not in identity.get("tickers", [])):
        raise ValueError("the pinned SEC submission does not match this security")
    raw,meta,_ = pinned_pair(cache,url,sha)
    parsed = parse_document(raw,url=url,content_type=meta.get("content_type",""),
                            content_encoding=meta.get("content_encoding",""),http_status=meta["http_status"])
    if parsed["quality_status"] != "ok":
        raise ValueError("publisher body unavailable")
    text = parsed["text"]
    publication_markers = list(_PUBLISHED.finditer(text[:5000]))
    authors = list(_AUTHORS.finditer(text))
    key = _name_key(name)
    publisher_pattern = re.escape(key)
    if key.endswith(" corp"):
        publisher_pattern = re.escape(key[:-5])+r"[,]?\s+corp(?:oration)?\.?"
    symbol_pattern = re.escape(ticker)
    security = re.compile(rf"\b{publisher_pattern}\s*\(\s*{_EXCHANGE}\s*:\s*{symbol_pattern}\s*\)", re.I)
    issuer = security.search(text[:7000])
    if (len(publication_markers)!=1 or len(authors)!=1 or _name_key(authors[0][1])!=key
        or not issuer or publication_markers[0].end()>issuer.start() or issuer.end()>authors[0].start()):
        raise ValueError("publication header, ticker or issuer attribution is ambiguous")
    wire_links = set(_WIRE.findall(text[issuer.end():authors[0].start()]))
    if len(wire_links) != 1:
        raise ValueError("a unique source wire link is required")
    day = parse_date(publication_markers[0][1])
    if day is None or not start <= day <= end:
        raise ValueError("release is outside the requested window")
    doc = SourceDocument(sha,url,SourceType.VENDOR,"",200,True,text=text,sha256=sha,published_at=day.isoformat())
    chunks = select_chunks(text,sha)
    prepared = ReferenceInput(chunks,*build_reference_prompt(doc,chunks,parsed["tables"]))
    events = rule_reference_reviews(prepared,day.isoformat())
    events = [event for event in events if all(
        issuer.end() <= f["span"][0] < f["span"][1] <= authors[0].start()
        and text[slice(*f["span"])] == f["quote"] for f in event["field_evidence"].values())]
    return dict(ticker=ticker,cik=int(cik),publisher=name,publication_date=day.isoformat(),
                source_class="issuer_attributed_syndication",source_role="VENDOR",authority="research_only",
                state="needs_independent_official_evidence",verdict=None,url=url,sha256=sha,
                original_wire_url=next(iter(wire_links)),
                security_identity=dict(url=sec_url,sha256=submissions_sha),
                publisher_quote=dict(quote=authors[0][1],span=list(authors[0].span(1))),
                trading_symbol_quote=dict(quote=issuer[0],span=list(issuer.span())),
                events=events)
