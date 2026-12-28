#!/usr/bin/env python3
"""Build webapp/daily_data.{json,js} from reports/ca-daily snapshots."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from d2d.ca_engine_spec import ENGINE_REQUIRED_FIELDS

DEFAULT_SNAPSHOT_DIR = ROOT / "reports/ca-daily"
DEFAULT_OUT_DIR = ROOT / "webapp"



def _ledger_summary(snapshot_dir: Path) -> dict:
    """Expose a small read-model summary without loading the full ledger into the page."""
    path = snapshot_dir / "ledger.json"
    if not path.exists():
        return {}
    try:
        ledger = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    warnings = ledger.get("warnings") or []
    return {
        "schema_version": ledger.get("schema_version"),
        "field_schema_version": ledger.get("field_schema_version"),
        "coverage": ledger.get("coverage") or {},
        "warning_count": len(warnings),
        "warning_types": sorted({str(w.get("type")) for w in warnings}),
    }

def build(snapshot_dir: Path, limit: int = 0) -> dict:
    snaps = []
    if snapshot_dir.exists():
        for p in snapshot_dir.glob("*/summary.json"):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if d.get("schema_version") != "ca-daily-watch-v1" or not d.get("us_session_date"):
                continue
            snaps.append(d)
    snaps.sort(key=lambda d: str(d["us_session_date"]), reverse=True)
    if limit > 0:
        snaps = snaps[:limit]
    history = [{
        "us_session_date": d["us_session_date"],
        "status": d.get("status"),
        "generated_at": d.get("generated_at"),
        "summary": d.get("summary") or {},
    } for d in snaps]
    archive_path = ROOT / "reports/ca-legacy-import/archive.json"
    archive = json.loads(archive_path.read_text(encoding="utf-8")) if archive_path.exists() and snapshot_dir.resolve() == DEFAULT_SNAPSHOT_DIR.resolve() else {}
    return {
        "archive": archive,
        "ledger_summary": _ledger_summary(snapshot_dir),
        "schema_version": "ca-daily-webapp-v1",
        "generated_from": "reports/ca-daily/*/summary.json",
        "basket_id": snaps[0].get("basket_id") if snaps else "us-daily-watch-v1",
        "latest_session": snaps[0]["us_session_date"] if snaps else None,
        "required_fields": ENGINE_REQUIRED_FIELDS,
        "history": history,
        "snapshots": {d["us_session_date"]: d for d in snaps},
        "note": ("Production snapshots use the blind ticker/date workflow. Primary rows are session observations; "
                 "Lookforward uses announcements observed through the selected date. "
                 "Imported replay and benchmark records are labelled in archive scopes and do not establish full-pool coverage."),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot-dir", type=Path, default=DEFAULT_SNAPSHOT_DIR)
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--limit", type=int, default=0, help="Sessions to include (default all, for historical queries)")
    args = ap.parse_args()
    data = build(args.snapshot_dir, args.limit)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "daily_data.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (args.out_dir / "daily_data.js").write_text(
        "window.CA_DAILY_DATA = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8")
    print(f"daily webapp data: sessions={len(data['history'])} latest={data['latest_session']}")


if __name__ == "__main__":
    main()
