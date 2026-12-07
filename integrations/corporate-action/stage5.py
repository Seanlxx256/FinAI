"""Compare recorded AI candidate discovery with rules and verify official evidence."""

import argparse
import hashlib
import io
import json
import re
import sys
from pathlib import Path
from time import perf_counter
from urllib.parse import urljoin, urlsplit

from baseline import PageText, US_DATE, date_value, evidence
from fetch import HOSTS, ROOT
from stage3 import TablesAndLinks, read_source, sec_candidates
from stage3_collect import Collector, STORE as STAGE3_STORE, put_json, read_json


PLAN = ROOT / "cases/stage5-ai-plan.json"
REPORT = ROOT / "runs/stage5"
STORE = ROOT / "data/stage5"
MIRROR_HOST = "stock.walmart.com"
MIRROR_PREFIX = "/sec-filings/all-sec-filings/content/"
WMT_RELEASE = "https://corporate.walmart.com/news/2024/04/25/walmart-releases-2024-annual-report-and-proxy-statement"
WMT_PDF = ("https://corporate.walmart.com/content/dam/corporate/documents/newsroom/2024/04/25/"
           "walmart-releases-2024-annual-report-and-proxy-statement/walmart-inc-2024-annual-report.pdf")
RELEASE_ROLE = "ai_issuer_annual_publication"
ACCESSION = r"\d{10}-\d{2}-\d{6}"
SPLIT_SENTENCE = re.compile(
    rf"On (?P<date>{US_DATE}), the Company effected a (?P<new>\d+)-for-(?P<old>\d+) forward split of its common stock",
    re.I,
)
CASE_IDS = ("wmt-split-completion", "aapl-ex-date")
MAX_CANDIDATES = 2
MAX_PDF_PAGES = 150


def stage_inputs():
    folder = ROOT / "runs/stage3"
    events = read_json(folder / "events.json")
    if not any(event["ticker"] == "WMT" and event["route"] == "SPLIT_ANNOUNCEMENT" for event in events):
        folder = ROOT / "runs/stage5/reference-stage3"
        events = read_json(folder / "events.json")
    cases = {
        CASE_IDS[0]: next(e for e in events if e["ticker"] == "WMT" and e["route"] == "SPLIT_ANNOUNCEMENT"),
        CASE_IDS[1]: next(e for e in events if e.get("case_id") == "aapl-dist"),
    }
    return cases, read_json(folder / "candidates.json"), read_json(folder / "summary.json")


def read_plan(path):
    plan = read_json(path)
    rows = plan["case_plans"]
    if len(rows) != len(CASE_IDS) or {row["case_id"] for row in rows} != set(CASE_IDS):
        raise ValueError("Plan must supply one decision for each fixed evaluation case.")
    for row in rows:
        candidates = row["candidates"]
        if len(candidates) > MAX_CANDIDATES:
            raise ValueError("Plan exceeds the source budget.")
        expected = "CANDIDATES" if candidates else "ABSTAIN"
        if row["decision"] != expected or len({candidate["url"] for candidate in candidates}) != len(candidates):
            raise ValueError("Invalid or duplicate plan candidates.")
    return plan, {row["case_id"]: row for row in rows}


def initial_request(cases, candidates, summary):
    event = cases[CASE_IDS[0]]
    end = summary["window"][1]
    next_10k = min(
        (row for row in candidates if row["ticker"] == "WMT" and row["form"] == "10-K"
         and event["fields"]["announcement_date"] < row["filed"] <= end),
        key=lambda row: (row["filed"], row["accession"]),
    )
    apple = cases[CASE_IDS[1]]
    source, announcement = read_source(STAGE3_STORE, "WMT", "ir_1")
    if not announcement or source["snapshot"]["sha256"] != event["evidence"]["sha256"]:
        raise ValueError("The WMT announcement archive does not match the selected event.")
    text = normalized_html(announcement)
    date_match = re.search(rf"payable after market close on (?:Monday|Tuesday|Wednesday|Thursday|Friday), ({US_DATE})", text, re.I)
    if not date_match:
        raise ValueError("Missing explicit WMT distribution date in the original announcement.")
    distribution = {
        "value": date_value(date_match[1]),
        "proof": evidence(source["snapshot"], date_match[0],
                          {"normalized_html_chars": [date_match.start(), date_match.end()]}),
    }
    return {
        CASE_IDS[0]: {"event_id": event["event_id"], "ticker": "WMT", "as_of": end,
                      "gap": "completion_evidence", "announcement_date": event["fields"]["announcement_date"],
                      "ratio": event["fields"]["new_per_old"], "planned_distribution": distribution,
                      "rule_candidate": next_10k},
        CASE_IDS[1]: {"event_id": apple["event_id"], "ticker": "AAPL", "as_of": apple["as_of"],
                      "gap": "ex_date", "record_date": apple["fields"]["record_date"]["value"],
                      "pay_date": apple["fields"]["pay_date"]["value"],
                      "amount_per_share": apple["fields"]["amount_per_share"]["value"]},
    }


