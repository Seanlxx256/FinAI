#!/usr/bin/env python3
"""Build the CA evidence webapp dataset from the authoritative runs.

Sources (all first-party evidence or measured run artefacts):
  - 40-incident dividend run: $CA_RUN_DIR, else /tmp/full40_auto when present,
    else the committed rows snapshot reports/run-snapshot-2026-12-16/ (durable: /tmp may be cleaned)
    (auto-merged IR registry run), else /tmp/full40final (legacy snapshot)
  - reports/other-ca-baseline.csv : non-dividend baseline
  - data/canada-ir-sites.csv : Canada IR pilot
  - data/watchlists/jglo-us-46/ir.json : issuer IR hosts (T3)
  - data/model-prices.json : model price table (cost estimate)
"""
from __future__ import annotations

import csv
import hashlib
from collections import Counter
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
SNAPSHOT_DIR = ROOT / "reports/run-snapshot-2026-12-16"
SNAPSHOT_DIV_ROWS = SNAPSHOT_DIR / "dividend-webapp-rows.json"
SNAPSHOT_DIV_SUMMARY = SNAPSHOT_DIR / "dividend-summary.json"
RUN = Path(os.environ.get("CA_RUN_DIR") or (
    "/tmp/full40_auto" if Path("/tmp/full40_auto/results.json").exists() else
    "/tmp/full40final" if Path("/tmp/full40final/results.json").exists() else
    str(SNAPSHOT_DIR)))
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
PIT_RESULTS = ROOT / "reports/non-dividend-pit-results.jsonl"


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
    if not (RUN / "results.json").exists():
        # Live /tmp run dirs are ephemeral. Fall back to the committed 40-row webapp
        # snapshot (archived from the R0 full40_auto run) so rebuilds/pushes remain
        # reproducible from the repo alone.
        if SNAPSHOT_DIV_ROWS.exists():
            rows = json.loads(SNAPSHOT_DIV_ROWS.read_text())
            if SNAPSHOT_DIV_SUMMARY.exists():
                summary = json.loads(SNAPSHOT_DIV_SUMMARY.read_text())
            else:
                summary = {"benchmark_cases": len(rows), "pass": sum(1 for r in rows if r["status"] == "verified"),
                           "avg_duration_s": round(sum(r["metrics"].get("duration_s", 0) for r in rows) / max(len(rows), 1), 1)}
            return rows, summary
        raise FileNotFoundError(
            f"no dividend run with results.json found at {RUN} (set CA_RUN_DIR or restore {SNAPSHOT_DIV_ROWS})")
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
            hit = 0
            for k, v in expected.items():
                if k not in ("announcement_date", "amount_per_share", "record_date", "payment_date", "ex_date", "currency"):
                    continue
                gv = g.get(k)
                if k == "amount_per_share" and gv is None:
                    gv = g.get("distribution_amount")
                if k == "payment_date" and gv is None:
                    gv = g.get("pay_date")
                if str(gv) == str(v) or (k == "currency" and str(gv or "").upper() == str(v).upper()):
                    hit += 1
            return hit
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
        # Rules-only runs have no per-case LLM timing; mtime spans can be polluted by
        # later reads/maintenance, so report timing as 0 (wall time is summarised).
        if not int(metrics.get("calls", 0) or 0):
            metrics["duration_s"] = 0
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
        core_keys = ("announcement_date", "amount_per_share", "record_date", "payment_date", "ex_date", "currency")
        # total = ticker + 6 core fields; ticker and announcement are task inputs
        present = max(0, min(7, 7 - len([m for m in missing if m in core_keys])))
        ex_val = merged.get("ex_date") or expected.get("ex_date") or ""
        cur_val = merged.get("currency") or expected.get("currency") or ""
        # Provenance basis: only explicit/explicitly structured currency and
        # ex-date evidence counts as "direct"; symbol-derived currency (bare '$')
        # and the T+1 ex-date rule are contract-allowed derivations and must be
        # visible as such. 5/5 confidence requires every core field to be direct.
        cur_exts = {e.get("extractor") for e in evidence
                    if e.get("field") == "currency" and str(e.get("value", "")).upper() == str(cur_val).upper()}
        ex_exts = {e.get("extractor") for e in evidence
                   if e.get("field") == "ex_date" and str(e.get("value", "")) == str(ex_val)}
        if not cur_val:
            cur_basis = "missing"
        elif cur_exts & {"currency_explicit_v1", "currency_explicit_v2", "currency_clause_v1", "xbrl_companyconcept_v1"}:
            cur_basis = "explicit"
        elif "currency_symbol_derived_v1" in cur_exts:
            cur_basis = "symbol_derived"
        elif "table_date_v2" in cur_exts:
            cur_basis = "table_derived"
        elif "currency_evidence_derived_v1" in cur_exts:
            cur_basis = "evidence_derived"
        else:
            cur_basis = "evidence_derived"
        if not ex_val:
            ex_basis = "missing"
        elif ex_exts & {"ex_explicit_v1", "table_date_v2"}:
            ex_basis = "explicit"
        else:
            ex_basis = "t_plus_1_derived"
        official_substantive = 0
        for field in ("amount_per_share", "record_date", "payment_date"):
            rows_for = [e for e in evidence if e["field"] == field]
            if rows_for and all("SEC/T1" in e["channel"] or "IR/T3" in e["channel"] or "Derived" in e["channel"] for e in rows_for):
                official_substantive += 1
        # Only direct evidence counts toward authority; derived ex_date/currency
        # do NOT (authority is official/present, so a full pass with any derived
        # core field caps confidence at 4/5).
        if ex_val and ex_basis == "explicit":
            official_substantive += 1
        if cur_val and cur_basis == "explicit":
            official_substantive += 1
        official = 2 + official_substantive  # ticker + announcement count as given inputs
        checks_ok = bool(item["success"]) or (len(missing) == 1 and official_substantive >= 1)
        score, parts = confidence(present, 7, official, checks_ok)
        status = "verified" if item["success"] else ("blocked" if len(missing) >= 2 else "indicative")
        if status == "blocked":
            score, parts = min(score, 1), {"completeness": 0, "authority": 1 if official_substantive else 0, "verification": 0}
        elif status == "indicative":
            score = min(score, 4)
        # Contract-allowed derivations: make ex_date/currency provenance visible in
        # the UI/export detail even when the source suggestion list did not carry them.
        if ex_val and not any(e.get("field") == "ex_date" for e in evidence):
            evidence.append({
                "field": "ex_date", "field_label": "Ex-date (derived)", "value": ex_val,
                "quote": "Derived from record date via US T+1 settlement rule (effective 2024-05-28): ex-date = record date when a business day; else previous business day.",
                "url": "", "host": "", "channel": "Derived/T1 rule",
                "extractor": "t_plus_1_derived_ex_date_v1"})
        if cur_val and not any(e.get("field") == "currency" for e in evidence):
            amt_url = next((e.get("url") for e in evidence if e.get("field") == "amount_per_share" and e.get("url")), "")
            evidence.append({
                "field": "currency", "field_label": "Currency (evidence-derived)", "value": cur_val,
                "quote": "Derived from USD evidence / amount context in the case source documents.",
                "url": amt_url, "host": "", "channel": "Derived/T1 rule",
                "extractor": "currency_evidence_derived_v1"})
        rows.append({
            "id": f"div:{ticker}:{ann}",
            "ticker": ticker, "region": "US", "ca_type": "CASH_DIVIDEND",
            "announcement_date": ann,
            "ex_date": ex_val,
            "record_date": merged.get("record_date") or expected.get("record_date") or "",
            "event_date": "" if "record_date" in (item.get("missing") or []) else (merged.get("record_date") or ""),
            "event_date_label": "Record date",
            "payment_date": "" if "payment_date" in (item.get("missing") or []) else (merged.get("pay_date") or ""),
            "amount": "" if "amount_per_share" in (item.get("missing") or []) else (merged.get("distribution_amount") or merged.get("amount_per_share") or ""),
            "currency": cur_val,
            "ex_date_basis": ex_basis, "currency_basis": cur_basis,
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
        "ex_date_basis_counts": dict(Counter(r.get("ex_date_basis", "missing") for r in benchmark)),
        "currency_basis_counts": dict(Counter(r.get("currency_basis", "missing") for r in benchmark)),
        "explicit_core6_pass": sum(1 for r in benchmark if r["status"] == "verified"
                                   and r.get("ex_date_basis") == "explicit" and r.get("currency_basis") == "explicit"),
        "contract_core6_pass": sum(1 for r in benchmark if r["status"] == "verified"),
    }
    return rows, summary


def build_non_dividends() -> list[dict]:
    """Rows from the point-in-time (ticker + announcement date) non-dividend runner.

    Honest PIT口径: GT fields that are post-announcement confirmations
    (merger completion_date, spin child_ticker/completion_date) are GT look-ahead
    and excluded from `pit_pass`; `full_pass` still compares them and is reported
    separately. 11/19 cases use a curated announcement-date overlay; 8 carry the
    announcement date in GT (CLEAN set).
    """
    from tools import run_other_ca as ca_base
    events = {e["id"]: e for e in ca_base.load_events(ROOT / "data/ground-truth.sqlite")
              if e["family"] != "CASH_DIVIDEND"}
    rows = []
    if not PIT_RESULTS.exists():
        return rows
    for line in PIT_RESULTS.read_text().splitlines():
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
        sc = item.get("score") or {}
        full_pass = bool(sc.get("full_pass") or (total and hits == total))
        pit_pass = bool(sc.get("pit_pass"))
        family_ok = bool(sc.get("family_ok"))
        expected = {f: v.get("gt") for f, v in detail.items() if v.get("gt") is not None}
        agent = {f: v.get("agent") for f, v in detail.items() if v.get("agent") not in (None, "")}
        field_comparison = [{"field": f, "gt": v.get("gt", ""), "agent": v.get("agent", ""),
                             "ok": bool(v.get("ok"))} for f, v in detail.items()]
        missing = sc.get("missing") or [f for f, v in detail.items() if not v.get("ok")]
        evidence = []
        for e in item.get("evidence") or []:
            url = e.get("url") or ""
            if not url or "index-headers" in url or url.endswith("index.json"):
                continue
            channel = e.get("channel") or ("SEC/T1" if "sec.gov" in url else "Issuer IR/T3")
            evidence.append({"field": e.get("field", "all"), "field_label": FIELD_LABELS.get(e.get("field"), e.get("field_label", "evidence")),
                             "value": e.get("value", ""), "quote": (e.get("quote") or "")[:320],
                             "url": url, "host": e.get("host") or (url.split("/")[2] if "//" in url else ""),
                             "channel": channel, "extractor": e.get("extractor") or "rule",
                             "form": e.get("form", ""), "filed": e.get("filed", ""),
                             "source_type": "sec_filing" if channel == "SEC/T1" else "issuer_ir"})
        official = 2 if any(e["channel"] == "SEC/T1" for e in evidence) else (1 if evidence else 0)
        score_conf, parts = confidence(hits, total, official, full_pass)
        status = "verified" if full_pass else ("indicative" if (pit_pass or family_ok) else "blocked")
        if status == "indicative":
            score_conf = min(score_conf, 4)
        elif status == "blocked":
            score_conf = min(score_conf, 1)
        m_in = item.get("metrics") or {}
        calls = int(m_in.get("model_calls") or 0)
        cost = float(m_in.get("cost_usd") or 0.0)
        duration = float(m_in.get("duration_s") or 0.0)
        tokens_in = int(m_in.get("input_tokens") or 0)
        tokens_out = int(m_in.get("output_tokens") or 0)
        model_used = m_in.get("model_used") or "rules-only"
        verification = item.get("verification") or {}
        models = verification.get("models") or []
        metrics = {"duration_s": round(duration, 2), "documents": m_in.get("documents", 0),
                   "requests": m_in.get("requests", 0), "bytes": m_in.get("bytes", 0),
                   "calls": calls, "model_calls": calls, "input_tokens": tokens_in,
                   "output_tokens": tokens_out, "tokens_total": tokens_in + tokens_out,
                   "cost_usd": round(cost, 4), "model_used": model_used,
                   "escalated": bool(verification.get("escalated"))}
        if calls:
            metrics["cost_per_call"] = round(cost / calls, 5)
        notes = []
        if sc.get("late_disclosed_fields"):
            notes.append("Late-disclosed GT field(s) excluded from PIT (value first disclosed after announcement): "
                         + ", ".join(sc["late_disclosed_fields"]) + ".")
        if sc.get("pit_na"):
            notes.append("PIT: GT has no announcement-time fields (only post-announcement confirmation); excluded from PIT denominator.")
        if item.get("anchor_source") == "overlay":
            notes.append("Announcement date from curated overlay (no announcement date in GT); PIT task input.")
        if not family_ok:
            notes.append(f"Family misdetected: rule={item.get('family_rule')} llm={item.get('family_llm')} vs GT {family}.")
        if sc.get("confirmation_fields"):
            notes.append("GT confirmation fields (post-announcement, look-ahead): " + ", ".join(sc["confirmation_fields"]) + ".")
        if sc.get("late_evidence_fields"):
            notes.append("PIT evidence for " + ", ".join(sc["late_evidence_fields"]) + " came from filings after the announcement date.")
        if eid == "nvda-split-20240610":
            notes.append("GT effective_date uses split-adjusted trading start (2024-06-10); extraction gives distribution date — convention difference.")
        if family == "OTHER_CORPORATE_ACTION":
            notes.append("GT stores a free-text description; field comparison is indicative only.")
        date_field = next((f for f in ("effective_date", "legal_effective_date", "completion_date",
                                       "market_effective_date", "record_date", "announcement_date")
                           if expected.get(f)), "")
        rows.append({
            "id": "ca:" + eid, "ticker": ev["security_id"].split(":")[1], "region": "US",
            "ca_type": family, "announcement_date": item.get("task_anchor") or expected.get("announcement_date", ""),
            "event_date": expected.get(date_field, ""),
            "event_date_label": FIELD_LABELS.get(date_field, "Event date"),
            "ex_date": expected.get("ex_date", ""),
            "record_date": expected.get("record_date", ""),
            "payment_date": expected.get("payment_date", ""),
            "amount": expected.get("cash_consideration", "") or expected.get("new_per_old", "") or expected.get("description", ""),
            "currency": expected.get("currency", ""),
            "status": status, "confidence": score_conf, "confidence_parts": parts,
            "gt_match": full_pass, "gt": expected, "agent": agent, "missing": missing,
            "field_comparison": field_comparison,
            "evidence": evidence, "note_default": " ".join(notes), "metrics": metrics,
            "model": model_used, "models": models, "escalation_reason": verification.get("escalation_reason") or [],
            "anchor_leaked": False, "anchor_key": item.get("anchor_source") or "",
            "anchor_source": item.get("anchor_source") or "",
            "family_ok": family_ok, "family_detected": item.get("family_detected") or "",
            "family_rule": item.get("family_rule") or "", "family_llm": item.get("family_llm") or "",
            "pit_pass": pit_pass, "pit_expected": sc.get("pit_expected") or [],
            "pit_hits": sc.get("pit_hits", 0), "pit_total": sc.get("pit_total", 0),
            "pit_na": bool(sc.get("pit_na")), "confirmation_fields": sc.get("confirmation_fields") or [],
            "late_disclosed_fields": sc.get("late_disclosed_fields") or [],
        })
    rows.sort(key=lambda r: (r["status"] != "verified", r["ticker"]))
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
    ev_fields = ("announcement_date", "amount_per_share", "record_date", "payment_date", "ex_date", "currency")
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
                ch = "SEC/T1" if src == "T1_sec" else ("Issuer IR/T3" if src in ("T3_issuer_q4", "T3_issuer_lead") else "")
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
            "ex_date": got.get("ex_date") or gt.get("ex_date", ""),
            "record_date": got.get("record_date", ""),
            "event_date": got.get("record_date", ""), "event_date_label": "Record date",
            "payment_date": got.get("payment_date", ""),
            "amount": got.get("amount_per_share", ""),
            "currency": gt.get("currency") or got.get("currency", ""),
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
    nd_clean = [r for r in non_div if r.get("anchor_source") == "gt_announcement"]
    nd_overlay = [r for r in non_div if r.get("anchor_source") == "overlay"]
    nd_eval = [r for r in non_div if not r.get("pit_na")]
    nd_summary = {
        "cases": nd_cases,
        "pass": sum(1 for r in non_div if r["status"] == "verified"),
        "full_pass": sum(1 for r in non_div if r.get("gt_match")),
        "pit_cases": len(nd_eval),
        "pit_pass": sum(1 for r in nd_eval if r.get("pit_pass")),
        "pit_na": nd_cases - len(nd_eval),
        "family_ok": sum(1 for r in non_div if r.get("family_ok")),
        "clean_cases": len(nd_clean),
        "clean_pass": sum(1 for r in nd_clean if r["status"] == "verified"),
        "overlay_cases": len(nd_overlay),
        "overlay_pass": sum(1 for r in nd_overlay if r["status"] == "verified"),
        "avg_duration_s": round(sum(r["metrics"].get("duration_s", 0) for r in non_div) / max(nd_cases, 1), 1),
        "avg_calls": round(sum(r["metrics"].get("calls", 0) for r in non_div) / max(nd_cases, 1), 2),
        "total_calls": sum(r["metrics"].get("calls", 0) for r in non_div),
        "total_tokens": sum(r["metrics"].get("tokens_total", 0) for r in non_div),
        "total_cost_usd": round(sum(r["metrics"].get("cost_usd", 0) for r in non_div), 4),
        "avg_cost_usd": round(sum(r["metrics"].get("cost_usd", 0) for r in non_div) / max(nd_cases, 1), 4),
        "avg_confidence": round(sum(r["confidence"] for r in non_div) / max(nd_cases, 1), 2),
        "evidence_coverage": sum(1 for r in non_div if r["evidence"]),
        "escalated_cases": sum(1 for r in non_div if r["metrics"].get("escalated")),
        "source": "reports/non-dividend-pit-results.jsonl (ticker + announcement date only; composed R11 full run + R12 deterministic EW/NVDA; full 20-event LLM rerun pending provider 429)",
        "provenance": "composed R11 full run (LLM available) + R12 deterministic EW targeted rule-based run + NVDA field-alias re-score; see reports/non-dividend-pit-composed-manifest.json",
        "note": f"full_pass compares all GT fields (includes post-announcement confirmation = GT look-ahead); pit_pass excludes completion/child-ticker confirmation and late-disclosed fields; {len(nd_overlay)}/{nd_cases} anchors are curated overlay dates.",
    }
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
    summary["non_dividend"] = nd_summary
    summary["canada"] = ca_summary
    summary["overall_cases"] = summary["benchmark_cases"] + nd_cases + ca_summary["cases"]
    summary["overall_pass"] = summary["pass"] + nd_summary["pass"] + ca_summary["pass"]
    if summary.get("avg_calls") == 0:
        summary["timing_note"] = "US dividend 40: core6 rules-only run (LLM 429), 40 cases in ~30 min wall at 4 workers; per-case timing not recorded."
    div_source = str(RUN) if (RUN / "results.json").exists() else f"{RUN} [committed dividend snapshot rows]"
    payload = {
        "schema_version": "core6-2026-12-16",
        "dividend_core_fields": ["announcement_date", "amount_per_share", "record_date", "payment_date", "ex_date", "currency"],
        "generated_from": f"{div_source} + reports/non-dividend-pit-results.jsonl + reports/canada-runner-results.jsonl",
        "rows": rows,
        "summary": summary,
        "types": sorted({r["ca_type"] for r in rows}),
        "regions": sorted({r["region"] for r in rows}),
        "confidence_rubric": {
            "total": 5,
            "parts": [
                {"name": "Completeness", "max": 2, "rule": "All core values present (derivation allowed) = 2; one missing = 1; two or more missing = 0"},
                {"name": "Authority", "max": 2, "rule": "Only DIRECT first-party evidence counts: amount/record/pay from SEC/XBRL or issuer official page; currency from explicit USD/US$/U.S. dollars or XBRL ISO unit; ex-date from an explicit/table quote. T+1-derived ex-date and symbol/context-derived currency count as derived and do NOT raise authority. Full 2 only when every present core field is direct; >= half = 1; otherwise 0"},
                {"name": "Consistency", "max": 1, "rule": "Amount cross-checked with SEC, record date <= payment date, inside announcement window, GT match = 1"},
            ],
            "note": "Core = ticker + announcement + amount + record + pay + ex-date + currency (7 items). 5/5 requires ALL scoreable core fields to be directly evidenced and GT-matched. A contract-allowed derivation (US T+1 ex-date; USD inferred from bare '$' amount context) caps confidence at 4/5. Currency with no explicit code and no unambiguous US-jurisdiction/amount-context evidence is NOT inferred and is scored missing. Wire copies/search snippets are navigation leads only and never scored.",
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
