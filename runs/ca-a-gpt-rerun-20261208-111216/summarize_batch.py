"""Score the live A batch using repo reference dates and provider receipts."""
from collections import Counter
from pathlib import Path
import json
import sqlite3

ROOT = Path(__file__).resolve().parents[2]
BATCH = Path(__file__).resolve().parent


def load(path, default):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else default


def connect(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def references():
    sql = """
        select s.ticker,e.id,v.dates,doc.url from events e
        join securities s on s.id=e.security_id
        join event_versions v on v.event_id=e.id
        left join documents doc on doc.id='doc:'||e.id
        where e.family='CASH_DIVIDEND' and v.version=(
            select max(v2.version) from event_versions v2 where v2.event_id=e.id
        )
    """
    with connect(ROOT / "data/ground-truth.sqlite") as db:
        return [(ticker, event_id, json.loads(dates), url)
                for ticker, event_id, dates, url in db.execute(sql)]


def used_tokens(path):
    rows = []
    if path.is_file():
        with connect(path) as db:
            db.row_factory = sqlite3.Row
            rows = [dict(row) for row in db.execute(
                """select operation,state,error_kind,input_tokens,output_tokens,
                          input_basis,output_basis,web_search_calls
                   from llm_event order by id""")]
    calls = [r for r in rows if r["state"] in {"started", "failed", "succeeded"}]
    return {
        "api_attempts": len(calls),
        "errors": dict(Counter(r["error_kind"] for r in calls if r["error_kind"])),
        "known_inputs": sum(r["input_tokens"] or 0 for r in calls if r["input_basis"] == "reported"),
        "known_outputs": sum(r["output_tokens"] or 0 for r in calls if r["output_basis"] == "reported"),
        "calls_without_full_report": sum(not (r["input_basis"] == r["output_basis"] == "reported"
                                                and r["input_tokens"] is not None and r["output_tokens"] is not None)
                                         for r in calls),
        "web_search_calls_reported": sum(r["web_search_calls"] or 0 for r in calls),
        "receipts": rows,
    }


def field(event, name):
    value = event.get("fields", {}).get(name)
    return value.get("value") if isinstance(value, dict) else None


def inspect(task, refs, progress):
    task_id, ticker = task["Id"], task["Ticker"]
    out = BATCH / task_id
    targets = []
    for ticker_ref, event_id, dates, url in refs:
        if ticker_ref != ticker:
            continue
        if task.get("PayDate"):
            eligible = dates.get("payment_date") == task["PayDate"]
        elif ticker == "WDC":
            eligible = event_id == "wdc-div-2026-12-04"
        else:
            eligible = dates.get("announcement_date") == task["Start"]
        if eligible:
            targets.append(dict(id=event_id, dates=dates, url=url))
    predictions = load(out / "predictions.json", {})
    summary = predictions.get("summary", {})
    cases = load(out / "case-results.json", [])
    found = {}
    selected_docs = []
    for case in cases:
        for doc in case.get("documents", []):
            selected_docs.append(doc["url"])
            for origin in ("rule_events", "model_events"):
                for event in doc.get(origin) or []:
                    for target in targets:
                        dates = target["dates"]
                        if (field(event, "pay_date") == dates.get("payment_date")
                                and field(event, "record_date") == dates.get("record_date")):
                            found.setdefault(target["id"], []).append({
                                "origin": origin, "url": doc["url"], "state": case["state"]})
    issuer = load(out / "issuers" / f"{ticker}.json", {}).get("securities", [{}])[0]
    attempts = issuer.get("attempts", [])
    return dict(task=task_id, ticker=ticker, target_count=len(targets), targets=targets,
                matched_count=len(found), matched=found, selected_docs=selected_docs,
                wall_seconds=summary.get("wall_seconds"), completed=bool(predictions),
                case_states=summary.get("case_states"), model_configuration=summary.get("model_configuration"),
                sec=issuer.get("sec", {}), ir=issuer.get("ir", {}),
                non_ok_attempts=[{k: a.get(k) for k in ("step", "outcome", "detail", "url", "http_status")}
                                 for a in attempts if a.get("outcome") not in {"OK", "CACHED"}],
                usage=used_tokens(BATCH / f"{task_id}-usage.sqlite"), progress=progress.get(task_id))


def main():
    progress_file = BATCH / "progress.jsonl"
    progress = {x["task"]: x for x in map(json.loads, progress_file.read_text(
        encoding="utf-8-sig").splitlines())} if progress_file.is_file() else {}
    refs = references()
    rows = [inspect(task, refs, progress) for task in load(BATCH / "tasks.json", [])]
    usage = {k: sum(r["usage"][k] for r in rows) for k in (
        "api_attempts", "known_inputs", "known_outputs", "calls_without_full_report", "web_search_calls_reported")}
    print(json.dumps({"tasks": rows, "usage_totals": usage}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