def issuer_url(accession, primary_document):
    if not re.fullmatch(ACCESSION, accession) or not re.fullmatch(r"[\w.-]+\.htm", primary_document):
        raise ValueError("Unsafe issuer filing path.")
    return f"https://{MIRROR_HOST}{MIRROR_PREFIX}{accession}/{primary_document}"


def canonical_mirror(candidate, candidates):
    url = candidate["url"]
    accession = candidate["accession"]
    metadata = next((row for row in candidates if row["ticker"] == "WMT"
                     and row.get("accession") == accession and row["form"] == "10-K"), None)
    if metadata is None:
        raise ValueError("AI suggestion is outside the approved WMT filing set.")
    primary = urlsplit(metadata["url"]).path.rsplit("/", 1)[1]
    if candidate["role"] == "ISSUER_ANNUAL_PDF" and url == WMT_PDF and accession == "0000104169-24-000056":
        return metadata
    if candidate["role"] != "ISSUER_HOSTED_SEC_FILING" or url != issuer_url(accession, primary):
        raise ValueError("AI suggested a URL outside the approved issuer filing path.")
    return metadata


def make_jobs(requests, plans, candidates):
    government = requests[CASE_IDS[0]]["rule_candidate"]
    if plans[CASE_IDS[1]]["candidates"]:
        raise ValueError("No AAPL ex-date document contract is approved for automatic fetch in this pilot.")
    jobs = [("WMT", "sec_rule_annual", government["url"])]
    mirror_jobs = []
    for candidate in plans[CASE_IDS[0]]["candidates"]:
        filing = canonical_mirror(candidate, candidates)
        is_pdf = candidate["role"] == "ISSUER_ANNUAL_PDF"
        role = ("ai_issuer_pdf_" if is_pdf else "ai_issuer_annual_") + filing["accession"].replace("-", "")
        mirror_jobs.append((candidate, filing, role))
        jobs.append(("WMT", role, candidate["url"]))
        if is_pdf:
            jobs.append(("WMT", RELEASE_ROLE, WMT_RELEASE))
    return jobs, mirror_jobs


def collect_sources(jobs, contact, store):
    for folder in ("sources", "blobs", "versions"):
        (store / folder).mkdir(parents=True, exist_ok=True)
    HOSTS.update({MIRROR_HOST, "corporate.walmart.com"})
    collector = Collector(contact, store, "backfill",
                          content_types=("text/html", "application/pdf"), max_bytes=20 * 1024 * 1024)
    for job in jobs:
        print(*collector.fetch(job), flush=True)


def normalized_html(html):
    page = PageText()
    page.feed(html)
    return " ".join("".join(page.parts).split())


def filing_proof(metadata, store):
    digest = metadata["index_sha256"]
    if not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError("Invalid SEC metadata hash.")
    body = (store / "blobs" / digest).read_bytes()
    if hashlib.sha256(body).hexdigest() != digest:
        raise ValueError("SEC filing index snapshot failed integrity verification.")
    index_payload = json.loads(body)
    if int(index_payload["cik"]) != 104169:
        raise ValueError("SEC filing index has an unexpected WMT CIK.")
    actual = next((row for row in sec_candidates("WMT", "0000104169", index_payload,
                                                 metadata["filed"], metadata["filed"])
                   if row["accession"] == metadata["accession"] and row["url"] == metadata["url"]), None)
    if actual is None or actual["form"] != metadata["form"]:
        raise ValueError("The archived SEC index does not support the filing identity/date.")
    return {"url": metadata["index_url"], "sha256": digest, "filed": actual["filed"],
            "accession": actual["accession"], "lookup": "filings.recent.accessionNumber + filingDate"}


