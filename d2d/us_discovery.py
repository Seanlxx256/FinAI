"""Discover US disclosure candidates without a vendor claim or an expected amount."""

from collections import Counter
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path
import re
import json
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from .extract import classify_event, extract_from_document, has_distribution_content
from .model import SourceType
from .net import Fetcher
from .sources.issuer import link_date, rank_links
from .sources.sec import SecAdapter
from .us_event import competing_dividends


_FORMS = {"8-K", "8-K/A", "6-K", "6-K/A"}


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def live_sec_fetcher(cache_dir, recorder):
    opener = build_opener(_NoRedirect()).open
    return Fetcher(cache_dir, recorder, opener=opener,
                   allowed_hosts={"www.sec.gov", "data.sec.gov"}, content_parse=True)


def _issuer_publication_day(raw, url):
    """Use the publisher's release date only when its NewsArticle identifies this URL."""
    days = set()
    for block in re.findall(rb"""<script\b[^>]*\btype=["']application/ld\+json["'][^>]*>(.*?)</script\s*>""",
                            raw, re.I | re.S):
        try:
            data = json.loads(block)
        except (ValueError, UnicodeError):
            continue
        nodes = data if isinstance(data, list) else [data]
        for item in nodes:
            if not isinstance(item, dict) or item.get("@type") != "NewsArticle" or item.get("url") != url:
                continue
            try:
                days.add(datetime.fromisoformat(item["datePublished"]).date())
            except (KeyError, ValueError, TypeError):
                return None
    return next(iter(days)) if len(days) == 1 else None


def _links(fetcher, entry, start, end, limit, *, approved_live=False):
    """Inspect approved, already captured IR pages. Link dates are hints."""
    result = {"scope": "replay of configured IR homepage, same-host links only", "complete": False}
    home = entry.get("ir_home")
    if not home:
        return [], {**result, "status": "not_configured"}
    if approved_live:
        result["scope"] = "approved IR homepage and ranked same-host releases"
    if fetcher.mode != "replay" and not approved_live:
        return [], {**result, "status": "requires_historical_snapshot_replay"}
    home_doc = fetcher.fetch(home, source_type=SourceType.ISSUER, step="official_ir_home")
    if not home_doc.ok or not home_doc.snapshot_path:
        return [], {**result, "status": "home_unavailable"}
    raw = Path(home_doc.snapshot_path).read_bytes().decode("utf-8", "replace")
    links = []
    ranked = rank_links(home, raw, limit=None, allow_pdf=True)
    same_host_links = 0
    for _, url, label in ranked:
        if urlsplit(url).netloc != urlsplit(home).netloc or url == home:
            continue
        same_host_links += 1
        hint = link_date(url, label)
        if hint is None or start <= hint <= end:
            links.append((url, label))
    if not links:
        if not ranked:
            result["zero_links_reason"] = "no_ranked_disclosure_links"
        elif all(url == home for _, url, _ in ranked):
            result["zero_links_reason"] = "only_archive_self_link"
        elif not same_host_links:
            result["zero_links_reason"] = "no_eligible_same_host_links"
        else:
            result["zero_links_reason"] = "all_dated_links_outside_window"
    result["ranked_links"] = len(ranked)
    result["same_host_links"] = same_host_links
    docs = [home_doc]
    dated_articles = []
    for url, label in links[:limit]:
        doc = fetcher.fetch(url, source_type=SourceType.ISSUER, step="official_ir_announcement", title=label)
        day = _issuer_publication_day(Path(doc.snapshot_path).read_bytes(), url) if doc.ok and doc.snapshot_path else None
        if day:
            included = start <= day <= end
            dated_articles.append({"url": url, "sha256": doc.sha256, "published": day.isoformat(),
                                   "basis": "NewsArticle.datePublished", "in_window": included})
            if not included:
                continue
            doc.published_at = day.isoformat()
        docs.append(doc)
    result["dated_articles"] = dated_articles
    return docs, {**result, "status": "examined", "candidate_links": len(links),
                  "links_attempted": min(len(links), limit), "budget_limited": len(links) > limit}


def _candidate(doc):
    if not doc.ok or not has_distribution_content(doc.text or ""):
        return None
    event_type, flags = classify_event(doc.text)
    fields = extract_from_document(doc)
    amounts = competing_dividends(doc.text)
    return {
        "status": "needs_event_review",
        "doc_id": doc.doc_id, "source_type": doc.source_type.value,
        "url": doc.url, "sha256": doc.sha256, "accession": doc.accession or None,
        "publication_date": doc.published_at, "fetched_at": doc.fetched_at,
        "event_type_hint": event_type, "event_flags": flags,
        "competing_components": amounts,
        "field_suggestions": [
            {"field": item.field_name, "value": str(item.value), "quote": item.quote,
             "span": list(item.span), "extractor": item.extractor}
            for item in fields
        ],
    }


