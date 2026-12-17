#!/usr/bin/env python3
"""Unified CA task runner.

Runs one event of any CA family through the same first-party document set and,
optionally, one LLM pass driven by d2d/ai/task_profiles.py. Rule extraction from
ca_extract.py is the deterministic baseline; the LLM only runs when the rule pass
has not filled the family's core fields, and every extracted field carries the
source document URL + supporting sentence as evidence.

Usage:
  python3 tools/run_ca_agent.py --llm                    # all non-dividend events
  python3 tools/run_ca_agent.py --only crwd-split-20260701 --llm
  python3 tools/run_ca_agent.py --llm --workers 4
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tools.run_other_ca as base  # noqa: E402
from d2d.ai import task_profiles  # noqa: E402
from d2d import ca_pilot  # noqa: E402
from d2d.sources import ca_extract  # noqa: E402

RULE = {"STOCK_SPLIT": ca_extract.split_fields, "MERGER": ca_extract.merger_fields,
        "SPIN_OFF": ca_extract.spin_fields, "BUYBACK": ca_pilot.extract_buyback}
PROFILE = {"STOCK_SPLIT": "split", "MERGER": "merger", "SPIN_OFF": "spin_off",
           "BUYBACK": "buyback",
           "OTHER_CORPORATE_ACTION": "other", "CASH_DIVIDEND": "dividend"}
FIELD_LABELS = {
    "ticker": "Ticker", "new_per_old": "Split ratio", "announcement_date": "Announcement date",
    "record_date": "Record date", "pay_date": "Pay date", "effective_date": "Effective date",
    "legal_effective_date": "Legal effective date", "market_effective_date": "Market effective date",
    "target": "Target company", "cash_consideration": "Cash consideration",
    "completion_date": "Completion date", "parent_ticker": "Parent ticker",
    "child_ticker": "Child ticker", "description": "Description",
    "event_stage": "Event stage", "buyback_method": "Buyback method",
    "authorization_amount": "Authorization amount", "currency": "Currency",
    "price_range": "Price range", "expiration_date": "Expiration date",
    "program_term": "Program term", "status": "Status",
    "direction": "Split direction", "split_ratio": "Split ratio",
    "split_ratio_direction": "Split ratio direction",
    "parent": "Parent", "subsidiary": "Subsidiary",
    "distribution_ratio": "Distribution ratio",
}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
WORD_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
            "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "twenty": 20}
# Core fields a family must have before the LLM pass can be skipped.
CORE_FIELDS = {
    "STOCK_SPLIT": (("new_per_old",), ("announcement_date",),
                    ("effective_date", "legal_effective_date"), ("record_date", "market_effective_date")),
    "MERGER": (("target",), ("cash_consideration",), ("completion_date",)),
    "SPIN_OFF": (("parent_ticker",), ("child_ticker",), ("completion_date",)),
    "BUYBACK": (("event_stage",), ("buyback_method",),
                ("authorization_amount", "price_range"), ("currency",)),
}
FIELD_HINTS = {
    "announcement_date": (r"announc|declar|approv|board of directors", r"will pay|to be paid"),
    "record_date": (r"record date|of record|record holder|holders of record", r"close of business"),
    "pay_date": (r"payable|payment date|paid on", r"to be paid|will pay"),
    "effective_date": (r"effective time|became effective|to effect|distributed|distribution date", r"effect|complet"),
    "legal_effective_date": (r"filed an amendment|certificate of amendment|effective time", r"effect"),
    "market_effective_date": (r"split-adjusted|begin trading|commence.*trading|trading.*commence", r"trading|market open"),
    "completion_date": (r"complet|closed|consummat|acquired|separation|spin-off|exchange offer",
                        r"acquisition|distribution date"),
    "target": (r"acqui(?:re|red|sition)|merger|purchase|buyout", r"agreement|transaction"),
    "cash_consideration": (r"cash consideration|purchase price|for (?:approximately )?\$|aggregate consideration|consideration of",
                           r"consideration|acquired|acquisition"),
    "child_ticker": (r"NYSE|Nasdaq|TSX|symbol", r"shares of"),
    "parent_ticker": (r"NYSE|Nasdaq|TSX|symbol", r"common stock"),
    "event_stage": (r"authoriz|tender offer|repurchase program|complet|repurchased",
                    r"buyback|share repurchase"),
    "buyback_method": (r"tender offer|open market|accelerated share repurchase|\bASR\b",
                       r"repurchase|buyback"),
    "authorization_amount": (r"authoriz|repurchase program|buyback|tender offer",
                             r"repurchase|buyback"),
    "price_range": (r"per share|tender offer|price range", r"offer"),
    "expiration_date": (r"expire|expiration date", r"tender offer|program"),
    "program_term": (r"program|repurchase|buyback", r"expiration|term|years"),
}
_TLS = threading.local()


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def model_client():
    load_env(ROOT / ".env.ca-evidence")
    from d2d.ai.client import EnvHttpClient
    client = EnvHttpClient.from_env()
    if getattr(client, "unavailable", False):
        return None
    return client


def _worker_client():
    client = getattr(_TLS, "client", None)
    if client is None:
        client = model_client()
        _TLS.client = client
    return client


def _sentences(text: str) -> list[str]:
    return ca_extract._sentences(text)


def _date_variants(iso: str) -> list[str]:
    try:
        year, month, day = (int(x) for x in iso.split("-"))
    except (ValueError, AttributeError):
        return [iso]
    name = MONTHS[month - 1]
    abbr = name[:3]
    return [rf"{name}\s+{day},\s*{year}", rf"{abbr}\.?\s+{day},\s*{year}", iso]


def _ratio_variants(value: str) -> list[str]:
    m = re.match(r"(\d+)\s*-?\s*for\s*-?\s*(\d+)", str(value), re.I)
    if not m:
        return [str(value)]
    a, b = m.group(1), m.group(2)
    words = {str(v): k for k, v in WORD_NUM.items()}
    out = {f"{a}-for-{b}", f"{a} for {b}", f"{a}-to-{b}", f"{a}:{b}"}
    if a in words and b in words:
        out |= {f"{words[a]}-for-{words[b]}", f"{words[a]} for {words[b]}",
                f"{words[a]}-for-{b}", f"{a}-for-{words[b]}"}
    return sorted(out, key=len, reverse=True)


def _search_positions(field: str, value, text: str) -> list[int]:
    raw = str(value).strip()
    if not raw:
        return []
    patterns: list[str] = []
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        patterns = _date_variants(raw)
    elif field == "new_per_old":
        patterns = _ratio_variants(raw)
    elif field in ("cash_consideration", "authorization_amount"):
        m = re.search(r"(\d[\d,.]*)\s*(million|billion)?", raw, re.I)
        if m:
            num = re.escape(m.group(1)).replace(r"\.", r"[.,]?").replace(",", r",?")
            patterns = [rf"\$\s*{num}\s*(?:million|billion)", rf"\$\s*{num}"]
        else:
            patterns = [re.escape(raw)]
    else:
        patterns = [re.escape(raw)]
        words = [w for w in re.split(r"\s+", raw) if len(w) > 3]
        if len(words) >= 2:
            patterns.append(re.escape(" ".join(words[:2])))
    positions: set[int] = set()
    for pat in patterns:
        try:
            for m in re.finditer(pat, text, re.I):
                positions.add(m.start())
                if len(positions) > 60:
                    break
        except re.error:
            continue
        if positions:
            break
    return sorted(positions)


def _quote_at(text: str, pos: int, limit: int = 320) -> str:
    start = max(text.rfind(". ", 0, pos), text.rfind("\n", 0, pos), text.rfind("; ", 0, pos)) + 1
    start = max(start, pos - 180)  # ensure the matched value stays inside the quote
    end = text.find(". ", pos)
    if end == -1 or end - start > limit:
        end = min(len(text), pos + 220)
    else:
        end += 1
    return re.sub(r"\s+", " ", text[start:end]).strip()[:limit]


def _value_in_quote(field: str, value, quote: str) -> bool:
    raw = str(value).strip()
    low = quote.lower()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        return any(re.search(v, quote, re.I) for v in _date_variants(raw))
    if field == "new_per_old":
        return any(v.lower() in low for v in _ratio_variants(raw))
    if field in ("cash_consideration", "authorization_amount"):
        m = re.search(r"(\d[\d,.]*)", raw)
        return bool(m and ("$" in low) and m.group(1).replace(",", "") in low.replace(",", ""))
    tokens = [w.lower() for w in raw.split() if len(w) > 3]
    if tokens:
        return any(t in low for t in tokens)
    return raw.lower() in low


def _quote_for(field: str, value, text: str) -> tuple[str, tuple[bool, bool, bool]]:
    """Return (quote, (value_ok, strong_hint_ok, weak_hint_ok)) for the best match."""
    positions = _search_positions(field, value, text)
    if not positions:
        return "", (False, False, False)
    hints = FIELD_HINTS.get(field)
    best = None
    for pos in positions[:20]:
        quote = _quote_at(text, pos)
        value_ok = _value_in_quote(field, value, quote)
        if hints:
            strong_ok = bool(re.search(hints[0], quote, re.I))
            weak_ok = strong_ok or bool(re.search(hints[1], quote, re.I))
        else:
            strong_ok = weak_ok = True
        score = (value_ok, strong_ok, weak_ok)
        if best is None or score > best[0]:
            best = (score, quote)
            if value_ok and strong_ok:
                break
    return (best[1], best[0]) if best else ("", (False, False, False))


def _build_evidence(got: dict, docs: list[dict], llm_quotes: dict, rule_keys: set[str]) -> list[dict]:
    evidence, seen = [], set()
    for field, value in got.items():
        if value in (None, "") or field in ("tickers", "children", "child_name"):
            continue
        best = None  # (score, doc, quote)
        for doc in docs:
            quote, score = _quote_for(field, value, doc["text"])
            if not quote:
                continue
            if best is None or score > best[0]:
                best = (score, doc, quote)
                if score[0] and score[1]:
                    break
        if best is None and field in (llm_quotes or {}):
            quote = str(llm_quotes.get(field) or "").strip()
            if quote:
                doc = next((d for d in docs if quote[:60].lower() in d["text"].lower()), docs[0] if docs else None)
                if doc:
                    best = ((True, False, False), doc, quote[:320])
        if best is None:
            continue
        score, doc, quote = best
        key = (field, doc["url"], str(value))
        if key in seen:
            continue
        seen.add(key)
        host = doc["url"].split("/")[2] if "//" in doc["url"] else ""
        evidence.append({
            "field": field, "field_label": FIELD_LABELS.get(field, field), "value": str(value),
            "quote": quote, "url": doc["url"], "host": host, "form": doc["form"],
            "filed": doc["filed"], "channel": "SEC/T1",
            "extractor": "rule" if field in rule_keys else "llm",
            "match_quality": "strong" if score[0] and score[1] else "weak",
        })
    return evidence


def _rule_complete(family: str, got: dict) -> bool:
    required = CORE_FIELDS.get(family)
    if not required:
        return False
    return all(any(str(got.get(k) or "").strip() for k in group) for group in required)


def llm_extract(client, profile: str, event: dict, docs: list[dict]) -> tuple[dict, dict, dict]:
    fields = task_profiles.fields_for(profile)
    n_docs = 5 if event["family"] == "MERGER" else 4
    n_chars = 9000 if event["family"] == "MERGER" else 8000
    excerpts = []
    for doc in docs[:n_docs]:
        excerpts.append(f"--- {doc['form']} {doc['filed']} {doc['url']}\n{doc['text'][:n_chars]}")
    # NOTE: never include the event id or any GT-derived date in the prompt.
    user = (f"Task: identify {event['family'].lower().replace('_', ' ')} for ticker {event['ticker']}. "
            f"Task date (known before extraction): {event['anchor']}\n"
            f"Fields to fill: {', '.join(fields)}\n\n"
            "Primary documents (SEC / issuer):\n" + "\n\n".join(excerpts) +
            "\n\nReturn JSON: {\"fields\": {field: value}, \"quotes\": {field: exact sentence}}")
    started = time.monotonic()
    response = client.complete(system=task_profiles.prompt_for(profile) or "Extract fields from the documents.",
                               user=user, max_output_tokens=900, timeout=120)
    latency = int((time.monotonic() - started) * 1000)
    text = getattr(response, "text", "") or ""
    match = re.search(r"\{.*\}", text, re.S)
    parsed = json.loads(match.group(0)) if match else {}
    tokens_in = int(getattr(response, "input_tokens", 0) or 0)
    tokens_out = int(getattr(response, "output_tokens", 0) or 0)
    latency = int(getattr(response, "latency_ms", latency) or latency)
    cost = (tokens_in * 2.0 + tokens_out * 10.0) / 1_000_000  # gpt-6.1-sol price table
    return (parsed.get("fields", {}), parsed.get("quotes", {}) or {},
            {"calls": 1, "input_tokens": tokens_in, "output_tokens": tokens_out,
             "model_latency_ms": latency, "cost_usd": round(cost, 6)})


def process_event(ev: dict, cmap: dict, titles: dict, use_llm: bool) -> dict | None:
    ticker = ev["security_id"].split(":")[1]
    anchor, anchor_key, anchor_leaked = base.benchmark_anchor(ev)
    if not anchor:
        return {"event": ev["id"], "family": ev["family"], "skipped": "no_anchor_date"}
    started = time.monotonic()
    base.reset_stats()
    day = base.dt.date.fromisoformat(anchor)
    lookback = 365 if ev["family"] in ("MERGER", "SPIN_OFF") else 180
    lookahead = 90 if ev["family"] in ("MERGER", "SPIN_OFF") else 30
    docs = base.documents_for(cmap[ticker], day - base.dt.timedelta(days=lookback),
                              day + base.dt.timedelta(days=lookahead), anchor=day,
                              max_filings=10 if ev["family"] == "MERGER" else 8)
    got: dict = {}
    rule_keys: set[str] = set()

    def _set_rule(fields: dict) -> None:
        for key, value in fields.items():
            if key not in got:
                got[key] = value
                rule_keys.add(key)

    if ev["family"] == "SPIN_OFF":
        spin_completion_candidates = []
        for doc in docs:
            sub = ca_extract.spin_fields(doc["text"])
            if sub.get("completion_date"):
                spin_completion_candidates.append(sub["completion_date"])
            low = doc["text"].lower()
            if re.search(r"complet(?:ed|ion)", low) and re.search(r"separation|spin|exchange offer", low):
                spin_completion_candidates.append(doc["filed"])
            for sent in ca_extract._sentences(doc["text"]):
                if re.search(r"complet", sent, re.I) and re.search(r"separation|spin|exchange offer", sent, re.I):
                    for _s, _e, iso in ca_extract.dates_in(sent):
                        spin_completion_candidates.append(iso)
        chosen_completion = ca_extract.pick_spin_completion(spin_completion_candidates, anchor)
        if chosen_completion:
            _set_rule({"completion_date": chosen_completion})
    if ev["family"] == "MERGER":
        merger_candidates = []
        for doc in docs:
            sub = ca_extract.merger_fields(doc["text"], anchor)
            if sub:
                merger_candidates.append((doc["filed"], sub))
        chosen = ca_extract.pick_merger(merger_candidates, anchor)
        _set_rule({key: value for key, value in chosen.items() if value})
    for doc in docs:
        # splits need the event anchor to ignore earlier splits in old filings
        if ev["family"] == "STOCK_SPLIT":
            sub = ca_pilot.normalize_split_fields(
                ca_extract.split_fields(doc["text"], anchor))
        elif ev["family"] == "MERGER":
            sub = ca_extract.merger_fields(doc["text"], anchor)
        elif ev["family"] == "SPIN_OFF":
            sub = ca_extract.spin_fields(doc["text"])
            sub.setdefault("parent_ticker", ticker.upper())
            for exchange_ticker in sub.get("tickers") or []:
                if exchange_ticker != ticker.upper():
                    sub["child_ticker"] = exchange_ticker
                    break
            for name in sub.get("children") or [sub.get("child_name")]:
                if sub.get("child_ticker"):
                    break
                child = base.ticker_for_name(name, titles)
                if child and child != ticker.upper():
                    sub["child_ticker"] = child
                    break
            sub = ca_pilot.normalize_spinoff_fields(sub, parent=ticker)
        else:
            rule = RULE.get(ev["family"])
            sub = rule(doc["text"]) if rule else {}
        _set_rule(sub)

    metrics = {"duration_s": round(time.monotonic() - started, 2), "documents": len(docs),
               "requests": 0, "bytes": 0, "model_calls": 0, "input_tokens": 0,
               "output_tokens": 0, "cost_usd": 0.0}
    llm_quotes: dict = {}
    llm_skipped = True
    if use_llm:
        client = _worker_client()
        if client and not _rule_complete(ev["family"], got):
            profile = PROFILE[ev["family"]]
            if ev["family"] == "MERGER":
                keys = ("acquire", "acquisition", "merger", "consideration", "per share",
                        "tender", "closing", "completed", "purchase price", "transaction")
                docs = sorted(docs, key=lambda d: (abs((base.dt.date.fromisoformat(d["filed"]) - day).days),
                                                   -sum(d["text"].lower().count(k) for k in keys)))
            ctx = {"id": ev["id"], "family": ev["family"], "ticker": ticker, "anchor": anchor}
            fields, llm_quotes, usage = llm_extract(client, profile, ctx, docs)
            for k, v in fields.items():
                if k in task_profiles.fields_for(profile) and v not in (None, ""):
                    got.setdefault(k, v)
            llm_skipped = False
            metrics.update({"model_calls": usage["calls"], "input_tokens": usage["input_tokens"],
                            "output_tokens": usage["output_tokens"],
                            "cost_usd": usage.get("cost_usd", 0.0),
                            "model_latency_ms": usage["model_latency_ms"]})
    stats = base.get_stats()
    metrics.update({"duration_s": round(time.monotonic() - started, 2),
                    "requests": stats.get("requests", 0), "bytes": stats.get("bytes", 0)})
    evidence = _build_evidence(got, docs, llm_quotes, rule_keys)
    sources = [{"url": d["url"], "form": d["form"], "filed": d["filed"]}
               for d in docs[:6] if "index" not in d["url"].lower()]
    return {"event": ev["id"], "family": ev["family"], "profile": PROFILE[ev["family"]],
            "fields": got, "evidence": evidence, "sources": sources, "llm_skipped": llm_skipped,
            "anchor_key": anchor_key, "anchor_leaked": anchor_leaked,
            "metrics": metrics}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--llm", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    events = [e for e in base.load_events(ROOT / "data/ground-truth.sqlite")
              if e["family"] != "CASH_DIVIDEND"]
    if args.only:
        events = [e for e in events if e["id"] == args.only]
    if args.limit:
        events = events[: args.limit]
    cmap = base.cik_map()
    titles = base.title_map() if any(e["family"] == "SPIN_OFF" for e in events) else {}
    if args.llm:
        _worker_client()  # fail fast if the client is misconfigured
    workers = max(1, args.workers)
    if workers == 1 or len(events) == 1:
        for ev in events:
            result = process_event(ev, cmap, titles, args.llm)
            if result:
                print(json.dumps(result, ensure_ascii=False), flush=True)
        return
    results: list[dict] = [None] * len(events)  # type: ignore[list-item]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        future_map = {pool.submit(process_event, ev, cmap, titles, args.llm): idx
                      for idx, ev in enumerate(events)}
        for future, idx in future_map.items():
            results[idx] = future.result()
    for result in results:
        if result:
            print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
