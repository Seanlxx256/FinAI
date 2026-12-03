"""Score independent official-event discovery at the disclosure stage."""
from collections import Counter
from contextlib import closing
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import re
import hashlib
import json
from pathlib import Path
import sqlite3
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlsplit

from .decision_ops import authorized_reviewer
from .snapshots import pinned_pair
from .us_review import _read_snapshot, _pins
from .us_store import _json, _now
from .textutil import parse_date

_SCHEMA = """CREATE TABLE IF NOT EXISTS window_answer(
 cohort TEXT, ticker TEXT, window TEXT, version INTEGER, signed_at TEXT, answer TEXT,
 PRIMARY KEY(cohort,ticker,window,version))"""


class _ArchiveLinks(HTMLParser):
    def __init__(self, url):
        super().__init__()
        self.url = url
        self.links = set()

    def handle_starttag(self, tag, attrs):
        href = dict(attrs).get("href")
        if tag == "a" and href:
            self.links.add(urldefrag(urljoin(self.url, href)).url)


def _issuer_review(answer, ir_home, window):
    """The independent reviewer attests enumeration. Every page and release must be pinned."""
    review = answer.get("issuer_archive_review")
    if not isinstance(review, dict) or not ir_home:
        raise ValueError("a complete combined reference requires a registered issuer archive review")
    pages = review.get("pages")
    releases = review.get("releases")
    if (not isinstance(pages, list) or not pages
            or not isinstance(releases, list) or review.get("pagination_checked") is not True
            or review.get("start") != window["start"] or review.get("end") != window["end"]):
        raise ValueError("attest pagination and the exact issuer window; enumerate archive pages and releases")
    inventory = {e["url"] for e in answer["inventory"]}
    for url in pages + releases:
        if (not isinstance(url, str) or url not in inventory or urlsplit(url).scheme != "https"
                or urlsplit(url).netloc != urlsplit(ir_home).netloc):
            raise ValueError("issuer archive review requires pinned same-host sources")
    if len(set(pages + releases)) != len(pages + releases):
        raise ValueError("duplicate issuer archive pages or releases")
    if not isinstance(review.get("boundary_evidence"), dict):
        raise ValueError("provide dated issuer archive boundary evidence")
    return {"boundary_evidence": review["boundary_evidence"], "start": window["start"], "end": window["end"],
            "pages": pages, "releases": releases, "pagination_checked": True}


