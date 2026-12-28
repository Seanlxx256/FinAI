#!/usr/bin/env python3
"""Run the CA agent against the US-only engine v2.1 GT.

SEC discovery is reused from run_ca_benchmark.  Tasks are grouped by unique
(ticker, announcement_date); a task may own several expected references.
Registered issuer Q4 same-day releases are additionally included when enabled.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tools.run_ca_agent as agent_runner  # noqa: E402
import tools.run_other_ca as base  # noqa: E402
from tools.run_ca_benchmark import _docs_for  # noqa: E402
from d2d.ca_agent import run_engine_agent  # noqa: E402
from d2d.ca_benchmark import build_pair_tasks, load_references  # noqa: E402
from d2d.ca_engine_benchmark import evaluate_engine_dataset  # noqa: E402
from d2d.ca_research_agent import run_guided_agent  # noqa: E402
from d2d.security_master import defaults  # noqa: E402
from d2d.sources.ca_all_extract import detect_actions  # noqa: E402
from d2d.sources.q4 import Q4Adapter, strip_html  # noqa: E402


class _SimpleQ4Fetcher:
    """Minimal fetch adapter for Q4Adapter using the runner's SEC fetch helper."""

    class _Response:
        def __init__(self, raw: bytes):
            self.ok = bool(raw)
            self.text = raw.decode("utf-8", "ignore") if raw else ""

    def fetch(self, url: str, *, source_type=None, step=None):
        return self._Response(base.fetch(url))


def _issuer_q4_docs(ticker: str, day: str) -> list[dict]:
    """Same-day issuer Q4 press releases from registered official origins."""
    try:
        announced = date.fromisoformat(day)
    except ValueError:
        return []
    _ids, origins = defaults()
    home = ((origins or {}).get(ticker.upper()) or {}).get("ir_home") or ""
    if not home:
        return []
    parts = urlsplit(home)
    if parts.scheme != "https" or not parts.netloc:
        return []
    q4_base = f"{parts.scheme}://{parts.netloc}"
    try:
        releases = Q4Adapter(_SimpleQ4Fetcher()).releases(q4_base, announced.year)
    except Exception:
        return []
    out = []
    for release in releases:
        if release.published != day or not release.body:
            continue
        out.append({
            "url": release.url,
            "form": "ISSUER_Q4",
            "filed": release.published,
            "text": strip_html(release.body),
        })
    return out[:5]


