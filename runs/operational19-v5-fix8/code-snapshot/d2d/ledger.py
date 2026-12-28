"""Append-only CA evidence ledger with bitemporal (knowledge-time) views.

Layers:
  documents     immutable raw source archive (content-addressed blobs + metadata)
  observations  every extracted field value + quote + doc + observed_at + method/model
  events        stable event identity (ticker + anchor date; aliases; lifecycle status)
  event_versions materialised state snapshots (only when state changes)
  changes       append-only CDC stream (event.created / field.added / field.updated / status.transitioned / field.conflict)
  conflicts     rejected lower-authority observations (kept for audit)
  runs          batch metadata / cost / model
Nothing here overwrites raw documents or observations: new information creates new
observations + a new event version + change rows; `as_of(known_at)` reconstructs
what was known at any earlier time.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(run_id TEXT PRIMARY KEY, started_at TEXT, finished_at TEXT,
  pipeline_version TEXT, args TEXT, stats TEXT);
CREATE TABLE IF NOT EXISTS documents(doc_sha TEXT PRIMARY KEY, url TEXT, form TEXT, filed TEXT,
  fetched_at TEXT, accession TEXT, items TEXT, channel TEXT, bytes INTEGER, blob_path TEXT);
CREATE TABLE IF NOT EXISTS events(event_key TEXT PRIMARY KEY, ticker TEXT, family TEXT,
  anchor_date TEXT, anchor_kind TEXT, status TEXT, first_seen_at TEXT, last_updated_at TEXT,
  current_version INTEGER DEFAULT 0, aliases TEXT, gt_event_id TEXT);
CREATE TABLE IF NOT EXISTS observations(obs_id INTEGER PRIMARY KEY AUTOINCREMENT,
  event_key TEXT, field TEXT, value TEXT, quote TEXT, doc_sha TEXT, doc_url TEXT,
  observed_at TEXT, run_id TEXT, method TEXT, model_id TEXT, phase TEXT,
  authority INTEGER DEFAULT 1, status TEXT DEFAULT 'active', valid_time TEXT, meta TEXT,
  UNIQUE(run_id, event_key, field, value, doc_sha));
CREATE TABLE IF NOT EXISTS event_versions(event_key TEXT, version INTEGER, created_at TEXT,
  run_id TEXT, family TEXT, status TEXT, fields TEXT, field_meta TEXT,
  PRIMARY KEY(event_key, version));
CREATE TABLE IF NOT EXISTS changes(change_id INTEGER PRIMARY KEY AUTOINCREMENT, event_key TEXT,
  version INTEGER, changed_at TEXT, run_id TEXT, change_type TEXT, field TEXT,
  old_value TEXT, new_value TEXT, evidence TEXT);
CREATE TABLE IF NOT EXISTS conflicts(id INTEGER PRIMARY KEY AUTOINCREMENT, event_key TEXT,
  field TEXT, kept_value TEXT, rejected_value TEXT, obs_id INTEGER, observed_at TEXT,
  run_id TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS checkpoints(source TEXT, key TEXT, value TEXT, updated_at TEXT,
  PRIMARY KEY(source, key));
"""

AUTHORITY = {
    "human": 5,
    "rule+llm_confirmed": 4,
    "llm_verified": 4,
    "rule": 3,
    "llm": 2,
    "derived": 2,
}

# 11-CA confirmation-phase fields (extended from legacy 4-family completion_date/child_ticker)
CONFIRMATION_PHASE_FIELDS = {
    "completion_date",
    "child_ticker",
    "effective_date",
    "legal_effective_date",
    "market_effective_date",
    "delisting_date",
    "suspension_end_date",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: Path | str) -> sqlite3.Connection:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.executescript(SCHEMA)
    return conn


def run_start(conn, run_id: str, args: dict | None = None, pipeline_version: str = "") -> None:
    conn.execute("INSERT OR IGNORE INTO runs(run_id, started_at, pipeline_version, args) VALUES (?,?,?,?)",
                 (run_id, now_iso(), pipeline_version, json.dumps(args or {}, ensure_ascii=False)))
    conn.commit()


def run_finish(conn, run_id: str, stats: dict) -> None:
    conn.execute("UPDATE runs SET finished_at=?, stats=? WHERE run_id=?",
                 (now_iso(), json.dumps(stats, ensure_ascii=False), run_id))
    conn.commit()


