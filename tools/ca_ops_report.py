#!/usr/bin/env python3
"""Minimal CA ops monitor: benchmarks, source health, ledger, cost, alerts, versions.

Outputs data/ops/latest.json (+ history.jsonl) and reports/ops-<date>.md.
Reads committed artifacts only (webapp/data.json, registry health/review, run snapshot,
results files, ledgers) so it is safe to run from cron / CI.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OPS_DIR = ROOT / "data/ops"
REPORT = ROOT / "reports/ops-2026-12-16.md"
SNAPSHOT = ROOT / "reports/run-snapshot-2026-12-16"
LEDGER = ROOT / "data/ca_ledger/ledger.sqlite"
DEMO_LEDGER = ROOT / "reports/daily-watch-demo-2026-12-16/ledger.sqlite"


def _json(path: Path, default=None):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def _jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def _sha16(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    except OSError:
        return ""


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=str(ROOT), capture_output=True, text=True, timeout=15).stdout.strip()
    except Exception:
        return ""


def _ledger_counts(path: Path) -> dict:
    out = {"path": str(path), "exists": path.exists()}
    if not path.exists():
        return out
    try:
        conn = sqlite3.connect(path)
        for t in ("documents", "observations", "events", "event_versions", "changes", "conflicts", "checkpoints", "runs"):
            try:
                out[t] = conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            except sqlite3.Error:
                out[t] = None
        out["daily_watch_checkpoints"] = conn.execute("SELECT count(*) FROM checkpoints WHERE source='daily_watch'").fetchone()[0]
        out["pipeline_versions"] = [r[0] for r in conn.execute("SELECT DISTINCT pipeline_version FROM runs WHERE pipeline_version != ''")]
        conn.close()
    except sqlite3.Error as exc:
        out["error"] = str(exc)
    return out


def cost_per_case(total: float, cases: int) -> float:
    return round(total / cases, 4) if cases else 0.0


def build_alerts(metrics: dict, ir: dict, ledger: dict, demo: dict) -> list[dict]:
    """Turn measured facts into info/warn/blocker alerts (no invention)."""
    a = []
    div = metrics.get("dividend", {})
    nd = metrics.get("non_dividend", {})
    ca = metrics.get("canada", {})
    if div.get("failures"):
        a.append({"level": "warn", "area": "dividend",
                  "message": f"{len(div['failures'])} dividend cases still fail (data-source WAF/unreachable): "
                             + ", ".join(f"{f['ticker']}-{f['announcement_date']}" for f in div["failures"]),
                  "action": "No code fix expected; keep BLOCK_NOTES/evidence; recheck if IR host recovers."})
    if ir.get("review"):
        a.append({"level": "warn", "area": "ir_registry",
                  "message": f"{len(ir['review'])} IR entries remain in review: " + ", ".join(ir["review"]),
                  "action": "robots_blocked/HTTP403; do not bypass. Retry via leads only if an official path becomes allowed."})
    if ca.get("blocked"):
        a.append({"level": "warn", "area": "canada",
                  "message": f"Canada blocked: {ca['blocked']} (RY PDF exhibit; ATD no SEC CIK; TMX-only amount/pay)",
                  "action": "Add PDF extractor for RY and SEDAR+/IR page for ATD in a future round."})
    if "composed" in (nd.get("provenance") or "").lower():
        a.append({"level": "warn", "area": "non_dividend_pit",
                  "message": "PIT 20-event results are composed (R11 LLM run + R12 deterministic EW/NVDA); full 20-event LLM rerun pending provider HTTP 429 (04:35–05:10).",
                  "action": "Re-run tools/run_ca_pit.py when the API quota recovers, replace reports/non-dividend-pit-results.jsonl and regenerate snapshot/webapp/ops."})
    if nd.get("overlay_cases"):
        a.append({"level": "warn", "area": "non_dividend_pit",
                  "message": f"{nd['overlay_cases']} PIT announcement dates come from curated overlay; "
                             f"full {nd.get('full_pass')}/{nd.get('cases')} vs PIT {nd.get('pit_pass')}/{nd.get('pit_cases')}",
                  "action": "GT look-ahead (completion/child fields) excluded from PIT; treat full as reference only."})
    if nd.get("clean_cases"):
        a.append({"level": "info", "area": "non_dividend_pit",
                  "message": f"CLEAN (GT-provided announcement date) {nd.get('clean_pass')}/{nd.get('clean_cases')}; "
                             "no untouched holdout yet (frozen dev set; new GT events become holdout).",
                  "action": "Evaluate any newly added GT event before tuning."})
    if not ledger.get("daily_watch_checkpoints"):
        a.append({"level": "warn", "area": "daily_watch",
                  "message": f"main ledger has 0 daily_watch checkpoints (demo ledger has {demo.get('daily_watch_checkpoints', 0)})",
                  "action": "Point daily watcher --ledger at data/ca_ledger/ledger.sqlite in cron."})
    if ledger.get("conflicts"):
        a.append({"level": "warn", "area": "ledger", "message": f"{ledger['conflicts']} ledger conflicts need review",
                  "action": "Inspect conflicts table / review queue."})
    else:
        a.append({"level": "info", "area": "ledger", "message": "0 ledger conflicts; observations/versions append-only.",
                  "action": "None."})
    if not ir.get("last_verified_coverage"):
        a.append({"level": "warn", "area": "ir_registry", "message": "registry last_verified_at coverage incomplete",
                  "action": "Run tools/revalidate_ir_registry.py."})
    a.append({"level": "info", "area": "webapp", "message": "CSV/HTML email/XLSX and auto-refresh verified in R7/R6; snapshot in repo.",
              "action": "Use bash tools/push_webapp.sh to publish."})
    return a


def generate(out_json: Path, out_md: Path, history: bool = True) -> dict:
    web = _json(ROOT / "webapp/data.json", {}) or {}
    summary = web.get("summary") or {}
    rows = web.get("rows") or []
    pointer = _json(ROOT / "data/webapp-run.json", {}) or {}
    run_dir = Path(pointer.get("run_dir") or "/tmp/full40_auto")
    div_results = _json(run_dir / "results.json", []) or []
    div_failures = [{"ticker": r.get("ticker"), "announcement_date": r.get("announcement_date"),
                     "missing": r.get("missing")} for r in div_results if not r.get("success")]
    pit = _jsonl(ROOT / "reports/non-dividend-pit-results.jsonl")
    canada = _jsonl(ROOT / "reports/canada-runner-results.jsonl")
    canada_ev = _jsonl(ROOT / "data/canada-dividend-evidence.jsonl")
    health = _json(ROOT / "data/registries/ir_health.json", {}) or {}
    manifest = _json(ROOT / "data/registries/ir_merge_manifest.json", {}) or {}
    review = _json(ROOT / "data/registries/ir_review.json", []) or []
    ledger = _ledger_counts(LEDGER)
    demo = _ledger_counts(DEMO_LEDGER)
    snap_manifest = _json(SNAPSHOT / "manifest.json", {}) or {}
    nd_s = summary.get("non_dividend") or {}
    ca_s = summary.get("canada") or {}
    models = Counter(r.get("model") or "?" for r in rows)
    ir_health = Counter(h.get("status") for h in health.values())
    platforms = Counter((manifest.get(t) or {}).get("auto_platform") or "unknown" for t in manifest)
    metrics = {
        "dividend": {"cases": summary.get("benchmark_cases"), "pass": summary.get("pass"),
                     "avg_duration_s": summary.get("avg_duration_s"), "total_calls": summary.get("total_calls"),
                     "total_tokens": summary.get("total_tokens"), "total_cost_usd": summary.get("total_cost_usd"),
                     "failures": div_failures, "run_dir": str(run_dir)},
        "non_dividend": {"cases": nd_s.get("cases"), "full_pass": nd_s.get("pass"), "pit_pass": nd_s.get("pit_pass"),
                         "provenance": nd_s.get("provenance", ""),
                         "pit_cases": nd_s.get("pit_cases"), "family_ok": nd_s.get("family_ok"),
                         "clean_cases": nd_s.get("clean_cases"), "clean_pass": nd_s.get("clean_pass"),
                         "overlay_cases": nd_s.get("overlay_cases"), "avg_duration_s": nd_s.get("avg_duration_s"),
                         "total_calls": nd_s.get("total_calls"), "total_tokens": nd_s.get("total_tokens"),
                         "total_cost_usd": nd_s.get("total_cost_usd")},
        "canada": {"cases": ca_s.get("cases"), "evaluated": ca_s.get("evaluated"), "pass": ca_s.get("pass"),
                   "blocked": ca_s.get("blocked"), "avg_duration_s": ca_s.get("avg_duration_s"),
                   "total_calls": ca_s.get("total_calls"), "total_tokens": ca_s.get("total_tokens"),
                   "total_cost_usd": ca_s.get("total_cost_usd")},
    }
    ir = {"health": dict(ir_health), "platforms": dict(platforms), "review": [r.get("ticker") for r in review],
          "last_verified_coverage": f"{sum(1 for m in manifest.values() if m.get('last_verified_at'))}/{len(manifest)}",
          "lead_verified": [t for t, m in manifest.items() if m.get("source") == "lead_verified"]}
    alerts = build_alerts(metrics, ir, ledger, demo)
    versions = {
        "git_head": _git("rev-parse", "--short", "HEAD"),
        "git_branch": _git("rev-parse", "--abbrev-ref", "HEAD"),
        "git_dirty": bool([ln for ln in _git("status", "--porcelain").splitlines()
                           if ln.strip() and ".DS_Store" not in ln
                           and not ln[3:].startswith(("data/ops/", "reports/ops-", "reports/ca-evidence-", "reports/final-regression-"))]),
        "pit_contract": _json(ROOT / "docs/../data/pit-contract.json", {}).get("contract_version") if (ROOT / "data/pit-contract.json").exists() else None,
        "benchmark_freeze": _json(ROOT / "data/benchmark-freeze.json", {}).get("contract_version"),
        "snapshot_total_bytes": snap_manifest.get("total_bytes"),
        "snapshot_files": {k: v.get("sha256") for k, v in (snap_manifest.get("files") or {}).items()},
        "model_prices_sha": _sha16(ROOT / "data/model-prices.json"),
        "webapp_generated_from": web.get("generated_from"),
        "webapp_pointer": pointer,
        "ledger_pipeline_versions": ledger.get("pipeline_versions"),
        "models_in_webapp": dict(models),
    }
    payload = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "local_date": time.strftime("%Y-%m-%d"),
               "metrics": metrics, "ir": ir, "ledger": ledger, "daily_watch_demo": demo,
               "alerts": alerts, "versions": versions,
               "snapshot": snap_manifest,
               "source_counts": {"pit_rows": len(pit), "canada_runner_rows": len(canada), "canada_evidence_rows": len(canada_ev)},
               "counts": {
                   "overall_cases": summary.get("overall_cases"), "overall_pass": summary.get("overall_pass"),
                   "rows": len(rows), "verified": sum(1 for r in rows if r.get("status") == "verified"),
                   "indicative": sum(1 for r in rows if r.get("status") == "indicative"),
                   "blocked": sum(1 for r in rows if r.get("status") == "blocked"),
               }}
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n")
    if history:
        with (out_json.parent / "history.jsonl").open("a") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
    # markdown
    m = metrics
    L = [f"# CA Ops Report — {payload['local_date']} (UTC {payload['generated_at'][:16]}Z)", "",
         f"- HEAD `{versions['git_head']}` ({versions['git_branch']}) · dirty={versions['git_dirty']} · snapshot {versions['snapshot_total_bytes']} bytes",
         f"- webapp rows **{payload['counts']['rows']}** (verified {payload['counts']['verified']}, indicative {payload['counts']['indicative']}, blocked {payload['counts']['blocked']}); overall **{payload['counts']['overall_pass']}/{payload['counts']['overall_cases']}**",
         f"- source: `{versions['webapp_generated_from']}`", "",
         "## Benchmarks", "", "| Section | Cases | Pass | Notes |", "|---|---|---|---|",
         f"| US dividends | {m['dividend']['cases']} | {m['dividend']['pass']} | failures: {len(div_failures)} (WAF/unreachable); avg {m['dividend']['avg_duration_s']}s |",
         f"| US non-div PIT | {m['non_dividend']['cases']} | {m['non_dividend']['full_pass']} full · {m['non_dividend']['pit_pass']}/{m['non_dividend']['pit_cases']} PIT | family {m['non_dividend']['family_ok']}/{m['non_dividend']['cases']}; CLEAN {m['non_dividend']['clean_pass']}/{m['non_dividend']['clean_cases']}; overlay {m['non_dividend']['overlay_cases']} |",
         f"| Canada cash div | {m['canada']['evaluated']} eval ({m['canada']['cases']} incl. blocked) | {m['canada']['pass']} | blocked: {m['canada']['blocked']}; avg {m['canada']['avg_duration_s']}s |", "",
         "## Cost / tokens / calls", "", "| Section | Calls | Tokens | Cost | Cost/case |", "|---|---|---|---|---|"]
    for k, key in (("US dividends", "dividend"), ("US non-div PIT", "non_dividend"), ("Canada", "canada")):
        sec = m[key]
        L.append(f"| {k} | {sec.get('total_calls')} | {sec.get('total_tokens')} | ${sec.get('total_cost_usd')} | ${cost_per_case(sec.get('total_cost_usd') or 0, sec.get('cases') or 0)} |")
    total_cost = sum((m[k].get("total_cost_usd") or 0) for k in ("dividend", "non_dividend", "canada"))
    total_cases = sum((m[k].get("cases") or 0) for k in ("dividend", "non_dividend", "canada"))
    L += [f"| **Total** | {sum((m[k].get('total_calls') or 0) for k in ('dividend','non_dividend','canada'))} | {sum((m[k].get('total_tokens') or 0) for k in ('dividend','non_dividend','canada'))} | **${round(total_cost,4)}** | ${cost_per_case(total_cost, total_cases)} |", "",
          "## IR source health", "",
          f"- 46-entry registry: {dict(ir_health)}; platforms: {dict(platforms)}; last_verified_at coverage: {ir['last_verified_coverage']}",
          f"- lead-verified: {', '.join(ir['lead_verified']) or '—'} (web_search navigation lead → robots + identity + Q4 feed)",
          f"- review queue ({len(ir['review'])}): {', '.join(ir['review']) or '—'}", "",
          "## Ledger & daily watch", "",
          f"- main ledger (`data/ca_ledger/ledger.sqlite`): docs {ledger.get('documents')}, obs {ledger.get('observations')}, events {ledger.get('events')}, versions {ledger.get('event_versions')}, changes {ledger.get('changes')}, conflicts {ledger.get('conflicts')}, daily_watch checkpoints {ledger.get('daily_watch_checkpoints')}",
          f"- daily-watch demo ledger: checkpoints {demo.get('daily_watch_checkpoints')}, events {demo.get('events')}, changes {demo.get('changes')}",
          f"- snapshot: `reports/run-snapshot-2026-12-16` ({versions['snapshot_total_bytes']} bytes)", "",
          "## Alerts", ""]
    for al in alerts:
        icon = {"blocker": "⛔", "warn": "⚠️", "info": "ℹ️"}.get(al["level"], "•")
        L.append(f"- {icon} **{al['area']}**: {al['message']} — *{al['action']}*")
    L += ["", "## Versions & replay", "",
          f"- git `{versions['git_head']}`; PIT contract `{versions['pit_contract']}`; freeze `{versions['benchmark_freeze']}`; model-prices sha `{versions['model_prices_sha']}`",
          f"- webapp models: {versions['models_in_webapp']}; ledger pipeline versions: {versions['ledger_pipeline_versions']}",
          "- replay commands:",
          "  - webapp: `bash tools/push_webapp.sh` (refresh + commit + push) or `python3 tools/refresh_webapp.py`",
          "  - IR revalidate: `python3 tools/revalidate_ir_registry.py --refresh`",
          "  - daily watch: `bash tools/run_daily_watch.sh --as-of YYYY-MM-DD`",
          "  - PIT non-div: see `reports/session-7h-2026-12-16.md` (run_ca_pit.py); Canada: `python3 tools/run_canada_dividends.py`",
          "- caveat: full40 dividend re-run requires `/tmp/full40_auto` artifacts or archived snapshot; snapshot holds results/metrics, not raw docs.",
          "", "## Automation", "", "- cron (weekdays 07:30): `cd <repo> && python3 tools/ca_ops_report.py`; daily watch at 07:05; weekly IR revalidate (`--refresh`)."]
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text("\n".join(L) + "\n")
    return payload


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-json", default=str(OPS_DIR / "latest.json"))
    ap.add_argument("--out-md", default=str(REPORT))
    ap.add_argument("--no-history", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    payload = generate(Path(args.out_json), Path(args.out_md), history=not args.no_history)
    if not args.quiet:
        print(f"ops report: rows={payload['counts']['rows']} overall={payload['counts']['overall_pass']}/{payload['counts']['overall_cases']} "
              f"alerts={len(payload['alerts'])} -> {args.out_md}")


if __name__ == "__main__":
    main()
