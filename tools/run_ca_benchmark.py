#!/usr/bin/env python3
"""Run the unified CA agent on the 191-reference benchmark.

Main mode gives the agent only ticker + announcement_date.  The reference's
action_type, fields and source URL are used only by the evaluator after the
prediction has been produced.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tools.run_other_ca as base  # noqa: E402
import tools.run_ca_agent as agent_runner  # noqa: E402
from d2d.ca_benchmark import build_tasks, evaluate_dataset, load_references  # noqa: E402
from d2d.ca_agent import run_agent as run_ca_llm_agent  # noqa: E402
from d2d.sources.ca_all_extract import detect_actions  # noqa: E402
from d2d.sources.sec_trading_suspensions import find_order  # noqa: E402


def _docs_for(task, cik_map, titles):
    """Discover only from the task ticker/date, never from a reference URL."""
    ticker = task.ticker
    day = dt.date.fromisoformat(task.announcement_date)
    docs = []
    cik = cik_map.get(ticker)
    if cik:
        docs = base.documents_for(
            cik, day - dt.timedelta(days=7), day + dt.timedelta(days=7),
            anchor=day, max_filings=10, max_docs=8,
        )
    if docs:
        return docs, "SEC_FILINGS"
    # The SEC 12(k) suspension index is a separate official source for actions
    # that do not have an issuer filing at the announcement date.
    order = find_order(ticker, task.announcement_date, titles=titles)
    if order:
        return [order], "SEC_12K_ORDER"
    return [], "NONE"


def _run_task(task, cik_map, titles, use_llm=False):
    started = time.monotonic()
    docs, discovery = _docs_for(task, cik_map, titles)
    candidates = []
    for doc in docs:
        for candidate in detect_actions(doc["text"], task.ticker, task.announcement_date):
            candidate["source_url"] = doc.get("url")
            candidate["source_form"] = doc.get("form")
            candidate["source_filed"] = doc.get("filed")
            candidate["origin"] = "rule"
            candidates.append(candidate)

    def add_candidate(action, fields, sources, origin, quotes=None):
        current = by_type.get(action)
        if current is None:
            by_type[action] = {
                "action_type": action,
                "fields": dict(fields or {}),
                "sources": list(sources or []),
                "origin": origin,
                "quotes": dict(quotes or {}),
            }
        else:
            for key, value in (fields or {}).items():
                current["fields"].setdefault(key, value)
            current["sources"].extend(sources or [])
            if origin == "llm":
                current["origin"] = "llm+rule"

    # Keep the richest candidate for each action type, merging fields across
    # documents when a subsequent filing supplies a missing date.
    by_type: dict[str, dict] = {}
    for candidate in candidates:
        add_candidate(candidate["action_type"], candidate.get("fields"), [{
            "url": candidate.get("source_url"), "form": candidate.get("source_form"),
            "filed": candidate.get("source_filed"),
        }], "rule")

    agent_calls = []
    if use_llm and docs:
        client = agent_runner._worker_client()
        if client is not None:
            hints = [{"action_type": c["action_type"], "fields": c.get("fields")}
                     for c in candidates]
            try:
                events, usage, _text = run_ca_llm_agent(
                    client, task.ticker, task.announcement_date, docs, hints)
                agent_calls.append({"profile": "generic_ca", "usage": usage,
                                    "events": [e["action_type"] for e in events]})
                for event in events:
                    add_candidate(
                        event["action_type"], event.get("fields"),
                        [{"url": d.get("url"), "form": d.get("form"), "filed": d.get("filed")}
                         for d in docs[:5]],
                        "llm", event.get("quotes"),
                    )
            except Exception as exc:
                agent_calls.append({"profile": "generic_ca", "error": repr(exc)[:300]})
        else:
            agent_calls.append({"profile": "generic_ca", "skipped": "client_unavailable"})

    predictions = list(by_type.values())
    return {
        "task_id": task.task_id,
        "input": task.as_input(),
        "cohort": task.cohort,
        "predictions": predictions,
        "discovery": discovery,
        "agent_calls": agent_calls,
        "documents": [{"url": d.get("url"), "form": d.get("form"), "filed": d.get("filed")}
                      for d in docs],
        "metrics": {"duration_s": round(time.monotonic() - started, 2),
                    "documents": len(docs), "candidates": len(predictions),
                    "model_calls": sum(c.get("usage", {}).get("calls", 0)
                                       for c in agent_calls)},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--groundtruth", type=Path,
                    default=ROOT / "data/ca-all-groundtruth-20261215.json")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "runs/ca-all-20261215-rules")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--ticker", action="append", default=[])
    ap.add_argument("--cohort", choices=("source_backed", "legacy_regular_dividend"), default="")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--llm", action="store_true",
                    help="run the generic CA LLM agent for each task (rules remain hints)")
    args = ap.parse_args()

    refs = load_references(args.groundtruth)
    tasks = build_tasks(refs)
    pairs = list(zip(refs, tasks))
    if args.limit:
        pairs = pairs[:args.limit]
    if args.ticker:
        wanted = {t.upper() for t in args.ticker}
        pairs = [(ref, task) for ref, task in pairs if task.ticker in wanted]
    if args.cohort:
        pairs = [(ref, task) for ref, task in pairs if task.cohort == args.cohort]
    selected_refs = [ref for ref, _task in pairs]
    tasks = [task for _ref, task in pairs]

    args.out_dir.mkdir(parents=True, exist_ok=True)
    cmap = base.cik_map()
    titles = base.title_map()
    if args.llm:
        client = agent_runner._worker_client()
        if client is None:
            raise SystemExit("LLM requested but model client is unavailable")
    # Record progress per completed task so an interrupted network run does not
    # lose all predictions.  The final files are still the canonical outputs.
    progress_path = args.out_dir / "progress.jsonl"
    rows: list[dict] = []
    print(f"START tasks={len(tasks)} workers={args.workers} llm={args.llm}", flush=True)
    with progress_path.open("w", encoding="utf-8") as progress:
        if args.workers <= 1:
            iterator = iter(_run_task(task, cmap, titles, use_llm=args.llm) for task in tasks)
        else:
            pool = ThreadPoolExecutor(max_workers=args.workers)
            iterator = (future.result() for future in as_completed(
                [pool.submit(_run_task, task, cmap, titles, args.llm) for task in tasks]))
        try:
            for row in iterator:
                rows.append(row)
                progress.write(json.dumps(row, ensure_ascii=False) + "\n")
                progress.flush()
                print(f"[{len(rows)}/{len(tasks)}] {row['task_id']} {row['input']['ticker']} "
                      f"{row['input']['announcement_date']} docs={len(row['documents'])} "
                      f"pred={[p['action_type'] for p in row['predictions']]}", flush=True)
        finally:
            if args.workers > 1:
                pool.shutdown(wait=True, cancel_futures=True)
    predictions = {row["task_id"]: row["predictions"] for row in rows}
    evaluation = evaluate_dataset(
        selected_refs, predictions, task_ids=[task.task_id for task in tasks])
    (args.out_dir / "predictions.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8")
    (args.out_dir / "evaluation.json").write_text(
        json.dumps(evaluation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# CA Agent Run",
        "",
        f"tasks: {len(rows)}",
        f"event_found: {evaluation['overall']['event_found']}/{evaluation['overall']['events']}",
        f"field_accuracy: {evaluation['overall']['fields_hit']}/{evaluation['overall']['fields_total']}",
        "",
        "| action_type | events | event_found | fields |",
        "|---|---:|---:|---:|",
    ]
    for action, stat in sorted(evaluation["by_action_type"].items()):
        lines.append(f"| {action} | {stat['events']} | {stat['event_found']} | "
                     f"{stat['fields_hit']}/{stat['fields_total']} |")
    (args.out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(evaluation["overall"], ensure_ascii=False), flush=True)
    print(f"WROTE {args.out_dir}", flush=True)


if __name__ == "__main__":
    main()