def save_documents(conn, blob_dir: Path | str, docs: list[dict], channel: str = "SEC/T1") -> dict:
    """Archive raw parsed document text (content-addressed, immutable) and metadata."""
    blob_dir = Path(blob_dir)
    url_to_sha = {}
    for doc in docs:
        text = doc.get("text", "") or ""
        sha = hashlib.sha256(text.encode("utf-8", "ignore")).hexdigest()
        url_to_sha[doc.get("url", "")] = sha
        blob = blob_dir / sha[:2] / f"{sha}.txt.gz"
        if not blob.exists():
            blob.parent.mkdir(parents=True, exist_ok=True)
            tmp = blob.with_suffix(".tmp")
            with gzip.open(tmp, "wt", encoding="utf-8") as fh:
                fh.write(text)
            tmp.replace(blob)
        conn.execute(
            "INSERT OR IGNORE INTO documents(doc_sha,url,form,filed,fetched_at,accession,items,channel,bytes,blob_path) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (sha, doc.get("url", ""), doc.get("form", ""), doc.get("filed", ""), now_iso(),
             doc.get("accession", ""), doc.get("items", ""), channel, len(text.encode("utf-8", "ignore")), str(blob)))
    conn.commit()
    return url_to_sha


def _authority(method: str, model_id: str = "") -> int:
    if method in AUTHORITY:
        return AUTHORITY[method]
    if (method or "").startswith(("issuer", "rule", "announcement")):
        return 3
    return 1


def _resolve_fields(conn, event_key: str, known_at: str | None = None) -> tuple[dict, dict]:
    sql = "SELECT * FROM observations WHERE event_key=? AND status='active'"
    params: list = [event_key]
    if known_at:
        sql += " AND observed_at <= ?"
        params.append(known_at)
    rows = conn.execute(sql + " ORDER BY authority DESC, observed_at DESC, obs_id DESC", params).fetchall()
    fields, meta = {}, {}
    for row in rows:
        field = row["field"]
        if field in fields:
            continue  # lower authority / older observation
        fields[field] = row["value"]
        meta[field] = {"obs_id": row["obs_id"], "method": row["method"], "model_id": row["model_id"],
                       "observed_at": row["observed_at"], "valid_time": row["valid_time"],
                       "phase": row["phase"], "authority": row["authority"],
                       "quote": row["quote"], "doc_sha": row["doc_sha"], "doc_url": row["doc_url"]}
    return fields, meta


