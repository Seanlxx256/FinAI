
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta, datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

BATCH = Path(__file__).resolve().parent
ROOT = BATCH.parents[1]
CUTOFF = date(2026, 12, 8)
LOOKBACK = 270


def write(name, data):
    (BATCH / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def make_questions():
    path = ROOT / "data/ground-truth.sqlite"
    with sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True) as db:
        db.row_factory = sqlite3.Row
        raw = [dict(r) for r in db.execute("""
            SELECT s.ticker,s.share_class,e.id,e.component,v.version,v.dates,v.terms,
                   v.published_at,v.status,COALESCE(version_doc.url, initial_doc.url) AS url
            FROM events e JOIN securities s ON s.id=e.security_id
            JOIN event_versions v ON v.event_id=e.id
            LEFT JOIN documents version_doc ON version_doc.id='doc:'||e.id||':v'||v.version
            LEFT JOIN documents initial_doc ON initial_doc.id='doc:'||e.id
                                         AND initial_doc.published_at IS v.published_at
            WHERE e.family='CASH_DIVIDEND' AND v.version=(
                SELECT max(v2.version) FROM event_versions v2 WHERE v2.event_id=e.id)
            ORDER BY s.ticker,e.id""")]
    grouped = defaultdict(list)
    omitted = []
    for row in raw:
        row["dates"] = json.loads(row["dates"])
        row["terms"] = json.loads(row["terms"])
        dates = row["dates"]
        public = (row["published_at"] or "")[:10]
        announced = dates.get("announcement_date")
        # Prior repo-local audit distinguished this board date from first public notice.
        if row["id"] == "wdc-div-2026-12-04":
            announced = "2026-10-22"
            row["date_note"] = "Disclosure date corrected from the prior repo-local A investigation."
        row["benchmark_announcement"] = announced
        materials = bool(row["url"] and public and row["status"] not in ("cancelled","canceled","withdrawn"))
        if materials and announced and announced <= str(CUTOFF):
            mode = "ann" if public == announced or row.get("date_note") else "ann-review"
            grouped[mode, row["ticker"], announced].append(row)
        else:
            omitted.append({"id":row["id"],"mode":"ann","reason":"insufficient_known_announcement_evidence"})
        pay = dates.get("payment_date")
        if materials and pay and public <= min(str(CUTOFF),pay):
            grouped["pay", row["ticker"], pay].append(row)
        else:
            omitted.append({"id":row["id"],"mode":"pay","reason":"missing_payment_or_point_in_time_evidence"})
    tasks, answers = [], {}
    for (mode,ticker,target), refs in sorted(grouped.items(), key=lambda item: (
            0 if item[0][0]=="ann" else 1 if item[0][0]=="pay" else 2, item[0][1],item[0][2])):
        day = date.fromisoformat(target)
        end = min(day, CUTOFF)
        start = day if mode.startswith("ann") else end - timedelta(days=LOOKBACK - 1)
        id = f"{mode}-{ticker.lower()}-{target}"
        tasks.append(dict(id=id, type=mode, ticker=ticker, target=target, start=str(start),
                          end=str(end), prospective=(mode=="pay" and day>CUTOFF)))
        answers[id] = refs
    write("tasks.json",tasks)
    write("reference_answers.json",dict(source_sha256=sha256(path.read_bytes()).hexdigest(),
                                       cutoff=str(CUTOFF),lookback_days=LOOKBACK,omitted=omitted,
                                       events=len(raw),answers=answers))
    print(f"Prepared {len(tasks)} tasks | {len(raw)} reference events", flush=True)
    return tasks


def run_task(task, with_model):
    case_id=task["id"]
    out=BATCH/case_id
    log=BATCH/f"{case_id}.log"
    settings = os.environ.copy()
    settings["CA_EVIDENCE_MODEL_USAGE_DB"]=str(BATCH/f"{case_id}-usage.sqlite")
    settings["CA_EVIDENCE_HTTP_USER_AGENT"]=settings.get(
        "CA_EVIDENCE_HTTP_USER_AGENT", "CA-Evidence-Research/0.1 (research@finai.example)")
    if not with_model:
        settings.pop("CA_EVIDENCE_MODEL_API_KEY",None)
    args=[sys.executable, "-",
          "--ticker",task["ticker"],"--start",task["start"],"--end",task["end"],
          "--registry","data/watchlists/jglo-us-46","--progress","--research-policy","agent",
          "--search-index","issuer","--out",str(out)]
    args += (["--model","required","--web-search","openai","--max-model-tokens","48000",
              "--planner-max-tokens","32000","--max-model-calls","6","--max-research-seconds","90",
              "--max-research-actions","14","--research-rounds","2"] if with_model else
             ["--model","off","--web-search","off","--max-research-seconds","90",
              "--max-research-actions","14","--research-rounds","2"])
    with log.open("x",encoding="utf-8") as stream:
        try:
            result=subprocess.run(args,cwd=ROOT,env=settings,input=(BATCH/"windows_research_launcher.py").read_bytes(),stdout=stream,stderr=subprocess.STDOUT,timeout=480)
            code=result.returncode
        except subprocess.TimeoutExpired:
            stream.write("\nRunner timeout after 480 seconds\n")
            code=124
    failures=[line for line in log.read_text(encoding="utf-8",errors="replace").splitlines()
              if line.startswith("OPENAI_ERROR_METADATA")]
    stopped=next((x for x in failures if any(s in x for s in (
        "insufficient_quota","credit_balance_exhausted","invalid_api_key","model_not_found"))),None)
    return dict(id=case_id,exit_code=code,provider_block=stopped,model_requested=with_model,
                ended_utc=datetime.now(timezone.utc).isoformat())


def launch(tasks):
    stop=None
    # Check one established research input before spending across the cohort.
    first=next(t for t in tasks if t["id"]=="ann-abbv-2026-09-10")
    queue=[t for t in tasks if t is not first]
    with (BATCH/"progress.jsonl").open("x",encoding="utf-8") as log:
        def record(row):
            print(json.dumps(row,ensure_ascii=False),file=log,flush=True)
            print(f'{row["id"]}: exit {row["exit_code"]}',flush=True)
        result=run_task(first,True)
        record(result)
        stop=result["provider_block"]
        if stop:
            print("Model provider blocked: " + stop,flush=True)
        with ThreadPoolExecutor(max_workers=5) as executor:
            for offset in range(0,len(queue),5):
                group=queue[offset:offset+5]
                for result in executor.map(lambda t: run_task(t,not stop),group):
                    record(result)
                    stop=stop or result["provider_block"]
    print("All task processes exited.",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--prepare",action="store_true")
    p.add_argument("--run",action="store_true")
    a=p.parse_args()
    if a.prepare:
        make_questions()
    if a.run:
        launch(json.loads((BATCH/"tasks.json").read_bytes()))
