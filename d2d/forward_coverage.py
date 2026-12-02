"""Score independent official-event discovery at the disclosure stage."""
from contextlib import closing
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import re
import hashlib
import json
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit

from .decision_ops import authorized_reviewer
from .us_review import _read_snapshot, _pins
from .us_store import _json, _now

_SCHEMA = """CREATE TABLE IF NOT EXISTS window_answer(
 cohort TEXT, ticker TEXT, window TEXT, version INTEGER, signed_at TEXT, answer TEXT,
 PRIMARY KEY(cohort,ticker,window,version))"""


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
    ir_host = urlsplit(ir).hostname
    archive_pattern = re.compile(rf"https://data\.sec\.gov/submissions/CIK{cik:010d}-submissions-[0-9]+\.json")
    required_pages = set()
    def official(url):
        parts = urlsplit(url)
        return parts.scheme=="https" and (url==sec_index or archive_pattern.fullmatch(url) or
              (parts.hostname=="www.sec.gov" and parts.path.startswith(f"/Archives/edgar/data/{cik}/")) or
              (ir_host and parts.hostname==ir_host))
    if sec_index not in {entry["url"] for entry in answer["inventory"]} and not answer["gaps"]:
        raise ValueError("a complete US window needs the registered issuer submissions snapshot")
    for entry in answer["inventory"]:
        url = entry["url"]
        key = hashlib.sha256(url.encode()).hexdigest()
        base = Path(cache)/key[:2]/key
        raw = base.with_suffix(".body").read_bytes()
        meta = json.loads(base.with_suffix(".json").read_text())
        if (not raw or meta["url"]!=url or meta["sha256"]!=entry["sha256"] or meta.get("http_status")!=200
                or hashlib.sha256(raw).hexdigest()!=entry["sha256"] or not official(url)):
            raise ValueError("reviewed inventory does not match the saved source")
        if not answer["gaps"]:
            captured = datetime.fromisoformat(meta.get("fetched_at", ""))
            cutoff = date.fromisoformat(window["end"]) + timedelta(days=1)
            if captured.tzinfo is None or captured.astimezone(ZoneInfo("America/New_York")).date() < cutoff:
                raise ValueError("inventory was not captured after the complete disclosure window")
        if archive_pattern.fullmatch(url):
            page = json.loads(raw)
            if (not isinstance(page.get("form"), list) or not isinstance(page.get("filingDate"), list)
                    or len(page["filingDate"]) != len(page["form"])):
                raise ValueError("invalid historical submissions page")
        if url == sec_index:
            index = json.loads(raw)
            if int(index["cik"]) != cik or not isinstance(index["filings"]["recent"]["form"],list):
                raise ValueError("the submissions snapshot does not identify this issuer")
            recent = index["filings"]["recent"]
            if not answer["gaps"] and (not isinstance(recent.get("filingDate"), list)
                    or len(recent["filingDate"]) != len(recent["form"])
                    or not isinstance(index["filings"].get("files"), list)):
                raise ValueError("incomplete SEC submissions inventory")
            for segment in index["filings"].get("files", []):
                if segment["filingFrom"] <= window["end"] and segment["filingTo"] >= window["start"]:
                    required_pages.add("https://data.sec.gov/submissions/" + segment["name"])
    if not answer["gaps"] and required_pages.difference(entry["url"] for entry in answer["inventory"]):
        raise ValueError("matching historical filing indexes are missing")
    for item in answer["events"]:
        event = item["event"]
        if (not window["start"]<=date.fromisoformat(event["published_at"][:10]).isoformat()<=window["end"]
                or event["state"]!="announced" or event["source_event_id"] in ids):
            raise ValueError("event is duplicated or outside the scope")
        if not official(item["document"]["url"]):
            raise ValueError("event must cite a registered issuer or SEC disclosure")
        ids.add(event["source_event_id"])
        _pins(event,item["evidence"],_read_snapshot(item["document"],cache))
    packed = _json(dict(answer, inventory_policy=2))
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


def score(path,cohort,cohort_hash,reports):
    from .us_batch import report
    runs = {}
    for batch in reports:
        data = report(batch)
        if data["audit"]["status"]!="verified":
            raise ValueError("require an audited batch")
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
            runs[key] = state, {doc["digest"] for doc in docs if doc["status"] == "done"}
    answers = {}
    if Path(path).is_file():
        with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True)) as db:
            for t,w,body in db.execute("SELECT ticker,window,answer FROM window_answer WHERE cohort=? ORDER BY version",(cohort_hash,)):
                answers[t,w] = json.loads(body)
    rows = []
    found = expected = 0
    for w in cohort["windows"]:
        for ticker in cohort["issuers"]:
            item = {"ticker":ticker,"window":w["id"]}
            a = answers.get((ticker,w["id"]))
            state,hits = runs.get((ticker,w["start"],w["end"]), ("missing_run",set()))
            item["run_status"] = state
            if not a or a["gaps"] or a.get("inventory_policy") != 2:
                item["status"] = "unsigned" if not a else "reference_gap" if a["gaps"] else "requires_resign"
            elif state != "completed":
                item["status"] = state
            else:
                events = a["events"]
                n = sum(x["document"]["sha256"] in hits for x in events)
                found += n
                expected += len(events)
                item.update(status="scored",expected=len(events),with_disclosure=n)
            rows.append(item)
    return {"registered":len(rows),"scored":sum(x["status"]=="scored" for x in rows),
            "expected_events":expected,"events_with_source_found":found,
            "event_disclosure_recall":found/expected if expected else None,"windows":rows}


def command(args):
    raw = args.cohort.read_bytes()
    cohort, digest = json.loads(raw), hashlib.sha256(raw).hexdigest()
    from .sources.issuer import load_registry
    result = (sign(args.db,cohort,digest,json.loads(args.answer.read_text()),args.cache,
                   load_registry(args.issuer_registry) if args.issuer_registry else {})
              if args.action=="sign" else score(args.db,cohort,digest,args.batch))
    print(json.dumps(result,indent=2))