def record_event(conn, run_id: str, event_key: str, ticker: str, family: str, anchor_date: str,
                 anchor_kind: str, fields: dict, evidence: list[dict], observed_at: str | None = None,
                 docs_by_url: dict | None = None, model_used: str = "rules-only",
                 gt_event_id: str | None = None, status: str | None = None,
                 aliases: list[str] | None = None) -> dict:
    """Insert observations for one run and materialise a new version + changes if needed."""
    observed_at = observed_at or now_iso()
    docs_by_url = docs_by_url or {}
    ev = conn.execute("SELECT * FROM events WHERE event_key=?", (event_key,)).fetchone()
    if ev is None:
        conn.execute("INSERT INTO events(event_key,ticker,family,anchor_date,anchor_kind,status,first_seen_at,"
                     "last_updated_at,current_version,aliases,gt_event_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                     (event_key, ticker, family, anchor_date, anchor_kind, "announced", observed_at,
                      observed_at, 0, json.dumps(aliases or [], ensure_ascii=False), gt_event_id or ""))
        conn.commit()
    ev = conn.execute("SELECT * FROM events WHERE event_key=?", (event_key,)).fetchone()
    # Build evidence lookup by field (prefer rule+llm_confirmed/llm_verified entries).
    ev_by_field: dict[str, list[dict]] = {}
    for e in evidence or []:
        ev_by_field.setdefault(e.get("field", ""), []).append(e)
    conflicts_added = []
    for field, value in (fields or {}).items():
        if value in (None, ""):
            continue
        entries = ev_by_field.get(field) or []
        entry = entries[0] if entries else {}
        doc_url = entry.get("url", "")
        doc_sha = docs_by_url.get(doc_url, "")
        method = entry.get("extractor") or ("rule" if model_used == "rules-only" else "llm")
        if method not in AUTHORITY and not method.startswith(("issuer", "rule", "announcement")):
            method = "llm"
        phase = "confirmation" if field in CONFIRMATION_PHASE_FIELDS else "announced"
        authority = _authority(method)
        # Check current highest-authority observation for this field.
        cur = conn.execute("SELECT * FROM observations WHERE event_key=? AND field=? AND status='active' "
                           "ORDER BY authority DESC, observed_at DESC, obs_id DESC LIMIT 1",
                           (event_key, field)).fetchone()
        if cur is not None and str(cur["value"]) != str(value) and authority < int(cur["authority"] or 0):
            # Lower-authority differing value never overrides; keep for audit.
            conn.execute("INSERT OR IGNORE INTO observations(event_key,field,value,quote,doc_sha,doc_url,"
                         "observed_at,run_id,method,model_id,phase,authority,status,valid_time,meta) "
                         "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (event_key, field, str(value), entry.get("quote", ""), doc_sha, doc_url,
                          observed_at, run_id, method, model_used, phase, authority, "conflict", None,
                          json.dumps({"reason": "lower_authority_than_current"}, ensure_ascii=False)))
            conflicts_added.append({"field": field, "kept": cur["value"], "rejected": value, "note": "lower authority"})
            continue
        conn.execute("INSERT OR IGNORE INTO observations(event_key,field,value,quote,doc_sha,doc_url,"
                     "observed_at,run_id,method,model_id,phase,authority,status,valid_time,meta) "
                     "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (event_key, field, str(value), entry.get("quote", ""), doc_sha, doc_url,
                      observed_at, run_id, method, model_used, phase, authority, "active", None,
                      json.dumps({"form": entry.get("form", ""), "filed": entry.get("filed", "")}, ensure_ascii=False)))
    conn.commit()
    # Materialise current fields from observations (knowledge time = now / this run).
    current_fields, current_meta = _resolve_fields(conn, event_key)
    latest = conn.execute("SELECT * FROM event_versions WHERE event_key=? ORDER BY version DESC LIMIT 1",
                          (event_key,)).fetchone()
    old_fields = json.loads(latest["fields"]) if latest else {}
    old_status = latest["status"] if latest else ""
    if status is None:
        status = "completed" if any(current_fields.get(f) for f in ("completion_date",)) else "announced"
    changes = []
    if latest is None:
        new_version = 1
        conn.execute("INSERT INTO event_versions(event_key,version,created_at,run_id,family,status,fields,field_meta) "
                     "VALUES (?,?,?,?,?,?,?,?)",
                     (event_key, new_version, observed_at, run_id, family, status,
                      json.dumps(current_fields, ensure_ascii=False), json.dumps(current_meta, ensure_ascii=False)))
        changes.append({"change_type": "event.created", "field": "", "old": None, "new": status})
    else:
        new_version = int(latest["version"])
        field_changes = []
        for field, value in current_fields.items():
            if field not in old_fields:
                field_changes.append(("field.added", field, None, value))
            elif str(old_fields[field]) != str(value):
                field_changes.append(("field.updated", field, old_fields[field], value))
        if old_status != status:
            field_changes.append(("status.transitioned", "status", old_status, status))
        if field_changes:
            new_version += 1
            conn.execute("INSERT INTO event_versions(event_key,version,created_at,run_id,family,status,fields,field_meta) "
                         "VALUES (?,?,?,?,?,?,?,?)",
                         (event_key, new_version, observed_at, run_id, family, status,
                          json.dumps(current_fields, ensure_ascii=False), json.dumps(current_meta, ensure_ascii=False)))
            changes.extend({"change_type": ct, "field": f, "old": o, "new": n} for ct, f, o, n in field_changes)
    for c in changes:
        evidence_txt = current_meta.get(c["field"], {}).get("quote", "") if c["field"] else ""
        conn.execute("INSERT INTO changes(event_key,version,changed_at,run_id,change_type,field,old_value,new_value,evidence) "
                     "VALUES (?,?,?,?,?,?,?,?,?)",
                     (event_key, new_version, observed_at, run_id, c["change_type"], c["field"],
                      None if c["old"] is None else str(c["old"]), None if c["new"] is None else str(c["new"]), evidence_txt))
    for cf in conflicts_added:
        conn.execute("INSERT INTO conflicts(event_key,field,kept_value,rejected_value,obs_id,observed_at,run_id,note) "
                     "VALUES (?,?,?,?,?,?,?,?)",
                     (event_key, cf["field"], str(cf["kept"]), str(cf["rejected"]), None, observed_at, run_id, cf["note"]))
    conn.execute("UPDATE events SET family=?, status=?, current_version=?, last_updated_at=?, aliases=?, gt_event_id=? WHERE event_key=?",
                 (family, status, new_version, observed_at, ev["aliases"], ev["gt_event_id"] or (gt_event_id or ""), event_key))
    conn.commit()
    return {"event_key": event_key, "version": new_version, "changes": changes,
            "conflicts": conflicts_added, "fields": current_fields}


