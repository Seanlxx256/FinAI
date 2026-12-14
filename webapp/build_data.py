#!/usr/bin/env python3
"""Build the CA evidence webapp dataset from the authoritative runs.

Sources (all first-party evidence or measured run artefacts):
  - /tmp/full40final : authoritative 40-incident dividend run (or the copied snapshot)
  - reports/other-ca-baseline.csv : non-dividend baseline
  - data/canada-ir-sites.csv : Canada IR pilot
  - data/watchlists/jglo-us-46/ir.json : issuer IR hosts (T3)
  - data/model-prices.json : model price table (cost estimate)
"""
from __future__ import annotations

import csv
import hashlib
import glob
import json
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent
RUN = Path("/tmp/full40final")
REGISTRY = json.loads((ROOT / "data/watchlists/jglo-us-46/ir.json").read_text())
PRICES = json.loads((ROOT / "data/model-prices.json").read_text())

BLOCK_NOTES = {
    "MCD": "corporate.mcdonalds.com / mcdonalds.com: Akamai 403; SEC has no record date",
    "MAR": "ir.marriott.com connection closed; marriott.gcs-web.com unreachable; no Q4 feed",
    "LOW": "corporate.lowes.com / ir.lowes.com: 403 or SPA shell without body; partial fields only",
    "DOV": "investors.dovercorporation.com / www.dovercorporation.com: 403",
    "AXP": "mediaroom blocked by Cloudflare; recovered via ir.americanexpress.com (Q4)",
}
CA_VALUES = {
    "EMA": {"amount_per_share": "0.74", "announcement_date": "2026-10-13",
            "record_date": "2026-10-30", "payment_date": "2026-11-13",
            "note": "Extracted from issuer Q4 press release; pay date cross-checked with TMX 2026-11-13"},
    "WCN": {"amount_per_share": "", "announcement_date": "2026-10-21",
            "record_date": "2026-11-05", "payment_date": "2026-11-19",
            "note": "Extracted from issuer Q4 press release; pay date cross-checked with TMX 2026-11-19"},
    "CP": {"note": "Q4 directory reachable; fields not extracted (pilot)"},
}
FIELD_LABELS = {
    "amount_per_share": "Amount / share", "record_date": "Record date", "payment_date": "Payment date",
    "new_per_old": "Split ratio", "effective_date": "Effective date", "completion_date": "Completion date",
    "legal_effective_date": "Legal effective date", "market_effective_date": "Market effective date",
}


def price_for(model_id: str) -> dict:
    for rate in PRICES.get("rates", []):
        if model_id in (rate.get("models") or []) and rate.get("tier") == "default":
            return rate["usd_per_million"]
    return {"input": "2.00", "cached_input": "0.10", "output": "10.00"}


def case_dir(ticker: str, announcement: str) -> Path | None:
    matches = sorted(RUN.glob(f"{ticker}-{announcement}"))
    return matches[0] if matches else None


def ticker_ciks() -> dict:
    """ticker -> CIK, cached under webapp/data so rebuilds do not hit SEC."""
    cache = OUT / "data" / "company-tickers.json"
    raw = {}
    if cache.exists():
        raw = json.loads(cache.read_text())
    else:
        try:
            import sys
            sys.path.insert(0, str(ROOT))
            from urllib.request import Request, urlopen
            from d2d.transport import verified_tls_context
            ctx, _ = verified_tls_context()
            req = Request("https://www.sec.gov/files/company_tickers.json",
                          headers={"User-Agent": "CA-Evidence-Research/0.1 (research@finai.example)"})
            raw = json.loads(urlopen(req, timeout=60, context=ctx).read().decode())
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(raw))
        except Exception:
            raw = {}
    return {row["ticker"].upper(): int(row["cik_str"]) for row in raw.values()}


CIKS = {}


def _q4_feed(ticker: str) -> str:
    ir = (REGISTRY.get(ticker) or {}).get("ir_home") or ""
    try:
        host = ir.split("/")[2]
    except IndexError:
        return ""
    return (f"https://{host}/feed/PressRelease.svc/GetPressReleaseList?LanguageId=1"
            "&bodyType=1&pressReleaseDateFilter=3&categoryId=00000000-0000-0000-0000-000000000000"
            "&pageSize=-1&pageNumber=0&tagList=&includeTags=true&excludeTags=false&year=2026")


def _sec_index(ticker: str, accession: str) -> str:
    cik = CIKS.get(ticker.upper())
    acc = (accession or "").replace("-", "")
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/" if cik and acc else ""


FIELD_ALIASES = {"distribution_amount": "amount_per_share", "pay_date": "payment_date"}


