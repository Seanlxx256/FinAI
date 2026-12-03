"""Exercise interrupted US monitor and a separate local delivery consumer without source or model requests."""
from contextlib import closing
from datetime import date
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
from d2d.decision_ops import operate
from d2d.delivery import deliver
from d2d.model import Claim
from d2d.publication import publish
from d2d.us_monitor import tick, inspect_queue

NAMES = [f"TEST{i:04}" for i in range(1000)]
FIRST, LAST = date(2026,11,4),date(2026,11,5)


def source(fetcher, tickers, start, end, **kwargs):
    return {"start":str(start),"end":str(end),"mode":"replay","candidate_count":0,
            "securities":[{"ticker":tickers[0],"sec":{"status":"examined"},"ir":{},
                           "candidates":[],"attempts":[],"documents_available":0}]}


def run(path):
    if path.exists():
        raise ValueError("drill requires a new private output directory")
    path.mkdir(parents=True)
    started = time.monotonic()
    first = subprocess.run([sys.executable,__file__,"interrupt",str(path)],timeout=45,check=False)
    if first.returncode != 73:
        raise ValueError("controlled interruption did not occur")
    with patch("d2d.us_monitor.discover",side_effect=source) as discovery:
        for _ in range(12):
            summary = tick(path,NAMES,FIRST,through=LAST,max_jobs=200)
            if not summary["windows"].get("pending"):
                break
    health=inspect_queue(SimpleNamespace(root=path,action="health"))
    with closing(sqlite3.connect(path/"monitor.sqlite")) as db:
        duplicates, = db.execute("SELECT count(*)-count(DISTINCT ticker || '/' || day) FROM job").fetchone()
        interrupted, = db.execute("SELECT count(*) FROM attempt WHERE json_extract(report,'$.reason')='worker_interrupted'").fetchone()
    if (summary["windows"]!={"examined_configured_scope":2000} or duplicates or interrupted!=1
            or discovery.call_count!=2000):
        raise AssertionError("restart failed to recover every synthetic window exactly once")
    journal, sink = path/"decisions.sqlite",path/"consumer.sqlite"
    sha = "a"*64
    claim=Claim("fixture","TEST0000","2026-11-05",fields={"distribution_amount":"0.42"})
    publish(journal,claim,{"status":"VERIFIED","route_version":"synthetic-drill","fields":[],"evidence":[],
                           "reason_codes":[],"documents":[{"doc_id":"fixture","sha256":sha}]},None,0)
    operate(journal,"source-change",digest=sha,change="synthetic correction")
    with patch("d2d.delivery._ack_batch",side_effect=OSError("simulated ack interruption")):
        try:
            deliver(journal,sink,"drill",1)
        except OSError:
            pass
    delivery = deliver(journal,sink,"drill")
    again = deliver(journal,sink,"drill")
    with closing(sqlite3.connect(sink)) as db:
        [(version,status)] = db.execute("SELECT revision,json_extract(payload,'$.status') FROM current_decision")
    if (version,status,again["acknowledged"],delivery["replayed_revisions"]) != (2,"REVIEW_REQUIRED",0,1):
        raise AssertionError("delivery did not converge after the injected fault")
    return {"synthetic":True,"source_requests":0,"model_calls":0,"watchlist_size":len(NAMES),
            "empty_fixture_windows":2000,"days":[str(FIRST),str(LAST)],
            "worker_interruption_exit_code":first.returncode,"recovered_interrupted_attempts":interrupted,
            "duplicate_windows":duplicates,"elapsed_wall_seconds":round(time.monotonic()-started,3),
            "health":health,"handoff":{"after_resume":delivery,"after_noop":again,
            "latest_status":status,"latest_revision":version}}


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="interrupt":
        with patch("d2d.us_monitor.discover",side_effect=lambda *_a,**_k: os._exit(73)):
            tick(Path(sys.argv[2]),NAMES,FIRST,through=LAST,max_jobs=1)
    else:
        with tempfile.TemporaryDirectory() as temp:
            print(json.dumps(run(Path(temp)/"isolated"),indent=2))