def current_state(conn) -> dict:
    out = {}
    for ev in conn.execute("SELECT * FROM events ORDER BY event_key"):
        v = conn.execute("SELECT * FROM event_versions WHERE event_key=? ORDER BY version DESC LIMIT 1",
                         (ev["event_key"],)).fetchone()
        out[ev["event_key"]] = {"ticker": ev["ticker"], "family": ev["family"],
                                "anchor_date": ev["anchor_date"], "status": ev["status"],
                                "version": ev["current_version"], "last_updated_at": ev["last_updated_at"],
                                "fields": json.loads(v["fields"]) if v else {}}
    return out


def as_of(conn, known_at: str) -> dict:
    """What did we know at knowledge time `known_at`? (rebuilt from observations)."""
    out = {}
    for ev in conn.execute("SELECT * FROM events ORDER BY event_key"):
        fields, meta = _resolve_fields(conn, ev["event_key"], known_at)
        if not fields:
            continue
        out[ev["event_key"]] = {"ticker": ev["ticker"], "family": ev["family"],
                                "anchor_date": ev["anchor_date"], "fields": fields,
                                "field_meta": meta}
    return out


def record_ca_prediction(conn, run_id: str, ticker: str, announcement_date: str,
                         prediction: dict, *, docs_by_url: dict | None = None,
                         observed_at: str | None = None, model_used: str = "") -> dict:
    """Adapter for writing a local 11-CA engine prediction into the append-only ledger.

    Preserves bitemporal auditability, assigns lower authority ('derived'=2) to derived
    fields so direct/explicit observations always take precedence, and keys events by
    (ticker, action_type, announcement_date).
    """
    action_type = str(prediction.get("action_type") or "UNKNOWN").strip().upper()
    event_key = f"{ticker.upper()}:{action_type}:{announcement_date}"
    fields = prediction.get("fields") or {}
    field_status = prediction.get("field_status") or {}
    field_basis = prediction.get("field_basis") or {}
    quotes = prediction.get("quotes") or {}
    sources = prediction.get("sources") or []
    verdict_log = prediction.get("verdict_log") or {}
    origin = str(prediction.get("origin") or "rule")
    primary_src = sources[0] if sources else {}

    flat_fields: dict[str, str] = {}
    evidence: list[dict] = []
    for key, val in fields.items():
        if val in (None, "", [], {}):
            continue
        str_val = json.dumps(val, sort_keys=True, ensure_ascii=False) if isinstance(val, (dict, list)) else str(val)
        flat_fields[key] = str_val
        is_derived = (
            field_status.get(key) == "DERIVED"
            or (isinstance(field_basis.get(key), str) and field_basis[key].endswith("derived"))
        )
        verdict = verdict_log.get(key)
        if is_derived:
            extractor = "derived"
        elif verdict == "confirmed":
            extractor = "rule+llm_confirmed"
        elif verdict in ("corrected", "added"):
            extractor = "llm_verified"
        elif origin == "llm+rule":
            extractor = "rule+llm_confirmed"
        elif origin == "llm":
            extractor = "llm"
        else:
            extractor = "rule"
        evidence.append({
            "field": key,
            "value": str_val,
            "quote": str(quotes.get(key) or ""),
            "url": str(primary_src.get("url") or ""),
            "form": str(primary_src.get("form") or ""),
            "filed": str(primary_src.get("filed") or announcement_date),
            "extractor": extractor,
        })

    return record_event(
        conn,
        run_id=run_id,
        event_key=event_key,
        ticker=ticker.upper(),
        family=action_type,
        anchor_date=announcement_date,
        anchor_kind="announcement_date",
        fields=flat_fields,
        evidence=evidence,
        observed_at=observed_at,
        docs_by_url=docs_by_url,
        model_used=model_used or origin,
    )


def change_log(conn, since: str | None = None, event_key: str | None = None) -> list[dict]:
    sql = "SELECT * FROM changes"
    where, params = [], []
    if since:
        where.append("changed_at >= ?"); params.append(since)
    if event_key:
        where.append("event_key = ?"); params.append(event_key)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY change_id"
    return [dict(r) for r in conn.execute(sql, params)]
