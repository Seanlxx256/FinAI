"""Resolve currency and listed share classes from bounded official evidence."""
from datetime import date
from collections import Counter
from dataclasses import asdict
import re
from urllib.parse import urlsplit

from .content.parse import parse_document
from .snapshots import pinned_pair
from .sources.sec import SecAdapter, ARCHIVE

_CLASS = re.compile(r"\bClass\s+([A-Z0-9]+)\s+common\s+(?:stock|shares?)\b", re.I)
_LISTING = re.compile(r"^(?:Nasdaq|New York Stock Exchange|NYSE|Cboe|The Nasdaq)\b", re.I)
_CODE = re.compile(
    r"(?<![A-Za-z])(?P<code>USD|CAD|EUR|GBP|AUD|JPY|CHF)\b"
    r"|(?<![A-Za-z])(?P<symbol>US\$|C\$|A\$|€|£)"
    r"|\b(?P<words>U\.?\s*S\.?|United States|Canadian|Australian)\s+dollars?\b", re.I)
_SYMBOLS = {"US$": "USD", "C$": "CAD", "A$": "AUD", "€": "EUR", "£": "GBP"}


def currency_codes(quote):
    """Extract explicit denomination. Bare dollar and yen signs are ambiguous."""
    codes = set()
    for match in _CODE.finditer(quote):
        if match["code"]:
            codes.add(match["code"].upper())
        elif match["symbol"]:
            codes.add(_SYMBOLS[match["symbol"].upper()])
        else:
            words = match["words"].casefold()
            codes.add("CAD" if words == "canadian" else "AUD" if words == "australian" else "USD")
    return codes


def common_classes(text):
    return sorted({m.upper() for m in _CLASS.findall(text)})


def collect_listing_source(fetcher, row):
    """Add at most one official cover for an announcement naming multiple classes."""
    candidates = []
    for candidate in row.get("candidates", ()):
        if any(len(common_classes(f.get("quote", ""))) > 1 for f in candidate.get("field_suggestions", [])):
            candidates.append(candidate)
    if not candidates or row["sec"].get("status") != "examined" or not row["sec"].get("cik"):
        return
    cutoff = min(c["publication_date"] for c in candidates)
    offset = len(fetcher.recorder.attempts)
    row["listing_source_status"] = "not_found"
    try:
        _collect_cover(fetcher,row,cutoff)
    finally:
        row["attempts"].extend(asdict(a) for a in fetcher.recorder.attempts[offset:])
        row["attempt_counts"] = dict(Counter(a["outcome"] for a in row["attempts"]))


def _collect_cover(fetcher,row,cutoff):
    cik = int(row["sec"]["cik"])
    sec = SecAdapter(fetcher)
    submission, _ = sec.submissions(cik)
    if not isinstance(submission,dict) or str(submission.get("cik","")).lstrip("0")!=str(cik):
        return
    filings = [f for f in sec._recent(submission)
               if isinstance(f.get("filingDate"), str) and f["filingDate"] <= cutoff
               and f.get("form") in ("10-Q","10-K","20-F")
               and re.fullmatch(r"\d{10}-\d{2}-\d{6}",f.get("accessionNumber",""))
               and re.fullmatch(r"[A-Za-z0-9_.-]+\.html?", f.get("primaryDocument",""))]
    if not filings:
        return
    filing = max(filings,key=lambda f:f["filingDate"])
    if (date.fromisoformat(cutoff)-date.fromisoformat(filing["filingDate"])).days > 180:
        return
    for doc in sec.filing_documents(cik,filing,exhibits=False,max_docs=1):
        if doc.ok and doc.sha256:
            row["listing_source"] = dict(url=doc.url,sha256=doc.sha256,filing_date=filing["filingDate"],
                                         cik=cik,form=filing["form"],accession=filing["accessionNumber"])
            row["listing_source_status"] = "captured"
        else:
            row["listing_source_status"] = "unavailable"


def verified_listing(cache, source, ticker, cik, publication):
    """Bind exact class, ticker and exchange cells in a contemporaneous SEC cover."""
    if not source or not cik:
        return None
    try:
        official = ARCHIVE.format(cik=int(cik),acc=source["accession"].replace("-",""))
        url = source["url"]
        if (int(cik)!=source["cik"] or urlsplit(url).netloc!="www.sec.gov" or not url.startswith(official)
            or not re.fullmatch(r"[A-Za-z0-9_.-]+\.html?",url[len(official):])
            or source["form"] not in ("10-Q","10-K","20-F")
            or not 0 <= (date.fromisoformat(publication)-date.fromisoformat(source["filing_date"])).days <= 180):
            return None
        raw,meta,_=pinned_pair(cache,url,source["sha256"])
        parsed=parse_document(raw,url=url,content_type=meta.get("content_type",""),
                              content_encoding=meta.get("content_encoding",""),http_status=meta["http_status"])
    except (OSError,ValueError,KeyError,TypeError):
        return None
    if parsed["quality_status"]!="ok":
        return None
    matches=[]
    for table in parsed["tables"]:
        if not table["closed"]:
            continue
        def populated(row):
            return [c for c in row["cells"] if c.get("text")]
        for index,row in enumerate(table["rows"]):
            header=" ".join(c["text"].lower() for c in populated(row))
            if not all(label in header for label in ("title of each class","trading symbol","name of each exchange")):
                continue
            for candidate in table["rows"][index+1:]:
                cells=populated(candidate)
                if len(cells)!=3 or candidate["grid_errors"] or candidate["carried_cells"]:
                    continue
                title,symbol,exchange=cells
                if symbol["text"].upper()!=ticker or not _LISTING.search(exchange["text"]):
                    continue
                labels=common_classes(title["text"])
                if len(labels)!=1 or not all(c.get("span") and c["span"][1]<=12000 and c.get("quote")
                                              and not c.get("nested") for c in cells):
                    continue
                matches.append(dict(**source,share_class=labels[0],
                                    cells={k:{"quote":c["quote"],"span":c["span"]} for k,c in zip(
                                         ("security_title","trading_symbol","exchange"),cells)}))
    return matches[0] if len(matches)==1 else None
