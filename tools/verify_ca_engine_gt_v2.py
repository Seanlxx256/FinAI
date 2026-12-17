#!/usr/bin/env python3
"""Incrementally verify v2 engine fields that were marked not disclosed.

Only uses each frozen v2 reference's existing official source URL.  The model
may propose a value only when the exact quote is present in the fetched
first-party document.  Accepted findings are written to a verification report;
--apply updates the v2 JSON and re-freezes its content hash.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.textutil import html_to_text  # noqa: E402
from tools.run_ca_agent import _worker_client  # noqa: E402

V2_PATH = ROOT / "data" / "ca-engine-groundtruth-v2.json"
OUT_DIR = ROOT / "runs" / "ca-engine-v2-verify-20261216"
UA = "CA-Evidence-Research/0.1 (research@finai.example)"
SYSTEM = (
    "You are a careful corporate-actions evidence analyst. Use only the supplied "
    "first-party source document and return valid JSON."
)


def fetch_text(url: str) -> tuple[str, str]:
    if not url:
        return "", "no source_url"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=45) as response:
        raw = response.read()
        ctype = response.headers.get("Content-Type", "")
    if "pdf" in ctype.lower() or raw.startswith(b"%PDF"):
        return "", "pdf source skipped in incremental HTML verification"
    return html_to_text(raw.decode("utf-8", "ignore")), ""


def norm(text) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().lower()


def quote_present(quote: str, source: str) -> bool:
    q = norm(quote)
    if len(q) < 8:
        return False
    return q in norm(source)


def prompt_for(ref: dict, source: str, missing: list[str]) -> str:
    fields = "\n".join(f"- {name}" for name in missing)
    return (
        "You are verifying only first-announcement fields for a corporate action.\n\n"
        f"Ticker: {ref['ticker']}\n"
        f"Announcement date: {ref['announcement_date']}\n"
        f"Action type: {ref['action_type']}\n"
        f"Engine required fields missing from the current GT:\n{fields}\n\n"
        "Allowed statuses:\n"
        "  PRESENT: the supplied official source states the field.\n"
        "  NOT_DISCLOSED_AT_ANNOUNCEMENT: the supplied official source does not "
        "state the field.\n"
        "Do not use outside knowledge. Do not use later documents. Do not infer.\n\n"
        "Return exactly one JSON object:\n"
        '{"fields": {"FIELD": {"value": "...", "status": "PRESENT|NOT_DISCLOSED_AT_ANNOUNCEMENT", '
        '"quote": "exact sentence from the source"}}}\n\n'
        "Every PRESENT finding must have an exact quote from the supplied text.\n"
        "If a field is absent, set value to null and quote to null.\n\n"
        f"Official source: {ref.get('source', {}).get('url')}\n"
        "--- SOURCE START ---\n"
        f"{source[:24000]}\n"
        "--- SOURCE END ---"
    )


def parse_result(text: str) -> dict:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.I)
        raw = re.sub(r"\s*```$", "", raw)
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        return {}
    try:
        payload = json.loads(match.group(0))
    except (TypeError, ValueError):
        return {}
    fields = payload.get("fields") if isinstance(payload, dict) else None
    return fields if isinstance(fields, dict) else {}


def verify_one(ref: dict, client) -> dict:
    missing = [name for name, item in ref["engine_fields"].items()
               if item["status"] == "NOT_DISCLOSED_AT_ANNOUNCEMENT"]
    result = {
        "reference_id": ref.get("reference_id"),
        "ticker": ref.get("ticker"),
        "announcement_date": ref.get("announcement_date"),
        "action_type": ref.get("action_type"),
        "source_url": (ref.get("source") or {}).get("url"),
        "missing_fields": missing,
        "accepted": {},
        "rejected": {},
        "error": "",
    }
    if not missing:
        return result
    try:
        source, fetch_error = fetch_text(result["source_url"])
        if fetch_error:
            result["error"] = fetch_error
            return result
        if not source:
            result["error"] = "empty source text"
            return result
        prompt = prompt_for(ref, source, missing)
        response = None
        for attempt in range(2):
            response = client.complete(system=SYSTEM, user=prompt,
                                       max_output_tokens=2400, timeout=240)
            if not getattr(response, "error", ""):
                break
            if attempt == 0:
                time.sleep(3)
        if getattr(response, "error", ""):
            result["error"] = str(getattr(response, "error", ""))[:300]
            return result
        text = getattr(response, "text", "") or ""
        result["usage"] = {
            "input_tokens": int(getattr(response, "input_tokens", 0) or 0),
            "output_tokens": int(getattr(response, "output_tokens", 0) or 0),
            "finish_reason": getattr(response, "finish_reason", "") or "",
            "prompt_chars": len(prompt),
        }
        fields = parse_result(text)
        for name in missing:
            item = fields.get(name)
            if not isinstance(item, dict):
                result["rejected"][name] = "not returned"
                continue
            status = str(item.get("status") or "").upper()
            if status != "PRESENT":
                result["rejected"][name] = status or "no status"
                continue
            value = item.get("value")
            quote = item.get("quote")
            if value in (None, "", [], {}):
                result["rejected"][name] = "PRESENT without value"
                continue
            if not isinstance(quote, str) or not quote_present(quote, source):
                result["rejected"][name] = "quote not found in source"
                continue
            result["accepted"][name] = {
                "value": value,
                "status": "PRESENT",
                "quote": quote,
                "source_url": result["source_url"],
                "source_date": ref.get("announcement_date"),
                "verification_method": "incremental_source_quote_match",
            }
    except Exception as exc:
        result["error"] = repr(exc)[:300]
    return result


def apply_verification(v2: dict, rows: list[dict]) -> dict:
    accepted_by_id = {
        row["reference_id"]: row["accepted"]
        for row in rows if row.get("accepted")
    }
    for ref in v2["references"]:
        accepted = accepted_by_id.get(ref.get("reference_id"))
        if not accepted:
            continue
        for name, finding in accepted.items():
            if name not in ref["engine_fields"]:
                continue
            ref["engine_fields"][name].update({
                "value": finding["value"],
                "status": "PRESENT",
                "source_url": finding["source_url"],
                "source_date": finding["source_date"],
                "source_basis": finding["verification_method"],
                "quote": finding["quote"],
            })
    counts = {}
    for ref in v2["references"]:
        for item in ref["engine_fields"].values():
            counts[item["status"]] = counts.get(item["status"], 0) + 1
    v2["field_status_counts"] = dict(sorted(counts.items()))
    content_sha = hashlib.sha256(
        json.dumps(v2["references"], ensure_ascii=False, sort_keys=True,
                   separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    v2["content_sha256"] = content_sha
    v2["frozen_at"] = datetime.now(ZoneInfo("Asia/Shanghai")).isoformat()
    return v2


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    v2 = json.loads(V2_PATH.read_text(encoding="utf-8"))
    refs = [ref for ref in v2["references"]
            if any(item["status"] == "NOT_DISCLOSED_AT_ANNOUNCEMENT"
                   for item in ref["engine_fields"].values())]
    if args.limit:
        refs = refs[:args.limit]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    client = _worker_client()
    if client is None:
        raise SystemExit("model client unavailable")
    print(f"START incremental verification events={len(refs)}", flush=True)
    rows = []
    with (OUT_DIR / "progress.jsonl").open("w", encoding="utf-8") as progress:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(verify_one, ref, client): ref for ref in refs}
            for future in as_completed(futures):
                row = future.result()
                rows.append(row)
                progress.write(json.dumps(row, ensure_ascii=False) + "\n")
                progress.flush()
                print(f"[{len(rows)}/{len(refs)}] {row['ticker']} {row['action_type']} "
                      f"accepted={list(row['accepted'])} error={row['error'][:60]}", flush=True)
    report = {
        "schema_version": "ca-engine-v2-verification-1",
        "source_dataset": str(V2_PATH.relative_to(ROOT)).replace("\\", "/"),
        "source_sha256": v2.get("content_sha256"),
        "events_checked": len(rows),
        "events_with_findings": sum(bool(r["accepted"]) for r in rows),
        "accepted_fields": sum(len(r["accepted"]) for r in rows),
        "errors": sum(bool(r["error"]) for r in rows),
        "rows": rows,
    }
    report_path = OUT_DIR / "verification.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("events_checked", "events_with_findings",
                                             "accepted_fields", "errors")},
                     ensure_ascii=False, indent=2), flush=True)
    if args.apply:
        apply_verification(v2, rows)
        V2_PATH.write_text(json.dumps(v2, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (ROOT / "data" / "ca-engine-groundtruth-v2.sha256").write_text(
            f"{v2['content_sha256']}  {V2_PATH.name}\n", encoding="utf-8")
        print(f"APPLIED content_sha256={v2['content_sha256']}", flush=True)
    print(f"WROTE {report_path}", flush=True)


if __name__ == "__main__":
    main()
