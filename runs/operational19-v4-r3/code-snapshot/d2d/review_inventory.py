"""Prepare unsigned, source-first US review packets without consulting machine outcomes."""
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from .sources.sec import ARCHIVE, SUBMISSIONS_URL
from .content.decode import inflate
from .snapshots import atomic_write, pinned_pair


def _catalog(caches, homes):
    hosts = {urlsplit(u).netloc for u in homes.values()}
    catalog = {}
    for slot, cache in enumerate(caches):
        # The active sidecar is an entry point. Older versions are independently addressable.
        for file in sorted(Path(cache).glob("[0-9a-f][0-9a-f]/*.json")):
            try:
                meta = json.loads(file.read_bytes())
                url, sha = meta["url"],meta["sha256"]
                parts = urlsplit(url)
                if parts.scheme!="https" or parts.netloc not in hosts | {"www.sec.gov","data.sec.gov"}:
                    continue
                raw, side, _ = pinned_pair(cache,url,sha)
                if (not raw or side.get("http_status")!=200 or side.get("fetched_at") is None
                        or hashlib.sha256(url.encode()).hexdigest()!=file.stem):
                    continue
                item = {"url":url,"sha256":sha,"fetched_at":side["fetched_at"],"cache_slot":slot,
                        "content_type":side.get("content_type",""),"bytes":len(raw)}
                catalog.setdefault(url,{}).setdefault(sha,item)
            except (ValueError, OSError, KeyError, TypeError):
                continue
    return catalog


def _sec_rows(catalog,caches,cik,start,end):
    primary = SUBMISSIONS_URL.format(cik=cik)
    def latest(url):
        return max(catalog.get(url,{}).values(),key=lambda x:x["fetched_at"],default=None)
    def data(row):
        raw, meta, _ = pinned_pair(caches[row["cache_slot"]],row["url"],row["sha256"])
        return json.loads(inflate(raw,meta.get("content_encoding",""))[0])
    requested, filings, gaps = [primary], {}, []
    root = latest(primary)
    if not root:
        return requested, [], ["missing_submissions_index"]
    try:
        full = data(root)["filings"]
        tables = [full["recent"]]
        for chunk in full["files"]:
            if chunk["filingFrom"]>end or chunk["filingTo"]<start:
                continue
            name = chunk["name"]
            if not re.fullmatch(rf"CIK{cik:010d}-submissions-[0-9]+\.json",name):
                gaps.append("unrecognized_index_segment")
                continue
            url = "https://data.sec.gov/submissions/"+name
            requested.append(url)
            saved = latest(url)
            if saved:
                tables.append(data(saved))
            else:
                gaps.append("missing_index_segment")
        for tab in tables:
            for i,day in enumerate(tab["filingDate"]):
                if not start<=day<=end:
                    continue
                acc = tab["accessionNumber"][i]
                primary_name = tab["primaryDocument"][i]
                if not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}",acc):
                    gaps.append("invalid_accession")
                    continue
                base = ARCHIVE.format(cik=cik,acc=acc.replace("-",""))
                filings[acc] = {"accession":acc,"filing_date":day,"form":tab["form"][i],
                                "directory":base+"index.json","primary":base+primary_name}
    except (ValueError,KeyError,IndexError,TypeError):
        gaps.append("unreadable_filing_inventory")
    return requested, sorted(filings.values(),key=lambda r:(r["filing_date"],r["accession"])), sorted(set(gaps))


def build(cohort_path, caches, destination, registry=None):
    raw = Path(cohort_path).read_bytes()
    cohort = json.loads(raw)
    homes = {t:(registry or {}).get(t,{}).get("ir_home","") for t in cohort["issuers"]}
    homes.update(cohort.get("issuer_archives",{}))
    digest = hashlib.sha256(raw).hexdigest()
    catalog = _catalog(caches,homes)
    directory = Path(destination)
    packets = []
    all_versions = {}
    for window in cohort["windows"]:
        for ticker,cik in sorted(cohort["issuers"].items()):
            home = homes[ticker]
            indexes, filings, gaps = _sec_rows(catalog,caches,cik,window["start"],window["end"])
            prefixes = tuple(r["directory"].removesuffix("index.json") for r in filings)
            scope_urls = sorted(url for url in catalog if url in indexes or url.startswith(prefixes)
                                or home and urlsplit(url).netloc==urlsplit(home).netloc)
            for url in scope_urls:
                all_versions[url] = list(catalog[url].values())
            packets.append({"ticker":ticker,"cik":cik,"window":window,"cohort_sha256":digest,
                            "issuer_archive":home or None,"required_sec_indexes":indexes,
                            "filings_in_window":filings,"source_urls":scope_urls,"known_index_gaps":gaps,
                            "reference_status":"unsigned","events":None})
    artifact = {"cohort_sha256":digest,"cache_slots":[str(Path(p)) for p in caches],
                "source_versions":all_versions,"windows":packets}
    atomic_write(directory/"unsigned-inventory.json",(json.dumps(artifact,indent=2)+"\n").encode())
    return {"windows":len(packets),"source_urls":len(all_versions),"submitted_signatures":0,
            "sha256":hashlib.sha256((directory/"unsigned-inventory.json").read_bytes()).hexdigest()}
