"""Append and verify the decision trail for a replay batch."""

import hashlib
import json

from .us_store import _json, _now


SCHEMA = """
CREATE TABLE IF NOT EXISTS batch_audit (
    seq INTEGER PRIMARY KEY,
    payload TEXT NOT NULL,
    previous_hash TEXT NOT NULL,
    entry_hash TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON batch_audit
BEGIN SELECT RAISE(ABORT, 'audit entries are append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON batch_audit
BEGIN SELECT RAISE(ABORT, 'audit entries are append-only'); END;
"""


def digest(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def append(db, action, *, actor="rule", **details):
    previous = db.execute("SELECT seq,entry_hash FROM batch_audit ORDER BY seq DESC LIMIT 1").fetchone()
    seq, parent = (previous[0] + 1, previous[1]) if previous else (1, "")
    payload = {"at": _now(), "actor": actor, "action": action, **details}
    entry = digest([seq, parent, payload])
    db.execute("INSERT INTO batch_audit VALUES (?,?,?,?)", (seq, _json(payload), parent, entry))


def read(db):
    exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='batch_audit'").fetchone()
    if not exists:
        return {"status": "legacy_unavailable", "entries": []}
    entries = []
    parent = ""
    for idx, row in enumerate(db.execute("SELECT * FROM batch_audit ORDER BY seq"), 1):
        seq, body, previous, entry = row
        payload = json.loads(body)
        if seq != idx or parent != previous or entry != digest([seq, parent, payload]):
            raise ValueError(f"invalid batch audit chain at entry {idx}")
        entries.append({"seq": seq, "previous_hash": previous, "entry_hash": entry, **payload})
        parent = entry
    return {"status": "verified" if entries else "empty", "head": parent, "entries": entries}
