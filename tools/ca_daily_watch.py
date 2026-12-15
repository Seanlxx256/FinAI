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


def watch_ticker(ticker: str, cik: int | None, registry: dict, titles: dict, as_of: dt.date,
                 lookback: int, ledger_path: str, run_id: str, blob_dir: Path, cache: Path, q4_year: int) -> dict:
    conn = L.connect(ledger_path)
    start = as_of - dt.timedelta(days=lookback)
    out = {"ticker": ticker, "as_of": str(as_of), "window": [str(start), str(as_of)],
           "events": [], "notes": [], "documents": 0}
    items: list[dict] = []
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
            out["documents"] += 1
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
        anchor = next((r["anchor_date"] for r in conn.execute("SELECT anchor_date FROM events WHERE event_key=?", (event_key,))),
                      ev["anchor"])
        docs = [c["doc"] for c in ev["candidates"]]
        docs_by_url = L.save_documents(conn, blob_dir, docs)
        fields, evidence = _merge_fields(ev["family"], ev["candidates"], anchor, ticker, titles, docs_by_url)
        if not fields:
            fields = {"announcement_date": anchor}
        rec = L.record_event(conn, run_id, event_key, ticker, ev["family"], anchor, "discovered",
                             fields, evidence, docs_by_url=docs_by_url, model_used="rules+q4",
                             aliases=[f"{ticker}:{ev['family']}"] if existing is None else None)
        out["events"].append({"event_key": event_key, "family": ev["family"], "anchor": anchor,
                              "fields": fields, "version": rec["version"],
                              "changes": rec["changes"], "documents": len(docs),
                              "sources": sorted({c["source"] for c in ev["candidates"]})})
    # ---- checkpoint ----
    ck = {"as_of": str(as_of), "window_start": str(start), "event_keys": [e["event_key"] for e in out["events"]]}
    prev = conn.execute("SELECT value FROM checkpoints WHERE source='daily_watch' AND key=?", (ticker,)).fetchone()
    if prev:
        try:
            old = json.loads(prev["value"])
            ck["processed_events"] = sorted(set(old.get("processed_events", [])) | set(ck["event_keys"]))[-200:]
        except ValueError:
            pass
    conn.execute("INSERT INTO checkpoints(source,key,value,updated_at) VALUES (?,?,?,?) "
                 "ON CONFLICT(source,key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                 ("daily_watch", ticker, json.dumps(ck, ensure_ascii=False), L.now_iso()))
    conn.commit()
    conn.close()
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
                            args.ledger, run_id, blob_dir, cache, q4_year) for t in tickers]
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
    L.run_finish(conn, run_id, {"tickers": len(tickers), "events": discovered})
    conn.close()
    print(f"tickers={len(tickers)} events={discovered} window=[{as_of - dt.timedelta(days=args.lookback_days)}, {as_of}]", file=sys.stderr)


if __name__ == "__main__":
    main()