def sign(path, cohort, cohort_hash, answer, cache, registry=None):
    authorized_reviewer(path,answer["reviewer"])
    window = next((w for w in cohort["windows"] if w["id"]==answer["window"]),None)
    ticker = answer["ticker"]
    if not window or ticker not in cohort["issuers"]:
        raise ValueError("answer outside registered cohort")
    if not answer.get("scope") or not isinstance(answer.get("gaps"),list):
        raise ValueError("sign the examined source scope and identify any coverage gaps")
    if not answer.get("inventory"):
        raise ValueError("include the actual disclosure indexes reviewed, including for negative windows")
    ids = set()
    if not isinstance(answer["events"],list) or not isinstance(answer["inventory"],list):
        raise ValueError("inventory and declared events must be arrays")
    cik = int(cohort["issuers"][ticker])
    sec_index = f"https://data.sec.gov/submissions/CIK{cik:010d}.json"
    ir = (registry or {}).get(ticker,{}).get("ir_home","")
    if "issuer_archives" in cohort:
        frozen = cohort["issuer_archives"][ticker]
        if ir and ir!=frozen:
            raise ValueError("issuer archive differs from pre-registration")
        ir = frozen
    ir_host = urlsplit(ir).hostname
    archive_pattern = re.compile(rf"https://data\.sec\.gov/submissions/CIK{cik:010d}-submissions-[0-9]+\.json")
    combined = bool(ir or cohort.get("protocol_version") == "us-forward-discovery-1")
    issuer_review = _issuer_review(answer, ir, window) if combined and not answer["gaps"] else None
    required_pages = set()
    current_reports = []
    inventory_urls = {entry["url"] for entry in answer["inventory"]}
    page_links = {}
    def official(url):
        parts = urlsplit(url)
        return parts.scheme=="https" and parts.netloc==parts.hostname and not parts.fragment and (url==sec_index or archive_pattern.fullmatch(url) or
              (parts.hostname=="www.sec.gov" and parts.path.startswith(f"/Archives/edgar/data/{cik}/")) or
              (ir_host and parts.hostname==ir_host))
    if sec_index not in {entry["url"] for entry in answer["inventory"]} and not answer["gaps"]:
        raise ValueError("a complete US window needs the registered issuer submissions snapshot")
    cache_dirs = list(cache) if isinstance(cache,(list,tuple)) else [cache]
    sources = {}
    for entry in answer["inventory"]:
        url = entry["url"]
        for directory in cache_dirs:
            try:
                raw, meta, _ = pinned_pair(directory,url,entry["sha256"])
                break
            except (FileNotFoundError,ValueError):
                continue
        else:
            raise ValueError("reviewed inventory does not match the saved source")
        sources[url,entry["sha256"]] = directory
        if (not raw or meta["url"]!=url or meta["sha256"]!=entry["sha256"] or meta.get("http_status")!=200
                or hashlib.sha256(raw).hexdigest()!=entry["sha256"] or not official(url)):
            raise ValueError("reviewed inventory does not match the saved source")
        dynamic_index = (not issuer_review or url == sec_index
                         or archive_pattern.fullmatch(url) or url in issuer_review["pages"])
        if not answer["gaps"] and dynamic_index:
            captured = datetime.fromisoformat(meta.get("fetched_at", ""))
            cutoff = date.fromisoformat(window["end"]) + timedelta(days=1)
            if captured.tzinfo is None or captured.astimezone(ZoneInfo("America/New_York")).date() < cutoff:
                raise ValueError("inventory was not captured after the complete disclosure window")
        if issuer_review and url in issuer_review["pages"] + issuer_review["releases"]:
            parsed = _read_snapshot(entry, directory, raw=raw)
            if url in issuer_review["pages"]:
                links = _ArchiveLinks(url)
                links.feed(raw.decode("utf-8", "replace"))
                page_links[url] = links.links
                if url == issuer_review["pages"][-1]:
                    boundary = issuer_review["boundary_evidence"]
                    quote = boundary.get("quote")
                    day = parse_date(quote) if isinstance(quote, str) else None
                    if (not day or day.isoformat() > window["start"] or quote not in parsed["text"]
                            or boundary.get("url") != url):
                        raise ValueError("oldest reviewed archive page needs a dated quote reaching the window start")
        if archive_pattern.fullmatch(url):
            page = json.loads(raw)
            if (not isinstance(page.get("form"), list) or not isinstance(page.get("filingDate"), list)
                    or len(page["filingDate"]) != len(page["form"])):
                raise ValueError("invalid historical submissions page")
            if issuer_review:
                current_reports.append(page)
        if url == sec_index:
            index = json.loads(raw)
            if int(index["cik"]) != cik or not isinstance(index["filings"]["recent"]["form"],list):
                raise ValueError("the submissions snapshot does not identify this issuer")
            recent = index["filings"]["recent"]
            if not answer["gaps"] and (not isinstance(recent.get("filingDate"), list)
                    or len(recent["filingDate"]) != len(recent["form"])
                    or not isinstance(index["filings"].get("files"), list)):
                raise ValueError("incomplete SEC submissions inventory")
            if issuer_review:
                current_reports.append(recent)
            for segment in index["filings"].get("files", []):
                if segment["filingFrom"] <= window["end"] and segment["filingTo"] >= window["start"]:
                    required_pages.add("https://data.sec.gov/submissions/" + segment["name"])
    if not answer["gaps"] and required_pages.difference(entry["url"] for entry in answer["inventory"]):
        raise ValueError("matching historical filing indexes are missing")
    if issuer_review:
        pages = issuer_review["pages"]
        if any(b not in page_links[a] for a, b in zip(pages, pages[1:])):
            raise ValueError("issuer archive pagination links do not connect the pinned pages")
        if set(issuer_review["releases"]).difference(set.union(*page_links.values())):
            raise ValueError("reviewed issuer releases must be linked from the archive pages")
        for page in current_reports:
            for i, form in enumerate(page["form"]):
                if form not in ("8-K", "6-K", "8-K/A", "6-K/A") or not window["start"] <= page["filingDate"][i] <= window["end"]:
                    continue
                accession = page["accessionNumber"][i]
                base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/"
                directories = {base + name for name in ("index.json", accession + "-index.htm", accession + "-index.html")}
                primary = page["primaryDocument"][i]
                mirror_path = "/" + accession + "/" + primary
                mirror = any(urlsplit(u).hostname == ir_host and urlsplit(u).path.endswith(mirror_path)
                             for u in inventory_urls)
                if not inventory_urls.intersection(directories) or not (base + primary in inventory_urls or mirror):
                    raise ValueError("combined reference needs a filing directory and primary document for " + accession)
    for item in answer["events"]:
        event = item["event"]
        if (not window["start"]<=date.fromisoformat(event["published_at"][:10]).isoformat()<=window["end"]
                or event["state"]!="announced" or event["source_event_id"] in ids):
            raise ValueError("event is duplicated or outside the scope")
        if not official(item["document"]["url"]):
            raise ValueError("event must cite a registered issuer or SEC disclosure")
        if issuer_review and item["document"]["url"] not in inventory_urls:
            raise ValueError("include the reviewed event document in the combined reference inventory")
        ids.add(event["source_event_id"])
        document = item["document"]
        directory = sources.get((document["url"],document["sha256"]))
        if issuer_review and not directory:
            raise ValueError("event document version differs from the reviewed inventory")
        for root in [directory] if directory else cache_dirs:
            try:
                parsed = _read_snapshot(document,root)
                break
            except (OSError,ValueError):
                continue
        else:
            raise ValueError("reviewed event snapshot unavailable")
        _pins(event,item["evidence"],parsed)
    record = dict(answer, inventory_policy=3, issuer_archive_review=issuer_review)
    if answer["gaps"] and answer.get("issuer_archive_review"):
        record["partial_issuer_archive_review"] = answer["issuer_archive_review"]
    packed = _json(record)
    with closing(sqlite3.connect(path)) as db,db:
        db.execute(_SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        key = (cohort_hash,ticker,window["id"])
        old = db.execute("SELECT version,answer FROM window_answer WHERE cohort=? AND ticker=? AND window=? ORDER BY version DESC LIMIT 1",key).fetchone()
        if old and old[1]==packed:
            return {"version":old[0],"duplicate":True}
        version = old[0] if old else 0
        if version!=answer["expected_version"]:
            raise ValueError("window was signed at another version")
        db.execute("INSERT INTO window_answer VALUES (?,?,?,?,?,?)",(*key,version+1,_now(),packed))
        return {"version":version+1,"events":len(ids),"gaps":answer["gaps"]}


def _scope_observation(row, docs):
    gaps = list(row.get("coverage_gaps", []))
    if any(d["status"] not in ("done", "pending") for d in docs):
        gaps.append("document_unavailable")
    sec, ir = row.get("sec", {}), row.get("ir", {})
    if sec.get("archive_page_gaps") or sec.get("archive_page_limit_reached"):
        gaps.append("sec_archive_incomplete")
    decisions = row.get("recovery_decisions", [])
    unreadable = [{"url": d["url"], "sha256": d.get("sha256"), "quality": d.get("content_quality")}
                  for d in decisions if d.get("reason") == "snapshot_unusable"]
    return {"unreadable_snapshots": unreadable, "gaps": gaps, "issuer_status": ir.get("status"),
            "zero_links_reason": ir.get("zero_links_reason"), "issuer_candidate_links": ir.get("candidate_links"),
            "issuer_links_attempted": ir.get("links_attempted"), "sec_oldest_filing": sec.get("recent_list_oldest"),
            "candidate_documents_read": sum(d["status"] == "done" for d in docs),
            "deferred_requests": [v["url"] for v in decisions if v["action"] == "defer"]}


def _reference_status(answer, combined, ir_home):
    if not answer:
        return "unsigned"
    if answer["gaps"]:
        return "reference_gap"
    version = answer.get("inventory_policy")
    if version not in (2, 3):
        return "requires_resign"
    if combined:
        review = answer.get("issuer_archive_review")
        if version != 3 or not review:
            return "requires_resign"
        if ir_home and urlsplit(review["pages"][0]).netloc != urlsplit(ir_home).netloc:
            return "requires_resign"
    return "signed"


def score(path,cohort,cohort_hash,reports):
    from .us_batch import report
    runs = {}
    for batch in reports:
        data = report(batch)
        if data["audit"]["status"]!="verified":
            raise ValueError("require an audited batch")
        if data["config"].get("cohort_sha256", cohort_hash) != cohort_hash:
            raise ValueError("batch was frozen against a different cohort")
        for row in data["coverage"]:
            key = (row["ticker"],data["config"]["start"],data["config"]["end"])
            if key in runs:
                raise ValueError("two supplied runs cover the same security window")
            docs = [doc for doc in data["documents"] if any(link["ticker"] == row["ticker"] for link in doc["links"])]
            if row.get("status") == "pending":
                state = "not_started"
            elif any(doc["status"] == "pending" for doc in docs):
                state = "partial"
            elif row.get("coverage_gaps") or any(doc["status"] != "done" for doc in docs):
                state = "source_gap"
            else:
                state = "completed"
            observation = _scope_observation(row, docs)
            if state == "completed" and observation["gaps"]:
                state = "source_gap"
            selected = {(v["url"], v["sha256"]) for v in row.get("recovery_decisions", [])
                        if row.get("origin") == "cache_discovery" and v["action"] == "selected"}
            runs[key] = (state, {doc["digest"] for doc in docs if doc["status"] == "done"},
                         observation, selected, data["config"].get("registry", {}).get(row["ticker"], {}).get("ir_home"))
    answers = {}
    if Path(path).is_file():
        with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True)) as db:
            for t,w,body in db.execute("SELECT ticker,window,answer FROM window_answer WHERE cohort=? ORDER BY version",(cohort_hash,)):
                answers[t,w] = json.loads(body)
    rows = []
    found = expected = 0
    all_expected = all_found = signed_windows = 0
    signed_execution = Counter()
    for w in cohort["windows"]:
        for ticker in cohort["issuers"]:
            item = {"ticker":ticker,"window":w["id"], "start": w["start"], "end": w["end"]}
            a = answers.get((ticker,w["id"]))
            state, hits, observation, selected, ir_home = runs.get(
                (ticker,w["start"],w["end"]), ("missing_run", set(), {}, set(), None))
            ir_home = cohort.get("issuer_archives",{}).get(ticker,ir_home)
            combined = bool(ir_home or cohort.get("protocol_version") == "us-forward-discovery-1")
            review = a.get("issuer_archive_review") if a else None
            reference = _reference_status(a, combined, ir_home)
            scan = "finished" if state in ("source_gap", "completed") else state
            scope = "known_gaps" if observation.get("gaps") else "not_assessed"
            if scan == "finished":
                scope = "known_gaps" if state == "source_gap" else "unproven"
                if scope == "unproven" and reference == "signed":
                    needed = {(v["url"], v["sha256"]) for v in a["inventory"]}
                    if needed and needed <= selected:
                        scope = "reviewed_inventory_matched"
                    else:
                        scope = "known_gaps"
                        selected_urls = {url for url, _ in selected}
                        observation["missing_reviewed_urls"] = sorted(url for url, _ in needed if url not in selected_urls)
                        observation["different_snapshot_urls"] = sorted(url for url, _ in needed - selected if url in selected_urls)
            if scan == "finished" and observation["issuer_candidate_links"] == 0 and not observation["zero_links_reason"]:
                observation["zero_links_reason"] = "no_in_scope_ranked_links" if observation["issuer_status"] == "examined" else "unknown"
            if review:
                observation["reviewed_issuer_archive"] = review
            item.update(run_status=state, execution_status=scan, source_status=scope,
                        reference_status=reference, source_observation=observation)
            if reference == "signed":
                # A missing source, missing run or manually supplied manifest must not
                # remove an independently established event from the service denominator.
                signed_windows += 1
                signed_execution[scan] += 1
                discovered = {digest for _, digest in selected} & hits
                events = a["events"]
                seen = [event["event"]["source_event_id"] for event in events
                        if event["document"]["sha256"] in discovered]
                item["end_to_end"] = {"expected_events": len(events), "found_event_ids": seen,
                                      "not_found_event_ids": [event["event"]["source_event_id"] for event in events
                                                              if event["document"]["sha256"] not in discovered]}
                all_expected += len(events)
                all_found += len(seen)
            if reference != "signed":
                item["status"] = reference
            elif state != "completed":
                item["status"] = state
            elif scope != "reviewed_inventory_matched":
                item["status"] = "source_gap"
            else:
                events = a["events"]
                n = sum(x["document"]["sha256"] in hits for x in events)
                found += n
                expected += len(events)
                item.update(status="scored",expected=len(events),with_disclosure=n)
            rows.append(item)
    return {"registered":len(rows),"scored":sum(x["status"]=="scored" for x in rows),
            "expected_events":expected,"events_with_source_found":found,
            "event_disclosure_recall":found/expected if expected else None,
            "end_to_end":{"signed_windows":signed_windows, "execution_status":dict(signed_execution),
                          "expected_events":all_expected, "events_with_source_found":all_found,
                          "events_not_found":all_expected-all_found,
                          "event_disclosure_recall":all_found/all_expected if all_expected else None},
            "status_counts": {key: dict(Counter(row[key] for row in rows))
                              for key in ("execution_status", "source_status", "reference_status")},
            "windows":rows}


def command(args):
    raw = args.cohort.read_bytes()
    cohort, digest = json.loads(raw), hashlib.sha256(raw).hexdigest()
    from .sources.issuer import load_registry
    if args.action=="packets":
        from .review_inventory import build
        result = build(args.cohort,args.cache,args.output,
                       load_registry(args.issuer_registry) if args.issuer_registry else {})
        return print(json.dumps(result,indent=2))
    result = (sign(args.db,cohort,digest,json.loads(args.answer.read_text()),args.cache,
                   load_registry(args.issuer_registry) if args.issuer_registry else {})
              if args.action=="sign" else score(args.db,cohort,digest,args.batch))
    print(json.dumps(result,indent=2))
