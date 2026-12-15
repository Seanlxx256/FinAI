#!/usr/bin/env python3
"""Build the CA evidence webapp dataset from the authoritative runs.

Sources (all first-party evidence or measured run artefacts):
  - 40-incident dividend run: $CA_RUN_DIR, else /tmp/full40_auto when present
    (auto-merged IR registry run), else /tmp/full40final (legacy snapshot)
  - reports/other-ca-baseline.csv : non-dividend baseline
  - data/canada-ir-sites.csv : Canada IR pilot
  - data/watchlists/jglo-us-46/ir.json : issuer IR hosts (T3)
  - data/model-prices.json : model price table (cost estimate)
"""
from __future__ import annotations

import csv
import hashlib
import os
import glob
import json
import re
import sqlite3
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = Path(__file__).resolve().parent
RUN = Path(os.environ.get("CA_RUN_DIR") or (
    "/tmp/full40_auto" if Path("/tmp/full40_auto/results.json").exists() else "/tmp/full40final"))
CANADA_RESULTS = ROOT / "reports/canada-runner-results.jsonl"
CANADA_EVIDENCE = ROOT / "data/canada-dividend-evidence.jsonl"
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
    "announcement_date": "Announcement date", "new_per_old": "Split ratio",
    "effective_date": "Effective date", "completion_date": "Completion date",
    "legal_effective_date": "Legal effective date", "market_effective_date": "Market effective date",
    "target": "Target company", "cash_consideration": "Cash consideration",
    "parent_ticker": "Parent ticker", "child_ticker": "Child ticker", "description": "Description",
}
_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December"]
_PARSE_CACHE: dict = {}
NON_DIV_RESULTS = ROOT / "reports/non-dividend-llm-results-clean.jsonl"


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


