"""Read registered issuer press directories as research-only fallback evidence."""
from datetime import date
import re
from urllib.parse import urljoin, urlsplit

from .ai.chunks import select_chunks
from .ai.references import ReferenceInput, build_reference_prompt, rule_reference_reviews
from .content.parse import parse_document
from .model import SourceType
from .research_tools import Links, action, legal, ranked
from .snapshots import pinned_pair
from .textutil import date_window
from .us_discovery import _issuer_publication

DIRECTORY = "search_distribution_directory"
RELEASE = "read_distribution_release"
TOOLS = {DIRECTORY, RELEASE}
_RULES = {
    "mtrustcompany.marketminute.com": (
        r"/article/publisher/[^/]+/?", r"/article/bizwire-\d{4}-\d{1,2}-\d{1,2}-[a-z0-9-]+/?"
    ),
    "www.prnewswire.com": (r"/news/[a-z0-9-]+/?", r"/news-releases/[a-z0-9-]+-\d+\.html"),
}


def allowed(url, kind):
    parts = urlsplit(url)
    patterns = _RULES.get(parts.hostname)
    return bool(patterns and parts.netloc == parts.hostname and parts.scheme == "https"
                and not parts.query and not parts.fragment
                and re.fullmatch(patterns[kind == RELEASE], parts.path))


def directory_option(url):
    if not allowed(url, DIRECTORY):
        raise ValueError("unapproved release directory")
    return {**action(DIRECTORY, url, "Search registered issuer press distributor",
                     "registered public distribution directory", 119),
            "search_recovery": "no_readable_original_try_issuer_distribution"}


def listing_options(raw, url, sha, start, end):
    parser = Links()
    parser.feed(raw.decode("utf-8", "replace"))
    options = []
    for href, title in parser.items:
        target = legal(url, urljoin(url, href))
        if not target or not allowed(target, RELEASE):
            continue
        path = urlsplit(target).path
        if not re.search(r"\bdividends?\b", path.replace("-", " ") + " " + title, re.I):
            continue
        if re.search(r"preferred.stock.dividends?", path, re.I) and "common" not in path:
            continue
        hint = re.search(r"bizwire-(\d{4})-(\d{1,2})-(\d{1,2})-", path)
        if hint:
            try:
                day = date(*map(int, hint.groups()))
            except ValueError:
                continue
            if not start <= day <= end:
                continue
        options.append(action(RELEASE, target, " ".join(title.split()) or path, sha, 123 if hint else 120))
    return ranked(options)[:4]


def _confirmed_release(doc, text, company, start, end, raw):
    head = text[:18000]
    name = re.sub(r"[, ]+(?:incorporated|inc|corporation|corp)\.?$", "", re.sub(r"\s*/[A-Z]+/?$", "", company.strip()), flags=re.I)
    issuer = re.escape(name)
    host = urlsplit(doc.url).hostname
    if host == "www.prnewswire.com":
        attributed = re.search(rf"\b(?:News provided by|SOURCE)\s+{issuer}\s+(?:Corporation|Inc\.?)\b", text, re.I)
    else:
        attributed = re.search(rf"\bBy\s+{issuer}\s+Investor Relations\b", head, re.I)
        if not attributed:
            attributed = re.search(rf"\b(?:Source|Author)\s*:\s*{issuer}\s+Investor Relations\b", head, re.I)
        if not attributed and re.search(r"View source version on businesswire\.com:\s*https://www\.businesswire\.com/news/home/\d+/en/", text):
            attributed = re.search(rf"\b{issuer}\s+Investor Relations Contact\b", text, re.I)
    declared = re.search(rf"\b{issuer}(?:\s+(?:Incorporated|Corporation|Inc\.?))?.{{0,190}}?\bdeclared\b.{{0,120}}?\bdividend\b", head, re.I|re.S)
    day, basis = _issuer_publication(raw, doc.url)
    if day is None and basis is None and declared:
        # Derive only from the article's pre-declaration text, never from its URL.
        header = head[max(0, declared.start()-460):declared.start()]
        header = re.sub(r"(\d{1,2})(?:st|nd|rd|th)\b", r"\1", header)
        dates = {day for day, _, _ in date_window(header)}
        if len(dates) == 1:
            day, basis = dates.pop(), "publisher release header"
    if not (attributed and declared and day and start <= day <= end):
        return None
    return day, basis, attributed.group()


def execute_distribution(spec, directory, fetcher, row, company, start, end):
    kind, url = spec["tool"], spec["url"]
    if not company or not legal(directory, url) or not allowed(url, kind) or (kind == DIRECTORY and url != directory):
        raise ValueError("distribution action is outside the registered issuer scope")
    doc = fetcher.fetch(url, source_type=SourceType.VENDOR, step=kind)
    obs = dict(url=url, sha256=doc.sha256 or None, outcome=doc.error or "distribution_body_unavailable",
               options=[], candidate=None, lead=None)
    if not doc.ok or not doc.sha256:
        return obs
    raw, meta, _ = pinned_pair(fetcher.cache_dir, url, doc.sha256)
    if kind == DIRECTORY:
        obs["options"] = listing_options(raw, url, doc.sha256, start, end)
        obs["outcome"] = "distribution_candidates_located" if obs["options"] else "distribution_directory_no_dividend_candidates"
        return obs
    parsed = parse_document(raw, url=url, content_type=meta.get("content_type", ""),
                            content_encoding=meta.get("content_encoding", ""), http_status=200)
    text = parsed["text"]
    confirmed = _confirmed_release(doc, text, company, start, end, raw) if parsed["quality_status"] == "ok" else None
    if not confirmed:
        obs["outcome"] = "distribution_date_or_attribution_unresolved"
        return obs
    day, basis, attribution = confirmed
    doc.published_at = day.isoformat()
    doc.text = text
    chunks = select_chunks(text, doc.sha256)
    prepared = ReferenceInput(chunks, *build_reference_prompt(doc, chunks, parsed["tables"]))
    events = rule_reference_reviews(prepared, doc.published_at)
    obs.update(outcome="issuer_distribution_body_read", attributed_lead=dict(
        ticker=row["ticker"], cik=row["sec"]["cik"], publisher=company, publication_date=doc.published_at,
        publication_basis=basis, publisher_quote=attribution, source_class="issuer_attributed_distribution",
        source_role="VENDOR", authority="research_only", state="needs_independent_official_evidence",
        verdict=None, url=url, sha256=doc.sha256, events=events))
    return obs
