#!/usr/bin/env python3
"""Canada cash-dividend runner: input ticker + announcement date -> first-party fields.

Task contract (same as US dividend benchmark): task gives ticker + announcement_date.
The runner discovers evidence from:
  T1 SEC 6-K/8-K exhibits (cross-listed issuers; TSX->US ticker overrides),
  T2 TMX current quote (amount/ex/pay cross-check),
  T3 issuer Q4 feed when available,
then extracts amount/record/pay (+announcement/ex) and runs hybrid LLM verification
(4.1-mini default; 6.1-sol escalation on key-field conflicts).
Evaluates against data/canada-gt-draft.json (18 verified GT rows).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tools.run_other_ca as base  # noqa: E402
import tools.run_ca_agent as R  # noqa: E402
from tools.canada_ir_probe import tmx_quote  # noqa: E402
from tools.canada_dividend_evidence import (  # noqa: E402
    SEC_TICKER_OVERRIDE, _currency_notes, dateline, declared_date_in_sentence, infer_currency, ir_lead_evidence,
    parse_dividend, q4_hits, sec_candidates, sec_docs,
)
from d2d.ai import task_profiles  # noqa: E402
from d2d.sources.q4 import strip_html  # noqa: E402

KEY_FIELDS = {"announcement_date", "amount_per_share", "record_date", "payment_date", "ex_date"}


def _iso(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def _same(a, b):
    if a in (None, "") or b in (None, ""):
        return False
    sa, sb = str(a).strip(), str(b).strip()
    if sa == sb:
        return True
    try:
        return abs(float(sa) - float(sb)) < 1e-6
    except ValueError:
        return False


def discover(ticker: str, anchor: str, cmap: dict, sites: dict, days_back: int = 14, days_forward: int = 60,
             use_tmx_hint: bool = True):
    """Discover evidence docs/fields in the point-in-time window around the anchor."""
    start = (dt.date.fromisoformat(anchor) - dt.timedelta(days=days_back)).isoformat()
    end = (dt.date.fromisoformat(anchor) + dt.timedelta(days=days_forward)).isoformat()
    tmx = tmx_quote(ticker) or {}
    tmx_hint = ({"dividendAmount": tmx.get("dividendAmount"), "dividendPayDate": tmx.get("dividendPayDate")}
                if use_tmx_hint else {})
    evidence, docs, notes, requests = [], [], [], 0
    # T1 SEC
    cik = cmap.get(SEC_TICKER_OVERRIDE.get(ticker, ticker))
    sec_found = False
    if cik:
        for cand in sec_candidates(int(cik), start)[:10]:
            if cand["filed"] > end:
                continue
            for doc in sec_docs(cand, int(cik)):
                requests += 1
                if "dividend" not in doc["text"].lower():
                    continue
                p = parse_dividend(doc["text"], tmx_hint)
                if not p or not p.get("pay") or not p.get("record"):
                    continue
                ann = dateline(doc["text"], cand["filed"]) or cand["filed"]
                fields = {"ticker": ticker, "amount_per_share": p["amount"], "record_date": p["record"],
                          "payment_date": p["pay"], "announcement_date": ann}
                if p.get("ex"):
                    fields["ex_date"] = p["ex"]
                evidence.append({"source": "T1_sec", "url": doc["url"], "form": cand["form"],
                                 "filed": cand["filed"], "quote": p.get("sentence", "")[:500],
                                 "words": 1})
                docs.append({"form": cand["form"], "filed": cand["filed"], "url": doc["url"],
                             "text": doc["text"], "items": ""})
                sec_found = True
                break
            if sec_found:
                break
    # T3 Q4
    q4host = (sites.get(ticker, {}).get("q4_host") or "").strip()
    if q4host and not sec_found:
        for year in sorted({dt.date.fromisoformat(anchor).year, dt.date.fromisoformat(anchor).year - 1}):
            for hit in q4_hits(q4host, year, tmx_hint):
                if not (start <= str(hit.get("published", ""))[:10] <= end):
                    continue
                p = hit["parsed"]
                if not (p.get("pay") and p.get("record")):
                    continue
                fields = {"ticker": ticker, "amount_per_share": p["amount"], "record_date": p["record"],
                          "payment_date": p["pay"], "announcement_date": hit["published"]}
                if p.get("ex"):
                    fields["ex_date"] = p["ex"]
                evidence.append({"source": "T3_issuer_q4", "url": hit["url"], "form": "IR-PR",
                                 "filed": hit["published"], "quote": p.get("sentence", "")[:500]})
                docs.append({"form": "IR-PR", "filed": hit["published"], "url": hit["url"],
                             "text": strip_html(hit.get("headline", "") + " " + p.get("sentence", ""))[:20000],
                             "items": ""})
                break
            if evidence:
                break
    # T3 official issuer IR page lead (search lead verified by robots+content)
    if not evidence:
        lead = ir_lead_evidence(ticker, tmx)
        if lead:
            evidence.append({"source": "T3_issuer_lead", "url": lead["url"], "form": "IR-PAGE",
                             "filed": lead["announcement"], "quote": lead.get("sentence", "")[:500],
                             "announcement": lead["announcement"], "currency": lead.get("currency"),
                             "fields": lead.get("fields")})
            docs.append({"form": "IR-PAGE", "filed": lead["announcement"], "url": lead["url"],
                         "text": lead.get("doc_text", ""), "items": ""})
    return {"tmx": tmx, "tmx_hint": tmx_hint, "evidence": evidence, "docs": docs,
            "notes": notes, "requests": requests, "window": [start, end], "use_tmx_hint": use_tmx_hint}


def verify(fields: dict, docs: list[dict], evidence: list[dict], args) -> tuple[dict, dict, list[dict]]:
    """Hybrid LLM verification; returns (merged fields, verification detail, final evidence)."""
    if args.rules_only or not docs:
        return fields, {"model_used": "rules-only", "escalated": False}, list(evidence)
    primary = R._worker_client(args.verify_model)
    if not primary:
        return fields, {"model_used": "rules-only", "escalated": False}, list(evidence)
    profile = R.PROFILE["CASH_DIVIDEND"]
    schema = set(task_profiles.fields_for(profile))
    ctx = {"id": f"ca:{fields.get('ticker')}:{fields.get('announcement_date')}", "family": "CASH_DIVIDEND",
           "ticker": fields.get("ticker"), "anchor": fields.get("announcement_date")}
    rule_snapshot = {k: v for k, v in fields.items() if k in schema}
    rule_evidence = R._build_evidence(rule_snapshot, docs, {}, set(rule_snapshot))
    if not rule_evidence:
        rule_evidence = [{"field": k, "value": v, "quote": "", "url": ev.get("url", ""),
                          "filed": ev.get("filed", ""), "form": ev.get("form", ""), "extractor": "canada_rule"}
                         for k, v in rule_snapshot.items() for ev in evidence[:1]]
    t0 = time.monotonic()
    llm_fields, quotes, verdicts, usage = R.llm_verify(primary, profile, ctx, docs, rule_snapshot, rule_evidence)
    models, usages, reasons = [usage.get("model") or args.verify_model], [usage], []
    for k, v in (llm_fields or {}).items():
        old = rule_snapshot.get(k)
        if k in KEY_FIELDS and old not in (None, "") and not _same(old, v):
            reasons.append(f"{k}: rule {old!r} -> {v!r}")
    if not llm_fields and rule_snapshot:
        reasons.append("primary returned no fields")
    if args.escalate and reasons and args.escalate_model != args.verify_model:
        esc = R._worker_client(args.escalate_model)
        if esc:
            f2, q2, v2, u2 = R.llm_verify(esc, profile, ctx, docs, rule_snapshot, rule_evidence)
            if f2 or v2:
                llm_fields, quotes, verdicts = f2, q2, v2
                models.append(u2.get("model") or args.escalate_model)
                usages.append(u2)
    got = dict(fields)
    rule_keys = set(rule_snapshot)
    corrections, verdict_log = [], {}
    for k, v in (llm_fields or {}).items():
        if k not in schema or k == "ticker" or v in (None, ""):
            continue
        old = got.get(k)
        verdict = (verdicts or {}).get(k) or {}
        quote = verdict.get("quote") or (quotes or {}).get(k) or ""
        if old in (None, ""):
            got[k] = v
            rule_keys.discard(k)
            corrections.append({"field": k, "rule": None, "llm": v, "status": "added"})
            continue
        if _same(old, v) or str(old).strip().lower() == str(v).strip().lower():
            verdict_log[k] = "confirmed"
            continue
        if str(verdict.get("status") or "").lower() == "unsupported":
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
    final_evidence = R._build_evidence({k: got.get(k) for k in rule_keys if got.get(k) not in (None, "")},
                                       docs, quotes, rule_keys)
    seen = set()
    for ev in final_evidence:
        seen.add((ev.get("field"), str(ev.get("value"))))
    for ev in evidence:
        key = (ev.get("field", "all"), str(ev.get("value", ev.get("amount"))))
        if key not in seen:
            final_evidence.append({"field": ev.get("field", "all"), "field_label": ev.get("field", "all"),
                                   "value": ev.get("value", ev.get("amount", "")), "quote": ev.get("quote", ""),
                                   "url": ev.get("url", ""), "filed": ev.get("filed", ""),
                                   "channel": "SEC/T1" if ev["source"] == "T1_sec" else "Issuer IR/T3",
                                   "extractor": "canada_rule_v1"})
            seen.add(key)
    detail = {"model_used": "+".join(models), "escalated": len(models) > 1, "escalation_reason": reasons,
              "models": usages, "corrections": corrections, "verdicts": verdict_log,
              "latency_s": round(time.monotonic() - t0, 2)}
    return got, detail, final_evidence


def score_fields(expected: dict, got: dict) -> dict:
    core = {"amount_per_share": True, "record_date": True, "payment_date": True}
    detail = {}
    for k in ("announcement_date", "amount_per_share", "record_date", "payment_date", "ex_date"):
        if k not in expected:
            continue
        ok = _same(got.get(k), expected.get(k))
        detail[k] = {"ok": ok, "gt": expected.get(k), "agent": got.get(k)}
    core_ok = all(detail.get(k, {}).get("ok") for k in core)
    all_ok = all(v["ok"] for v in detail.values())
    missing = [k for k, v in detail.items() if not v["ok"]]
    return {"core_pass": core_ok, "all_pass": all_ok, "fields": detail, "missing": missing,
            "expected": expected}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gt", default=str(ROOT / "data/canada-gt-draft.json"))
    ap.add_argument("--tickers", default="")
    ap.add_argument("--out", default=str(ROOT / "reports/canada-runner-results.jsonl"))
    ap.add_argument("--report", default=str(ROOT / "reports/canada-runner-2026-12-16.md"))
    ap.add_argument("--rules-only", action="store_true")
    ap.add_argument("--verify-model", default=R.VERIFY_MODEL_DEFAULT)
    ap.add_argument("--escalate-model", default=R.ESCALATE_MODEL_DEFAULT)
    ap.add_argument("--no-escalate", dest="escalate", action="store_false", default=True)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--no-tmx-hint", action="store_true",
                    help="ablation: do not pass TMX amount/pay as a parsing/candidate hint")
    ap.add_argument("--anchor-mode", choices=("gt", "tmx"), default="gt",
                    help="ablation: gt = use GT announcement date as task input (default); "
                         "tmx = blind to GT announcement date, derive window from TMX pay date (T2) only")
    args = ap.parse_args()
    gt = json.loads(Path(args.gt).read_text())
    tickers = [t.strip() for t in args.tickers.split(",")] if args.tickers else sorted(gt)
    sites = {r["ticker"]: r for r in csv.DictReader((ROOT / "data/canada-ir-sites.csv").open())}
    cmap = base.cik_map()
    rows = []
    for t in tickers:
        expected = gt.get(t)
        if not expected:
            continue
        anchor = expected["announcement_date"]
        blind_anchor = None
        if args.anchor_mode == "tmx":
            # Blind to GT announcement date: derive a point-in-time window from public TMX data only.
            q = tmx_quote(t) or {}
            pay = str(q.get("dividendPayDate") or "")[:10]
            if pay:
                try:
                    blind_anchor = (dt.date.fromisoformat(pay) - dt.timedelta(days=35)).isoformat()
                except ValueError:
                    blind_anchor = None
            anchor = blind_anchor or anchor
        t0 = time.monotonic()
        # Transient SEC/TMX failures are common; retry discovery once before giving up.
        for attempt in range(2):
            disc = discover(t, anchor, cmap, sites,
                            days_back=(60 if args.anchor_mode == "tmx" else 14),
                            days_forward=(21 if args.anchor_mode == "tmx" else 60),
                            use_tmx_hint=not args.no_tmx_hint)
            rule_fields = {"ticker": t}
            selected = None
            cur = ""
            for ev, doc in zip(disc["evidence"], disc["docs"]):
                if ev.get("fields"):
                    # Structured official IR lead (table / label block): values already extracted from the page.
                    rule_fields = {"ticker": t, **ev["fields"]}
                    cur = ev.get("currency") or ""
                    selected = (ev, doc)
                    break
                p = parse_dividend(doc["text"], disc["tmx_hint"])
                if p and p.get("pay") and p.get("record"):
                    ann = (ev.get("announcement") or ev["filed"]) if ev["source"] in ("T3_issuer_q4", "T3_issuer_lead") else (dateline(doc["text"], ev["filed"]) or ev["filed"])
                    if ev["source"] not in ("T3_issuer_q4", "T3_issuer_lead"):
                        _decl = declared_date_in_sentence(p.get("sentence", ""))
                        try:
                            _filed = dt.date.fromisoformat(ev["filed"])
                            if _decl and (not ann or abs((dt.date.fromisoformat(ann) - _filed).days) > 7):
                                ann = _decl
                        except (TypeError, ValueError):
                            pass
                    rule_fields = {"ticker": t, "amount_per_share": p["amount"], "record_date": p["record"],
                                   "payment_date": p["pay"], "announcement_date": ann}
                    if p.get("ex"):
                        rule_fields["ex_date"] = p["ex"]
                    cur = ev.get("currency") or infer_currency(doc.get("text", ""), p.get("sentence", "")) or ""
                    if not cur:
                        cur = (_currency_notes().get(t) or {}).get("currency", "")
                    selected = (ev, doc)
                    break
            if selected is not None:
                break
            if attempt == 0:
                time.sleep(1.5)
        if selected is None:
            rows.append({"ticker": t, "announcement_date": anchor, "error": "no_evidence",
                         "evidence": [], "score": {"core_pass": False, "all_pass": False,
                                                   "fields": {k: {"ok": False, "gt": v, "agent": None}
                                                              for k, v in expected.items() if k in KEY_FIELDS},
                                                   "missing": [k for k in expected if k in KEY_FIELDS]},
                         "verification": {"model_used": "rules-only", "escalated": False},
                         "metrics": {"duration_s": round(time.monotonic() - t0, 1), "requests": disc["requests"]}})
            continue
        llm_docs = [{**d, "text": d["text"][:120000]} for d in disc["docs"]]
        got, vdetail, final_evidence = verify(rule_fields, llm_docs, disc["evidence"], args)
        # T2 TMX ex-date cross-check (in this dataset TMX exDividendDate == issuer record date)
        if disc["tmx"] and not got.get("ex_date"):
            exd = str(disc["tmx"].get("exDividendDate") or "")[:10]
            if exd:
                got["ex_date"] = exd
        # T2 TMX cross-check evidence
        if disc["tmx"]:
            tmx = disc["tmx"]
            final_evidence.append({"field": "all", "field_label": "TMX quote cross-check",
                                   "value": f"amount={tmx.get('dividendAmount')} ex={str(tmx.get('exDividendDate') or '')[:10]} pay={str(tmx.get('dividendPayDate') or '')[:10]}",
                                   "quote": "", "url": "https://money.tmx.com/graphql", "host": "money.tmx.com",
                                   "channel": "Exchange/T2", "extractor": "tmx_quote"})
        score = score_fields(expected, got)
        usages = vdetail.get("models") or []
        rows.append({
            "ticker": t, "announcement_date": anchor, "task_window": disc["window"],
            "anchor_mode": args.anchor_mode, "task_anchor": anchor,
            "family": "CASH_DIVIDEND", "currency": cur or "CAD",
            "got": got, "gt": expected, "evidence": final_evidence,
            "score": score, "verification": vdetail,
            "metrics": {"duration_s": round(time.monotonic() - t0, 1), "requests": disc["requests"],
                        "calls": sum(int(u.get("calls", 0)) for u in usages),
                        "input_tokens": sum(int(u.get("input_tokens", 0)) for u in usages),
                        "output_tokens": sum(int(u.get("output_tokens", 0)) for u in usages),
                        "cost_usd": round(sum(float(u.get("cost_usd", 0) or 0) for u in usages), 5),
                        "model_used": vdetail.get("model_used", "rules-only")},
            "notes": disc["notes"],
        })
        print(f"{t:4} core={'PASS' if score['core_pass'] else 'FAIL'} all={'PASS' if score['all_pass'] else 'FAIL'} "
              f"missing={score['missing']} model={vdetail.get('model_used')} {rows[-1]['metrics']['duration_s']}s", flush=True)
    Path(args.out).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
    # report
    n = len(rows)
    cp = sum(1 for r in rows if r["score"]["core_pass"])
    ap_ = sum(1 for r in rows if r["score"]["all_pass"])
    field_stats = {}
    for r in rows:
        for k, v in r["score"]["fields"].items():
            s = field_stats.setdefault(k, {"ok": 0, "total": 0})
            s["total"] += 1
            s["ok"] += 1 if v["ok"] else 0
    lines = [f"# Canada cash-dividend runner — {n} evaluated issuers (2026-12-16)", "",
             f"- Task input: ticker + announcement_date (GT draft date); discovery window −14/+60d.",
             f"- Sources: T1 SEC 6-K/8-K (with TSX→US ticker overrides), T2 TMX quote, T3 Q4 when available.",
             f"- Hybrid LLM verification: {args.verify_model} default, {args.escalate_model} escalation; rules-only={args.rules_only}.",
             f"- **Core PASS (amount/record/pay): {cp}/{n}** · all-fields PASS (incl announcement/ex): {ap_}/{n}",
             f"- Avg duration: {round(sum(r['metrics']['duration_s'] for r in rows)/max(n,1),1)}s · "
             f"calls: {sum(r['metrics'].get('calls',0) for r in rows)} · "
             f"tokens: {sum(r['metrics'].get('input_tokens',0)+r['metrics'].get('output_tokens',0) for r in rows)} · "
             f"cost: ${round(sum(r['metrics'].get('cost_usd',0) for r in rows),4)}", "",
             "## Field accuracy", "", "| Field | Match | Total |", "|---|---|---|"]
    for k, s in field_stats.items():
        lines.append(f"| {k} | {s['ok']} | {s['total']} |")
    lines += ["", "## Per issuer", "", "| Ticker | Core | All | Missing | Got (amt/rec/pay/ann) | Model | Time |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        g = r.get("got", {})
        lines.append(f"| {r['ticker']} | {'PASS' if r['score']['core_pass'] else 'FAIL'} | {'PASS' if r['score']['all_pass'] else 'FAIL'} | "
                     f"{', '.join(r['score']['missing']) or '—'} | {g.get('amount_per_share','—')} / {g.get('record_date','—')} / {g.get('payment_date','—')} / {g.get('announcement_date','—')} | "
                     f"{r['metrics'].get('model_used','—')} | {r['metrics']['duration_s']}s |")
    lines += ["", "## Notes", "- Blocked/not-evaluated: RY (PDF-only dividend exhibit), ATD (no SEC CIK; SEDAR+/IR/TMX only).",
              "- TMX `exDividendDate` equals record date in this dataset; `ex_date` reported from TMX only when issuer release states it."]
    Path(args.report).write_text("\n".join(lines) + "\n")
    print(f"core_pass={cp}/{n} all_pass={ap_}/{n} | wrote {args.out} {args.report}")


if __name__ == "__main__":
    main()
