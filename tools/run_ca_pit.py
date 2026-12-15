#!/usr/bin/env python3
"""Point-in-time unified CA runner.

Task input is ONLY ticker + announcement date (same contract as the dividend
benchmark): the event family is inferred from the documents found in the
point-in-time window [announcement - back_days, announcement + forward_days],
then rule extraction runs and the LLM verifies globally (4.1-mini default,
6.1-sol escalation on key date/amount conflicts).

No GT family or answer-side anchor is passed to extraction.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tools.run_other_ca as base  # noqa: E402
import tools.run_ca_agent as R  # noqa: E402
from d2d.sources import ca_extract  # noqa: E402
from d2d.ai import task_profiles  # noqa: E402

OVERLAY_PATH = ROOT / "data/gt-announcement-overlay.json"


def task_anchor(ev: dict, overlay: dict):
    anchor, key, leaked = base.benchmark_anchor(ev)
    if not leaked and anchor:
        return anchor, key, "gt_announcement"
    entry = overlay.get(ev["id"]) or {}
    if entry.get("announcement_date"):
        return entry["announcement_date"], "announcement_date", "overlay"
    return None, None, "missing"


EVENT_FORMS = {"8-K", "8-K/A", "425", "425/A", "S-4", "S-4/A", "10-12B", "10-12B/A", "DEFA14A"}
MERGER_KW = re.compile(r"merger agreement|acquisition of|to acquire|acquire .{0,60} for|tender offer|definitive agreement", re.I)


def _signals(docs: list[dict], anchor: str, ticker: str, titles: dict):
    split, merger, spin = {}, {}, {}
    split_kw = merger_kw = spin_kw = 0
    for doc in docs:
        text = doc["text"]
        if ca_extract.SPLIT_RX.search(text):
            split_kw += 1
        if MERGER_KW.search(text):
            merger_kw += 1
        if ca_extract.SPIN_RX.search(text):
            spin_kw += 1
        for k, v in ca_extract.split_fields(text, anchor).items():
            split.setdefault(k, v)
        for k, v in ca_extract.merger_fields(text, anchor).items():
            merger.setdefault(k, v)
        sub = ca_extract.spin_fields(text)
        sub.setdefault("parent_ticker", ticker.upper())
        for ex in sub.get("tickers") or []:
            if ex != ticker.upper():
                sub["child_ticker"] = ex
                break
        if not sub.get("child_ticker"):
            for name in sub.get("children") or [sub.get("child_name")]:
                child = base.ticker_for_name(name, titles)
                if child and child != ticker.upper():
                    sub["child_ticker"] = child
                    break
        for k, v in sub.items():
            if k in ("child_name", "children", "tickers"):
                continue
            spin.setdefault(k, v)
    scores = {
        "STOCK_SPLIT": (5 if split.get("new_per_old") else 0)
        + (2 if split.get("effective_date") or split.get("legal_effective_date") or split.get("market_effective_date") else 0)
        + (1 if split.get("record_date") else 0) + min(split_kw, 2),
        "MERGER": (4 if merger.get("target") and merger.get("cash_consideration")
                   else (2 if merger.get("target") or merger.get("cash_consideration") else 0))
        + (1 if merger.get("completion_date") else 0) + min(merger_kw, 2),
        "SPIN_OFF": (4 if spin.get("parent_ticker") and (spin.get("child_ticker") or spin.get("child_name"))
                     else (2 if spin.get("child_ticker") or spin.get("child_name") else 0))
        + (1 if spin.get("completion_date") else 0) + min(spin_kw, 2),
    }
    return split, merger, spin, scores


def infer_family(docs: list[dict], anchor: str, ticker: str, titles: dict):
    event_docs = [d for d in docs if d.get("form") in EVENT_FORMS] or docs
    split, merger, spin, scores = _signals(event_docs, anchor, ticker, titles)
    if max(scores.values()) < 3:
        split2, merger2, spin2, scores2 = _signals(docs, anchor, ticker, titles)
        if max(scores2.values()) > max(scores.values()):
            split, merger, spin, scores = split2, merger2, spin2, scores2
    family = max(scores, key=scores.get)
    if scores[family] < 3:
        return "OTHER_CORPORATE_ACTION", {}, scores
    fields = {"STOCK_SPLIT": split, "MERGER": merger, "SPIN_OFF": spin}[family]
    fields = {k: v for k, v in fields.items() if v not in (None, "")}
    return family, fields, scores


def evaluate_pit(ev: dict, fields: dict, family: str, anchor: str, forward_days: int) -> dict:
    hits, total, detail = base.evaluate(ev["family"], ev["dates"], ev["terms"], fields)
    anchor_day = base.dt.date.fromisoformat(anchor)
    knowable_total = knowable_hits = 0
    future_fields = []
    for field, item in detail.items():
        gt_value = str(item.get("gt", ""))
        if field.endswith("_date") and re.fullmatch(r"\d{4}-\d{2}-\d{2}", gt_value):
            if base.dt.date.fromisoformat(gt_value) > anchor_day + base.dt.timedelta(days=forward_days):
                future_fields.append(field)
                continue
        knowable_total += 1
        knowable_hits += 1 if item.get("ok") else 0
    family_ok = family == ev["family"]
    return {
        "family_ok": family_ok,
        "full_pass": bool(family_ok and total and hits == total),
        "pit_pass": bool(family_ok and total > 0 and knowable_hits == knowable_total),
        "hits": hits, "total": total,
        "knowable_hits": knowable_hits, "knowable_total": knowable_total,
        "missing": [f for f, v in detail.items() if not v.get("ok")],
        "future_fields": future_fields,
    }


def process(ev: dict, cmap: dict, titles: dict, overlay: dict, args) -> dict | None:
    ticker = ev["security_id"].split(":")[1].upper()
    anchor, anchor_key, anchor_source = task_anchor(ev, overlay)
    if not anchor:
        return {"event": ev["id"], "ticker": ticker, "skipped": "no_task_announcement_date"}
    started = time.monotonic()
    base.reset_stats()
    ann = base.dt.date.fromisoformat(anchor)
    docs = base.documents_for(cmap[ticker], ann - base.dt.timedelta(days=args.back_days),
                              ann + base.dt.timedelta(days=args.forward_days), anchor=ann,
                              max_filings=args.max_filings, max_docs=args.max_docs)
    family, rule_fields, scores = infer_family(docs, anchor, ticker, titles)
    got = dict(rule_fields)
    rule_keys = set(got.keys())
    rule_snapshot = dict(got)
    rule_evidence = R._build_evidence(got, docs, {}, set(got.keys()))
    models_used, models_usage, escalation_reason = [], [], []
    llm_quotes, verdicts = {}, {}
    llm_skipped = True
    confirmed, corrections, verdict_log = [], [], {}
    if args.llm and not args.rules_only:
        primary = R._worker_client(args.verify_model)
        if primary:
            profile = R.PROFILE[family]
            if family == "MERGER":
                keys = ("acquire", "acquisition", "merger", "consideration", "per share",
                        "tender", "closing", "completed", "purchase price", "transaction")
                docs = sorted(docs, key=lambda d: (abs((base.dt.date.fromisoformat(d["filed"]) - ann).days),
                                                   -sum(d["text"].lower().count(k) for k in keys)))
            ctx = {"id": ev["id"], "family": family, "ticker": ticker, "anchor": anchor}
            schema_fields = set(task_profiles.fields_for(profile))
            fields, llm_quotes, verdicts, usage = R.llm_verify(primary, profile, ctx, docs, rule_snapshot, rule_evidence)
            models_used.append(usage.get("model") or args.verify_model)
            models_usage.append({k: v for k, v in usage.items() if k != "raw_head"})
            llm_skipped = False
            key_fields = {"announcement_date", "record_date", "effective_date", "legal_effective_date",
                          "market_effective_date", "completion_date", "cash_consideration", "new_per_old"}
            for k, v in (fields or {}).items():
                if k not in key_fields or v in (None, ""):
                    continue
                old = rule_snapshot.get(k)
                status = str(((verdicts or {}).get(k) or {}).get("status") or "").strip().lower()
                if old not in (None, "") and not R._same_value(k, old, v):
                    escalation_reason.append(f"{k}: rule {old!r} -> {v!r}")
                elif status == "unsupported":
                    escalation_reason.append(f"{k}: unsupported")
            if not fields and rule_snapshot:
                escalation_reason.append("primary returned no fields")
            if args.escalate and escalation_reason and args.escalate_model != (getattr(primary, "model_id", "") or ""):
                esc = R._worker_client(args.escalate_model)
                if esc:
                    f2, q2, v2, u2 = R.llm_verify(esc, profile, ctx, docs, rule_snapshot, rule_evidence)
                    if f2 or v2:
                        fields, llm_quotes, verdicts = f2, q2, v2
                        models_used.append(u2.get("model") or args.escalate_model)
                        models_usage.append({k: v for k, v in u2.items() if k != "raw_head"})
            for k, v in (fields or {}).items():
                if k not in schema_fields or k == "ticker" or v in (None, ""):
                    continue
                old = got.get(k)
                verdict = (verdicts or {}).get(k) or {}
                status = str(verdict.get("status") or "").strip().lower()
                quote = verdict.get("quote") or (llm_quotes or {}).get(k) or ""
                if old in (None, ""):
                    got[k] = v
                    rule_keys.discard(k)
                    corrections.append({"field": k, "rule": None, "llm": v, "status": "added"})
                    continue
                if R._same_value(k, old, v):
                    confirmed.append(k)
                    verdict_log[k] = "confirmed"
                    continue
                if status == "unsupported":
                    verdict_log[k] = "unsupported"
                    continue
                if quote and R._role_quote_ok(k, quote):
                    got[k] = v
                    rule_keys.discard(k)
                    corrections.append({"field": k, "rule": old, "llm": v, "status": "corrected"})
                    verdict_log[k] = "corrected"
                elif quote:
                    verdict_log[k] = "override_blocked_role_mismatch"
                else:
                    verdict_log[k] = "difference_without_quote_kept_rule"
    stats = base.get_stats()
    evidence = R._build_evidence(got, docs, llm_quotes, rule_keys)
    score = evaluate_pit(ev, got, family, anchor, args.forward_days)
    return {
        "event": ev["id"], "ticker": ticker,
        "family_gt": ev["family"], "family_detected": family, "family_scores": scores,
        "task_anchor": anchor, "anchor_source": anchor_source,
        "fields": got, "evidence": evidence,
        "verification": {"model_used": "+".join(models_used) if models_used else "rules-only",
                         "escalated": len(models_used) > 1, "escalation_reason": escalation_reason,
                         "models": models_usage, "confirmed": sorted(confirmed),
                         "corrections": corrections, "verdicts": verdict_log},
        "metrics": {"duration_s": round(time.monotonic() - started, 2), "documents": len(docs),
                    "requests": stats.get("requests", 0), "bytes": stats.get("bytes", 0),
                    "model_calls": sum(u["calls"] for u in models_usage),
                    "input_tokens": sum(u["input_tokens"] for u in models_usage),
                    "output_tokens": sum(u["output_tokens"] for u in models_usage),
                    "cost_usd": round(sum(u["cost_usd"] for u in models_usage), 6),
                    "model_used": "+".join(models_used) if models_used else "rules-only"},
        "score": score,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--llm", action="store_true", default=True)
    ap.add_argument("--rules-only", action="store_true")
    ap.add_argument("--verify-model", default=R.VERIFY_MODEL_DEFAULT)
    ap.add_argument("--escalate-model", default=R.ESCALATE_MODEL_DEFAULT)
    ap.add_argument("--no-escalate", dest="escalate", action="store_false", default=True)
    ap.add_argument("--back-days", type=int, default=14)
    ap.add_argument("--forward-days", type=int, default=60)
    ap.add_argument("--max-filings", type=int, default=8)
    ap.add_argument("--max-docs", type=int, default=8)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    events = [e for e in base.load_events(ROOT / "data/ground-truth.sqlite") if e["family"] != "CASH_DIVIDEND"]
    if args.only:
        events = [e for e in events if e["id"] == args.only]
    overlay = json.loads(OVERLAY_PATH.read_text()) if OVERLAY_PATH.exists() else {}
    cmap = base.cik_map()
    titles = base.title_map()
    results = [None] * len(events)
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = {pool.submit(process, ev, cmap, titles, overlay, args): i for i, ev in enumerate(events)}
        for fut, i in futs.items():
            results[i] = fut.result()
    rows = [r for r in results if r]
    lines = [json.dumps(r, ensure_ascii=False) for r in rows]
    text = "\n".join(lines) + "\n"
    if args.out:
        Path(args.out).write_text(text)
    else:
        print(text, end="")
    ran = [r for r in rows if "fields" in r]
    fam_ok = sum(1 for r in ran if r["score"]["family_ok"])
    full = sum(1 for r in ran if r["score"]["full_pass"])
    pit = sum(1 for r in ran if r["score"]["pit_pass"])
    print(f"events={len(ran)} skipped={len(rows)-len(ran)} | family_ok={fam_ok}/{len(ran)} | full_pass={full}/{len(ran)} | pit_pass={pit}/{len(ran)}", file=sys.stderr)


if __name__ == "__main__":
    main()
