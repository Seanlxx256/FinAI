"""Plan bounded official-source collection from missing lookups in audited discovery runs."""
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
try:
    import fcntl
except ImportError:
    fcntl = None
import json
from pathlib import Path
import sqlite3
import time
from urllib.parse import urlsplit

from . import us_batch
from .batch_audit import digest
from .model import SourceType
from .net import Fetcher, Recorder

_PRIORITY = {"official_ir_archive_page":0, "sec_filing_index":1, "official_ir_home":2,
             "official_ir_announcement":3, "sec_exhibit_document":4, "sec_primary_document":4,
             "sec_submissions_archive":5, "sec_submissions":6}
_STOP_HOST = {"access_challenge", "declared_access_denial", "policy_unavailable", "rate_limited"}


def plan(batches, *, previous=(), renders=()):
    targets, heads = {}, set()
    derivatives = {}
    for file in renders:
        result = json.loads(Path(file).read_bytes())
        if (result.get("kind")!="render" or result.get("engine")!="chromium-offline"
                or result.get("status")!="review_text_available" or result.get("review_required") is not True):
            raise ValueError("expected an offline render review artifact")
        derivatives[result["url"],result["source_sha256"]] = result
    for batch in batches:
        run = us_batch.report(batch)
        if run["audit"]["status"] != "verified":
            raise ValueError("refill requires an audited discovery batch")
        heads.add(run["audit"]["head"])
        registry = run["config"]["registry"]
        for row in run["coverage"]:
            if row.get("origin") != "cache_discovery":
                continue
            issuer = urlsplit(registry.get(row["ticker"], {}).get("ir_home", "")).netloc
            decisions = row.get("recovery_decisions", [])
            held = {v["url"] for v in decisions if v.get("content_quality") in
                    {"access_challenge","js_shell","template_shell"}}
            for item in decisions:
                step, url = item["step"], item["url"]
                rendered = derivatives.get((url,item.get("sha256")))
                if rendered and item.get("content_quality") in {"js_shell","template_shell"} and step.startswith("official_ir_"):
                    window = [row["ticker"],run["config"]["start"],run["config"]["end"]]
                    for hint in rendered.get("article_hints",[])[:5]:
                        target = hint["url"]
                        parts = urlsplit(target)
                        day = hint.get("date_hint")
                        if parts.netloc!=issuer or parts.scheme!="https" or target==url or day and not window[1]<=day<=window[2]:
                            continue
                        entry = targets.setdefault(target,{"url":target,"host":parts.hostname,"step":"official_ir_announcement",
                            "windows":[],"discovered_from":{"snapshot":item["sha256"],"render":digest(rendered)}})
                        if window not in entry["windows"]:
                            entry["windows"].append(window)
                if item["action"] != "defer" or step not in _PRIORITY or url in held:
                    continue
                parts = urlsplit(url)
                hosts = {issuer} if step.startswith("official_ir_") else {"www.sec.gov","data.sec.gov"}
                if (not parts.hostname or parts.scheme != "https" or parts.netloc not in hosts
                        or parts.username is not None or parts.port is not None):
                    continue
                if url not in targets:
                    targets[url] = {"url":url,"host":parts.hostname,"step":step,"windows":[]}
                window = [row["ticker"],run["config"]["start"],run["config"]["end"]]
                if window not in targets[url]["windows"]:
                    targets[url]["windows"].append(window)
    attempted, stopped, ledgers = set(), set(), []
    for directory in previous:
        ledger = (Path(directory)/"capture.sqlite").resolve()
        with closing(sqlite3.connect(ledger.as_uri()+"?mode=ro",uri=True)) as db:
            rows = db.execute("SELECT url,host,outcome FROM attempt ORDER BY url").fetchall()
        ledgers.append(digest(rows))
        attempted.update(row[0] for row in rows)
        stopped.update(row[1] for row in rows if row[2] in _STOP_HOST or row[2]=="in_flight")
    ordered = sorted((t for t in targets.values() if t["url"] not in attempted and t["host"] not in stopped),
                     key=lambda r:(_PRIORITY[r["step"]],r["url"]))
    return {"audit_heads":sorted(heads),"targets":ordered, "previous_ledgers":sorted(ledgers),
            "skipped_previous":len(targets)-len(ordered)}


