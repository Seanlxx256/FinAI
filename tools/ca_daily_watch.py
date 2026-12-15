#!/usr/bin/env python3
"""Daily CA event discovery: input ticker + as-of date only.

Agent discovers new corporate-action events itself (no announcement_date, no
family supplied):

  SEC new event filings (8-K/8-K/A/425/S-4/10-12B in [as-of-lookback, as-of])
  + issuer IR newsroom (auto/merged registry, Q4 feed releases in the window)
  -> classify family (dividend / split / merger / spin-off)
  -> group documents into one event, anchor = earliest disclosure date
  -> extract fields + evidence -> append to the evidence ledger
  -> emit event.created / field.updated changes + per-ticker checkpoints.

Ledger dedupe: an event of the same ticker+family within 10 days reuses the
existing event_key, so later filings attach instead of creating duplicates.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tools.run_other_ca as base  # noqa: E402
import tools.run_ca_pit as PIT  # noqa: E402
import tools.run_ca_agent as R  # noqa: E402
from d2d import ledger as L  # noqa: E402
from d2d.model import SourceType  # noqa: E402
from d2d.net import Fetcher, Recorder  # noqa: E402
from d2d.sources import ca_extract  # noqa: E402
from d2d.sources.q4 import Q4Adapter, dividend_fields, strip_html  # noqa: E402
from d2d.ai import task_profiles  # noqa: E402

DIVIDEND_FIELDS = ("distribution_amount", "record_date", "payment_date", "ex_date")


def _date(s: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def classify_dividend_text(text: str, anchor: str) -> dict:
    """Strict dividend extraction: need amount + valid record/pay dates.

    Requiring the amount and chronological dates prevents a split/merger 8-K
    that merely mentions dividends from being misread as a dividend event.
    """
    fields = dividend_fields(text or "")
    ann = _date(anchor)
    amount = fields.get("distribution_amount")
    record = _date(fields.get("record_date", ""))
    pay = _date(fields.get("pay_date", ""))
    if not (amount and ann and record and pay):
        return {}
    if record < ann or pay <= record:
        return {}
    return {"distribution_amount": amount, "record_date": fields["record_date"],
            "payment_date": fields["pay_date"], "announcement_date": anchor}


def classify_doc(doc: dict, ticker: str, titles: dict) -> tuple[str, dict] | None:
    """Return (family, fields) for a candidate SEC document, or None if not CA."""
    anchor = doc.get("filed", "")
    text = doc.get("text") or ""
    items = doc.get("items") or ""
    # Pure completion 8-K 2.01 updates existing events; do not create a new announcement event.
    if "2.01" in items and not any(code in items for code in ("1.01", "8.01", "2.02")):
        return None
    # Non-dividend families first: split/merger/spin signatures are specific;
    # a dividend mention inside a split 8-K must not hijack classification.
    family, all_fields, _scores, _hints, _kw = PIT.detect_rule_family([doc], anchor, ticker, titles)
    if family != "OTHER_CORPORATE_ACTION":
        return family, dict(all_fields.get(family, {}))
    div = classify_dividend_text(text, anchor)
    if div:
        return "CASH_DIVIDEND", div
    return None


def classify_release(release, ticker: str, titles: dict) -> tuple[str, dict] | None:
    published = release.published
    text = strip_html(release.body or "")
    body = release.body or ""
    low = text.lower()
    doc = {"form": "IR-PR", "filed": published, "url": release.url, "text": text, "items": ""}
    # Specific non-dividend signatures first (split ratio / merger target / spin).
    family, all_fields, _scores, _hints, _kw = PIT.detect_rule_family([doc], published, ticker, titles)
    if family != "OTHER_CORPORATE_ACTION":
        return family, {**dict(all_fields.get(family, {})), "announcement_date": published}
    if any(k in low for k in ("stock split", "share split", "split of", "forward split", "reverse split")):
        fields = ca_extract.split_fields(text, published)
        if fields.get("new_per_old"):
            return "STOCK_SPLIT", {**fields, "announcement_date": published}
    div = classify_dividend_text(body, published)
    if div:
        return "CASH_DIVIDEND", div
    return None


def group_candidates(items: list[dict], gap_days: int = 7) -> list[dict]:
    """Group per-ticker candidates of the same family with nearby dates into events."""
    by_family: dict[str, list[dict]] = {}
    for item in items:
        by_family.setdefault(item["family"], []).append(item)
    events = []
    for family, group in by_family.items():
        group.sort(key=lambda x: x["date"])
        current: list[dict] = []
        for item in group:
            if current and (_date(item["date"]) - _date(current[-1]["date"])).days > gap_days:
                events.append(_finish_cluster(family, current))
                current = []
            current.append(item)
        if current:
            events.append(_finish_cluster(family, current))
    return events


def _finish_cluster(family: str, cluster: list[dict]) -> dict:
    dates = sorted(x["date"] for x in cluster)
    return {"family": family, "anchor": dates[0], "candidates": cluster}


def _existing_event(conn, ticker: str, family: str, anchor: str, max_gap: int = 10) -> str | None:
    a = _date(anchor)
    for row in conn.execute("SELECT event_key, anchor_date FROM events WHERE ticker=? AND family=?", (ticker, family)):
        d = _date(row["anchor_date"])
        if d and a and abs((d - a).days) <= max_gap:
            return row["event_key"]
    return None


def _merge_fields(family: str, cluster: list[dict], anchor: str, ticker: str, titles: dict, docs_by_url: dict):
    fields: dict = {}
    evidence: list[dict] = []
    priority = {"issuer_q4": 0, "sec": 1}
    ordered = sorted(cluster, key=lambda c: priority.get(c["source"], 2))
    for cand in ordered:
        doc = cand["doc"]
        f = cand.get("fields") or {}
        if not f and family != "CASH_DIVIDEND":
            _, all_fields, *_ = PIT.detect_rule_family([doc], cand["date"], ticker, titles)
            f = dict(all_fields.get(family, {}))
        if family == "CASH_DIVIDEND":
            f.setdefault("announcement_date", cand["date"])
        for k, v in f.items():
            if v in (None, ""):
                continue
            if k not in fields:
                fields[k] = v
                quote = cand.get("quote") or doc.get("text", "")[:200]
                evidence.append({"field": k, "value": v, "quote": quote[:240],
                                 "url": doc["url"], "filed": doc.get("filed", cand["date"]),
                                 "form": doc.get("form", ""), "extractor": cand.get("extractor", "rule")})
    return fields, evidence


KEY_FIELDS = {"announcement_date", "record_date", "effective_date", "legal_effective_date",
              "market_effective_date", "completion_date", "cash_consideration", "new_per_old",
              "distribution_amount", "payment_date", "target", "parent_ticker"}


def llm_verify_cluster(family: str, ticker: str, anchor: str, docs: list[dict], got: dict,
                       evidence: list[dict], args) -> tuple[dict, list[dict], str, dict]:
    """Global LLM verification of rule fields, with guard + sol escalation (same policy as PIT)."""
    primary = R._worker_client(args.verify_model)
    if not primary or args.rules_only:
        return got, evidence, "rules-only", {"model_used": "rules-only"}
    profile = R.PROFILE[family]
    ctx = {"id": f"{ticker}|{anchor}", "family": family, "ticker": ticker, "anchor": anchor}
    schema_fields = set(task_profiles.fields_for(profile))
    rule_snapshot = dict(got)
    rule_evidence = list(evidence)
    fields, quotes, verdicts, usage = R.llm_verify(primary, profile, ctx, docs, rule_snapshot, rule_evidence)
    models, models_usage, escalation_reason = [usage.get("model") or args.verify_model], [usage], []
    confirmed, corrections, verdict_log = [], [], {}
    new_got = dict(got)
    rule_keys = set(rule_snapshot)
    key_fields = {"announcement_date", "record_date", "effective_date", "legal_effective_date",
                  "market_effective_date", "completion_date", "cash_consideration", "new_per_old",
                  "distribution_amount", "payment_date", "target", "parent_ticker"}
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
    if args.escalate and escalation_reason and args.escalate_model != args.verify_model:
        esc = R._worker_client(args.escalate_model)
        if esc:
            f2, q2, v2, u2 = R.llm_verify(esc, profile, ctx, docs, rule_snapshot, rule_evidence)
            if f2 or v2:
                fields, quotes, verdicts = f2, q2, v2
                models.append(u2.get("model") or args.escalate_model)
                models_usage.append(u2)
    for k, v in (fields or {}).items():
        if k not in schema_fields or k == "ticker" or v in (None, ""):
            continue
        old = new_got.get(k)
        verdict = (verdicts or {}).get(k) or {}
        status = str(verdict.get("status") or "").strip().lower()
        quote = verdict.get("quote") or (quotes or {}).get(k) or ""
        if old in (None, ""):
            new_got[k] = v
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
            new_got[k] = v
            rule_keys.discard(k)
            corrections.append({"field": k, "rule": old, "llm": v, "status": "corrected"})
            verdict_log[k] = "corrected"
        elif quote:
            verdict_log[k] = "override_blocked_role_mismatch"
        else:
            verdict_log[k] = "difference_without_quote_kept_rule"
    new_evidence = R._build_evidence(new_got, docs, quotes, rule_keys)
    detail = {"model_used": "+".join(models), "escalated": len(models) > 1,
              "escalation_reason": escalation_reason, "models": models_usage,
              "confirmed": sorted(confirmed), "corrections": corrections, "verdicts": verdict_log}
    return new_got, new_evidence, "+".join(models), detail


def process_completions(conn, ticker: str, completion_docs: list[dict], titles: dict, run_id: str,
                        out: dict, blob_dir: Path, docs_by_url_extra: dict | None = None) -> None:
    """Attach completion 8-K 2.01 filings to the existing announced event."""
    for doc in completion_docs:
        filed = doc.get("filed", "")
        family, _all, *_ = PIT.detect_rule_family([doc], filed, ticker, titles)
        if family == "OTHER_CORPORATE_ACTION":
            low = (doc.get("text") or "").lower()
            family = "SPIN_OFF" if any(k in low for k in ("spin-off", "spinoff", "separation", "distribution of")) else "MERGER"
        row = conn.execute("SELECT event_key, anchor_date FROM events WHERE ticker=? AND family=? AND anchor_date<=? "
                           "ORDER BY anchor_date DESC", (ticker, family, filed)).fetchone()
        if not row:
            out["notes"].append(f"completion_without_event:{family}:{filed}")
            continue
        a, f = _date(row["anchor_date"]), _date(filed)
        if not a or not f or (f - a).days > 1100:
            out["notes"].append(f"completion_too_far:{family}:{filed}")
            continue
        docs_by_url = L.save_documents(conn, blob_dir, [doc])
        fields = {"completion_date": filed}
        evidence = R._build_evidence(fields, [doc], {}, {"completion_date"})
        rec = L.record_event(conn, run_id, row["event_key"], ticker, family, row["anchor_date"], "discovered",
                             fields, evidence, docs_by_url=docs_by_url, model_used="rule", status="completed")
        out["events"].append({"event_key": row["event_key"], "family": family, "anchor": row["anchor_date"],
                              "fields": rec["fields"], "version": rec["version"], "changes": rec["changes"],
                              "documents": 1, "sources": ["sec_completion"], "completion_update": True})


def merge_seen(old, new, limit: int = 500) -> list:
    """Checkpoint URL watermarks: append-only, bounded (keeps the newest entries)."""
    return list(dict.fromkeys([*(old or []), *(new or [])]))[-limit:]


def build_digest(results: list[dict], run_id: str, as_of: dt.date, lookback: int, ledger: str) -> dict:
    """Daily digest payload: per-ticker events/changes, skipped watermarks, failures."""
    events = []
    changes = []
    for r in results:
        for e in r["events"]:
            events.append({"ticker": r["ticker"], **e})
            for c in e.get("changes") or []:
                changes.append({"ticker": r["ticker"], "event_key": e["event_key"], **c})
    payload = {
        "run_id": run_id,
        "as_of": str(as_of),
        "window": [str(as_of - dt.timedelta(days=lookback)), str(as_of)],
        "ledger": ledger,
        "tickers": len(results),
        "events": events,
        "changes": changes,
        "skipped": {"sec": sum((r.get("incremental") or {}).get("skipped_sec", 0) for r in results),
                    "q4": sum((r.get("incremental") or {}).get("skipped_q4", 0) for r in results)},
        "notes": [{"ticker": r["ticker"], "note": n} for r in results for n in r.get("notes", [])],
        "per_ticker": [{"ticker": r["ticker"], "events": [e["event_key"] for e in r["events"]],
                        "documents": r.get("documents", 0),
                        "incremental": r.get("incremental", {}),
                        "checkpoint": r.get("checkpoint", {}),
                        "notes": r.get("notes", [])} for r in results],
    }
    return payload


def digest_markdown(d: dict) -> str:
    lines = [f"# Daily CA watch digest — {d['as_of']}",
             "",
             f"- run: `{d['run_id']}`",
             f"- window: `{d['window'][0]} → {d['window'][1]}` (lookback)",
             f"- tickers: {d['tickers']} · events: {len(d['events'])} · changes: {len(d['changes'])} · "
             f"skipped seen docs (SEC/Q4): {d['skipped']['sec']}/{d['skipped']['q4']}",
             f"- ledger: `{d['ledger']}`",
             ""]
    if d["events"]:
        lines += ["## Events", "", "| Ticker | Event key | Family | Anchor | Fields | Changes | Sources |", "|---|---|---|---|---|---|---|"]
        for e in d["events"]:
            fields = ", ".join(f"{k}={v}" for k, v in (e.get("fields") or {}).items())
            chs = ", ".join(f"{c['change_type']}:{c.get('field','')}" for c in e.get("changes") or []) or "—"
            lines.append(f"| {e['ticker']} | {e['event_key']} | {e['family']} | {e['anchor']} | {fields[:160]} | {chs} | {','.join(e.get('sources') or [])} |")
        lines.append("")
    else:
        lines += ["## Events", "", "No new events in this window.", ""]
    notes = [n for n in d["notes"]]
    if notes:
        lines += ["## Notes / failures", ""] + [f"- {n['ticker']}: {n['note']}" for n in notes] + [""]
    lines += ["## Per-ticker checkpoint", "", "| Ticker | Docs | New events | Skipped SEC/Q4 | As-of | Notes |", "|---|---|---|---|---|---|"]
    for p in d["per_ticker"]:
        inc = p.get("incremental") or {}
        cp = p.get("checkpoint") or {}
        lines.append(f"| {p['ticker']} | {p['documents']} | {len(p['events'])} | {inc.get('skipped_sec',0)}/{inc.get('skipped_q4',0)} | {cp.get('as_of','')} | {'; '.join(p.get('notes') or [])[:120]} |")
    lines.append("")
    return "\n".join(lines)


def watch_ticker(ticker: str, cik: int | None, registry: dict, titles: dict, as_of: dt.date,
                 lookback: int, ledger_path: str, run_id: str, blob_dir: Path, cache: Path, q4_year: int,
                 args=None) -> dict:
    conn = L.connect(ledger_path)
    start = as_of - dt.timedelta(days=lookback)
    out = {"ticker": ticker, "as_of": str(as_of), "window": [str(start), str(as_of)],
           "events": [], "notes": [], "documents": 0,
           "incremental": {"skipped_sec": 0, "skipped_q4": 0, "prev_as_of": ""}}
    items: list[dict] = []
    completion_docs: list[dict] = []
    prev_row = conn.execute("SELECT value FROM checkpoints WHERE source='daily_watch' AND key=?", (ticker,)).fetchone()
    old_ck = {}
    if prev_row:
        try:
            old_ck = json.loads(prev_row["value"])
        except ValueError:
            old_ck = {}
    full_scan = bool(getattr(args, "full_scan", False)) if args is not None else False
    seen_sec = set() if full_scan else set(old_ck.get("sec_seen") or [])
    seen_q4 = set() if full_scan else set(old_ck.get("q4_seen") or [])
    out["incremental"]["prev_as_of"] = old_ck.get("as_of", "")
    new_sec_urls: list[str] = []
    new_q4_urls: list[str] = []
    # ---- SEC new event filings ----
    if cik:
        try:
            docs = base.documents_for(cik, start, as_of, anchor=as_of, max_filings=8, max_docs=8)
        except Exception as exc:
            docs = []
            out["notes"].append(f"sec_error:{type(exc).__name__}")
        for doc in docs:
            if doc.get("form") not in PIT.EVENT_FORMS:
                continue
            d = _date(doc.get("filed", ""))
            if not d or not (start <= d <= as_of):
                continue
            url = doc.get("url", "")
            if url in seen_sec:
                out["incremental"]["skipped_sec"] += 1
                continue
            new_sec_urls.append(url)
            out["documents"] += 1
            items_txt = doc.get("items") or ""
            if "2.01" in items_txt and not any(code in items_txt for code in ("1.01", "8.01", "2.02")):
                completion_docs.append(doc)
                continue
            got = classify_doc(doc, ticker, titles)
            if not got:
                continue
            family, fields = got
            items.append({"family": family, "date": doc["filed"], "source": "sec", "doc": doc,
                          "fields": fields, "extractor": "rule", "quote": ""})
    # ---- issuer IR / Q4 releases ----
    entry = registry.get(ticker) or {}
    home = entry.get("ir_home") or ""
    if home:
        host = urlsplit(home).netloc
        if host:
            rec = Recorder(f"daily-watch-{ticker}")
            fetcher = Fetcher(cache, rec, allowed_hosts={host}, timeout=8, content_parse=True)
            for year in sorted({as_of.year, as_of.year - 1}):
                try:
                    releases = Q4Adapter(fetcher).releases(f"https://{host}", year)
                except Exception as exc:
                    out["notes"].append(f"q4_error:{type(exc).__name__}")
                    break
                for rel in releases:
                    rd = _date(rel.published)
                    if not rd or not (start <= rd <= as_of):
                        continue
                    if rel.url in seen_q4:
                        out["incremental"]["skipped_q4"] += 1
                        continue
                    new_q4_urls.append(rel.url)
                    out["documents"] += 1
                    try:
                        got = classify_release(rel, ticker, titles)
                    except Exception:
                        got = None
                    if not got:
                        continue
                    family, fields = got
                    doc = {"form": "IR-PR", "filed": rel.published, "url": rel.url,
                           "text": rel.body or "", "items": "", "accession": ""}
                    items.append({"family": family, "date": rel.published, "source": "issuer_q4",
                                  "doc": doc, "fields": fields, "extractor": "issuer_q4_v1",
                                  "quote": f"{rel.headline} ({rel.published})"})
    # ---- group, dedupe against ledger, extract, write ----
    for ev in group_candidates(items):
        existing = _existing_event(conn, ticker, ev["family"], ev["anchor"])
        event_key = existing or f"{ticker}|{ev['anchor']}"
        if not existing:
            row = conn.execute("SELECT event_key, family FROM events WHERE event_key=?", (event_key,)).fetchone()
            if row and row["family"] != ev["family"]:
                # Same ticker+date but a different CA family (e.g. board notice vs
                # dividend): disambiguate instead of mutating the first event.
                event_key = f"{ticker}|{ev['anchor']}|{ev['family']}"
        anchor = next((r["anchor_date"] for r in conn.execute("SELECT anchor_date FROM events WHERE event_key=?", (event_key,))),
                      ev["anchor"])
        docs = [c["doc"] for c in ev["candidates"]]
        docs_by_url = L.save_documents(conn, blob_dir, docs)
        fields, evidence = _merge_fields(ev["family"], ev["candidates"], anchor, ticker, titles, docs_by_url)
        if not fields:
            fields = {"announcement_date": anchor}
        family = ev["family"]
        llm_detail: dict = {}
        model_used = "rules+q4"
        docs_llm = [{**d, "text": strip_html(d["text"]) if d.get("form") == "IR-PR" else d.get("text", "")} for d in docs]
        if args is not None and getattr(args, "llm", False) and not getattr(args, "rules_only", False):
            # Family arbitration (non-dividend only): LLM reviews rule prior on the same docs.
            if family != "CASH_DIVIDEND":
                try:
                    _rf, _all, _scores, _hints, _kw = PIT.detect_rule_family(docs_llm, anchor, ticker, titles)
                    _ns = SimpleNamespace(rules_only=False, verify_model=args.verify_model,
                                          escalate_model=args.escalate_model, escalate=args.escalate)
                    chosen, fmeta = PIT.decide_family(_rf, _scores, docs_llm, ticker, anchor, _hints, _ns)
                    if chosen != family and chosen in ("STOCK_SPLIT", "MERGER", "SPIN_OFF", "OTHER_CORPORATE_ACTION"):
                        family = chosen
                        _split, _merger, _spin, _ = PIT._signals(docs_llm, anchor, ticker, titles)
                        fields = {"STOCK_SPLIT": _split, "MERGER": _merger, "SPIN_OFF": _spin}.get(family, {})
                        fields.setdefault("announcement_date", anchor)
                        docs_by_url = L.save_documents(conn, blob_dir, docs)
                        fields, evidence = _merge_fields(family, [{**c, "fields": fields} for c in ev["candidates"]],
                                                          anchor, ticker, titles, docs_by_url)
                    llm_detail["family_rule"], llm_detail["family_llm"] = _rf, fmeta.get("llm_family", "")
                    llm_detail["family_model"] = fmeta.get("family_model", "")
                except Exception as exc:
                    out["notes"].append(f"family_llm_error:{type(exc).__name__}")
            if family == "OTHER_CORPORATE_ACTION":
                fields = fields or {"announcement_date": anchor}
            try:
                fields, evidence, model_used, vdetail = llm_verify_cluster(family, ticker, anchor, docs_llm,
                                                                           fields, evidence, args)
                llm_detail.update(vdetail)
            except Exception as exc:
                out["notes"].append(f"verify_error:{type(exc).__name__}")
        elif args is not None and getattr(args, "rules_only", False):
            model_used = "rules"
        if family == "OTHER_CORPORATE_ACTION":
            low_txt = " ".join((d.get("text") or "") for d in docs).lower()[:250000]
            material = any(k in low_txt for k in (
                "share repurchase", "buyback", "buy-back", "tender offer", "delisting",
                "going private", "rights plan", "strategic review", "special dividend",
                "spin-off", "spinoff", "separation", "reorganization", "recapitalization"))
            if not material:
                out["notes"].append(f"other_non_material_skipped:{event_key}")
                continue
        rec = L.record_event(conn, run_id, event_key, ticker, family, anchor, "discovered",
                             fields, evidence, docs_by_url=docs_by_url, model_used=model_used,
                             aliases=[f"{ticker}:{family}"] if existing is None else None)
        out["events"].append({"event_key": event_key, "family": family, "anchor": anchor,
                              "fields": fields, "version": rec["version"],
                              "changes": rec["changes"], "documents": len(docs),
                              "sources": sorted({c["source"] for c in ev["candidates"]}),
                              "verification": llm_detail})
    if completion_docs:
        process_completions(conn, ticker, completion_docs, titles, run_id, out, blob_dir)
    # ---- checkpoint (SEC/Q4 watermarks + processed event keys) ----
    ck = {"as_of": str(as_of), "window_start": str(start),
          "event_keys": [e["event_key"] for e in out["events"]],
          "sec_seen": merge_seen(old_ck.get("sec_seen"), new_sec_urls),
          "q4_seen": merge_seen(old_ck.get("q4_seen"), new_q4_urls),
          "last_filed": max([d.get("filed", "") for d in completion_docs] + [i["date"] for i in items] + [old_ck.get("last_filed", "")] or [""]),
          "last_release": max([i["date"] for i in items if i["source"] == "issuer_q4"] + [old_ck.get("last_release", "")] or [""]),
          "processed_events": sorted(set(old_ck.get("processed_events", [])) | set(e["event_key"] for e in out["events"]))[-200:]}
    conn.execute("INSERT INTO checkpoints(source,key,value,updated_at) VALUES (?,?,?,?) "
                 "ON CONFLICT(source,key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                 ("daily_watch", ticker, json.dumps(ck, ensure_ascii=False), L.now_iso()))
    conn.commit()
    conn.close()
    out["checkpoint"] = {"as_of": ck["as_of"], "sec_seen": len(ck["sec_seen"]), "q4_seen": len(ck["q4_seen"]),
                         "last_filed": ck["last_filed"], "last_release": ck["last_release"]}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", default="", help="comma separated; default = watchlist")
    ap.add_argument("--watchlist", default=str(ROOT / "data/watchlists/jglo-us-46/watchlist.json"))
    ap.add_argument("--registry", default=str(ROOT / "data/watchlists/jglo-us-46/ir_merged.json"))
    ap.add_argument("--as-of", required=True)
    ap.add_argument("--lookback-days", type=int, default=7)
    ap.add_argument("--ledger", default=str(ROOT / "data/ca_ledger/ledger.sqlite"))
    ap.add_argument("--out", default="")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--q4-year", type=int, default=0)
    ap.add_argument("--llm", dest="llm", action="store_true", default=True)
    ap.add_argument("--rules-only", dest="rules_only", action="store_true", default=False)
    ap.add_argument("--verify-model", default=R.VERIFY_MODEL_DEFAULT)
    ap.add_argument("--escalate-model", default=R.ESCALATE_MODEL_DEFAULT)
    ap.add_argument("--no-escalate", dest="escalate", action="store_false", default=True)
    ap.add_argument("--full-scan", action="store_true", help="ignore checkpoint watermarks and rescan the whole window")
    ap.add_argument("--digest-dir", default=str(ROOT / "data/daily_watch"), help="write <as-of>.md/.json digest here")
    ap.add_argument("--no-digest", action="store_true")
    args = ap.parse_args()
    as_of = dt.date.fromisoformat(args.as_of)
    watch = json.loads(Path(args.watchlist).read_text())
    ciks = watch.get("issuers") or {}
    tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()] if args.tickers else list(ciks)
    registry = json.loads(Path(args.registry).read_text()) if Path(args.registry).exists() else {}
    titles = base.title_map()
    conn = L.connect(args.ledger)
    run_id = "watch-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    L.run_start(conn, run_id, args=vars(args), pipeline_version="daily-watch-v1")
    blob_dir = Path(args.ledger).parent / "blobs"
    cache = Path(args.ledger).parent / "snapshots"
    q4_year = args.q4_year or as_of.year
    results: list = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = [pool.submit(watch_ticker, t, ciks.get(t), registry, titles, as_of, args.lookback_days,
                            args.ledger, run_id, blob_dir, cache, q4_year, args) for t in tickers]
        for fut in futs:
            res = fut.result()
            results.append(res)
            for e in res["events"]:
                print(f"{res['ticker']:6} {e['anchor']} {e['family']:21} v{e['version']} {e['event_key']} "
                      f"changes={[c['change_type'] for c in e['changes']]}", file=sys.stderr)
    text = "\n".join(json.dumps(r, ensure_ascii=False) for r in results) + "\n"
    if args.out:
        Path(args.out).write_text(text)
    else:
        print(text, end="")
    discovered = sum(len(r["events"]) for r in results)
    digest = build_digest(results, run_id, as_of, args.lookback_days, args.ledger)
    if not args.no_digest:
        ddir = Path(args.digest_dir)
        ddir.mkdir(parents=True, exist_ok=True)
        stem = f"{as_of}-{run_id}"
        (ddir / f"{stem}.json").write_text(json.dumps(digest, ensure_ascii=False, indent=1) + "\n")
        (ddir / f"{stem}.md").write_text(digest_markdown(digest))
        (ddir / "latest.md").write_text(digest_markdown(digest))
    L.run_finish(conn, run_id, {"tickers": len(tickers), "events": discovered,
                                "skipped_sec": digest["skipped"]["sec"], "skipped_q4": digest["skipped"]["q4"]})
    conn.close()
    print(f"tickers={len(tickers)} events={discovered} skipped_sec={digest['skipped']['sec']} "
          f"skipped_q4={digest['skipped']['q4']} window=[{as_of - dt.timedelta(days=args.lookback_days)}, {as_of}]",
          file=sys.stderr)


if __name__ == "__main__":
    main()
