#!/usr/bin/env python3
"""Search later official SEC filings for open CA event chains.

This is a queue-support tool, not an agent benchmark run.  It uses SEC full-text
search to find later filings for the same CIK/action phrase, fetches the filing
documents, and asks a model only about the still-missing engine fields.  A field
is accepted only when its exact quote appears in a fetched official document.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tools.run_other_ca as base
from d2d.content.parse import parse_document
from tools.run_ca_agent import _worker_client
from tools.verify_ca_engine_gt_v2 import parse_result, quote_present

CHAINS_PATH = ROOT / "data" / "ca-engine-groundtruth-v2-chains.json"
UPDATES_PATH = ROOT / "data" / "ca-engine-groundtruth-v2-chain-updates.json"
AUTO_UPDATES_PATH = ROOT / "data" / "ca-engine-groundtruth-v2-chain-updates-auto.json"
REPORT_PATH = ROOT / "runs" / "ca-chain-later-search-20261216" / "search.json"

ACTION_QUERIES = {
    "REGULAR_CASH_DIVIDEND": ("dividend",),
    "SPECIAL_CASH_DIVIDEND": ('"special dividend"', '"special cash dividend"'),
    "RETURN_OF_CAPITAL": ('"return of capital"', '"tax character"'),
    "STOCK_OR_BONUS_DIVIDEND": ('"stock dividend"', '"bonus issue"'),
    "STOCK_SPLIT_REVERSE": ('"stock split"',),
    "MERGER_AND_ACQUISITION": ("merger", "acquisition"),
    "DEMERGER_OR_SPIN_OFF": ('"spin-off"', '"spin off"', "separation"),
    "RIGHTS_ISSUE": ('"rights offering"', '"rights issue"', '"subscription rights"'),
    "BUYBACK_OR_TENDER": ("repurchase", "buyback"),
    "DELISTING": ("delisting",),
    "TRADING_SUSPENSION": ("suspension",),
}
FORMS_BY_ACTION = {
    "REGULAR_CASH_DIVIDEND": ("8-K", "8-K/A", "10-Q", "10-Q/A", "10-K", "10-K/A", "6-K"),
    "SPECIAL_CASH_DIVIDEND": ("8-K", "8-K/A", "10-Q", "10-Q/A", "10-K", "10-K/A", "6-K"),
    "RETURN_OF_CAPITAL": ("8-K", "8-K/A", "10-Q", "10-Q/A", "10-K", "10-K/A", "6-K"),
    "STOCK_OR_BONUS_DIVIDEND": ("8-K", "8-K/A", "10-Q", "10-Q/A", "10-K", "10-K/A", "6-K"),
    "STOCK_SPLIT_REVERSE": ("8-K", "8-K/A", "10-Q", "10-Q/A", "10-K", "10-K/A", "6-K"),
    "MERGER_AND_ACQUISITION": (
        "8-K", "8-K/A", "10-Q", "10-Q/A", "10-K", "10-K/A", "S-4", "S-4/A",
        "425", "10-12B", "10-12B/A", "SC TO-I", "SC TO-T", "SC 14D9",
        "S-3", "S-3/A", "424B", "424B3", "424B4", "424B5",
        "DEFM14A", "DEF 14A", "DEFA14A", "6-K"),
    "DEMERGER_OR_SPIN_OFF": (
        "8-K", "8-K/A", "10-Q", "10-Q/A", "10-K", "10-K/A", "S-4", "S-4/A",
        "425", "10-12B", "10-12B/A", "SC TO-I", "SC TO-T", "SC 14D9",
        "S-3", "S-3/A", "424B", "424B3", "424B4", "424B5",
        "DEFM14A", "DEF 14A", "DEFA14A", "6-K"),
    "RIGHTS_ISSUE": (
        "8-K", "8-K/A", "10-Q", "10-Q/A", "10-K", "10-K/A",
        "S-3", "S-3/A", "424B", "424B3", "424B4", "424B5", "6-K"),
    "BUYBACK_OR_TENDER": (
        "8-K", "8-K/A", "10-Q", "10-Q/A", "10-K", "10-K/A",
        "SC TO-I", "SC TO-T", "SC 14D9", "6-K"),
    "DELISTING": ("8-K", "8-K/A", "25", "25-NSE", "6-K"),
    "TRADING_SUSPENSION": ("8-K", "8-K/A", "6-K"),
}
STATUSES = {"PRESENT", "NOT_DISCLOSED_AT_ANNOUNCEMENT", "DERIVED", "NOT_APPLICABLE"}


def fetch_filing_docs(cik: str, hit: dict, max_docs: int = 3) -> list[dict]:
    source = hit.get("_source") or {}
    adsh = str(source.get("adsh") or "")
    if not adsh:
        return []
    acc = adsh.replace("-", "")
    base_url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/"
    try:
        idx = json.loads(base.fetch(base_url + "index.json"))
    except Exception:
        return []
    names = [
        item["name"] for item in idx.get("directory", {}).get("item", [])
        if item.get("name", "").endswith((".htm", ".html"))
        and not re.match(r"R\d+\.html?$", item["name"], re.I)
        and "index" not in item["name"].lower()
    ]
    def rank(name):
        low = name.lower()
        if "ex99" in low or "ex-99" in low:
            return 0
        return 1
    names.sort(key=rank)
    docs = []
    for name in names[:max_docs]:
        try:
            raw = base.fetch(base_url + name)
            if not raw:
                continue
            text = parse_document(raw, url=base_url + name)["text"]
        except Exception:
            continue
        docs.append({
            "url": base_url + name,
            "form": source.get("form"),
            "filed": source.get("file_date"),
            "accession": adsh,
            "text": text,
        })
    return docs


def candidate_hits(chain: dict, root: dict, max_hits: int) -> list[dict]:
    cik = root.get("cik")
    if not cik:
        return []
    queries = ACTION_QUERIES.get(chain["action_type"], ())
    forms = FORMS_BY_ACTION.get(chain["action_type"], ())
    found = {}
    for phrase in queries:
        for form in forms:
            params = {
                "q": f"{chain['ticker']} {phrase}".strip(),
                "ciks": cik,
                "forms": form,
                "dateRange": "custom",
                "startdt": chain["latest_announcement_date"],
                "enddt": date.today().isoformat(),
            }
            try:
                data = json.loads(base.fetch(
                    "https://efts.sec.gov/LATEST/search-index?" + urllib.parse.urlencode(params)
                ))
            except Exception:
                continue
            for hit in data.get("hits", {}).get("hits", []):
                source = hit.get("_source") or {}
                if str(source.get("file_date") or "") <= chain["latest_announcement_date"]:
                    continue
                key = (source.get("adsh"), source.get("file_date"), source.get("form"))
                found.setdefault(key, hit)
    hits = list(found.values())
    hits.sort(key=lambda h: str((h.get("_source") or {}).get("file_date") or ""))
    return hits[:max_hits]


def build_prompt(chain: dict, root: dict, docs: list[dict]) -> str:
    missing = chain["latest_missing_required_fields"]
    blocks = []
    for doc in docs:
        blocks.append(f"--- {doc['form']} filed {doc['filed']} {doc['url']}\n{doc['text'][:9000]}")
    fields = "\n".join(f"- {name}" for name in missing)
    return (
        "You are checking LATER official filings for fields missing from a corporate "
        "action's first announcement. Use only the supplied first-party documents.\n\n"
        f"Ticker: {chain['ticker']}\n"
        f"Initial announcement date: {chain['initial_announcement_date']}\n"
        f"Action type: {chain['action_type']}\n"
        f"Missing fields:\n{fields}\n\n"
        "Return exactly one JSON object:\n"
        '{"fields": {"FIELD": {"value": "...", "status": "PRESENT|NOT_DISCLOSED_AT_ANNOUNCEMENT|DERIVED|NOT_APPLICABLE", '
        '"quote": "exact sentence from one supplied document", "source_url": "document URL"}}}\n\n'
        "Do not use outside knowledge. Do not infer. Only PRESENT values with an exact "
        "quote are accepted. If a field is not stated in these documents, set value null "
        "and status NOT_DISCLOSED_AT_ANNOUNCEMENT.\n\n"
        + "\n\n".join(blocks)
    )


def search_one(chain: dict, root: dict, max_hits: int, max_docs: int) -> dict:
    result = {
        "chain_id": chain["chain_id"],
        "ticker": chain["ticker"],
        "action_type": chain["action_type"],
        "latest_announcement_date": chain["latest_announcement_date"],
        "missing_fields": chain["latest_missing_required_fields"],
        "candidate_filings": [],
        "checked_documents": [],
        "accepted": [],
        "error": "",
    }
    hits = candidate_hits(chain, root, max_hits)
    result["candidate_filings"] = [
        {"filed": (h.get("_source") or {}).get("file_date"),
         "form": (h.get("_source") or {}).get("form"),
         "accession": (h.get("_source") or {}).get("adsh")}
        for h in hits
    ]
    docs = []
    for hit in hits:
        docs.extend(fetch_filing_docs(str(root.get("cik")), hit, max_docs=max_docs))
    result["checked_documents"] = [
        {"url": d["url"], "filed": d["filed"], "form": d["form"]}
        for d in docs
    ]
    if not docs:
        return result
    client = _worker_client()
    if client is None:
        result["error"] = "model_client_unavailable"
        return result
    prompt = build_prompt(chain, root, docs)
    response = None
    for attempt in range(2):
        response = client.complete(
            system="You are a careful corporate-actions evidence analyst. Use only supplied official documents and return valid JSON.",
            user=prompt, max_output_tokens=3000, timeout=300,
        )
        if not getattr(response, "error", ""):
            break
        if attempt == 0:
            time.sleep(3)
    if getattr(response, "error", ""):
        result["error"] = str(getattr(response, "error", ""))[:300]
        return result
    result["usage"] = {
        "input_tokens": int(getattr(response, "input_tokens", 0) or 0),
        "output_tokens": int(getattr(response, "output_tokens", 0) or 0),
        "finish_reason": getattr(response, "finish_reason", "") or "",
    }
    fields = parse_result(getattr(response, "text", "") or "")
    for field in chain["latest_missing_required_fields"]:
        item = fields.get(field)
        if not isinstance(item, dict):
            continue
        if str(item.get("status") or "").upper() != "PRESENT":
            continue
        quote = item.get("quote")
        if not isinstance(quote, str):
            continue
        matched = next((doc for doc in docs if quote_present(quote, doc["text"])), None)
        if not matched:
            continue
        value = item.get("value")
        if value in (None, "", [], {}):
            continue
        result["accepted"].append({
            "field": field,
            "value": value,
            "status": "PRESENT",
            "quote": quote,
            "source_url": item.get("source_url") or matched["url"],
            "source_form": matched["form"],
            "source_date": matched["filed"],
        })
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--ticker", action="append", default=[])
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--max-hits", type=int, default=4)
    ap.add_argument("--max-docs", type=int, default=3)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    chains = json.loads(CHAINS_PATH.read_text(encoding="utf-8"))
    refs = {r["reference_id"]: r for r in chains["references"]}
    open_chains = [c for c in chains["chains"] if c["status"] == "open"]
    if args.ticker:
        wanted = {t.upper() for t in args.ticker}
        open_chains = [c for c in open_chains if c["ticker"] in wanted]
    if args.limit:
        open_chains = open_chains[:args.limit]
    results = []
    print(f"START later search open_chains={len(open_chains)}", flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(search_one, c, refs[c["root_reference_id"]],
                               args.max_hits, args.max_docs): c for c in open_chains}
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            print(f"{result['ticker']} {result['action_type']} docs={len(result['checked_documents'])} "
                  f"accepted={[a['field'] for a in result['accepted']]} error={result['error'][:50]}",
                  flush=True)
    report = {
        "schema_version": "ca-chain-later-search-1",
        "generated_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
        "chains_checked": len(results),
        "chains_with_findings": sum(bool(r["accepted"]) for r in results),
        "rows": results,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    updates = []
    for result in results:
        if not result["accepted"]:
            continue
        by_date = {}
        for finding in result["accepted"]:
            by_date.setdefault(finding["source_date"], []).append(finding)
        for idx, (source_date, findings) in enumerate(sorted(by_date.items()), start=1):
            first = findings[0]
            updates.append({
                "root_reference_id": result["chain_id"],
                "reference_id": f"{result['chain_id']}-later-{source_date.replace('-', '')}",
                "announcement_date": source_date,
                "date_role": "subsequent_filing",
                "source": {
                    "url": first["source_url"],
                    "form": first["source_form"],
                    "source_type": "SEC",
                    "source_tier": 1,
                },
                "fields": {
                    f["field"]: {
                        "value": f["value"], "status": f["status"],
                        "quote": f["quote"], "source_url": f["source_url"],
                    }
                    for f in findings
                },
            })
    AUTO_UPDATES_PATH.write_text(json.dumps(updates, ensure_ascii=False, indent=2) + "\n",
                                 encoding="utf-8")
    print(json.dumps({
        "chains_checked": report["chains_checked"],
        "chains_with_findings": report["chains_with_findings"],
        "accepted_fields": sum(len(r["accepted"]) for r in results),
        "auto_updates": len(updates),
        "report": str(REPORT_PATH),
        "auto_updates_path": str(AUTO_UPDATES_PATH),
    }, ensure_ascii=False, indent=2))
    if args.apply:
        # Merge the auto-generated updates into the reviewed update file.  The
        # caller must inspect the report and quotes before using the result.
        existing = json.loads(UPDATES_PATH.read_text(encoding="utf-8"))
        existing_ids = {u["reference_id"] for u in existing}
        for update in updates:
            if update["reference_id"] not in existing_ids:
                existing.append(update)
        UPDATES_PATH.write_text(json.dumps(existing, ensure_ascii=False, indent=2) + "\n",
                                encoding="utf-8")
        print("APPLIED auto updates into reviewed update file", flush=True)


if __name__ == "__main__":
    main()
