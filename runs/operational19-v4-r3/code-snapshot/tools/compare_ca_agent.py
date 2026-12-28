#!/usr/bin/env python3
"""Compare the unified LLM runner against the rule baseline for non-dividend CA.

Reads /tmp/ca_agent_results.jsonl (tools/run_ca_agent.py --llm) and
reports/other-ca-baseline.csv, scores both against data/ground-truth.sqlite with
the same per-family expected fields, and writes reports/non-dividend-llm-vs-rule.csv.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tools.run_other_ca as base  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="/tmp/ca_agent_results.jsonl")
    ap.add_argument("--out", default=str(ROOT / "reports/non-dividend-llm-vs-rule.csv"))
    args = ap.parse_args()

    events = {e["id"]: e for e in base.load_events(ROOT / "data/ground-truth.sqlite")
              if e["family"] != "CASH_DIVIDEND"}
    rule_rows = {r["event"]: r for r in csv.DictReader((ROOT / "reports/other-ca-baseline.csv").open())}
    llm = {}
    for line in Path(args.results).read_text().splitlines():
        if line.strip():
            item = json.loads(line)
            if "fields" in item:
                llm[item["event"]] = item

    rows = []
    for eid, ev in events.items():
        rule = rule_rows.get(eid, {})
        item = llm.get(eid)
        anchor, anchor_key, anchor_leaked = base.benchmark_anchor(ev)
        if item:
            hits, total, detail = base.evaluate(ev["family"], ev["dates"], ev["terms"], item.get("fields") or {})
            missing = [k for k, v in detail.items() if not v["ok"]]
            llm_result = "PASS" if total and hits == total else "FAIL"
            m = item.get("metrics") or {}
            rows.append({"event": eid, "family": ev["family"], "rule_result": rule.get("result", ""),
                         "rule_fields": rule.get("fields_found", ""), "llm_fields": f"{hits}/{total}",
                         "llm_result": llm_result, "llm_missing": ";".join(missing),
                         "documents": m.get("documents", ""), "calls": m.get("model_calls", ""),
                         "tokens_in": m.get("input_tokens", ""), "tokens_out": m.get("output_tokens", ""),
                         "cost_usd": m.get("cost_usd", ""), "duration_s": m.get("duration_s", ""),
                         "model_latency_ms": m.get("model_latency_ms", ""),
                         "anchor_key": anchor_key or "", "anchor_leaked": anchor_leaked})
        else:
            rows.append({"event": eid, "family": ev["family"], "rule_result": rule.get("result", ""),
                         "rule_fields": rule.get("fields_found", ""), "llm_fields": "", "llm_result": "NOT_RUN",
                         "llm_missing": "", "documents": "", "calls": "", "tokens_in": "", "tokens_out": "",
                         "cost_usd": "", "duration_s": "", "model_latency_ms": "",
                         "anchor_key": anchor_key or "", "anchor_leaked": anchor_leaked})

    out = Path(args.out)
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader(); writer.writerows(rows)

    # Per-field hit rates (P0: shows which fields still fail, by family)
    field_stats = {}
    for eid, ev in events.items():
        item = llm.get(eid)
        if not item:
            continue
        _, _, detail = base.evaluate(ev["family"], ev["dates"], ev["terms"], item.get("fields") or {})
        for k, v in detail.items():
            key = (ev["family"], k)
            hit, tot = field_stats.get(key, (0, 0))
            field_stats[key] = (hit + (1 if v["ok"] else 0), tot + 1)
    field_out = out.with_name("non-dividend-field-stats.csv")
    with field_out.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["family", "field", "hits", "total", "rate"])
        for (fam, field), (hit, tot) in sorted(field_stats.items()):
            w.writerow([fam, field, hit, tot, f"{hit / tot * 100:.1f}%" if tot else ""])
    print("\nfield-level pass rates:")
    for (fam, field), (hit, tot) in sorted(field_stats.items(), key=lambda kv: kv[1][0] / kv[1][1]):
        print(f"  {fam:22s} {field:24s} {hit}/{tot} = {hit / tot * 100:.0f}%")
    print("wrote", field_out)

    done = [r for r in rows if r["llm_result"] != "NOT_RUN"]
    print(f"{'event':32s} {'family':22s} {'rule':6s} {'llm':6s} {'missing'}")
    for r in rows:
        print(f"{r['event']:32s} {r['family']:22s} {r['rule_result']:6s} {r['llm_result']:6s} {r['llm_missing']}")
    clean = [r for r in rows if not r["anchor_leaked"]]
    leaked = [r for r in rows if r["anchor_leaked"]]
    print(f"\nALL   rule PASS: {sum(1 for r in rows if r['rule_result']=='PASS')}/{len(rows)}"
          f" | LLM PASS (completed {len(done)}/{len(rows)}): {sum(1 for r in rows if r['llm_result']=='PASS')}")
    print(f"CLEAN (anchor from announcement/disclosure only) n={len(clean)}: "
          f"rule {sum(1 for r in clean if r['rule_result']=='PASS')}/{len(clean)}"
          f" | LLM {sum(1 for r in clean if r['llm_result']=='PASS')}/{len(clean)}")
    if leaked:
        print("EXCLUDED (anchor only from answer-side dates): " + ", ".join(f"{r['event']} ({r['anchor_key']})" for r in leaked))
    if done:
        print("LLM fields: " + ", ".join(f"{r['event']}={r['llm_fields']}" for r in done))
    print("wrote", out)


if __name__ == "__main__":
    main()