def verify_split(text, source, metadata, request, archive=STAGE3_STORE, released=None, page=None, issuer_text=None):
    filing = filing_proof(metadata, archive)
    available = released or {"filed": filing["filed"], "evidence": filing}
    cutoff = request["as_of"]
    if available["filed"] > cutoff:
        return {"outcome": "AFTER_CUTOFF", "public_date": available["filed"], "as_of": cutoff}
    if not re.search(r"\bWalmart Inc\.", issuer_text or text, re.I):
        return {"outcome": "ISSUER_NOT_FOUND"}
    matches = list(SPLIT_SENTENCE.finditer(text))
    found = {
        (date_value(match["date"]), int(match["new"]), int(match["old"]))
        for match in matches
    }
    if len(found) != 1:
        return {"outcome": "COMPLETION_NOT_FOUND" if not found else "CONFLICTING_COMPLETION_TERMS"}
    effective, new, old = found.pop()
    if {"new": new, "old": old} != request["ratio"]:
        return {"outcome": "RATIO_CONFLICT"}
    if effective != request["planned_distribution"]["value"]:
        return {"outcome": "DISTRIBUTION_DATE_NEEDS_REVIEW"}
    if not request["announcement_date"] <= effective <= available["filed"]:
        return {"outcome": "DATE_ORDER_CONFLICT"}
    match = matches[0]
    locator = {"normalized_html_chars": [match.start(), match.end()]}
    if page is not None:
        locator = {"pdf_page": page, "normalized_page_chars": [match.start(), match.end()]}
    quote = evidence(source, match[0], locator)
    return {"outcome": "SUPPORTED", "field": request["gap"], "effective_date": effective,
            "new_per_old": {"new": new, "old": old}, "proof": quote, "publication": available,
            "sec_filing_identity": filing}


def verify_pdf_release(store):
    release, html = read_source(store, "WMT", RELEASE_ROLE)
    if not html or release["snapshot"]["final_url"] != WMT_RELEASE:
        return None
    text = normalized_html(html)
    date_match = re.search(
        rf"BENTONVILLE, Ark\., (?P<date>{US_DATE})\s*[\u2013\u2014-]\s*"
        r"Walmart Inc\. \(NYSE: WMT\) issued its 2024 Annual Report",
        text,
    )
    links = TablesAndLinks()
    links.feed(html)
    if not date_match or not any(urljoin(WMT_RELEASE, link) == WMT_PDF for link, _ in links.links if link):
        return None
    return {"filed": date_value(date_match["date"]), "evidence": evidence(
        release["snapshot"], date_match[0],
        {"normalized_html_chars": list(date_match.span()), "linked_pdf": WMT_PDF},
    )}


def evaluate_pdf(role, url, filing, req, store, profile=None):
    path = store / "sources" / f"WMT-{role}.json"
    source = read_json(path) if path.is_file() else {"status": "NOT_RUN"}
    snapshot = source.get("snapshot")
    result = {"role": role, "url": url, "fetch_state": source["status"], "archived": bool(snapshot)}
    if not snapshot:
        return {**result, "outcome": "SOURCE_UNAVAILABLE", "error": source.get("error")}
    if (snapshot["url"], snapshot["final_url"], snapshot["content_type"]) != (WMT_PDF, WMT_PDF, "application/pdf"):
        return {**result, "outcome": "UNEXPECTED_SOURCE"}
    released = verify_pdf_release(store)
    if not released:
        return {**result, "outcome": "PUBLICATION_DATE_UNVERIFIED"}
    if released["filed"] > req["as_of"]:
        return {**result, "outcome": "AFTER_CUTOFF", "public_date": released["filed"], "as_of": req["as_of"]}
    digest = snapshot["sha256"]
    if not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError("Invalid archived PDF digest.")
    body = (store / "blobs" / digest).read_bytes()
    if hashlib.sha256(body).hexdigest() != digest:
        raise ValueError("Archived PDF failed integrity verification.")
    if profile and profile["source_sha256"] != digest:
        return {**result, "outcome": "SOURCE_VERSION_CHANGED"}
    dependency_dir = STORE / "dependencies"
    if dependency_dir.is_dir() and str(dependency_dir) not in sys.path:
        sys.path.insert(0, str(dependency_dir))
    try:
        from pypdf import PdfReader
    except ImportError:
        return {**result, "outcome": "PDF_DEPENDENCY_UNAVAILABLE"}
    reader = PdfReader(io.BytesIO(body), strict=False)
    if len(reader.pages) > MAX_PDF_PAGES:
        return {**result, "outcome": "PDF_PAGE_BUDGET_EXCEEDED", "page_count": len(reader.pages)}
    page_range = range(1, len(reader.pages) + 1)
    if profile:
        page = profile.get("pdf_page")
        if type(page) is not int or page not in page_range:
            return {**result, "outcome": "INVALID_SAVED_LOCATOR"}
        page_range = sorted({page, *range(1, min(10, len(reader.pages)) + 1)})
    pages = {n: " ".join((reader.pages[n - 1].extract_text() or "").split()) for n in page_range}
    issuer = " ".join(pages[n] for n in range(1, min(10, len(reader.pages)) + 1))
    proposals = [
        verify_split(text, snapshot, filing, req, released=released, page=n, issuer_text=issuer)
        for n, text in pages.items() if SPLIT_SENTENCE.search(text)
    ]
    terms = {row["effective_date"] for row in proposals if row["outcome"] == "SUPPORTED"}
    if proposals and any(row["outcome"].endswith("CONFLICT") or row["outcome"].endswith("NEEDS_REVIEW") for row in proposals):
        return {**result, "outcome": "CONFLICTING_COMPLETION_TERMS"}
    match = next((row for row in proposals if row["outcome"] == "SUPPORTED"), None)
    if len(terms) == 1 and match:
        return {**result, **match, "pages_examined": len(pages)}
    return {**result, "outcome": "COMPLETION_NOT_FOUND", "pages_examined": len(pages)}


