#!/usr/bin/env python3
"""Derive strict same-day GT v2.2 from frozen GT v2.1 without modifying v2.1.

In strict same-day mode (`lookback_days=0, lookahead_days=0`), each task's
`announcement_date` represents the exact calendar date on which the official
disclosure is searchable/filed (SEC `filingDate` or issuer IR publication date).
After-hours SEC filings submitted after the 17:30 ET EDGAR cutoff automatically
receive the next SEC business day's `filingDate` (`T+1`), matching the production
pre-market / post-cutoff sweep design in `docs/ca-engine-end-to-end-design-20261217.md`.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import date, timedelta
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d import snapshots
from d2d.ca_engine_benchmark import validate_reference_required_fields
from d2d.ca_profiles import ALL_SEC_CA_FORMS


_EDGAR_URL_RX = re.compile(r"/Archives/edgar/data/(\d+)/(\d{18})/")


def _load_submissions(cache_dir: Path, cik: int, mem: dict[int, dict]) -> dict:
    if cik in mem:
        return mem[cik]
    url = f"https://data.sec.gov/submissions/CIK{cik:010d}.json"
    body = snapshots.url_base(cache_dir, url).with_suffix(".body")
    if body.exists():
        try:
            mem[cik] = json.loads(body.read_text(encoding="utf-8", errors="ignore"))
            return mem[cik]
        except Exception:
            pass
    mem[cik] = {}
    return mem[cik]


def _sec_filing_date(sub: dict, acc_nodash: str) -> str | None:
    rec = (sub.get("filings") or {}).get("recent") or {}
    for acc, fdate in zip(rec.get("accessionNumber") or [], rec.get("filingDate") or []):
        if str(acc).replace("-", "") == acc_nodash:
            return str(fdate)
    return None


def _sec_ca_filings_on(sub: dict, target_iso: str) -> list[tuple[str, str]]:
    rec = (sub.get("filings") or {}).get("recent") or {}
    out: list[tuple[str, str]] = []
    for form, fdate, acc in zip(
        rec.get("form") or [],
        rec.get("filingDate") or [],
        rec.get("accessionNumber") or [],
    ):
        if str(fdate) == target_iso and str(form).strip() in ALL_SEC_CA_FORMS:
            out.append((str(form).strip(), str(acc)))
    return out


def _primary_url(ref: dict) -> str:
    src = ref.get("source") or {}
    if src.get("url"):
        return str(src["url"])
    for fv in (ref.get("same_day_fields") or ref.get("engine_fields") or {}).values():
        if isinstance(fv, dict) and fv.get("source_url"):
            return str(fv["source_url"])
    return ""


def _ref_cik(ref: dict) -> int | None:
    url = _primary_url(ref)
    m = _EDGAR_URL_RX.search(url)
    if m:
        return int(m.group(1))
    for key in ("issuer_identity", "parent_identity"):
        fv = (ref.get("same_day_fields") or ref.get("engine_fields") or {}).get(key)
        if isinstance(fv, dict) and isinstance(fv.get("value"), dict) and fv["value"].get("cik"):
            try:
                return int(str(fv["value"]["cik"]))
            except ValueError:
                pass
    return None


def build_sameday_dataset(v21_path: Path, cache_dir: Path) -> tuple[dict, list[dict]]:
    data = json.loads(v21_path.read_text(encoding="utf-8"))
    out = deepcopy(data)
    out["version"] = "ca-engine-groundtruth-v2.2-sameday"
    out["derived_from"] = v21_path.name
    out["date_policy"] = (
        "Strict same-day announcement/filing date: each reference's announcement_date "
        "equals the calendar date on which its official source filing/release is searchable "
        "(SEC filingDate after 17:30 ET rolls to next SEC business day)."
    )

    sub_mem: dict[int, dict] = {}
    changes: list[dict] = []

    for ref in out.get("references") or []:
        rid = str(ref.get("reference_id") or "")
        ticker = str(ref.get("ticker") or "")
        ann = str(ref.get("announcement_date") or "")
        url = _primary_url(ref)
        cik = _ref_cik(ref)
        sub = _load_submissions(cache_dir, cik, sub_mem) if cik else {}
        same_day_sec = _sec_ca_filings_on(sub, ann) if sub else []

        new_date: str | None = None
        basis: str | None = None

        m = _EDGAR_URL_RX.search(url)
        if m and sub:
            fdate = _sec_filing_date(sub, m.group(2))
            if fdate and fdate != ann:
                if fdate > ann:
                    # Source SEC filing was filed on a later date (e.g. after 17:30 ET cutoff
                    # or press release followed by 8-K). Align directly to the source filingDate.
                    new_date = fdate
                    basis = "sec_source_filing_date"
                elif fdate < ann and not same_day_sec:
                    # E.g. UNP 2025-07-28: talks 8-K filed 07-24, definitive merger 8-K/425 filed 07-29.
                    next_day = (date.fromisoformat(ann) + timedelta(days=1)).isoformat()
                    if _sec_ca_filings_on(sub, next_day):
                        new_date = next_day
                        basis = "sec_next_day_definitive_filing"
        elif not url and not same_day_sec:
            # Legacy dividend reference with no same-day SEC filing: check if field source_date
            # (or an adjacent SEC filing) provides the exact official disclosure date.
            sdates = sorted({
                str(fv.get("source_date"))
                for fv in (ref.get("same_day_fields") or ref.get("engine_fields") or {}).values()
                if isinstance(fv, dict) and fv.get("source_date")
            })
            if len(sdates) == 1 and sdates[0] > ann:
                # Prefer exact 8-K filing date between ann and source_date if present (e.g. WDC 8-K on 10-22).
                cand_d = date.fromisoformat(ann) + timedelta(days=1)
                found_8k = None
                while cand_d.isoformat() <= sdates[0]:
                    forms = [f for f, _ in _sec_ca_filings_on(sub, cand_d.isoformat())]
                    if any(f in ("8-K", "8-K/A", "6-K") for f in forms):
                        found_8k = cand_d.isoformat()
                        break
                    cand_d += timedelta(days=1)
                new_date = found_8k or sdates[0]
                basis = "legacy_sec_filing_date" if found_8k else "legacy_field_source_date"

        if new_date and new_date != ann:
            ref["v2_1_announcement_date"] = ann
            ref["announcement_date"] = new_date
            ref["date_alignment_basis"] = basis
            for bucket_name in ("same_day_fields", "engine_fields"):
                bucket = ref.get(bucket_name)
                if isinstance(bucket, dict):
                    for fv in bucket.values():
                        if isinstance(fv, dict) and fv.get("source_date") == ann:
                            fv["source_date"] = new_date
            changes.append({
                "reference_id": rid,
                "action_type": ref.get("action_type"),
                "ticker": ticker,
                "old_date": ann,
                "new_date": new_date,
                "basis": basis,
                "had_same_day_sec": [f for f, _ in same_day_sec],
            })

    out["sameday_alignment_count"] = len(changes)
    out["sameday_alignments"] = changes
    return out, changes


def main() -> None:
    ap = argparse.ArgumentParser(description="Build strict same-day GT v2.2 from frozen GT v2.1.")
    ap.add_argument("--v21", type=Path, default=ROOT / "data/ca-engine-groundtruth-v2.1.json")
    ap.add_argument("--out", type=Path, default=ROOT / "data/ca-engine-groundtruth-v2.2-sameday.json")
    ap.add_argument("--cache-dir", type=Path, default=ROOT / "runs/ca-blind-cache")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    dataset, changes = build_sameday_dataset(args.v21, args.cache_dir)
    issues = []
    for ref in dataset.get("references") or []:
        res = validate_reference_required_fields(ref)
        issues.extend(res.get("schema_issues") or [])
    print(f"Total references: {len(dataset.get('references') or [])} | Aligned: {len(changes)} | Schema issues: {len(issues)}")
    for ch in changes:
        print(
            f"  {ch['reference_id']:28s} {ch['action_type']:24s} {ch['ticker']:5s} "
            f"{ch['old_date']} -> {ch['new_date']} ({ch['basis']}, old_day_sec={ch['had_same_day_sec']})"
        )
    if issues:
        raise SystemExit(f"Schema validation failed: {issues[:5]}")
    if not args.dry_run:
        args.out.write_text(json.dumps(dataset, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