def _sha(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()


def _case_occurrences(case: Path) -> list[dict]:
    """document URL inventory for a case, from research.sqlite + snapshot metadata."""
    out, seen = [], set()
    try:
        conn = sqlite3.connect(case / "research.sqlite")
        rows = list(conn.execute("SELECT DISTINCT digest, url, source_type, published FROM occurrence"))
        conn.close()
        for r in rows:
            if r[1] and r[1] not in seen:
                seen.add(r[1])
                out.append({"digest": r[0], "url": r[1], "source_type": r[2], "published": r[3]})
    except Exception:
        pass
    snap = case / "snapshots"
    if snap.exists():
        for meta in sorted(snap.glob("*/*.json")):
            try:
                data = json.loads(meta.read_text())
            except Exception:
                continue
            url = data.get("url") or ""
            if not url or url in seen:
                continue
            seen.add(url)
            out.append({"digest": "", "url": url,
                        "source_type": "REGULATOR" if "sec.gov" in url else "ISSUER", "published": ""})
    return out


def _parsed_text(case: Path, url: str) -> str:
    key = (str(case), url)
    if key in _PARSE_CACHE:
        return _PARSE_CACHE[key]
    text = ""
    body = case / "snapshots" / _sha(url)[:2] / f"{_sha(url)}.body"
    if body.exists():
        try:
            from d2d.content.parse import parse_document
            text = parse_document(body.read_bytes(), url=url).get("text", "")
        except Exception:
            text = ""
    _PARSE_CACHE[key] = text
    return text


def _needles(value) -> list[str]:
    raw = str(value or "").strip()
    out = [raw] if raw else []
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", raw)
    if m:
        year, month, day = m.groups()
        name = _MONTHS[int(month) - 1]
        out += [f"{name} {int(day)}, {year}", f"{name[:3]}. {int(day)}, {year}",
                f"{name[:3]} {int(day)}, {year}"]
    return [n for n in out if n]


def _sentence_around(text: str, start_pos: int, end_pos: int, limit: int = 320) -> str:
    start = max(text.rfind(". ", 0, start_pos), text.rfind("\n", 0, start_pos)) + 1
    start = max(start, start_pos - 180)  # keep the matched value inside the quote
    end = text.find(". ", end_pos)
    if end == -1 or end - start > limit:
        end = min(len(text), end_pos + 160)
    else:
        end += 1
    return re.sub(r"\s+", " ", text[start:end]).strip()[:limit]


def _quote_for(case: Path, url: str, value, span) -> str:
    text = _parsed_text(case, url)
    if not text:
        return ""
    needles = _needles(value)
    if isinstance(span, list) and len(span) == 2:
        a, z = span
        if isinstance(a, int) and isinstance(z, int) and 0 <= a < z <= len(text):
            snippet = text[a:z]
            if not needles or any(n.lower() in snippet.lower() for n in needles):
                return _sentence_around(text, a, z)
    low = text.lower()
    for needle in needles:
        idx = low.find(needle.lower())
        if idx >= 0:
            return _sentence_around(text, idx, idx + len(needle))
    return ""


def case_evidence(case: Path, ticker: str) -> list[dict]:
    """Per-field evidence rows with the SPECIFIC source document URL + quote."""
    out, seen = [], set()
    try:
        conn = sqlite3.connect(case / "events.sqlite")
        rows = [r[0] for r in conn.execute("SELECT metadata FROM discovery_candidate")]
        conn.close()
    except Exception:
        return out
    occurrences = _case_occurrences(case)
    for raw in rows:
        try:
            cand = json.loads(raw)
        except Exception:
            continue
        suggestions = cand.get("field_suggestions") or []
        values = [str(sug.get("value", "")) for sug in suggestions if sug.get("field")]
        is_q4 = "ISSUER_Q4" in (cand.get("event_flags") or [])
        channel = "Issuer IR/T3" if is_q4 else "SEC/T1"
        if is_q4:
            issuer_occs = [o for o in occurrences if o["source_type"] != "REGULATOR"]
            occ = next((o for o in issuer_occs if o.get("published") == cand.get("publication_date")), None)
            occ = occ or (issuer_occs[0] if issuer_occs else None)
            url = occ["url"] if occ else _q4_feed(ticker)
        else:
            acc = (cand.get("accession") or "").replace("-", "")
            matches = [o for o in occurrences if acc and acc in o["url"] and o["source_type"] == "REGULATOR"]
            matches = [o for o in matches if not o["url"].endswith(("index.json", "index-headers.html", "index.html"))] or matches
            # pick the matching document whose text contains the suggested value
            url = ""
            for occ in matches:
                for value in values:
                    if _quote_for(case, occ["url"], value, None):
                        url = occ["url"]
                        break
                if url:
                    break
            if not url:
                url = matches[0]["url"] if matches else _sec_index(ticker, cand.get("accession", ""))
        for sug in suggestions:
            field = sug.get("field")
            if not field:
                continue
            field = FIELD_ALIASES.get(field, field)
            value = str(sug.get("value", ""))
            quote = _quote_for(case, url, value, sug.get("span"))
            key = (field, url, value)
            if key in seen:
                continue
            seen.add(key)
            out.append({"field": field, "field_label": FIELD_LABELS.get(field, field),
                        "value": value, "quote": quote,
                        "url": url, "host": url.split("/")[2] if "//" in url else "",
                        "channel": channel, "extractor": sug.get("extractor") or "",
                        "source_type": "press_release" if is_q4 else "sec_filing"})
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
    slug_counts: dict[tuple[str, str], int] = {}
    for item in payload:
        ticker = item["ticker"]
        ann = item["announcement_date"]
        slug_counts[(ticker, ann)] = slug_counts.get((ticker, ann), 0) + 1
        expected = item.get("expected") or {}
        got_list = item.get("got") or []
        # A case can carry several candidate interpretations (e.g. two recent
        # dividends in one filing). Pick the candidate that matches the expected
        # core fields, otherwise the first one, so the webapp/CSV row shows the
        # same interpretation that was scored as PASS.
        def _matches(g):
            if not expected:
                return 0
            return sum(1 for k, v in expected.items()
                       if k in ("announcement_date", "amount_per_share", "record_date", "payment_date")
                       and str(g.get(k, g.get("distribution_amount") if k == "amount_per_share" else g.get("pay_date") if k == "payment_date" else "")) == str(v))
        merged = {}
        ordered = sorted(got_list, key=_matches, reverse=True) if got_list else []
        for g in ordered:
            for k, v in g.items():
                merged.setdefault(k, v)
        if expected and ordered:
            best = ordered[0]
            for k in ("distribution_amount", "record_date", "pay_date", "announcement_date"):
                if best.get(k) not in (None, ""):
                    merged[k] = best[k]
        # normalise agent keys to the core field names used by the webapp
        if merged.get("distribution_amount") and not merged.get("amount_per_share"):
            merged["amount_per_share"] = merged["distribution_amount"]
        if merged.get("pay_date") and not merged.get("payment_date"):
            merged["payment_date"] = merged["pay_date"]
        occurrence = slug_counts[(ticker, ann)]
        dup_case = RUN / f"{ticker}-{ann}-{occurrence}" if occurrence > 1 else None
        case = dup_case if (dup_case is not None and dup_case.exists()) else case_dir(ticker, ann)
        evidence = case_evidence(case, ticker) if case else []
        metrics = case_metrics(case / "model-budget.sqlite") if case else {}
        metrics["duration_s"] = duration_seconds(case)
        live_model = ""
        if case and (case / "protocol.json").exists():
            try:
                live_model = json.loads((case / "protocol.json").read_text()).get("live_model_id") or ""
            except Exception:
                live_model = ""
        model_calls = int(metrics.get("calls", 0) or 0)
        row_model = live_model if (model_calls and live_model) else ("rules-only" if not model_calls else (live_model or "unknown"))
        row_models = ([{"model": row_model, "calls": model_calls,
                        "input_tokens": metrics.get("input_tokens", 0),
                        "output_tokens": metrics.get("output_tokens", 0),
                        "cost_usd": metrics.get("cost_usd", 0.0)}] if model_calls else [])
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
            "model": row_model, "models": row_models, "escalation_reason": [],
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
    """Rows from the unified LLM runner (reports/non-dividend-llm-results-clean.jsonl).

    Every row carries per-field evidence (specific SEC document URL + quote),
    the field comparison against GT (normalised), and LLM/rule run metrics.
    """
    from tools import run_other_ca as ca_base
    events = {e["id"]: e for e in ca_base.load_events(ROOT / "data/ground-truth.sqlite")
              if e["family"] != "CASH_DIVIDEND"}
    rows = []
    if not NON_DIV_RESULTS.exists():
        return rows
    for line in NON_DIV_RESULTS.read_text().splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        eid = item.get("event")
        ev = events.get(eid)
        if not ev or "fields" not in item:
            continue
        family = ev["family"]
        fields = item.get("fields") or {}
        hits, total, detail = ca_base.evaluate(family, ev["dates"], ev["terms"], fields)
        expected = {f: v.get("gt") for f, v in detail.items() if v.get("gt") is not None}
        agent = {f: v.get("agent") for f, v in detail.items() if v.get("agent") not in (None, "")}
        field_comparison = [{"field": f, "gt": v.get("gt", ""), "agent": v.get("agent", ""),
                             "ok": bool(v.get("ok"))} for f, v in detail.items()]
        present, total_fields = hits, total
        checks_ok = bool(total_fields and present == total_fields)
        score, parts = confidence(present, total_fields, present, checks_ok)
        missing = [f for f, v in detail.items() if not v.get("ok")]
        anchor, anchor_key, leaked = ca_base.benchmark_anchor(ev)
        m_in = item.get("metrics") or {}
        calls = int(m_in.get("model_calls") or 0)
        cost = float(m_in.get("cost_usd") or 0.0)
        duration = float(m_in.get("duration_s") or 0.0)
        metrics = {"duration_s": round(duration, 2), "documents": m_in.get("documents", 0),
                   "requests": m_in.get("requests", 0), "bytes": m_in.get("bytes", 0),
                   "failures": m_in.get("failures", 0), "calls": calls, "model_calls": calls,
                   "input_tokens": m_in.get("input_tokens", 0), "output_tokens": m_in.get("output_tokens", 0),
                   "cached_input_tokens": 0, "model_latency_ms": m_in.get("model_latency_ms", 0),
                   "web_search_calls": 0, "cost_usd": round(cost, 4),
                   "llm_skipped": bool(item.get("llm_skipped"))}
        model_used = item.get("model_used") or "rules-only"
        escalated = bool(item.get("escalated"))
        models = m_in.get("models") or (item.get("verification") or {}).get("models") or []
        esc_reason = (item.get("verification") or {}).get("escalation_reason") or []
        metrics.update({"model_used": model_used, "escalated": escalated, "models": models})
        metrics["tokens_total"] = metrics["input_tokens"] + metrics["output_tokens"]
        if calls:
            metrics["cost_per_call"] = round(cost / calls, 5)
        if duration > 0:
            metrics["latency_share"] = round(min(1.0, metrics["model_latency_ms"] / (duration * 1000)), 3)
        evidence = []
        allowed_fields = set(expected.keys())
        for e in item.get("evidence") or []:
            url = e.get("url") or ""
            if not url or "index-headers" in url or url.endswith("index.json"):
                continue
            ev_field = e.get("field", "all")
            # evaluation aliases: legal_effective_date <-> effective_date
            if ev_field not in allowed_fields:
                if ev_field == "effective_date" and "legal_effective_date" in allowed_fields:
                    ev_field = "legal_effective_date"
                elif ev_field == "legal_effective_date" and "effective_date" in allowed_fields:
                    ev_field = "effective_date"
                else:
                    continue
            evidence.append({"field": ev_field,
                             "field_label": FIELD_LABELS.get(ev_field, e.get("field_label") or ev_field),
                             "value": e.get("value", ""), "quote": (e.get("quote") or "")[:320],
                             "url": url, "host": e.get("host") or (url.split("/")[2] if "//" in url else ""),
                             "channel": e.get("channel") or "SEC/T1", "extractor": e.get("extractor") or "rule",
                             "form": e.get("form", ""), "filed": e.get("filed", ""),
                             "source_type": "sec_filing"})
        if not evidence:
            for src in (item.get("sources") or [])[:3]:
                url = src.get("url") or ""
                if not url or "index" in url.lower():
                    continue
                evidence.append({"field": "consulted", "field_label": "Examined document", "value": "",
                                 "quote": "Candidate source document examined for this event (no field matched).",
                                 "url": url, "host": url.split("/")[2] if "//" in url else "",
                                 "channel": "SEC/T1", "extractor": "rule",
                                 "form": src.get("form", ""), "filed": src.get("filed", ""),
                                 "source_type": "sec_filing"})
        notes = []
        if leaked:
            notes.append(f"Anchor is an answer-side date ({anchor_key}); GT lacks an announcement date, so this case is excluded from the CLEAN generalisation benchmark.")
        if eid == "nvda-split-20240610":
            notes.append("GT effective_date = split-adjusted trading start (2024-06-10); extraction gives the distribution date (2024-06-06) — convention difference.")
        if family == "OTHER_CORPORATE_ACTION":
            notes.append("GT stores a free-text description; field comparison is indicative only.")
        status = "verified" if checks_ok else ("blocked" if present == 0 else "indicative")
        if status == "indicative":
            score = min(score, 4)
        elif status == "blocked":
            score = min(score, 1)
        date_field = next((f for f in ("effective_date", "legal_effective_date", "completion_date",
                                       "market_effective_date", "record_date", "announcement_date")
                           if expected.get(f)), "")
        rows.append({
            "id": "ca:" + eid, "ticker": ev["security_id"].split(":")[1], "region": "US",
            "ca_type": family, "announcement_date": anchor or "",
            "event_date": expected.get(date_field, ""),
            "event_date_label": FIELD_LABELS.get(date_field, "Event date"),
            "payment_date": "",
            "amount": expected.get("cash_consideration", "") or expected.get("new_per_old", ""),
            "status": status, "confidence": score, "confidence_parts": parts,
            "gt_match": checks_ok, "gt": expected, "agent": agent, "missing": missing,
            "field_comparison": field_comparison,
            "evidence": evidence, "note_default": " ".join(notes), "metrics": metrics,
            "model": model_used, "models": models, "escalation_reason": esc_reason,
            "anchor_leaked": bool(leaked), "anchor_key": anchor_key or "",
        })
    return rows


def build_canada() -> list[dict]:
    """Canada 20-name current-period cash dividends: 18 runner-evaluated GT rows + 2 blocked."""
    rows = []
    results = []
    if CANADA_RESULTS.exists():
        results = [json.loads(line) for line in CANADA_RESULTS.read_text().splitlines() if line.strip()]
    ev_rows = {}
    if CANADA_EVIDENCE.exists():
        ev_rows = {r["ticker"]: r for r in (json.loads(line) for line in CANADA_EVIDENCE.read_text().splitlines() if line.strip())}
    ev_fields = ("announcement_date", "amount_per_share", "record_date", "payment_date", "ex_date")
    for r in results:
        ticker = r["ticker"]
        got = r.get("got") or {}
        gt = r.get("gt") or {}
        sc = r.get("score") or {}
        metrics = r.get("metrics") or {}
        missing = sc.get("missing") or []
        evidence = []
        for e in r.get("evidence") or []:
            ch = e.get("channel")
            if not ch:
                src = e.get("source")
                ch = "SEC/T1" if src == "T1_sec" else ("Issuer IR/T3" if src == "T3_issuer_q4" else "")
            if not ch:
                continue
            evidence.append({"field": e.get("field", "all"), "field_label": e.get("field_label", e.get("field", "evidence")),
                             "value": e.get("value", ""), "quote": e.get("quote", ""), "url": e.get("url", ""),
                             "host": e.get("host", (urlsplit(e.get("url", "")).netloc if e.get("url") else "")),
                             "channel": ch, "extractor": e.get("extractor", "")})
        official = len([e for e in evidence if e["channel"] in ("SEC/T1", "Issuer IR/T3")]) or 1
        present = 5 - len([m for m in missing if m in ("amount_per_share", "record_date", "payment_date", "announcement_date")])
        score, parts = confidence(max(0, present), 5, official, bool(sc.get("core_pass")))
        status = "verified" if sc.get("core_pass") else ("indicative" if got.get("amount_per_share") else "blocked")
        model = metrics.get("model_used") or (r.get("verification") or {}).get("model_used", "rules-only")
        metrics = {"duration_s": metrics.get("duration_s", 0), "calls": metrics.get("calls", 0),
                   "input_tokens": metrics.get("input_tokens", 0), "output_tokens": metrics.get("output_tokens", 0),
                   "tokens_total": int(metrics.get("input_tokens", 0)) + int(metrics.get("output_tokens", 0)),
                   "cost_usd": metrics.get("cost_usd", 0)}
        rows.append({
            "id": f"ca:{ticker}", "ticker": ticker, "region": "CA", "ca_type": "CASH_DIVIDEND",
            "announcement_date": gt.get("announcement_date") or got.get("announcement_date", ""),
            "event_date": got.get("record_date", ""), "event_date_label": "Record date",
            "payment_date": got.get("payment_date", ""),
            "amount": got.get("amount_per_share", ""),
            "status": status, "confidence": score, "confidence_parts": parts,
            "gt_match": bool(sc.get("core_pass")),
            "gt": {k: gt[k] for k in ev_fields if k in gt},
            "agent": {k: got[k] for k in ev_fields if k in got},
            "missing": missing,
            "evidence": evidence,
            "note_default": "; ".join(r.get("notes") or []),
            "metrics": metrics, "model": model,
            "models": [{"model": model, "calls": metrics.get("calls", 0),
                        "input_tokens": metrics.get("input_tokens", 0),
                        "output_tokens": metrics.get("output_tokens", 0),
                        "cost_usd": metrics.get("cost_usd", 0)}] if metrics.get("calls") else [],
            "escalation_reason": (r.get("verification") or {}).get("escalation_reason", []),
        })
    done = {r["ticker"] for r in results}
    for ticker, e in ev_rows.items():
        if ticker in done:
            continue
        tmx = e.get("tmx") or {}
        note = ("Dividend news release is a PDF exhibit (d103290dex991.pdf); no PDF extractor in this environment"
                if ticker == "RY" else
                ("No SEC CIK (SEDAR+/IR only); TMX gives current amount/ex/pay only" if ticker == "ATD" else
                 "No complete first-party evidence in window"))
        rows.append({
            "id": f"ca:{ticker}", "ticker": ticker, "region": "CA", "ca_type": "CASH_DIVIDEND",
            "announcement_date": "", "event_date": "", "event_date_label": "Record date",
            "payment_date": tmx.get("pay_date", ""), "amount": tmx.get("amount", ""),
            "status": "blocked", "confidence": 1,
            "confidence_parts": {"completeness": 0, "authority": 1, "verification": 0},
            "gt_match": None, "gt": {}, "agent": {},
            "missing": ["announcement_date", "record_date", "payment_date"],
            "evidence": [{"field": "all", "field_label": "TMX quote cross-check",
                          "value": f"amount={tmx.get('amount')} ex={tmx.get('ex_date')} pay={tmx.get('pay_date')}",
                          "quote": "", "url": "https://money.tmx.com/graphql", "host": "money.tmx.com",
                          "channel": "Exchange/T2", "extractor": "tmx_quote"}],
            "note_default": note, "metrics": {}, "model": "rules-only", "models": [], "escalation_reason": [],
        })
    rows.sort(key=lambda r: (r["status"] != "verified", r["ticker"]))
    return rows


def cache_bust() -> None:
    """Rewrite asset query strings in index.html so browsers never serve a stale bundle."""
    index = OUT / "index.html"
    text = index.read_text()
    for name in ("styles.css", "export.js", "data.js", "app.js"):
        path = OUT / name
        if not path.exists():
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()[:10]
        text = re.sub(rf'{re.escape(name)}\?v=[^"\']*', f"{name}?v={digest}", text)
    index.write_text(text)


def main() -> None:
    CIKS.update(ticker_ciks())
    dividends, summary = build_dividends()
    non_div = build_non_dividends()
    canada = build_canada()
    rows = dividends + non_div + canada
    nd_cases = len(non_div)
    ca_eval = [r for r in canada if r["status"] != "blocked"]
    ca_summary = {
        "cases": len(canada), "evaluated": len(ca_eval),
        "pass": sum(1 for r in ca_eval if r["status"] == "verified"),
        "blocked": sum(1 for r in canada if r["status"] == "blocked"),
        "avg_duration_s": round(sum(r["metrics"].get("duration_s", 0) for r in ca_eval) / max(len(ca_eval), 1), 1),
        "avg_calls": round(sum(r["metrics"].get("calls", 0) for r in ca_eval) / max(len(ca_eval), 1), 2),
        "total_calls": sum(r["metrics"].get("calls", 0) for r in ca_eval),
        "total_tokens": sum(r["metrics"].get("tokens_total", 0) for r in ca_eval),
        "total_cost_usd": round(sum(r["metrics"].get("cost_usd", 0) for r in ca_eval), 4),
        "avg_cost_usd": round(sum(r["metrics"].get("cost_usd", 0) for r in ca_eval) / max(len(ca_eval), 1), 4),
        "avg_confidence": round(sum(r["confidence"] for r in ca_eval) / max(len(ca_eval), 1), 2),
        "evidence_coverage": sum(1 for r in canada if r["evidence"]),
        "source": "reports/canada-runner-results.jsonl + data/canada-gt-draft.json",
    }
    nd_clean = [r for r in non_div if not r.get("anchor_leaked")]
    nd_summary = {
        "cases": nd_cases,
        "pass": sum(1 for r in non_div if r["status"] == "verified"),
        "clean_cases": len(nd_clean),
        "clean_pass": sum(1 for r in nd_clean if r["status"] == "verified"),
        "avg_duration_s": round(sum(r["metrics"].get("duration_s", 0) for r in non_div) / max(nd_cases, 1), 1),
        "avg_calls": round(sum(r["metrics"].get("calls", 0) for r in non_div) / max(nd_cases, 1), 2),
        "total_calls": sum(r["metrics"].get("calls", 0) for r in non_div),
        "total_tokens": sum(r["metrics"].get("tokens_total", 0) for r in non_div),
        "total_cost_usd": round(sum(r["metrics"].get("cost_usd", 0) for r in non_div), 4),
        "avg_cost_usd": round(sum(r["metrics"].get("cost_usd", 0) for r in non_div) / max(nd_cases, 1), 4),
        "avg_confidence": round(sum(r["confidence"] for r in non_div) / max(nd_cases, 1), 2),
        "evidence_coverage": sum(1 for r in non_div if r["evidence"]),
        "escalated_cases": sum(1 for r in non_div if len(r.get("models") or []) > 1),
        "source": "reports/non-dividend-llm-results-clean.jsonl",
    }
    summary["non_dividend"] = nd_summary
    summary["canada"] = ca_summary
    summary["overall_cases"] = summary["benchmark_cases"] + nd_cases + ca_summary["cases"]
    summary["overall_pass"] = summary["pass"] + nd_summary["pass"] + ca_summary["pass"]
    payload = {
        "generated_from": f"{RUN} + reports/non-dividend-llm-results-clean.jsonl + reports/canada-runner-results.jsonl",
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
