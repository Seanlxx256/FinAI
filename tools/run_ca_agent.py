#!/usr/bin/env python3
"""Unified CA task runner (first slice).

Runs one event of any CA family through the same first-party document set and,
optionally, one LLM pass driven by d2d/ai/task_profiles.py. Rule extraction from
ca_extract.py is the deterministic baseline; the LLM fills fields the rules miss
and its usage (tokens/latency) is recorded like the dividend agent does.

Usage:
  python3 tools/run_ca_agent.py --limit 1 --llm
  python3 tools/run_ca_agent.py --only crwd-split-20260701 --llm
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tools.run_other_ca as base  # noqa: E402
from d2d.ai import task_profiles  # noqa: E402
from d2d.sources import ca_extract  # noqa: E402

RULE = {"STOCK_SPLIT": ca_extract.split_fields, "MERGER": ca_extract.merger_fields,
        "SPIN_OFF": ca_extract.spin_fields}
PROFILE = {"STOCK_SPLIT": "split", "MERGER": "merger", "SPIN_OFF": "spin_off",
           "OTHER_CORPORATE_ACTION": "other", "CASH_DIVIDEND": "dividend"}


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


def llm_extract(client, profile: str, event: dict, docs: list[dict]) -> tuple[dict, dict]:
    fields = task_profiles.fields_for(profile)
    excerpts = []
    for doc in docs[:6]:
        excerpts.append(f"--- {doc['form']} {doc['filed']} {doc['url']}\n{doc['text'][:12000]}")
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
    return parsed.get("fields", {}), {"calls": 1, "input_tokens": tokens_in,
                                      "output_tokens": tokens_out, "model_latency_ms": latency,
                                      "cost_usd": round(cost, 6)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--llm", action="store_true")
    args = ap.parse_args()
    events = [e for e in base.load_events(ROOT / "data/ground-truth.sqlite")
              if e["family"] != "CASH_DIVIDEND"]
    if args.only:
        events = [e for e in events if e["id"] == args.only]
    if args.limit:
        events = events[: args.limit]
    cmap = base.cik_map()
    titles = base.title_map() if any(e["family"] == "SPIN_OFF" for e in events) else {}
    client = model_client() if args.llm else None
    for ev in events:
        ticker = ev["security_id"].split(":")[1]
        anchor, anchor_key, anchor_leaked = base.benchmark_anchor(ev)
        if not anchor:
            print(json.dumps({"event": ev["id"], "family": ev["family"], "skipped": "no_anchor_date"}))
            continue
        started = time.monotonic()
        base.STATS.update(requests=0, bytes=0, failures=0)
        day = base.dt.date.fromisoformat(anchor)
        # merger / spin-off anchors often sit at the completion date, so the
        # announcement filing can be up to a year earlier: widen those windows.
        lookback = 365 if ev["family"] in ("MERGER", "SPIN_OFF") else 180
        lookahead = 90 if ev["family"] in ("MERGER", "SPIN_OFF") else 30
        docs = base.documents_for(cmap[ticker], day - base.dt.timedelta(days=lookback),
                                  day + base.dt.timedelta(days=lookahead), anchor=day,
                                  max_filings=10 if ev["family"] == "MERGER" else 8)
        got = {}
        spin_completion_candidates = []
        if ev["family"] == "SPIN_OFF":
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
                got["completion_date"] = chosen_completion
        if ev["family"] == "MERGER":
            merger_candidates = []
            for doc in docs:
                sub = ca_extract.merger_fields(doc["text"], anchor)
                if sub:
                    merger_candidates.append((doc["filed"], sub))
            chosen = ca_extract.pick_merger(merger_candidates, anchor)
            for key, value in chosen.items():
                if value:
                    got[key] = value
        for doc in docs:
            # splits need the event anchor to ignore earlier splits in old filings
            if ev["family"] == "STOCK_SPLIT":
                sub = ca_extract.split_fields(doc["text"], anchor)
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
            else:
                rule = RULE.get(ev["family"])
                sub = rule(doc["text"]) if rule else {}
            for k, v in sub.items():
                got.setdefault(k, v)
        metrics = {"duration_s": round(time.monotonic() - started, 2), "documents": len(docs),
                   "requests": base.STATS["requests"], "bytes": base.STATS["bytes"],
                   "model_calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}
        if client:
            profile = PROFILE[ev["family"]]
            if ev["family"] == "MERGER":
                # rank documents by deal-term keywords so the announcement 8-K and
                # its EX-99.1 reach the LLM prompt before earnings filings
                keys = ("acquire", "acquisition", "merger", "consideration", "per share",
                        "tender", "closing", "completed", "purchase price", "transaction")
                docs = sorted(docs, key=lambda d: (abs((base.dt.date.fromisoformat(d["filed"]) - day).days),
                                                   -sum(d["text"].lower().count(k) for k in keys)))
            ctx = {"id": ev["id"], "family": ev["family"], "ticker": ticker, "anchor": anchor}
            fields, usage = llm_extract(client, profile, ctx, docs)
            for k, v in fields.items():
                if k in task_profiles.fields_for(profile) and v not in (None, ""):
                    got.setdefault(k, v)
            metrics.update({"model_calls": usage["calls"], "input_tokens": usage["input_tokens"],
                            "output_tokens": usage["output_tokens"],
                            "cost_usd": usage.get("cost_usd", 0.0),
                            "model_latency_ms": usage["model_latency_ms"]})
        print(json.dumps({"event": ev["id"], "family": ev["family"], "profile": PROFILE[ev["family"]],
                          "fields": got, "anchor_key": anchor_key, "anchor_leaked": anchor_leaked,
                          "metrics": metrics}, ensure_ascii=False))


if __name__ == "__main__":
    main()
