#!/usr/bin/env python3
"""Capture official documents listed by replay cases but missing from the baseline cache.

Some baseline cases list a source document (for example an SEC 12(k) trading
suspension PDF) in tasks/*.json even though the baseline rule path never fetched
or cached it.  The LLM-first replay corpus can only expose documents that have a
snapshot, so this one-time capture tool fetches those official sources into a
separate, read-only supplemental cache.  The agent runtime itself stays in
replay mode and never touches the network.

Example:
  python3 tools/capture_agent_replay_documents.py \
    --case-dir runs/ca-live-baseline-mini-4w-20261225/o/219_MGN_2026-12-14 \
    --cache-dir runs/ca-agent-runtime/replay-supplemental-cache

Then pass --extra-cache-dir runs/ca-agent-runtime/replay-supplemental-cache to
tools/run_ca_research_agent.py.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.net import Fetcher, Recorder
from d2d.agent_runtime.corpus import _source_for


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-dir", action="append", default=[], required=True,
                        help="case artifact dir containing tasks/*.json (repeatable)")
    parser.add_argument("--cache-dir", default="runs/ca-agent-runtime/replay-supplemental-cache",
                        help="supplemental replay cache directory")
    parser.add_argument("--manifest", default="",
                        help="manifest path (default <cache-dir>/capture-manifest.json)")
    args = parser.parse_args()

    cache_dir = Path(args.cache_dir)
    if not cache_dir.is_absolute():
        cache_dir = ROOT / cache_dir
    cache_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = Path(args.manifest) if args.manifest else cache_dir / "capture-manifest.json"
    if not manifest_path.is_absolute():
        manifest_path = ROOT / manifest_path

    live = Fetcher(cache_dir, Recorder("agent-replay-capture"), mode="live", content_parse=True)
    replay = Fetcher(cache_dir, Recorder("agent-replay-probe"), mode="replay", content_parse=True)

    rows: list[dict] = []
    for case in args.case_dir:
        case_dir = Path(case)
        if not case_dir.is_absolute():
            case_dir = ROOT / case_dir
        task_files = sorted((case_dir / "tasks").glob("*.json"))
        if not task_files:
            print(f"skip {case_dir}: no task json", file=sys.stderr)
            continue
        for task_file in task_files:
            task = json.loads(task_file.read_text(encoding="utf-8"))
            for meta in task.get("documents") or []:
                url = str(meta.get("url") or "")
                if not url:
                    continue
                common = {
                    "source_type": _source_for(url),
                    "published_at": str(meta.get("filed") or "") or None,
                    "title": f"{meta.get('form') or 'document'} filed {meta.get('filed') or ''}",
                    "form": str(meta.get("form") or ""),
                }
                row = {
                    "case": case_dir.name,
                    "url": url,
                    "form": str(meta.get("form") or ""),
                    "filed": str(meta.get("filed") or ""),
                }
                probe = replay.fetch(url, step="capture-probe", **common)
                if probe.ok and (probe.text or "").strip():
                    row.update(status="already_cached", sha256=probe.sha256,
                               chars=len(probe.text or ""),
                               snapshot_path=probe.snapshot_path,
                               content_quality=probe.content_quality)
                    rows.append(row)
                    continue
                doc = live.fetch(url, step="capture-supplemental", **common)
                if not doc.ok or not (doc.text or "").strip():
                    row.update(status="failed", error=doc.error or doc.content_quality or "no text",
                               http_status=doc.http_status)
                else:
                    row.update(status="captured", sha256=doc.sha256,
                               chars=len(doc.text or ""),
                               snapshot_path=doc.snapshot_path,
                               content_quality=doc.content_quality,
                               parser_version=getattr(doc, "parser_version", ""),
                               fetched_at=doc.fetched_at,
                               http_status=doc.http_status)
                rows.append(row)

    summary = {
        "cache_dir": str(cache_dir),
        "cases": [str(case) for case in args.case_dir],
        "captured": sum(1 for row in rows if row["status"] == "captured"),
        "already_cached": sum(1 for row in rows if row["status"] == "already_cached"),
        "failed": sum(1 for row in rows if row["status"] == "failed"),
        "documents": rows,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("cache_dir", "captured", "already_cached", "failed")},
                     ensure_ascii=False, indent=2))
    for row in rows:
        print(f"  {row['status']:14} {row['case']} {row['form'] or '?'} {row['url'].rsplit('/', 1)[-1]}")
    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