def evaluate_doc(role, url, filing, req, store, profile=None):
    if role.startswith("ai_issuer_pdf_"):
        return evaluate_pdf(role, url, filing, req, store, profile)
    source, content = read_source(store, "WMT", role)
    status = source["status"]
    result = {"role": role, "url": url, "fetch_state": status, "archived": bool(content)}
    if not content:
        return {**result, "outcome": "SOURCE_UNAVAILABLE", "error": source.get("error")}
    snapshot = source["snapshot"]
    if snapshot["url"] != url or snapshot["final_url"] != url or snapshot["content_type"] != "text/html":
        return {**result, "outcome": "UNEXPECTED_SOURCE"}
    return {**result, **verify_split(normalized_html(content), snapshot, filing, req)}


def path_replay(profile, request, candidates, store):
    if not profile:
        return {"outcome": "NO_VERIFIED_PATH"}
    metadata = next((row for row in candidates if row["ticker"] == profile["ticker"] == "WMT"
                     and row["form"] == "10-K" and row["accession"] == profile["validated_accession"]), None)
    if metadata is None:
        return {"outcome": "SCOPE_MISMATCH"}
    is_pdf = profile["scope"] == "ISSUER_ANNUAL_PDF"
    role = ("ai_issuer_pdf_" if is_pdf else "ai_issuer_annual_") + metadata["accession"].replace("-", "")
    url = WMT_PDF if is_pdf else issuer_url(metadata["accession"], urlsplit(metadata["url"]).path.rsplit("/", 1)[1])
    started = perf_counter()
    result = evaluate_doc(role, url, metadata, request, store, profile)
    if result["outcome"] == "SUPPORTED" and result["proof"]["sha256"] != profile["source_sha256"]:
        return {"outcome": "SOURCE_VERSION_CHANGED"}
    return {"mode": "OFFLINE_PROFILE_REPLAY", "planner_calls": 0, "web_fetches": 0,
            "verification_elapsed_seconds": round(perf_counter() - started, 3), **result}


