#!/usr/bin/env python3
"""English-market (AU + HK) dividend runner: ticker + announcement date -> T1/T3-only fields.

Task input: RIC/listing + announcement date (first public disclosure). No T2 hint, no GT fields in
discovery/extraction. Evidence tiers: T1 exchange/SEC filings + T3 issuer IR pages.

Usage:
  python3 tools/run_english_dividends.py --out reports/english-pilot-runner-results.jsonl \
      --report reports/english-pilot-runner-2026-12-16.md
  python3 tools/run_english_dividends.py --tiers T1_EXCHANGE,T1_SEC ...   # T1-only ablation
  python3 tools/run_english_dividends.py --tiers T3_ISSUER_IR_LEAD ...    # T3-only ablation
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.english_market_evidence import AS_OF_DEFAULT, extract_event  # noqa: E402

CORE_FIELDS = ("amount_per_share", "record_date", "payment_date")
FIVE_FIELDS = ("announcement_date", "amount_per_share", "record_date", "payment_date", "ex_date")
V2_FIELDS = ("currency", "period_type", "frequency", "approval_required", "approval_date", "event_status", "announcement_status")
ALLOWED_TIERS = {"T1_EXCHANGE", "T1_SEC", "T1_REGULATOR", "T1_EXCHANGE_DATA", "T3_ISSUER_IR_LEAD"}


def _same(a, b):
    if a in (None, "") or b in (None, ""):
        return a in (None, "") and b in (None, "")
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) == bool(b)
    sa, sb = str(a).strip(), str(b).strip()
    if sa == sb:
        return True
    try:
        return abs(float(sa) - float(sb)) < 1e-6
    except ValueError:
        return False


def score_fields(expected: dict, got: dict) -> dict:
    detail = {}
    for k in FIVE_FIELDS:
        if k not in expected:
            continue
        detail[k] = {"ok": _same(got.get(k), expected.get(k)), "gt": expected.get(k), "agent": got.get(k)}
    v2 = {}
    for k in V2_FIELDS:
        if k not in expected:
            continue
        v2[k] = {"ok": _same(got.get(k), expected.get(k)), "gt": expected.get(k), "agent": got.get(k)}
    core_ok = all(detail.get(k, {}).get("ok") for k in CORE_FIELDS)
    all_ok = all(v["ok"] for v in detail.values())
    v2_ok = all(v["ok"] for v in v2.values())
    missing = [k for k, v in detail.items() if not v["ok"]]
    missing_v2 = [k for k, v in v2.items() if not v["ok"]]
    return {"core_pass": core_ok, "all_pass": all_ok, "v2_pass": v2_ok, "fields": detail, "v2_fields": v2,
            "missing": missing, "missing_v2": missing_v2}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gt", default=str(ROOT / "data/markets/english-pilot-gt.json"))
    ap.add_argument("--out", default=str(ROOT / "reports/english-pilot-runner-results.jsonl"))
    ap.add_argument("--report", default=str(ROOT / "reports/english-pilot-runner-2026-12-16.md"))
    ap.add_argument("--evidence-out", default=str(ROOT / "data/markets/english-pilot-evidence.jsonl"))
    ap.add_argument("--tiers", default="T1_EXCHANGE,T1_SEC,T1_EXCHANGE_DATA,T3_ISSUER_IR_LEAD",
                    help="allowed evidence tiers (comma-separated); default full T1-F+T1-D+T3")
    ap.add_argument("--as-of", default=AS_OF_DEFAULT)
    ap.add_argument("--mode-label", default="")
    args = ap.parse_args()
    tiers = [t.strip() for t in args.tiers.split(",") if t.strip()]
    bad = [t for t in tiers if t not in ALLOWED_TIERS]
    if bad:
        raise SystemExit(f"unknown tiers: {bad}")
    gt = json.loads(Path(args.gt).read_text())
    events = gt["events"] if isinstance(gt, dict) else gt
    rows = []
    for ev in events:
        t0 = time.monotonic()
        ric, anchor = ev["ric"], ev["announcement_date"]
        res = extract_event(ric, anchor, as_of=args.as_of, allow_tiers=tiers)
        got = res.get("fields", {}) if res.get("ok") else {}
        score = score_fields(ev, got)
        rows.append({
            "event_id": ev["event_id"], "issuer_event_id": ev.get("issuer_event_id"), "ric": ric,
            "market_id": ev["market_id"], "anchor": anchor, "as_of": args.as_of,
            "tiers_allowed": tiers, "tiers_used": res.get("tiers_used", []),
            "ok": res.get("ok", False), "error": res.get("error", ""),
            "source_tier": res.get("source_tier", ""),
            "got": got, "gt": {k: ev.get(k) for k in set(FIVE_FIELDS) | set(V2_FIELDS) | {"event_id", "issuer_event_id", "ric"}},
            "score": score, "notes": res.get("notes", []),
            "evidence": res.get("evidence", []),
            "metrics": {"duration_s": round(time.monotonic() - t0, 1), "documents": len(res.get("docs", []))},
            "verification": {"model_used": "rules-only", "escalated": False},
        })
        print(f"{ric:9} core={'PASS' if score['core_pass'] else 'FAIL'} all={'PASS' if score['all_pass'] else 'FAIL'} "
              f"v2={'PASS' if score['v2_pass'] else 'FAIL'} missing={score['missing']} missing_v2={score['missing_v2']} "
              f"tiers={res.get('tiers_used')} {rows[-1]['metrics']['duration_s']}s", flush=True)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
    ev_out = Path(args.evidence_out)
    ev_out.parent.mkdir(parents=True, exist_ok=True)
    ev_out.write_text("\n".join(json.dumps({"ticker": r["ric"], "event_id": r["event_id"], "anchor": r["anchor"],
                                            "tiers_used": r["tiers_used"], "fields": r["got"], "evidence": r["evidence"],
                                            "notes": r["notes"]}, ensure_ascii=False) for r in rows) + "\n")
    n = len(rows)
    cp = sum(1 for r in rows if r["score"]["core_pass"])
    ap_ = sum(1 for r in rows if r["score"]["all_pass"])
    v2p = sum(1 for r in rows if r["score"]["v2_pass"])
    mode = args.mode_label or ("+".join(tiers))
    L = [f"# English-market pilot runner (AU + HK) — {args.as_of}", "",
         f"- mode: **{mode}** · rules-only (no LLM, no T2 hint) · events: {n}",
         f"- **core PASS (amount/record/pay): {cp}/{n}** · 5-field all PASS (incl announcement/ex): {ap_}/{n} · v2 lifecycle+currency PASS: {v2p}/{n}",
         f"- allowed tiers: {', '.join(tiers)}; tiers actually used: {sorted({t for r in rows for t in r['tiers_used']})}", "",
         "| Event | Market | Core | 5-field | v2 | Amount | Ex | Record | Pay | Currency | Approval | Status | Tiers | Missing |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        g, s = r["got"], r["score"]
        def mark(k):
            return "✅" if s["fields"].get(k, {}).get("ok") or s["v2_fields"].get(k, {}).get("ok") else "❌"
        L.append(f"| {r['event_id']} | {r['market_id']} | {'PASS' if s['core_pass'] else 'FAIL'} | {'PASS' if s['all_pass'] else 'FAIL'} | "
                 f"{'PASS' if s['v2_pass'] else 'FAIL'} | {g.get('amount_per_share')} {g.get('currency','')} {mark('amount_per_share')} | {g.get('ex_date')} {mark('ex_date')} | "
                 f"{g.get('record_date')} {mark('record_date')} | {g.get('payment_date')} {mark('payment_date')} | {g.get('currency')} {mark('currency')} | "
                 f"{g.get('approval_required')}{'/'+str(g.get('approval_date')) if g.get('approval_date') else ''} {mark('approval_required')} | {g.get('event_status')} {mark('event_status')} | "
                 f"{','.join(r['tiers_used'])} | {','.join(s['missing']+s['missing_v2']) or '-'} |")
    fields = ["announcement_date", "amount_per_share", "record_date", "payment_date", "ex_date", *V2_FIELDS]
    L += ["", "## Per-field accuracy", "", "| Field | Pass |", "|---|---|"]
    for k in fields:
        ok = sum(1 for r in rows if (r["score"]["fields"].get(k) or r["score"]["v2_fields"].get(k) or {}).get("ok"))
        tot = sum(1 for r in rows if k in r["score"]["fields"] or k in r["score"]["v2_fields"])
        if tot:
            L.append(f"| {k} | {ok}/{tot} |")
    L += ["", "## Per-event evidence & notes", ""]
    for r in rows:
        L.append(f"### {r['event_id']} ({r['ric']}, anchor {r['anchor']})")
        for e in r["evidence"]:
            L.append(f"- **{e.get('tier')}** · {e.get('label','')} · {e.get('url')}")
            if e.get("quote"):
                L.append(f"  > {e['quote'][:500]}")
        for note in r["notes"]:
            L.append(f"- note: {note}")
        if r["error"]:
            L.append(f"- ERROR: {r['error']}")
        L.append("")
    Path(args.report).write_text("\n".join(L) + "\n")
    # summary JSON
    summary = {"mode": mode, "as_of": args.as_of, "n": n, "core_pass": cp, "all_pass": ap_, "v2_pass": v2p,
               "tiers_allowed": tiers, "tiers_used_counts": {t: sum(1 for r in rows if t in r["tiers_used"]) for t in ALLOWED_TIERS},
               "avg_duration_s": round(sum(r["metrics"]["duration_s"] for r in rows) / n, 1) if n else 0,
               "events": [{"event_id": r["event_id"], "ric": r["ric"], "core_pass": r["score"]["core_pass"],
                           "all_pass": r["score"]["all_pass"], "v2_pass": r["score"]["v2_pass"],
                           "missing": r["score"]["missing"], "missing_v2": r["score"]["missing_v2"],
                           "tiers_used": r["tiers_used"], "ok": r["ok"], "error": r["error"]} for r in rows]}
    Path(str(out).replace(".jsonl", "-summary.json")).write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n")
    print(f"core={cp}/{n} all={ap_}/{n} v2={v2p}/{n} | wrote {out} {args.report}")


if __name__ == "__main__":
    main()
