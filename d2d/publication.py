"""Versioned publication of single-claim decisions in the escalation journal."""
from contextlib import closing
import json
import os
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
import sqlite3
import tempfile

from .coordinator import (
    REVIEW_REQUIRED, _SCHEMA, _business_input, _canonical, _claim_input,
    _coordinate_locked, _digest, _identity,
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
CREATE TABLE IF NOT EXISTS source_change (
    old_sha256 TEXT NOT NULL, change_id TEXT NOT NULL, observed_at TEXT NOT NULL,
    PRIMARY KEY(old_sha256,change_id)
);
CREATE TABLE IF NOT EXISTS event_change (
    old_sha256 TEXT NOT NULL, change_id TEXT NOT NULL, scope TEXT NOT NULL,
    PRIMARY KEY(old_sha256,change_id)
);
CREATE TABLE IF NOT EXISTS decision_ack (
    consumer TEXT NOT NULL, claim_key TEXT NOT NULL, revision INTEGER NOT NULL,
    acknowledged_at TEXT NOT NULL, PRIMARY KEY(consumer,claim_key,revision)
);
CREATE TRIGGER IF NOT EXISTS publication_no_update BEFORE UPDATE ON claim_publication
BEGIN SELECT RAISE(ABORT, 'published decisions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS publication_no_delete BEFORE DELETE ON claim_publication
BEGIN SELECT RAISE(ABORT, 'published decisions are immutable'); END;
"""


def claim_key(claim):
    return _digest(_identity(_business_input(_claim_input(claim))))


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


def affected_component(payload, digest, scope):
    """Exclude only a uniquely evidenced sibling in the same official disclosure."""
    doc_ids = {d["doc_id"] for d in payload.get("documents", []) if d.get("sha256") == digest}
    quotes = [e.get("quote", "") for e in payload.get("evidence", []) if e.get("doc_id") in doc_ids]
    labels = {label for quote in quotes for label in
              re.findall(r"\b(regular|special|supplemental)\b(?=(?: cash)? (?:dividend|distribution)\b)", quote.lower())}
    if len(labels) != 1 or labels.intersection(scope["components"]) or "unknown" in scope["components"]:
        return True
    label = next(iter(labels))
    siblings = [entry for entry in scope["siblings"] if entry["component"] == label]
    if len(siblings) != 1 or not siblings[0].get("amount"):
        return True
    try:
        amount = Decimal(siblings[0]["amount"])
        if amount != Decimal(str(payload["claim"]["fields"].get("distribution_amount"))):
            return True
    except InvalidOperation:
        return True
    # A mere occurrence of a component word elsewhere in a long quote is insufficient.
    pattern = rf"\b{label}(?: cash)? (?:dividend|distribution)(?: of)?\s+\$?([0-9]+(?:\.[0-9]+)?) per share\b"
    for quote in quotes:
        match = re.fullmatch(r"(?:a |the )?" + pattern + r"[.]?", quote.strip().lower())
        if match and Decimal(match.group(1)) == amount:
            return False
    return True


def retired_sources(path, key=None):
    path = Path(path).resolve()
    if not path.is_file():
        return set()
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='source_change'").fetchone():
            return set()
        hashes = {row[0] for row in db.execute("SELECT DISTINCT old_sha256 FROM source_change")}
        if key and db.execute("SELECT 1 FROM sqlite_master WHERE name='claim_publication'").fetchone():
            row = _latest(db, key)
            if row:
                prior = json.loads(row[2])
                # A scoped hold retires the evidence for this claim only.
                for ticket in prior["coordination"]["escalation_ids"]:
                    entry = db.execute("SELECT payload FROM escalation WHERE id=?", (ticket,)).fetchone()
                    if entry:
                        digest = json.loads(entry[0])["finding"].get("old_sha256")
                        if digest:
                            hashes.add(digest)
        return hashes


def publish(path, claim, rule, shadow, expected_revision, *, review=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript(_SCHEMA + _PUBLICATIONS)
        db.execute("BEGIN IMMEDIATE")
        key = claim_key(claim)
        old = _latest(db, key)
        revision = old[0] if old else 0
        previous = json.loads(old[2]) if old else None
        record = claim.provenance.get("source_record")
        if record and not previous:
            legacy = _business_input(_claim_input(claim))
            legacy.pop("source_record")
            if db.execute("SELECT 1 FROM escalation WHERE claim_key=? OR "
                          "json_remove(json_extract(payload,'$.claim'),'$.case_id')=json(?)",
                          (_digest(legacy), _canonical(legacy))).fetchone():
                raise ValueError("legacy escalation requires identity reconciliation before enrollment")
        if record and previous:
            if previous["claim"]["ticker"] != claim.ticker or previous["claim"]["event_type"] != claim.event_type:
                raise ValueError("source record changed security or event family; reconcile identity before publication")
            prior = previous["claim"]["source_record"]
            if record["revision"] < prior["revision"]:
                return previous
            if (record["revision"] == prior["revision"] and
                    _canonical(_business_input(previous["claim"])) != _canonical(_business_input(_claim_input(claim)))):
                raise ValueError("different claim content for the same source revision")
        if review:
            if not previous or revision != review["revision"] or previous["status"] != REVIEW_REQUIRED:
                raise ValueError("review does not match the current frozen revision")
            if sorted(review["tickets"]) != sorted(previous["coordination"]["escalation_ids"]):
                raise ValueError("review must address all current tickets")
            if rule["status"] == "PENDING_EVIDENCE":
                raise ValueError("recheck still needs comparable evidence")
            for ticket in review["tickets"]:
                owner = db.execute("SELECT actor FROM ticket_work WHERE ticket=? AND action='claim' "
                                   "ORDER BY seq DESC LIMIT 1",(ticket,)).fetchone()
                if owner and owner[0] != review["reviewer"]:
                    raise ValueError("review belongs to another operator")
                finding = json.loads(db.execute("SELECT payload FROM escalation WHERE id=?",
                                                (ticket,)).fetchone()[0])["finding"]
                obsolete = finding.get("old_sha256")
                if obsolete and obsolete in review["documents"].values():
                    raise ValueError("recheck still relies on the superseded source")
                db.execute("INSERT INTO review_resolution VALUES (?,?,?,?,?,?)",
                           (ticket, key, revision, review["reviewer"], review["reason"], now_iso()))
        for doc in rule["documents"]:
            changes = [row[0] for row in db.execute("SELECT change_id FROM source_change WHERE old_sha256=?", (doc["sha256"],))]
            for change,scope in db.execute("SELECT change_id,scope FROM event_change WHERE old_sha256=?", (doc["sha256"],)):
                if affected_component(dict(rule,claim=_claim_input(claim)),doc["sha256"],json.loads(scope)):
                    changes.append(change)
            for change in changes:
                finding = {"source_change":change,"old_sha256":doc["sha256"]}
                ticket = _digest([key,finding])
                # Even a new claim must not publish using a previously retired source.
                if db.execute("SELECT 1 FROM review_resolution WHERE ticket=?", (ticket,)).fetchone():
                    raise ValueError("previously superseded official evidence cannot be reused")
                item = {"claim":_claim_input(claim),"finding":finding}
                db.execute("INSERT OR IGNORE INTO escalation VALUES (?,?,?,?)",
                           (ticket,key,now_iso(),_canonical(item)))
        gate = _coordinate_locked(db, claim, rule, shadow)
        if previous and previous["status"] == REVIEW_REQUIRED and gate["escalation_ids"] and not review:
            if (set(previous["coordination"]["escalation_ids"]) == set(gate["escalation_ids"])
                    and record == previous["claim"].get("source_record")):
                return previous
        if review and gate["escalation_ids"]:
            raise ValueError("new unresolved findings require review")
        held = gate["status"] == REVIEW_REQUIRED
        # A newly evidenced dispute takes precedence even when its worker started
        # from an older version. A stale ordinary result cannot replace the head.
        if old and revision != expected_revision and not held:
            if record and record["revision"] > previous["claim"]["source_record"]["revision"]:
                raise ValueError("current decision advanced; recheck the newer vendor revision")
            return json.loads(old[2])
        payload = dict(rule, coordination=gate, status=gate["status"], claim=_claim_input(claim))
        if shadow is not None:
            payload["shadow_audit"] = shadow
        if held:
            reasons = set()
            for ticket in gate["escalation_ids"]:
                item = json.loads(db.execute("SELECT payload FROM escalation WHERE id=?", (ticket,)).fetchone()[0])["finding"]
                reasons.add("SOURCE_CHANGE_REQUIRES_REVIEW" if "source_change" in item else
                            "REQUIRED_REVIEW_INCOMPLETE" if item.get("review_incomplete") else
                            "RECONCILIATION_REQUIRES_REVIEW" if "reconciliation" in item else "RULE_AGENT_DISAGREEMENT")
            payload.update(reason_codes=sorted(reasons), fields=[], evidence=[],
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
        fingerprint = _digest([identity, record] if record else identity)
        if review:
            payload["signed_review"] = review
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