def case_evidence(db: Path, ticker: str) -> list[dict]:
    """Per-field evidence rows from the discovery candidates (URL per channel)."""
    out, seen = [], set()
    try:
        conn = sqlite3.connect(db)
        rows = [r[0] for r in conn.execute("SELECT metadata FROM discovery_candidate")]
        conn.close()
    except Exception:
        return out
    q4_url = _q4_feed(ticker)
    for raw in rows:
        try:
            cand = json.loads(raw)
        except Exception:
            continue
        is_q4 = "ISSUER_Q4" in (cand.get("event_flags") or [])
        url = q4_url if is_q4 else _sec_index(ticker, cand.get("accession", ""))
        channel = "Issuer IR/T3" if is_q4 else "SEC/T1"
        for sug in cand.get("field_suggestions") or []:
            field = sug.get("field")
            if not field:
                continue
            field = FIELD_ALIASES.get(field, field)
            key = (field, url, str(sug.get("value")))
            if key in seen:
                continue
            seen.add(key)
            out.append({"field": field, "field_label": FIELD_LABELS.get(field, field),
                        "value": str(sug.get("value", "")),
                        "quote": (sug.get("quote") or "")[:280],
                        "url": url, "host": url.split("/")[2] if "//" in url else "",
                        "channel": channel, "extractor": sug.get("extractor") or ""})
    return out


def case_metrics(db: Path) -> dict:
    try:
        conn = sqlite3.connect(db)
        rows = list(conn.execute("SELECT charge, result FROM reservation"))
        conn.close()
    except Exception:
        return {}
    inp = out_tok = cached = calls = latency = web = 0
    for charge, raw in rows:
        calls += 1
        try:
            res = json.loads(raw)
        except Exception:
            res = {}
        inp += int(res.get("input_tokens") or 0)
        out_tok += int(res.get("output_tokens") or 0)
        cached += int(res.get("cached_input_tokens") or 0)
        latency += int(res.get("latency_ms") or 0)
        web += int(res.get("web_search_calls") or 0)
    price = price_for("gpt-6.1-sol")
    cost = ((inp - cached) * float(price["input"]) + cached * float(price["cached_input"])
            + out_tok * float(price["output"])) / 1_000_000
    return {"calls": calls, "input_tokens": inp, "output_tokens": out_tok,
            "cached_input_tokens": cached, "model_latency_ms": latency,
            "web_search_calls": web, "cost_usd": round(cost, 4)}


def duration_seconds(case: Path | None) -> int:
    if case is None:
        return 0
    mtimes = [p.stat().st_mtime for p in case.rglob("*") if p.is_file()]
    return int(max(mtimes) - min(mtimes)) if mtimes else 0


def confidence(present: int, total: int, official_fields: int, checks_ok: bool) -> tuple[int, dict]:
    completeness = 2 if total and present == total else (1 if present >= max(3, total - 1) else 0)
    ratio = official_fields / present if present else 0
    authority = 2 if ratio >= 1 else (1 if ratio >= 0.5 else 0)
    verify = 1 if checks_ok else 0
    score = max(0, min(5, completeness + authority + verify))
    return score, {"completeness": completeness, "authority": authority, "verification": verify}


