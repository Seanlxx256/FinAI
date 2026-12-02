"""Versioned publication of single-claim decisions in the escalation journal."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import tempfile

from .coordinator import (
    REVIEW_REQUIRED, _SCHEMA, _business_input, _canonical, _claim_input,
    _coordinate_locked, _digest,
)
from .net import now_iso

# The largest revision is the current one. There is no independently mutable pointer.
_PUBLICATIONS = """
CREATE TABLE IF NOT EXISTS claim_publication (
    claim_key TEXT NOT NULL,
    revision INTEGER NOT NULL,
    fingerprint TEXT NOT NULL,
    committed_at TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (claim_key, revision)
);
CREATE TRIGGER IF NOT EXISTS publication_no_update BEFORE UPDATE ON claim_publication
BEGIN SELECT RAISE(ABORT, 'published decisions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS publication_no_delete BEFORE DELETE ON claim_publication
BEGIN SELECT RAISE(ABORT, 'published decisions are immutable'); END;
"""


def claim_key(claim):
    return _digest(_business_input(_claim_input(claim)))


def _latest(db, key):
    return db.execute("""SELECT revision, fingerprint, payload FROM claim_publication
                         WHERE claim_key=? ORDER BY revision DESC LIMIT 1""", (key,)).fetchone()


def read_current(path, key):
    path = Path(path).resolve()
    if not path.is_file():
        return None
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='claim_publication'").fetchone():
            return None
        row = _latest(db, key)
        return json.loads(row[2]) if row else None


def publish(path, claim, rule, shadow, expected_revision):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript(_SCHEMA + _PUBLICATIONS)
        db.execute("BEGIN IMMEDIATE")
        gate = _coordinate_locked(db, claim, rule, shadow)
        key = gate["claim_key"]
        old = _latest(db, key)
        revision = old[0] if old else 0
        held = gate["status"] == REVIEW_REQUIRED
        # A newly evidenced dispute takes precedence even when its worker started
        # from an older version. A stale ordinary result cannot replace the head.
        if old and revision != expected_revision and not held:
            return json.loads(old[2])
        payload = dict(rule, coordination=gate, status=gate["status"], claim=_claim_input(claim))
        if shadow is not None:
            payload["shadow_audit"] = shadow
        if held:
            payload.update(reason_codes=["RULE_AGENT_DISAGREEMENT"], fields=[], evidence=[],
                           downstream_impact=None)
            identity = gate
        else:
            identity = {k: payload.get(k) for k in (
                "coordination", "fields", "evidence", "reason_codes", "route_version", "security",
                "downstream_impact", "case_corroboration_level", "corroboration")}
            identity["sources"] = [(d["doc_id"], d["sha256"]) for d in rule["documents"]]
            if shadow:
                identity["review"] = {k: shadow.get(k) for k in (
                    "shadow_status", "model_id", "prompt_version", "schema_version",
                    "shadow_fields", "ai_evidence", "skipped_reasons")}
        fingerprint = _digest(identity)
        if old and old[1] == fingerprint:
            return json.loads(old[2])
        gate["revision"] = revision + 1
        encoded = _canonical(payload)
        db.execute("INSERT INTO claim_publication VALUES (?,?,?,?,?)",
                   (key, revision + 1, fingerprint, now_iso(), encoded))
        return json.loads(encoded)


def export_current(path, key, output):
    """Serialize projections with publishers so late workers export the latest decision."""
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = _latest(db, key)
        if row is None:
            raise KeyError(key)
        with tempfile.NamedTemporaryFile(mode="w", dir=output.parent, delete=False) as tmp:
            name = tmp.name
            try:
                tmp.write(row[2])
                tmp.flush()
                os.fsync(tmp.fileno())
                os.replace(name, output)
            finally:
                Path(name).unlink(missing_ok=True)
        return json.loads(row[2])
