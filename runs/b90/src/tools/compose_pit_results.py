#!/usr/bin/env python3
"""Compose a PIT result set from a clean base run + targeted deterministic overrides/rescores.

Used when the LLM provider is temporarily rate-limited: R11 full run (LLM available)
already contains all LLM-dependent decisions; deterministic R12 changes (NVDA alias,
EW rule-based event) can be applied and re-scored without another LLM pass. Provenance
is recorded in every touched row and in the output manifest.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tools.run_ca_pit as PIT  # noqa: E402
import tools.run_other_ca as base  # noqa: E402


def _load(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def rescore(rows: list[dict], events: dict, forward_days: int) -> list[str]:
    changed = []
    for r in rows:
        if "fields" not in r or r["event"] not in events:
            continue
        ev = events[r["event"]]
        new = PIT.evaluate_pit(ev, r["fields"], r["family_detected"], r["task_anchor"], forward_days, r.get("evidence") or [])
        if new != r.get("score"):
            r.setdefault("composition", {})["rescored"] = "current evaluate_pit (field aliases / late-disclosed roles)"
            r["score"] = new
            changed.append(r["event"])
    return changed


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--override", action="append", default=[])
    ap.add_argument("--rescore", default="", help="comma-separated event ids to re-score with current evaluate_pit")
    ap.add_argument("--forward-days", type=int, default=60)
    ap.add_argument("--out", required=True)
    ap.add_argument("--manifest", default="")
    args = ap.parse_args()
    rows = _load(Path(args.base))
    events = {e["id"]: e for e in base.load_events(ROOT / "data/ground-truth.sqlite") if e["family"] != "CASH_DIVIDEND"}
    overrides = {}
    for p in args.override:
        for r in _load(Path(p)):
            if r.get("event"):
                overrides[r["event"]] = r
    applied = []
    for i, r in enumerate(rows):
        eid = r.get("event")
        if eid in overrides:
            ov = dict(overrides[eid])
            ov["composition"] = {"base": str(args.base), "override": "targeted deterministic run (rules/clients unavailable)",
                                 "note": "LLM provider HTTP 429 during R12; row produced by rule-based targeted run"}
            rows[i] = ov
            applied.append(eid)
    present = {r.get("event") for r in rows}
    for eid, ov in overrides.items():
        if eid not in present:
            rows.append(ov)
            applied.append(eid)
    rescored = []
    if args.rescore:
        ids = {x.strip() for x in args.rescore.split(",") if x.strip()}
        rescored = rescore(rows, {k: events[k] for k in ids if k in events}, args.forward_days)
    ran = [r for r in rows if "fields" in r and "score" in r]
    summary = {
        "events": len(ran),
        "family_ok": sum(1 for r in ran if r["score"].get("family_ok")),
        "pit_pass": sum(1 for r in ran if r["score"].get("pit_pass")),
        "pit_cases": sum(1 for r in ran if not r["score"].get("pit_na")),
        "pit_na": [r["event"] for r in ran if r["score"].get("pit_na")],
        "full_pass": sum(1 for r in ran if r["score"].get("full_pass")),
        "clean_cases": sum(1 for r in ran if r.get("anchor_source") == "gt_announcement"),
        "overlay_cases": sum(1 for r in ran if r.get("anchor_source") == "overlay"),
    }
    Path(args.out).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
    manifest = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "base": str(args.base), "overrides_applied": applied, "rescored": rescored,
                "forward_days": args.forward_days, "summary": summary,
                "provenance": "R11 full run (LLM available) + R12 deterministic changes (EW targeted rule-based run, NVDA field alias re-score). Full 20-event LLM rerun was blocked by provider HTTP 429 on 2026-12-16 04:35-04:55; re-run tools/run_ca_pit.py when the API recovers."}
    if args.manifest:
        Path(args.manifest).write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps(manifest, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