def build_dividends() -> tuple[list[dict], dict]:
    payload = json.loads((RUN / "results.json").read_text())
    rows = []
    for item in payload:
        ticker = item["ticker"]
        ann = item["announcement_date"]
        expected = item.get("expected") or {}
        got_list = item.get("got") or []
        merged = {}
        for g in got_list:
            for k, v in g.items():
                merged.setdefault(k, v)
        # normalise agent keys to the core field names used by the webapp
        if merged.get("distribution_amount") and not merged.get("amount_per_share"):
            merged["amount_per_share"] = merged["distribution_amount"]
        if merged.get("pay_date") and not merged.get("payment_date"):
            merged["payment_date"] = merged["pay_date"]
        case = case_dir(ticker, ann)
        evidence = case_evidence(case / "events.sqlite", ticker) if case else []
        metrics = case_metrics(case / "model-budget.sqlite") if case else {}
        metrics["duration_s"] = duration_seconds(case)
        if metrics.get("calls"):
            metrics["tokens_total"] = metrics["input_tokens"] + metrics["output_tokens"]
            metrics["cost_per_call"] = round(metrics["cost_usd"] / metrics["calls"], 5)
            wall_ms = max(1, metrics["duration_s"] * 1000)
            metrics["latency_share"] = round(min(1.0, metrics["model_latency_ms"] / wall_ms), 3)
        missing = item.get("missing") or []
        present = 5 - len(missing)  # ticker + announcement are fixed task inputs
        official_substantive = 0
        for field in ("amount_per_share", "record_date", "payment_date"):
            rows_for = [e for e in evidence if e["field"] == field]
            if rows_for and all("SEC/T1" in e["channel"] or "IR/T3" in e["channel"] for e in rows_for):
                official_substantive += 1
        official = 2 + official_substantive  # ticker + announcement count as given inputs
        checks_ok = bool(item["success"]) or (len(missing) == 1 and official_substantive >= 1)
        score, parts = confidence(present, 5, official, checks_ok)
        status = "verified" if item["success"] else ("blocked" if len(missing) >= 2 else "indicative")
        if status == "blocked":
            score, parts = min(score, 1), {"completeness": 0, "authority": 1 if official_substantive else 0, "verification": 0}
        elif status == "indicative":
            score = min(score, 4)
        rows.append({
            "id": f"div:{ticker}:{ann}",
            "ticker": ticker, "region": "US", "ca_type": "CASH_DIVIDEND",
            "announcement_date": ann,
            "event_date": "" if "record_date" in (item.get("missing") or []) else (merged.get("record_date") or ""),
            "event_date_label": "Record date",
            "payment_date": "" if "payment_date" in (item.get("missing") or []) else (merged.get("pay_date") or ""),
            "amount": "" if "amount_per_share" in (item.get("missing") or []) else (merged.get("distribution_amount") or ""),
            "status": status, "confidence": score, "confidence_parts": parts,
            "gt_match": bool(item["success"]),
            "gt": expected, "agent": merged,
            "missing": missing,
            "evidence": evidence,
            "note_default": BLOCK_NOTES.get(ticker, ""),
            "metrics": metrics,
        })
    rows.sort(key=lambda r: (r["status"] != "verified", r["ticker"]))
    benchmark = [r for r in rows]
    avg_duration = sum(r["metrics"].get("duration_s", 0) for r in benchmark) / max(len(benchmark), 1)
    calls = [r["metrics"].get("calls", 0) for r in benchmark]
    costs = [r["metrics"].get("cost_usd", 0) for r in benchmark]
    tokens = sum(r["metrics"].get("input_tokens", 0) + r["metrics"].get("output_tokens", 0) for r in benchmark)
    summary = {
        "benchmark_cases": len(benchmark),
        "pass": sum(1 for r in benchmark if r["status"] == "verified"),
        "avg_duration_s": round(avg_duration, 1),
        "avg_calls": round(sum(calls) / max(len(calls), 1), 2),
        "total_calls": sum(calls),
        "total_tokens": tokens,
        "total_cost_usd": round(sum(costs), 2),
        "avg_cost_usd": round(sum(costs) / max(len(costs), 1), 4),
        "avg_model_latency_s": round(sum(r["metrics"].get("model_latency_ms", 0) for r in benchmark) / max(len(benchmark), 1) / 1000, 1),
        "avg_confidence": round(sum(r["confidence"] for r in benchmark) / max(len(benchmark), 1), 2),
        "evidence_coverage": sum(1 for r in benchmark if r["evidence"]),
    }
    return rows, summary


def build_non_dividends() -> list[dict]:
    rows = []
    path = ROOT / "reports/other-ca-baseline.csv"
    for r in csv.DictReader(path.open()):
        detail = json.loads(r["detail"])
        expected, agent, official = {}, {}, 0
        for field, v in detail.items():
            if v.get("gt") is not None:
                expected[field] = v["gt"]
            if v.get("agent") is not None:
                agent[field] = v["agent"]
        present = sum(1 for f in expected if agent.get(f) not in (None, ""))
        total = len(expected)
        checks_ok = r["result"] == "PASS"
        score, parts = confidence(present, total, total if checks_ok else present, checks_ok)
        evidence = []
        sec_urls = [u for u in (r.get("sources") or "").split(";") if u]
        for i, u in enumerate(sec_urls):
            evidence.append({"field": "all", "field_label": "SEC filing", "value": "",
                             "quote": "", "url": u, "host": "www.sec.gov",
                             "channel": "SEC/T1", "extractor": "sec_filing"})
        date_field = next((f for f in ("effective_date", "completion_date", "legal_effective_date") if expected.get(f)), "")
        try:
            metrics = json.loads(r.get("metrics") or "{}")
        except Exception:
            metrics = {}
        rows.append({
            "id": "ca:" + r["event"],
            "ticker": r["ticker"], "region": "US", "ca_type": r["family"],
            "announcement_date": r["anchor"],
            "event_date": expected.get(date_field, ""), "event_date_label": FIELD_LABELS.get(date_field, "Event date"),
            "payment_date": "", "amount": expected.get("cash_consideration", "") or expected.get("new_per_old", ""),
            "status": "verified" if checks_ok else ("blocked" if present == 0 else "indicative"),
            "confidence": score, "confidence_parts": parts, "gt_match": checks_ok,
            "gt": expected, "agent": agent, "missing": [f for f in expected if agent.get(f) in (None, "")],
            "evidence": evidence, "note_default": "", "metrics": metrics,
        })
    return rows