def discover(fetcher, tickers, start, end, *, issuer_registry=None,
             max_filings=10, max_docs=3, max_ir_links=5, sec_adapter=None, ir_fetcher=None, registered_ciks=None, max_archive_pages=0):
    if start > end:
        raise ValueError("discovery start must be on or before end")
    if min(max_filings, max_docs, max_ir_links) < 1:
        raise ValueError("discovery limits must be positive")
    registry = issuer_registry or {}
    sec = sec_adapter or SecAdapter(fetcher)
    reports = []
    for ticker in dict.fromkeys(ticker.upper() for ticker in tickers):
        ticker_attempt_start = len(fetcher.recorder.attempts)
        known = (registered_ciks or {}).get(ticker)
        match = {"cik_str":int(known)} if known else sec.resolve(ticker)[0]
        docs = []
        coverage = {"scope": "EDGAR recent current reports and selected exhibits", "complete": False}
        if not match:
            coverage["status"] = "unresolved_sec_identity"
        else:
            cik = int(match["cik_str"])
            sub, _ = sec.submissions(cik)
            if known:
                coverage.update(identity_source="registered_cohort",cik=str(cik))
            if not sub:
                coverage["status"] = "submissions_unavailable"
            elif known and str(sub.get("cik","")).lstrip("0") != str(cik):
                coverage["status"] = "registered_identity_mismatch"
            else:
                recent = sec._recent(sub)
                if max_archive_pages:
                    segments = [segment for segment in sub["filings"].get("files",[])
                                if segment.get("filingFrom","") <= end.isoformat() and
                                segment.get("filingTo","9999") >= start.isoformat()]
                    gaps = []
                    seen = {f["accessionNumber"] for f in recent}
                    for segment in segments[:max_archive_pages]:
                        name = segment.get("name","")
                        if not re.fullmatch(rf"CIK{cik:010d}-submissions-[0-9]+\.json",name):
                            gaps.append("invalid_archive_name")
                            continue
                        page,_ = fetcher.fetch_json("https://data.sec.gov/submissions/"+name,
                                                    source_type=SourceType.REGULATOR,step="sec_submissions_archive")
                        if not isinstance(page,dict) or not isinstance(page.get("form"),list):
                            gaps.append(name)
                            continue
                        for filing in sec._recent({"filings":{"recent":page}}):
                            if filing["accessionNumber"] not in seen:
                                recent.append(filing)
                                seen.add(filing["accessionNumber"])
                    coverage.update(archive_pages_selected=len(segments),archive_page_gaps=gaps,
                                    archive_page_limit_reached=len(segments)>max_archive_pages)
                dated = [(date.fromisoformat(filing["filingDate"]), filing)
                         for filing in recent if filing.get("filingDate")]
                chosen = sorted(((day, filing) for day, filing in dated
                                 if start <= day <= end and filing.get("form") in _FORMS),
                                key=lambda pair: (pair[0], pair[1]["accessionNumber"]), reverse=True)
                oldest = min((day for day, _ in dated), default=None)
                coverage.update(status="examined", cik=str(cik), matching_filings=len(chosen),
                                filings_attempted=min(max_filings, len(chosen)),
                                recent_list_oldest=oldest.isoformat() if oldest else None,
                                older_index_not_examined=bool(sub.get("filings", {}).get("files")),
                                start_precedes_recent=oldest is None or start < oldest,
                                budget_limited=len(chosen) > max_filings, max_documents_per_filing=max_docs)
                for _, filing in chosen[:max_filings]:
                    docs.extend(sec.filing_documents(cik, filing, exhibits=True, max_docs=max_docs))
        ir_docs, ir = _links(ir_fetcher or fetcher, registry.get(ticker, {}), start, end, max_ir_links,
                             approved_live=ir_fetcher is not None)
        unique_docs = {doc.doc_id: doc for doc in docs + ir_docs if doc.doc_id}
        candidates = []
        for doc in unique_docs.values():
            candidate = _candidate(doc)
            if candidate:
                candidates.append(candidate)
        rows = fetcher.recorder.attempts[ticker_attempt_start:]
        reports.append({"ticker": ticker, "sec": coverage, "ir": ir, "candidates": candidates,
                        "documents_available": sum(doc.ok for doc in unique_docs.values()),
                        "attempt_counts": dict(Counter(attempt.outcome.value for attempt in rows)),
                        "attempts": [asdict(attempt) for attempt in rows]})
    return {"start": start.isoformat(), "end": end.isoformat(), "mode": fetcher.mode,
            "securities": reports, "candidate_count": sum(len(row["candidates"]) for row in reports),
            "note": "Candidate coverage only. Review against source text and normalize stable event identities before official feed import."}