def _run_task(task, cik_map, titles, issuer_ir=True, guided=True):
    started = time.monotonic()
    docs, discovery = _docs_for(task, cik_map, titles)
    if issuer_ir:
        issuer_docs = _issuer_q4_docs(task.ticker, task.announcement_date)
        if issuer_docs:
            docs = docs + issuer_docs
            discovery = discovery + "+ISSUER_Q4"
    candidates = []
    for doc in docs:
        for candidate in detect_actions(doc["text"], task.ticker, task.announcement_date):
            candidate["source_url"] = doc.get("url")
            candidate["source_form"] = doc.get("form")
            candidate["source_filed"] = doc.get("filed")
            candidates.append(candidate)

    by_type: dict[str, dict] = {}

    def add(action, fields, sources, origin, statuses=None, quotes=None):
        current = by_type.get(action)
        if current is None:
            by_type[action] = {
                "action_type": action,
                "fields": dict(fields or {}),
                "field_status": dict(statuses or {}),
                "sources": list(sources or []),
                "origin": origin,
                "quotes": dict(quotes or {}),
            }
        else:
            for key, value in (fields or {}).items():
                current["fields"].setdefault(key, value)
            for key, value in (statuses or {}).items():
                current["field_status"].setdefault(key, value)
            for key, value in (quotes or {}).items():
                current["quotes"].setdefault(key, value)
            current["sources"].extend(sources or [])
            if origin == "llm":
                current["origin"] = "llm+rule"

    for candidate in candidates:
        add(candidate["action_type"], candidate.get("fields"),
            [{"url": candidate.get("source_url"), "form": candidate.get("source_form"),
              "filed": candidate.get("source_filed")}], "rule")

    agent_calls = []
    if docs:
        client = agent_runner._worker_client()
        if client is not None:
            hints = [{"action_type": c["action_type"], "fields": c.get("fields")}
                     for c in candidates]
            try:
                if guided:
                    events, usages, _text = run_guided_agent(
                        client, task.ticker, task.announcement_date, docs, hints)
                    for usage in usages:
                        agent_calls.append({"profile": usage.get("profile", "guided_ca"),
                                            "usage": usage,
                                            "events": [e["action_type"] for e in events]})
                else:
                    events, usage, _text = run_engine_agent(
                        client, task.ticker, task.announcement_date, docs, hints)
                    agent_calls.append({"profile": "engine_ca", "usage": usage,
                                        "events": [e["action_type"] for e in events]})
                sources = [{"url": d.get("url"), "form": d.get("form"), "filed": d.get("filed")}
                           for d in docs[:5]]
                for event in events:
                    add(event["action_type"], event.get("fields"), sources, "llm",
                        event.get("field_status"), event.get("quotes"))
            except Exception as exc:
                agent_calls.append({"profile": "guided_ca" if guided else "engine_ca",
                                    "error": repr(exc)[:300]})
        else:
            agent_calls.append({"profile": "engine_ca", "skipped": "client_unavailable"})

    return {
        "task_id": task.task_id,
        "input": task.as_input(),
        "cohort": task.cohort,
        "predictions": list(by_type.values()),
        "discovery": discovery,
        "agent_calls": agent_calls,
        "documents": [{"url": d.get("url"), "form": d.get("form"), "filed": d.get("filed")}
                      for d in docs],
        "metrics": {"duration_s": round(time.monotonic() - started, 2),
                    "documents": len(docs), "candidates": len(by_type),
                    "model_calls": sum(c.get("usage", {}).get("calls", 0)
                                       for c in agent_calls)},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--groundtruth", type=Path,
                    default=ROOT / "data/ca-engine-groundtruth-v2.1.json")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "runs/ca-engine-v2")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--ticker", action="append", default=[])
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--issuer-ir", action=argparse.BooleanOptionalAction, default=True,
                    help="include same-day official issuer Q4 releases when registered")
    ap.add_argument("--guided", action=argparse.BooleanOptionalAction, default=True,
                    help="use the plan -> targeted extraction CA research loop")
    args = ap.parse_args()

    refs = load_references(args.groundtruth)
    refs_by_id = {str(ref["reference_id"]): ref for ref in refs}
    tasks = build_pair_tasks(refs)
    if args.ticker:
        wanted = {t.upper() for t in args.ticker}
        tasks = [task for task in tasks if task.ticker in wanted]
    if args.limit:
        tasks = tasks[:args.limit]
    selected_refs = [refs_by_id[rid] for task in tasks for rid in task.reference_ids]
    ref_task_ids = [task.task_id for task in tasks for _ in task.reference_ids]
    args.out_dir.mkdir(parents=True, exist_ok=True)

    cmap = base.cik_map()
    titles = base.title_map()
    progress_path = args.out_dir / "progress.jsonl"
    rows = []
    print(f"START engine tasks={len(tasks)} workers={args.workers}", flush=True)
    with progress_path.open("w", encoding="utf-8") as progress:
        if args.workers <= 1:
            iterator = iter(_run_task(task, cmap, titles, issuer_ir=args.issuer_ir,
                                      guided=args.guided) for task in tasks)
        else:
            pool = ThreadPoolExecutor(max_workers=args.workers)
            iterator = (future.result() for future in as_completed(
                [pool.submit(_run_task, task, cmap, titles, issuer_ir=args.issuer_ir,
                             guided=args.guided) for task in tasks]))
        try:
            for row in iterator:
                rows.append(row)
                progress.write(json.dumps(row, ensure_ascii=False) + "\n")
                progress.flush()
                print(f"[{len(rows)}/{len(tasks)}] {row['task_id']} {row['input']['ticker']} "
                      f"docs={len(row['documents'])} "
                      f"pred={[p['action_type'] for p in row['predictions']]}", flush=True)
        finally:
            if args.workers > 1:
                pool.shutdown(wait=True, cancel_futures=True)

    predictions = {row["task_id"]: row["predictions"] for row in rows}
    evaluation = evaluate_engine_dataset(selected_refs, predictions,
                                         task_ids=ref_task_ids)
    (args.out_dir / "predictions.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8")
    (args.out_dir / "evaluation.json").write_text(
        json.dumps(evaluation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    overall = evaluation["overall"]
    lines = [
        "# CA Engine Agent Run",
        "",
        f"tasks: {len(rows)}",
        f"references: {len(selected_refs)}",
        f"event_found: {overall['event_found']}/{overall['events']}",
        f"value_accuracy: {overall['value_hits']}/{overall['value_total']}",
        f"status_accuracy: {overall['status_hits']}/{overall['status_total']}",
        f"fabricated_fields: {overall['fabricated_fields']}",
        "",
        "| action_type | events | event_found | values | status | fabricated |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for action, stat in sorted(evaluation["by_action_type"].items()):
        lines.append(f"| {action} | {stat['events']} | {stat['event_found']} | "
                     f"{stat['value_hits']}/{stat['value_total']} | "
                     f"{stat['status_hits']}/{stat['status_total']} | {stat['fabricated_fields']} |")
    (args.out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(overall, ensure_ascii=False), flush=True)
    print(f"WROTE {args.out_dir}", flush=True)


if __name__ == "__main__":
    main()