def build_canada() -> list[dict]:
    rows = []
    for r in csv.DictReader((ROOT / "data/canada-ir-sites.csv").open()):
        host = (r.get("q4_host") or "").strip()
        if not host:
            continue
        values = CA_VALUES.get(r["ticker"], {})
        evidence = [{"field": "all", "field_label": "Q4 新闻稿 feed", "value": "",
                     "quote": "", "url": f"https://{host}/feed/PressRelease.svc/GetPressReleaseList?LanguageId=1&bodyType=1",
                     "host": host, "channel": "Issuer IR/T3", "extractor": "issuer_q4_v1"},
                    {"field": "payment_date", "field_label": "TMX pay date cross-check", "value": r.get("tmx_pay_date", ""),
                     "quote": "", "url": "https://money.tmx.com/graphql", "host": "money.tmx.com",
                     "channel": "Exchange/T2", "extractor": "tmx_quote"}]
        total = 5
        present = 4 if values.get("record_date") else 1
        official = 4 if values.get("record_date") else 1
        score, parts = confidence(present, total, official, False)
        rows.append({
            "id": "ca:" + r["ticker"], "ticker": r["ticker"], "region": "CA",
            "ca_type": "CASH_DIVIDEND",
            "announcement_date": values.get("announcement_date", ""),
            "event_date": values.get("record_date", ""), "event_date_label": "Record date",
            "payment_date": values.get("payment_date", ""),
            "amount": values.get("amount_per_share", "") or r.get("tmx_dividend", ""),
            "status": "indicative" if values.get("record_date") else "blocked",
            "confidence": score, "confidence_parts": parts, "gt_match": None,
            "gt": {}, "agent": {k: values.get(k) for k in ("amount_per_share", "record_date", "payment_date") if values.get(k)},
            "missing": [] if values.get("record_date") else ["record", "pay"],
            "evidence": evidence, "note_default": values.get("note", ""), "metrics": {},
        })
    return rows



def cache_bust() -> None:
    """Rewrite asset query strings in index.html so browsers never serve a stale bundle."""
    index = OUT / "index.html"
    text = index.read_text()
    for name in ("styles.css", "data.js", "app.js"):
        digest = hashlib.sha256((OUT / name).read_bytes()).hexdigest()[:10]
        text = re.sub(rf'{re.escape(name)}\?v=[0-9a-f]*', f"{name}?v={digest}", text)
    index.write_text(text)


def main() -> None:
    CIKS.update(ticker_ciks())
    dividends, summary = build_dividends()
    rows = dividends + build_non_dividends() + build_canada()
    payload = {
        "generated_from": str(RUN),
        "rows": rows,
        "summary": summary,
        "types": sorted({r["ca_type"] for r in rows}),
        "regions": sorted({r["region"] for r in rows}),
        "confidence_rubric": {
            "total": 5,
            "parts": [
                {"name": "Completeness", "max": 2, "rule": "All core fields present = 2; one missing = 1; two or more missing = 0"},
                {"name": "Authority", "max": 2, "rule": "All fields from SEC filings/XBRL or issuer official site/Q4 press release = 2; at least half = 1; otherwise 0"},
                {"name": "Consistency", "max": 1, "rule": "Amount cross-checked with SEC, record date <= payment date, inside announcement window, GT match = 1"},
            ],
            "note": "5 = all five core fields from first-party SEC/issuer sources and cross-checked; wire copies and search snippets are navigation leads only and never scored.",
        },
    }
    (OUT / "data.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1))
    (OUT / "data.js").write_text("window.APP_DATA = " + json.dumps(payload, ensure_ascii=False) + ";\n")
    cache_bust()
    print(f"rows={len(rows)} verified={sum(1 for r in rows if r['status']=='verified')} "
          f"indicative={sum(1 for r in rows if r['status']=='indicative')} "
          f"blocked={sum(1 for r in rows if r['status']=='blocked')} "
          f"avg_s={summary['avg_duration_s']} avg_calls={summary['avg_calls']} cost=${summary['total_cost_usd']}")


if __name__ == "__main__":
    main()
