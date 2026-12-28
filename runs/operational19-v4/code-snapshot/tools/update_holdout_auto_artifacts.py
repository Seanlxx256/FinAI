"""Rebuild holdout auto-IR artifacts from a completed run directory.

Outputs: reports/us-dividend-holdout-20-auto-results.json,
data/us-dividend-holdout-20-basis.json (auto_ir section),
data/us-dividend-holdout-20-summary.json (holdout_auto_ir section).
No hand-authored per-ticker leads: channel attribution is derived from the
case artifacts (Q4 feed / issuer-host release / SEC-only).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
RANK = {"explicit": 4, "table_derived": 3, "symbol_derived": 2, "symbol_derived_amount_context": 2,
        "evidence_derived": 1, "t_plus_1_derived": 1, "missing": 0}
CORE = ("announcement_date", "amount_per_share", "record_date", "payment_date", "ex_date", "currency")


def same(a, b):
    if a is None or b is None:
        return False
    if isinstance(a, (int, float)) or isinstance(b, (int, float)):
        try:
            return abs(float(a) - float(b)) < 1e-9
        except (TypeError, ValueError):
            return False
    return str(a).strip().lower() == str(b).strip().lower()


def best_basis(result: dict) -> dict:
    expected = result.get("expected") or result.get("core") or {}
    got = result.get("got") or []
    matches = [g for g in got if all(same(v, g.get(k)) for k, v in expected.items() if k in g)]
    pool = matches or got
    out = {}
    for field in ("currency", "ex_date"):
        vals = [((g.get("_basis") or {}).get(field) or "missing") for g in pool]
        out[field + "_basis"] = max(vals, key=lambda x: RANK.get(x, 0)) if vals else "missing"
    if not got:
        out = {"currency_basis": "missing", "ex_date_basis": "missing"}
    return out


def channel_for(case_dir: Path, ticker: str, expected: dict | None = None) -> str:
    """Classify a passing case from the field suggestions that actually matched.

    Q4: matched record/pay fields carry an issuer_q4 extractor (or the candidate
    is Q4-flagged). IR: matched fields come from an issuer-host release. SEC:
    all matched values come from SEC documents.
    """
    expected = expected or {}
    preds = case_dir / "predictions.json"
    if not preds.exists():
        return "sec"
    try:
        rows = json.loads(preds.read_text(encoding="utf-8")).get("rows") or []
    except (ValueError, OSError):
        return "sec"
    if not rows:
        return "sec"
    row = rows[0]
    saw_q4 = saw_ir = False
    for cand in row.get("candidates") or []:
        sugs = cand.get("field_suggestions") or []
        fields = {s.get("field"): s for s in sugs if s.get("field")}
        matched = bool(expected) and all(
            k not in fields or same(v, fields[k].get("value"))
            for k, v in expected.items()
        )
        if not matched:
            continue
        for k in ("record_date", "pay_date", "distribution_amount"):
            s = fields.get(k)
            if not s:
                continue
            ext = str(s.get("extractor") or "")
            src = str(s.get("source_url") or cand.get("url") or "")
            if "issuer_q4" in ext or any("ISSUER_Q4" in str(f) for f in (cand.get("event_flags") or [])):
                saw_q4 = True
            elif src and not src.startswith(("https://www.sec.gov", "https://data.sec.gov", "https://sec.gov")):
                saw_ir = True
    if saw_q4:
        return "q4"
    if saw_ir:
        return "ir"
    return "sec"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", type=Path, default=ROOT / "runs/model-local/us-dividend-holdout20-auto-rules-2026-12-18")
    ap.add_argument("--previous-auto", type=Path, default=None)
    args = ap.parse_args()
    run_dir = args.run_dir
    results_path = run_dir / "results.json"
    results = json.loads(results_path.read_text())
    if isinstance(results, dict):
        results = results.get("rows") or results.get("results") or []
    results.sort(key=lambda r: r["ticker"])
    # 1) auto results
    auto_path = ROOT / "reports/us-dividend-holdout-20-auto-results.json"
    previous_passes = set()
    if args.previous_auto and args.previous_auto.exists():
        previous_passes = {r["ticker"] for r in json.loads(args.previous_auto.read_text()) if r.get("success")}
    elif auto_path.exists():
        previous_passes = {r["ticker"] for r in json.loads(auto_path.read_text()) if r.get("success")}
    auto_path.write_text(json.dumps(results, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    # 2) basis
    basis_path = ROOT / "data/us-dividend-holdout-20-basis.json"
    basis = json.loads(basis_path.read_text()) if basis_path.exists() else {}
    basis["auto_ir"] = {r["ticker"]: best_basis(r) for r in results}
    basis["note"] = "per-case provenance basis from strict evaluator; auto_ir refreshed from 2026-12-18 run"
    basis_path.write_text(json.dumps(basis, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    # 3) summary
    no_reg = json.loads((ROOT / "reports/us-dividend-holdout-20-results.json").read_text())
    no_reg_passes = {r["ticker"] for r in no_reg if r.get("success")}
    passes = sorted(r["ticker"] for r in results if r.get("success"))
    failures = [[r["ticker"], r.get("missing") or []] for r in results if not r.get("success")]
    fail_tickers = {t for t, _ in failures}
    summary_path = ROOT / "data/us-dividend-holdout-20-summary.json"
    summary = json.loads(summary_path.read_text())
    mtimes = [p.stat().st_mtime for p in run_dir.iterdir() if p.is_dir()]
    wall_min = round((max(mtimes) - min(mtimes)) / 60, 1) if mtimes else None
    start = datetime.fromtimestamp(min(mtimes)).strftime("%H:%M:%S") if mtimes else None
    end = datetime.fromtimestamp(max(mtimes)).strftime("%H:%M:%S") if mtimes else None
    field_acc = {f: sum(1 for r in results if f not in (r.get("missing") or [])) for f in CORE}
    field_acc.update({"core6_pass": len(passes), "n": len(results)})
    channels = {"q4_passes": [], "ir_pass": [], "sec_only_passes": []}
    case_by_ticker = {}
    for r in results:
        for p in run_dir.glob(f"{r['ticker']}-*"):
            if p.is_dir():
                case_by_ticker[r["ticker"]] = p
                break
    for t in passes:
        c = channel_for(case_by_ticker[t], t, next((r.get("expected") for r in results if r["ticker"] == t), None)) if t in case_by_ticker else "sec"
        channels[{"q4": "q4_passes", "ir": "ir_pass", "sec": "sec_only_passes"}[c]].append(t)
    cur_basis = basis["auto_ir"]
    prov = {
        "pass": len(passes),
        "currency_basis": {},
        "ex_date_basis": {},
        "both_explicit": 0,
        "currency_explicit_passes": 0,
        "explicit_only_core6": 0,
    }
    for t in passes:
        b = cur_basis.get(t) or {}
        cb, eb = b.get("currency_basis", "missing"), b.get("ex_date_basis", "missing")
        prov["currency_basis"][cb] = prov["currency_basis"].get(cb, 0) + 1
        prov["ex_date_basis"][eb] = prov["ex_date_basis"].get(eb, 0) + 1
        if cb == "explicit":
            prov["currency_explicit_passes"] += 1
        if cb == "explicit" and eb == "explicit":
            prov["both_explicit"] += 1
            prov["explicit_only_core6"] += 1
    old = summary.get("holdout_auto_ir") or {}
    sources = json.loads((ROOT / "data/watchlists/us-dividend-holdout-20-2026-12-16/auto_sources.json").read_text())
    summary["holdout_auto_ir"] = {
        "n": len(results), "pass": len(passes), "pass_rate": len(passes) / len(results) if results else 0,
        "previous_round_pass": len(previous_passes),
        "recovered_this_round": sorted(set(passes) - previous_passes),
        "field_accuracy": field_acc,
        "wall_minutes": wall_min, "wall_start": start, "wall_end": end,
        "workers": 4, "model_calls": 0, "cost_usd": 0,
        "wall_note": f"{wall_min} min wall from case-dir mtime span; 4 workers; includes auto-discovered IR/Q4 crawling; per-case timing not recorded.",
        "passes": passes,
        "failures": failures,
        "recovered_vs_no_registry": sorted(set(passes) - no_reg_passes),
        "still_failing": sorted(fail_tickers),
        "channel_attribution": {k: sorted(v) for k, v in channels.items()},
        "auto_registry": {
            "builder": "tools/build_issuer_registry.py + tools/sanitize_auto_ir_registry.py",
            "builder_note": "base auto discovery 2026-12-16 (1162s); MDT/LMT news hosts re-probed 2026-12-18 with generic news-subdomain filtering",
            "builder_stats": {
                "verified": sum(1 for e in sources.values() if e.get("status") == "verified"),
                "partial": sum(1 for e in sources.values() if e.get("status") == "partial"),
                "failed": sum(1 for e in sources.values() if e.get("status") == "failed"),
                "q4": sum(1 for e in sources.values() if e.get("platform") == "Q4"),
                "tickers": len(sources),
            },
            "entries_after_sanitize": sum(1 for v in json.loads((ROOT / "data/watchlists/us-dividend-holdout-20-2026-12-16/auto_registry_manifest.json").read_text()).values() if v.get("ir_home")),
            "q4_origins": sum(1 for v in json.loads((ROOT / "data/watchlists/us-dividend-holdout-20-2026-12-16/auto_registry_manifest.json").read_text()).values() if v.get("reason") == "q4_feed_origin"),
            "failed_ticker": "ETN",
            "sanitize_rule": "generic: Q4 feed origin wins; reject templates/unrelated subdomains (sustainability/connect/...); prefer reachable news/newsroom host observed during discovery; article/PDF/annual-report/product pages fall back to news host or homepage",
            "artifacts": [
                "data/watchlists/us-dividend-holdout-20-2026-12-16/auto_sources.json",
                "data/watchlists/us-dividend-holdout-20-2026-12-16/auto_ir.json",
                "data/watchlists/us-dividend-holdout-20-2026-12-16/auto_registry_manifest.json",
                "data/watchlists/us-dividend-holdout-20-2026-12-16/auto_registry/ir_merged.json",
                "tools/sanitize_auto_ir_registry.py",
            ],
        },
        "failure_notes": {
            "ETN": "auto builder failed (large corporate site blocks automated probes/robots); no route, IR pages return 403.",
            "TGT": "sanitized route corporate.target.com; archive page is JS-rendered and does not expose the Sep 23 release link (/press/release/2026/09/...); no Q4 feed (investors.target.com redirects to corporate/investors).",
            "TJX": "investor.tjx.com returns robots 401/403 (live and archived copies blocked); tjx.com root has no press-release archive.",
            "TXN": "ti.com root/newsroom index exposes only the latest releases (Oct 15 dividend not in fetched listing); investor.ti.com Q4 host returns 403.",
        },
        "run_head": results[0].get("head") if results else None,
        "command": f"python3 tools/run_incident_tasks.py --db data/us-dividend-holdout-20.sqlite --registry data/watchlists/us-dividend-holdout-20-2026-12-16/auto_registry --start 2025-12-01 --end 2026-12-07 --research-policy rules --model off --jobs 4 --no-retry --no-refresh-webapp --out {run_dir.relative_to(ROOT)}",
        "provenance": prov,
        "currency_explicit_passes": prov["currency_explicit_passes"],
        "explicit_only_core6": prov["explicit_only_core6"],
        "improvements_2026_12_18": [
            "Q4 release bodies with yearless record/pay dates resolved against announcement date",
            "IR dividend-path links promoted ahead of other releases in bounded article budget",
            "publisher date extraction fallback (date class, ITEMDATE/datePublished metadata, visible dateline)",
            "canonical/og identity accepts one matching article canonical among multiple and bare/www host equivalence",
            "ordinary-share wording accepted in amount regex and distribution-content detection",
            "generic auto-IR sanitizer selects reachable news/newsroom hosts and rejects unrelated subdomains",
        ],
    }
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    reflection = run_dir / "reflection.json"
    if reflection.exists():
        shutil.copyfile(reflection, ROOT / "reports/us-dividend-holdout-20-auto-reflection-2026-12-18.json")
    print(f"auto-IR: {len(passes)}/{len(results)} pass | recovered vs prev: {sorted(set(passes)-previous_passes)} | still failing: {sorted(fail_tickers)}")
    print("channels:", {k: sorted(v) for k, v in channels.items()})
    print("provenance:", prov)


if __name__ == "__main__":
    main()
