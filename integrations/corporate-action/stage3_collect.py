"""Collect SEC indexes, dividend facts and scoped issuer pages for the Stage 3 universe."""

import argparse
import hashlib
import json
import re
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

from fetch import HOSTS, MAX_BYTES, ROOT, OfficialRedirect, require_official_url


UNIVERSE = ROOT / "cases/stage3-universe.json"
STORE = ROOT / "data/stage3"
IR_HOSTS = HOSTS | {"investor.apple.com", "investors.att.com", "corporate.walmart.com",
                    "investors.broadcom.com", "investor.costco.com", "www.verizon.com", "investors.pfizer.com"}
SEC = "https://data.sec.gov"
TAG = "CommonStockDividendsPerShareDeclared"


def load_universe():
    return json.loads(UNIVERSE.read_text(encoding="utf-8"))


def atomic_write(path, content):
    tmp = path.with_suffix(f".{threading.get_ident()}.tmp")
    tmp.write_bytes(content)
    tmp.replace(path)


def put_json(path, value):
    atomic_write(path, (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def jobs_for(universe):
    jobs = []
    for row in universe["securities"]:
        ticker, cik = row["ticker"], row["cik"]
        jobs += [
            (ticker, "submissions", f"{SEC}/submissions/CIK{cik}.json"),
            (ticker, "dividend_facts", f"{SEC}/api/xbrl/companyconcept/CIK{cik}/us-gaap/{TAG}.json"),
        ]
        if row.get("successor_cik"):
            jobs.append((ticker, "successor_submissions", f"{SEC}/submissions/CIK{row['successor_cik']}.json"))
        jobs.extend((ticker, f"ir_{i}", url) for i, url in enumerate(row.get("ir", []), 1))
    return jobs


def stamp():
    return datetime.now(timezone.utc).isoformat()


class Collector:
    def __init__(self, contact, store, mode, content_types=("application/json", "text/html"), max_bytes=MAX_BYTES):
        self.store, self.mode = store, mode
        self.content_types, self.max_bytes = content_types, max_bytes
        self.headers = {
            "User-Agent": f"CA Document-to-Data local research {contact}",
            "Accept": ", ".join(content_types),
        }
        self.lock = threading.Lock()
        self.next_sec = 0.0
        self.sec_paused = False

    def wait_for_source(self, host):
        if host not in {"data.sec.gov", "www.sec.gov"}:
            return True
        with self.lock:
            if self.sec_paused:
                return False
            time.sleep(max(0, self.next_sec - time.monotonic()))
            self.next_sec = time.monotonic() + 0.65
            return True

    def fetch(self, job):
        ticker, role, url = job
        require_official_url(url)
        manifest = self.store / "sources" / f"{ticker}-{role}.json"
        existing = read_json(manifest) if manifest.is_file() else {}
        previous = existing.get("snapshot")
        if self.mode == "backfill" and previous and previous["url"] == url:
            return ticker, role, "CACHE"
        if self.mode == "backfill" and role == "dividend_facts" and existing.get("status") == "NOT_FOUND":
            return ticker, role, "NOT_FOUND"

        opener = urllib.request.build_opener(OfficialRedirect())
        host = urlsplit(url).hostname
        headers = dict(self.headers)
        if previous and self.mode == "incremental":
            for field, header in (("etag", "If-None-Match"), ("last_modified", "If-Modified-Since")):
                if previous.get(field):
                    headers[header] = previous[field]

        error = None
        for retry in range(2):
            if not self.wait_for_source(host):
                status, error = "SOURCE_RATE_LIMITED", "SEC paused after HTTP 429"
                break
            try:
                with opener.open(urllib.request.Request(url, headers=headers), timeout=15) as response:
                    require_official_url(response.geturl())
                    content_type = response.headers.get_content_type()
                    if content_type not in self.content_types:
                        raise ValueError(f"Unsupported content type {content_type}")
                    body = response.read(self.max_bytes + 1)
                    if len(body) > self.max_bytes:
                        raise ValueError("Response exceeds byte limit")
                    if role.endswith("submissions") or role == "dividend_facts" or role.startswith("shard_"):
                        value = json.loads(body)
                        key = "filings" if role.endswith("submissions") else "units" if role == "dividend_facts" else "filingDate"
                        if key not in value:
                            raise ValueError(f"Missing SEC response field {key}")
                    digest = hashlib.sha256(body).hexdigest()
                    blob = self.store / "blobs" / digest
                    if not blob.exists():
                        atomic_write(blob, body)
                    snapshot = {
                        "url": url, "final_url": response.geturl(), "retrieved_at": stamp(),
                        "http_status": response.status, "sha256": digest, "content_type": content_type,
                        "charset": response.headers.get_content_charset("utf-8"),
                        "etag": response.headers.get("ETag"), "last_modified": response.headers.get("Last-Modified"),
                    }
                    same = previous and previous["sha256"] == digest
                    status = "UNCHANGED" if same else "ARCHIVED"
                    if same:
                        snapshot["retrieved_at"] = previous["retrieved_at"]
                    fetched = {"ticker": ticker, "role": role, "url": url, "status": status,
                               "checked_at": stamp(), "snapshot": snapshot}
                    revision = self.store / "versions" / f"{ticker}-{role}-{digest}.json"
                    if not revision.exists():
                        put_json(revision, fetched)
                    put_json(manifest, fetched)
                    return ticker, role, status
            except HTTPError as exc:
                error = f"HTTP {exc.code}"
                if exc.code == 304 and previous:
                    status, error = "UNCHANGED", None
                    break
                if exc.code == 429 and host in {"data.sec.gov", "www.sec.gov"}:
                    with self.lock:
                        self.sec_paused = True
                    status = "SOURCE_RATE_LIMITED"
                    break
                if exc.code in {403, 404, 429}:
                    status = {403: "ACCESS_DENIED", 404: "NOT_FOUND", 429: "SOURCE_RATE_LIMITED"}[exc.code]
                    break
                status = "HTTP_ERROR"
                if exc.code < 500:
                    break
            except (URLError, TimeoutError, OSError) as exc:
                status, error = "NETWORK_ERROR", str(exc)
            except (ValueError, TypeError) as exc:
                status, error = "CONTENT_ERROR", str(exc)
                break
            if retry == 0:
                time.sleep(0.6)

        put_json(manifest, {"ticker": ticker, "role": role, "url": url, "status": status,
                            "checked_at": stamp(), "error": error, "snapshot": previous})
        return ticker, role, status


def collect(contact, mode, store=STORE, selected=None, discover=False, shards=False):
    universe = load_universe()
    if selected:
        universe["securities"] = [row for row in universe["securities"] if row["ticker"] in selected]
    store = store.resolve()
    for component in ("sources", "blobs", "runs", "versions"):
        (store / component).mkdir(parents=True, exist_ok=True)
    HOSTS.update(IR_HOSTS)
    collector = Collector(contact, store, mode)
    started = stamp()
    jobs = jobs_for(universe)
    if discover or shards:
        from stage3 import discovery_jobs, shard_jobs
        jobs = shard_jobs(universe, store) if shards else discovery_jobs(universe, store)

    def timed_fetch(job):
        began = stamp()
        timer = time.perf_counter()
        ticker, role, status = collector.fetch(job)
        return {"ticker": ticker, "role": role, "url": job[2], "status": status,
                "started_at": began, "finished_at": stamp(),
                "elapsed_seconds": round(time.perf_counter() - timer, 3)}

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = []
        for result in pool.map(timed_fetch, jobs):
            results.append(result)
            print(result["ticker"], result["role"], result["status"], flush=True)
    run = {"mode": mode, "candidate_followup": discover, "historical_shards": shards, "started_at": started,
           "finished_at": stamp(), "sources": results}
    put_json(store / "runs" / (re.sub(r"[^0-9]", "", started) + ".json"), run)
    return run


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--contact", required=True)
    cli.add_argument("--mode", choices=("backfill", "incremental"), default="backfill")
    cli.add_argument("--ticker", action="append", help="Restrict this run to selected tickers")
    scope = cli.add_mutually_exclusive_group()
    scope.add_argument("--discover", action="store_true", help="Fetch a bounded selection of discovered links and filings")
    scope.add_argument("--shards", action="store_true", help="Fetch historical SEC index shards overlapping the window")
    scope.add_argument("--finish-backfill", action="store_true", help="Resume source, shard and candidate collections in order")
    args = cli.parse_args()
    if args.finish_backfill:
        for options in ({}, {"shards": True}, {"discover": True}):
            collect(args.contact, "backfill", selected=args.ticker, **options)
    else:
        collect(args.contact, args.mode, selected=args.ticker, discover=args.discover, shards=args.shards)