def run(plan_path=PLAN, output=REPORT, store=STORE, contact=None):
    cases, candidates, summary = stage_inputs()
    request = initial_request(cases, candidates, summary)
    plan, plans = read_plan(plan_path)
    jobs, mirrors = make_jobs(request, plans, candidates)
    if contact:
        collect_sources(jobs, contact, store)

    wmt = request[CASE_IDS[0]]
    baseline = next(row for row in summary["label_evaluation"]["cases"] if row["ticker"] == "WMT")
    rule_sec = wmt["rule_candidate"]
    rule_result = evaluate_doc("sec_rule_annual", rule_sec["url"], rule_sec, wmt, store)
    started = perf_counter()
    upcoming = [evaluate_doc(role, row["url"], filing, wmt, store) for row, filing, role in mirrors]
    candidate_verification_elapsed = round(perf_counter() - started, 3)
    supported = [row for row in upcoming if row["outcome"] == "SUPPORTED"]
    verified_terms = {(row["effective_date"], json.dumps(row["new_per_old"], sort_keys=True)) for row in supported}
    resolved = supported[0] if len(verified_terms) == 1 else None
    if len(verified_terms) > 1:
        ai_outcome = "CONFLICTING_CANDIDATE_EVIDENCE"
    else:
        ai_outcome = "SUPPORTED" if resolved else "UNRESOLVED"

    profile = None
    cutoff_control = None
    if resolved:
        match = next(item for item in mirrors if item[2] == resolved["role"])
        pdf_source = resolved["role"].startswith("ai_issuer_pdf_")
        profile = {
            "ticker": "WMT", "scope": "ISSUER_ANNUAL_PDF" if pdf_source else "ISSUER_HOSTED_10K",
            "url_template": WMT_PDF if pdf_source else f"https://{MIRROR_HOST}{MIRROR_PREFIX}" + "{accession}/{primary_document}",
            "validated_accession": match[1]["accession"], "source_sha256": resolved["proof"]["sha256"],
        }
        if pdf_source:
            profile["pdf_page"] = resolved["proof"]["locator"]["pdf_page"]
        cutoff_control = evaluate_doc(match[2], match[0]["url"], match[1],
                                      {**wmt, "as_of": resolved["effective_date"]}, store)

    apple = cases[CASE_IDS[1]]
    archived_history = [{
        "url": entry["evidence"]["url"], "sha256": entry["evidence"]["sha256"],
        "fields_present": sorted(name for name, value in entry["fields"].items() if value is not None),
    } for entry in apple.get("retrospective_evidence", [])]
    output.mkdir(parents=True, exist_ok=True)
    put_json(output / "requests.json", request)
    put_json(output / "source-profile.json", profile or {})
    report = {
        "mode": plan["mode"], "engine": plan["engine"], "token_usage": plan["token_usage"],
        "token_usage_reason": plan["token_usage_reason"],
        "scoped_search_queries": sum(len(row["queries"]) for row in plan["case_plans"]),
        "cases": [
            {**wmt, "case_id": CASE_IDS[0], "stage3_status": cases[CASE_IDS[0]]["status"],
             "planned_queries": plans[CASE_IDS[0]]["queries"],
             "fixed_rank": {"outcome": "UNRESOLVED", "announcement_filing_rank": baseline["rank"],
                             "rank_scope": "Stage 3 announcement filing, not the completion 10-K."},
             "gap_rules": rule_result, "ai": {"outcome": ai_outcome, "candidates": upcoming,
                                             "verification_elapsed_seconds": candidate_verification_elapsed},
             "cutoff_control": cutoff_control,
             "profile_replay": path_replay(read_json(output / "source-profile.json"), wmt, candidates, store)},
            {**request[CASE_IDS[1]], "case_id": CASE_IDS[1], "stage3_status": apple["status"],
             "planned_queries": plans[CASE_IDS[1]]["queries"],
             "fixed_rank": {"outcome": "UNRESOLVED", "reason": "EX_DATE_MISSING"},
             "gap_rules": {"outcome": "UNRESOLVED", "reason": "OFFICIAL_HISTORY_HAS_NO_EX_DATE",
                           "official_history": archived_history},
             "ai": {"outcome": "ABSTAINED", "reason": plans[CASE_IDS[1]]["reason"],
                    "observed": plans[CASE_IDS[1]].get("observed", [])}},
        ],
    }
    put_json(output / "comparison.json", report)
    for row in report["cases"]:
        print(row["ticker"], row["gap_rules"]["outcome"], row["ai"]["outcome"])
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--plan", type=Path, default=PLAN)
    cli.add_argument("--contact", help="Run the bounded live download. Omit to replay archives only.")
    cli.add_argument("--prepare", action="store_true", help="Emit the exact gap context for an interactive AI search.")
    cli.add_argument("--reuse", action="store_true", help="Recheck the approved path without reading the AI plan.")
    args = cli.parse_args()
    if args.prepare:
        print(json.dumps(initial_request(*stage_inputs()), ensure_ascii=False, indent=2))
    elif args.reuse:
        cases, candidates, summary = stage_inputs()
        request = initial_request(cases, candidates, summary)[CASE_IDS[0]]
        print(json.dumps(path_replay(read_json(REPORT / "source-profile.json"), request, candidates, STORE),
                         ensure_ascii=False, indent=2))
    else:
        run(args.plan, contact=args.contact)