def _outcome(doc, attempt):
    if doc.http_status and 300 <= doc.http_status < 400:
        return "redirect_requires_source_review"
    if doc.content_quality == "access_challenge":
        return "access_challenge"
    if doc.http_status in (401,403) or "robots.txt returned 401/403" in attempt.detail:
        return "declared_access_denial"
    if doc.http_status == 429 or "http_429" in attempt.detail:
        return "rate_limited"
    if attempt.outcome.value == "ROBOTS_DISALLOWED":
        return "path_disallowed" if "path disallowed" in attempt.detail else "policy_unavailable"
    if doc.ok and doc.content_quality == "ok":
        return "captured"
    return doc.content_quality or attempt.outcome.value


def capture(directory, work, *, max_targets, per_host, seconds):
    if min(max_targets, per_host, seconds) < 1:
        raise ValueError("provide positive target, host and time budgets")
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + seconds
    fingerprint = digest({"plan":work,"target_limit":max_targets,"per_host":per_host,"seconds":seconds})
    with (directory/"capture.lock").open("a") as lock, closing(sqlite3.connect(directory/"capture.sqlite")) as db:
        if fcntl is not None:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        db.executescript("""CREATE TABLE IF NOT EXISTS config(id INTEGER PRIMARY KEY, fingerprint TEXT);
            CREATE TABLE IF NOT EXISTS attempt(url TEXT PRIMARY KEY, host TEXT, started TEXT, outcome TEXT, result TEXT);""")
        with db:
            db.execute("INSERT OR IGNORE INTO config VALUES (1,?)",(fingerprint,))
            if db.execute("SELECT fingerprint FROM config").fetchone()[0] != fingerprint:
                raise ValueError("capture plan or limits changed; use a new output directory")
        readers = {}
        old = db.execute("SELECT url,host,outcome FROM attempt").fetchall()
        attempted = {row[0] for row in old}
        counts = Counter(row[1] for row in old)
        stopped = {row[1] for row in old if row[2] in _STOP_HOST or row[2]=="in_flight"}
        for target in work["targets"]:
            url, host, step = (target[k] for k in ("url","host","step"))
            if len(attempted) >= max_targets or time.monotonic() >= deadline:
                break
            if url in attempted or host in stopped or counts[host]>=per_host:
                continue
            if host not in readers:
                readers[host] = Fetcher(directory/"snapshots",Recorder("official-refill"),content_parse=True,
                                        allowed_hosts={host},timeout=8)
            reader = readers[host]
            with db:
                db.execute("INSERT INTO attempt VALUES (?,?,?,'in_flight',NULL)",
                           (url,host,datetime.now(timezone.utc).isoformat()))
            attempted.add(url)
            counts[host] += 1
            source = SourceType.ISSUER if step.startswith("official_ir_") else SourceType.REGULATOR
            try:
                doc = reader.fetch(url,source_type=source,step=step,timeout=max(1,min(8,deadline-time.monotonic())))
            except (OSError, ValueError) as exc:
                outcome = "capture_error"
                result = dict(target, outcome=outcome, detail=type(exc).__name__)
            else:
                trace = reader.recorder.attempts[-1]
                outcome = _outcome(doc,trace)
                result = dict(target, outcome=outcome, http_status=doc.http_status, quality=doc.content_quality,
                              sha256=doc.sha256, fetched_at=doc.fetched_at, detail=trace.detail, from_cache=trace.from_cache)
            with db:
                db.execute("UPDATE attempt SET outcome=?,result=? WHERE url=?",(outcome,json.dumps(result),url))
            if outcome in _STOP_HOST:
                stopped.add(host)
        rows = [json.loads(raw) if raw else {"url":url,"outcome":outcome}
                for url,outcome,raw in db.execute("SELECT url,outcome,result FROM attempt ORDER BY rowid")]
    return {"plan_sha256":fingerprint,"audit_heads":work["audit_heads"],"planned_urls":len(work["targets"]),
            "targets_attempted":len(rows),"outcomes":dict(Counter(row["outcome"] for row in rows)),
            "stopped_hosts":sorted(stopped),"attempts":rows}


def command(args):
    work = plan(args.batch,previous=args.previous_capture,renders=args.render_report)
    if args.fetch:
        if args.output is None:
            raise ValueError("live collection requires an output directory")
        result = capture(args.output,work,max_targets=args.max_targets,per_host=args.per_host,seconds=args.seconds)
    else:
        result = work
    print(json.dumps(result,indent=2))
