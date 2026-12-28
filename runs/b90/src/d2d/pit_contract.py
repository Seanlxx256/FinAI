"""Point-in-time (PIT) task contract for non-dividend corporate actions.

Task input: ticker + announcement_date only (no family, no answer-side anchor).
GT field phases: `announced` fields are knowable at announcement and scored in
pit_pass; `confirmation` fields (completion dates, later child tickers) are
reported separately and excluded from pit_pass.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

CONTRACT_VERSION = "pit-2026-12-15"

# Fields that only become knowable after the announcement (later confirmation).
PIT_FUTURE_FIELDS = {
    "STOCK_SPLIT": set(),
    "MERGER": {"completion_date"},
    "SPIN_OFF": {"child_ticker", "completion_date"},
    "OTHER_CORPORATE_ACTION": set(),
}

# Explicit phase for every known field role (announced unless listed as confirmation).
FIELD_PHASE = {
    "STOCK_SPLIT": {"announcement_date": "announced", "new_per_old": "announced",
                    "record_date": "announced", "effective_date": "announced",
                    "legal_effective_date": "announced", "market_effective_date": "announced"},
    "MERGER": {"announcement_date": "announced", "target": "announced",
               "cash_consideration": "announced", "completion_date": "confirmation"},
    "SPIN_OFF": {"announcement_date": "announced", "parent_ticker": "announced",
                 "child_ticker": "confirmation", "completion_date": "confirmation"},
    "OTHER_CORPORATE_ACTION": {"announcement_date": "announced", "description": "announced"},
}


def field_phase(family: str, field: str) -> str:
    if field in PIT_FUTURE_FIELDS.get(family, set()):
        return "confirmation"
    return FIELD_PHASE.get(family, {}).get(field, "announced")


def load_overlay(path: Path | str | None = None) -> dict:
    if path is None:
        path = Path(__file__).resolve().parents[1] / "data/gt-announcement-overlay.json"
    p = Path(path)
    return json.loads(p.read_text()) if p.exists() else {}


def task_anchor(ev: dict, overlay: dict | None = None):
    """Return (anchor, anchor_key, anchor_source) using only task-known dates."""
    overlay = overlay or {}
    for key in ("announcement_date", "disclosure_date"):
        if ev["dates"].get(key):
            return ev["dates"][key], key, "gt_announcement"
    entry = overlay.get(ev["id"]) or {}
    if entry.get("announcement_date"):
        return entry["announcement_date"], "announcement_date", "overlay"
    return None, None, "missing"


def split_expected(ev: dict, detail: dict) -> tuple[list[str], list[str]]:
    """Split GT-expected fields into (pit_announced, confirmation) lists."""
    expected = set(detail)
    future = set(PIT_FUTURE_FIELDS.get(ev["family"], set()))
    announced = sorted(expected - future)
    confirmation = sorted(expected & future)
    return announced, confirmation


def freeze_manifest(root: Path | None = None) -> dict:
    """Freeze the current dev set so newly added events become holdout."""
    root = root or Path(__file__).resolve().parents[1]
    import sqlite3
    db = root / "data/ground-truth.sqlite"
    rows = []
    if db.exists():
        conn = sqlite3.connect(db)
        rows = [r[0] for r in conn.execute("SELECT id FROM events ORDER BY id")]
        conn.close()
    digest = hashlib.sha256("|".join(rows).encode()).hexdigest()[:16]
    return {"contract_version": CONTRACT_VERSION, "frozen_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "gt_sha256_16": hashlib.sha256(db.read_bytes()).hexdigest()[:16] if db.exists() else "",
            "event_ids_sha256_16": digest, "dev_event_ids": rows,
            "holdout_policy": "Any event added after frozen_at is holdout: do not tune rules/prompts on it."}
