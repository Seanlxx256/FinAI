#!/usr/bin/env python3
"""Build the canonical, versioned Daily Watch event ledger from daily snapshots.

The ledger is a derived read model: it keeps every session observation immutable
and groups observations by a stable event key into version chains.  Snapshot
files remain the source material; the ledger adds:

- canonical event identity / first & last observed session;
- per-event versions with content hashes and derived NEW/UPDATED/UNCHANGED;
- explicit run/model/config comparability between consecutive sessions;
- warnings when provenance is missing or a model/config change is observed.

It deliberately does not infer new facts or rewrite historical snapshots.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SNAPSHOT_DIR = ROOT / "reports/ca-daily"

LEDGER_SCHEMA_VERSION = "ca-daily-ledger-v1"


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _content_hash(event: dict) -> str:
    payload = {
        "fields": event.get("fields") or {},
        "field_status": event.get("field_status") or {},
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _run_fingerprint(snapshot: dict) -> dict:
    model = snapshot.get("model") if isinstance(snapshot.get("model"), dict) else {}
    prov = snapshot.get("provenance") if isinstance(snapshot.get("provenance"), dict) else {}
    gate = prov.get("web_search_gate") if isinstance(prov.get("web_search_gate"), dict) else {}
    return {
        "model_id": model.get("model_id") or "",
        "model_mode": model.get("model_mode") or "",
        "web_search": bool(model.get("web_search")),
        "config_hash": prov.get("config_hash") or "",
        "schema_version": prov.get("schema_version") or "",
        "web_search_limit": gate.get("limit"),
        "web_search_max_searches": gate.get("max_searches_per_ticker"),
    }


def _same_run_config(a: dict, b: dict) -> bool:
    if a.get("config_hash") and b.get("config_hash"):
        return (a["config_hash"] == b["config_hash"] and a["model_id"] == b["model_id"]
                and a["web_search"] == b["web_search"])
    return (a["model_id"] == b["model_id"] and a["model_mode"] == b["model_mode"]
            and a["web_search"] == b["web_search"]
            and a.get("web_search_limit") == b.get("web_search_limit")
            and a.get("web_search_max_searches") == b.get("web_search_max_searches"))


def _load_snapshots(snapshot_dir: Path) -> list[dict]:
    snaps = []
    for p in sorted(snapshot_dir.glob("*/summary.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if d.get("schema_version") != "ca-daily-watch-v1" or not d.get("us_session_date"):
            continue
        snaps.append(d)
    snaps.sort(key=lambda d: str(d["us_session_date"]))
    return snaps


def build_ledger(snapshot_dir: Path = DEFAULT_SNAPSHOT_DIR, *, generated_at: str | None = None) -> dict:
    """Return a deterministic ledger built from ``*/summary.json`` snapshots."""
    snaps = _load_snapshots(snapshot_dir)
    observations: list[dict] = []
    events: dict[str, dict] = {}
    sessions: list[dict] = []
    warnings: list[dict] = []

    prev_session = None
    for snapshot in snaps:
        day = str(snapshot["us_session_date"])
        fp = _run_fingerprint(snapshot)
        model = snapshot.get("model") if isinstance(snapshot.get("model"), dict) else {}
        prov = snapshot.get("provenance") if isinstance(snapshot.get("provenance"), dict) else {}
        events_here = snapshot.get("events") or []
        sessions.append({
            "us_session_date": day,
            "status": snapshot.get("status"),
            "generated_at": snapshot.get("generated_at"),
            "event_count": len(events_here),
            "raw_prediction_count": (snapshot.get("summary") or {}).get("raw_predictions"),
            "model": model,
            "provenance": prov,
            "run_fingerprint": fp,
            "provenance_complete": bool(fp["config_hash"] and fp["schema_version"]),
        })
        if not fp["config_hash"] or not fp["schema_version"]:
            warnings.append({
                "type": "incomplete_provenance",
                "session": day,
                "message": "snapshot has no ca-field-registry config_hash/schema provenance (legacy run)",
            })
        if prev_session is not None:
            prev_fp = prev_session["run_fingerprint"]
            if not _same_run_config(prev_fp, fp):
                warnings.append({
                    "type": "run_config_changed",
                    "from_session": prev_session["us_session_date"],
                    "to_session": day,
                    "from": prev_fp,
                    "to": fp,
                    "message": "cross-session field changes are not directly comparable unless reviewed",
                })
        prev_session = {"us_session_date": day, "run_fingerprint": fp}

        for event in events_here:
            key = event.get("event_key") or f"{event.get('ticker')}|{event.get('action_type')}|{event.get('announcement_date')}"
            obs_id = f"{day}::{key}"
            content_hash = _content_hash(event)
            chain = events.get(key)
            if chain is None:
                chain = {
                    "event_key": key,
                    "ticker": event.get("ticker"),
                    "action_type": event.get("action_type"),
                    "announcement_date": event.get("announcement_date"),
                    "first_observed_session": day,
                    "last_observed_session": day,
                    "versions": [],
                }
                events[key] = chain
            prev_version = chain["versions"][-1] if chain["versions"] else None
            if prev_version is None:
                change = "NEW"
                comparability = "first_observation"
            elif prev_version["content_hash"] == content_hash:
                change = "UNCHANGED"
                comparability = ("same_run_config" if _same_run_config(prev_version["run_fingerprint"], fp)
                                 else "changed_run_config")
            else:
                change = "UPDATED"
                comparability = ("same_run_config" if _same_run_config(prev_version["run_fingerprint"], fp)
                                 else "changed_run_config")
            version = {
                "version": len(chain["versions"]) + 1,
                "observed_session": day,
                "observation_id": obs_id,
                "change": change,
                "reported_change": event.get("change"),
                "comparability": comparability,
                "content_hash": content_hash,
                "status": event.get("status"),
                "case_state": event.get("case_state"),
                "confidence": event.get("confidence"),
                "direct_evidence": event.get("direct_evidence"),
                "fields": event.get("fields") or {},
                "field_status": event.get("field_status") or {},
                "quotes": event.get("quotes") or {},
                "sources": event.get("sources") or [],
                "issues": event.get("issues") or [],
                "model": model,
                "run_fingerprint": fp,
            }
            chain["versions"].append(version)
            chain["last_observed_session"] = day
            if comparability == "changed_run_config":
                warnings.append({
                    "type": "changed_run_config_observation",
                    "event_key": key,
                    "from_session": prev_version["observed_session"] if prev_version else None,
                    "to_session": day,
                    "message": "same event key observed under a different model/run config; review before comparing versions",
                })
            observations.append({
                "observation_id": obs_id,
                "observed_session": day,
                "event_key": key,
                "ticker": event.get("ticker"),
                "action_type": event.get("action_type"),
                "announcement_date": event.get("announcement_date"),
                "status": event.get("status"),
                "fields": event.get("fields") or {},
                "field_status": event.get("field_status") or {},
                "sources": event.get("sources") or [],
                "change_as_reported": event.get("change"),
                "first_seen_as_reported": event.get("first_seen"),
                "content_hash": content_hash,
                "model": model,
                "provenance": prov,
            })

    events_list = []
    for key in sorted(events):
        chain = events[key]
        chain["version_count"] = len(chain["versions"])
        chain["current_version"] = chain["versions"][-1]["version"] if chain["versions"] else 0
        chain["latest"] = chain["versions"][-1] if chain["versions"] else None
        events_list.append(chain)

    model_ids = sorted({s["run_fingerprint"]["model_id"] for s in sessions if s["run_fingerprint"]["model_id"]})
    return {
        "schema_version": LEDGER_SCHEMA_VERSION,
        "field_schema_version": "ca-field-registry-v1",
        "basket_id": snaps[-1].get("basket_id") if snaps else "us-daily-watch-v1",
        "generated_at": generated_at or _now_iso(),
        "sessions": sessions,
        "events": events_list,
        "observations": observations,
        "coverage": {
            "session_count": len(sessions),
            "observation_count": len(observations),
            "event_count": len(events_list),
            "versioned_event_count": sum(1 for e in events_list if e["version_count"] > 1),
            "first_session": sessions[0]["us_session_date"] if sessions else None,
            "last_session": sessions[-1]["us_session_date"] if sessions else None,
            "models": model_ids,
        },
        "warnings": warnings,
        "notes": (
            "Derived read model; daily summary.json snapshots remain the source of truth. "
            "Observations are immutable by (observed_session, event_key). "
            "Version changes are marked NEW/UPDATED/UNCHANGED; comparability flags expose "
            "model/config changes across observations. No historical snapshot was rewritten."
        ),
    }


def write_ledger(snapshot_dir: Path = DEFAULT_SNAPSHOT_DIR, out_path: Path | None = None) -> dict:
    snapshot_dir = Path(snapshot_dir)
    ledger = build_ledger(snapshot_dir)
    path = Path(out_path) if out_path else snapshot_dir / "ledger.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return ledger


def main() -> None:
    ap = argparse.ArgumentParser(description="Build the canonical CA Daily Watch event ledger")
    ap.add_argument("--snapshot-dir", type=Path, default=DEFAULT_SNAPSHOT_DIR)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    ledger = write_ledger(args.snapshot_dir, args.out)
    print(json.dumps({"ledger": str(args.out or (args.snapshot_dir / "ledger.json")), "coverage": ledger["coverage"], "warnings": len(ledger["warnings"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
