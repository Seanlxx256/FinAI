"""Versioned, offline intake and reconciliation for US cash distributions."""

from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import sqlite3


_SCHEMA = """
CREATE TABLE IF NOT EXISTS source (
    id TEXT PRIMARY KEY, role TEXT NOT NULL CHECK(role IN ('vendor','official')),
    authorization_ref TEXT NOT NULL, cursor TEXT
);
CREATE TABLE IF NOT EXISTS import_batch (
    source_id TEXT REFERENCES source(id), cursor TEXT NOT NULL, sha256 TEXT NOT NULL,
    observed_at TEXT NOT NULL, PRIMARY KEY(source_id, cursor)
);
CREATE TABLE IF NOT EXISTS security (
    id TEXT PRIMARY KEY, mic TEXT NOT NULL, share_class TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS document_version (
    id INTEGER PRIMARY KEY, source_id TEXT NOT NULL REFERENCES source(id),
    url TEXT NOT NULL, sha256 TEXT NOT NULL, first_seen_at TEXT NOT NULL,
    retain_until TEXT NOT NULL, body BLOB, purged_at TEXT,
    UNIQUE(source_id, url, sha256)
);
CREATE TABLE IF NOT EXISTS event (
    id INTEGER PRIMARY KEY, source_id TEXT NOT NULL REFERENCES source(id),
    source_event_id TEXT NOT NULL, security_id TEXT NOT NULL REFERENCES security(id),
    UNIQUE(source_id, source_event_id)
);
CREATE TABLE IF NOT EXISTS event_version (
    event_id INTEGER REFERENCES event(id), version INTEGER NOT NULL,
    observed_at TEXT NOT NULL, published_at TEXT NOT NULL,
    payload TEXT NOT NULL, document_id INTEGER REFERENCES document_version(id),
    PRIMARY KEY(event_id, version)
);
CREATE INDEX IF NOT EXISTS event_version_asof ON event_version(event_id, observed_at);
CREATE TABLE IF NOT EXISTS event_disclosure (
    event_id INTEGER NOT NULL, version INTEGER NOT NULL,
    document_id INTEGER NOT NULL REFERENCES document_version(id),
    published_at TEXT NOT NULL, observed_at TEXT NOT NULL,
    payload TEXT NOT NULL, kind TEXT NOT NULL,
    PRIMARY KEY(event_id, document_id, published_at),
    FOREIGN KEY(event_id,version) REFERENCES event_version(event_id,version)
);
CREATE TABLE IF NOT EXISTS revision_conflict (
    id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES event(id),
    current_version INTEGER NOT NULL, observed_at TEXT NOT NULL,
    published_at TEXT NOT NULL, payload TEXT NOT NULL,
    document_id INTEGER REFERENCES document_version(id), reason TEXT NOT NULL
);
"""

_DATE_FIELDS = ("ex_date", "record_date", "pay_date")
_COMPARE_FIELDS = ("amount", "currency", "component", "amount_basis", *_DATE_FIELDS)


def _json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _timestamp(value):
    ts = datetime.fromisoformat(value)
    if ts.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return ts.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _required(row, key):
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a nonempty string")
    return value.strip()


@contextmanager
def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA secure_delete = ON")
        db.executescript(_SCHEMA)
        yield db
    finally:
        db.close()


def _document(db, row, source_id, observed):
    from urllib.parse import urlsplit
    url = _required(row, "url")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("document URL must be HTTP(S)")
    expires = _timestamp(_required(row, "retain_until"))
    if expires <= observed:
        raise ValueError("document retention has already expired")
    if "text" in row and not isinstance(row["text"], str):
        raise ValueError("document text must be a string")
    body = row["text"].encode("utf-8") if "text" in row else None
    sha = hashlib.sha256(body).hexdigest() if body is not None else _required(row, "sha256")
    if not re.fullmatch("[0-9a-f]{64}", sha) or row.get("sha256", sha) != sha:
        raise ValueError("document SHA256 mismatch")
    db.execute("""INSERT OR IGNORE INTO document_version
               (source_id, url, sha256, first_seen_at, retain_until, body)
               VALUES (?,?,?,?,?,?)""", (source_id, url, sha, observed, expires, body))
    doc = db.execute("""SELECT id FROM document_version
                       WHERE source_id=? AND url=? AND sha256=?""", (source_id, url, sha)).fetchone()
    # A repeated copy can shorten its retention. Extending it requires a distinct
    # authorization decision and must not happen through a routine feed update.
    db.execute("""UPDATE document_version SET retain_until=min(retain_until,?)
                  WHERE id=?""", (expires, doc["id"]))
    return doc["id"]


def _term_changes(before, after, *, shared_only=False):
    changes = {}
    for key in ("state", *_COMPARE_FIELDS):
        old, new = before.get(key), after.get(key)
        if shared_only and (old in (None, "unknown") or new in (None, "unknown")):
            continue
        if old == new or (key == "amount" and old is not None and new is not None
                          and Decimal(old) == Decimal(new)):
            continue
        changes[key] = {"before": old, "after": new}
    return changes


def _event(db, source_id, row, observed, role):
    kind = row.get("disclosure_kind")
    if kind is not None and (role != "official" or kind not in ("report", "amendment") or not row.get("document")):
        raise ValueError("disclosure_kind requires an official document and report or amendment")
    source_event_id = _required(row, "source_event_id")
    security_id = _required(row, "security_id")
    mic, share_class = _required(row, "mic"), _required(row, "share_class")
    if not re.fullmatch("[A-Z0-9]{4}", mic):
        raise ValueError("mic must be a four-character exchange identifier")
    db.execute("INSERT OR IGNORE INTO security VALUES (?,?,?)", (security_id, mic, share_class))
    security = db.execute("SELECT mic,share_class FROM security WHERE id=?", (security_id,)).fetchone()
    if tuple(security) != (mic, share_class):
        raise ValueError(f"security identity changed for {security_id}")
    published = _timestamp(_required(row, "published_at"))
    payload = {"state": _required(row, "state")}
    revision = row.get("source_revision")
    if revision is not None:
        if type(revision) is not int or revision < 0:
            raise ValueError("source_revision must be a nonnegative integer")
        payload["source_revision"] = revision
    if payload["state"] not in {"announced", "cancelled"}:
        raise ValueError("state must be announced or cancelled")
    for key in _DATE_FIELDS:
        if row.get(key) is not None:
            payload[key] = date.fromisoformat(_required(row, key)).isoformat()
    for key, allowed in (("component", {"regular", "special", "supplemental", "unknown"}),
                         ("amount_basis", {"gross_per_share", "net_per_share", "unknown"})):
        payload[key] = row.get(key, "unknown")
        if payload[key] not in allowed:
            raise ValueError(f"invalid {key}")
    if payload["state"] == "announced":
        amount = _required(row, "amount")
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", amount):
            raise ValueError("amount must be a positive decimal string")
        try:
            dec = Decimal(amount)
        except InvalidOperation as exc:
            raise ValueError("invalid amount") from exc
        if dec <= 0:
            raise ValueError("amount must be positive")
        payload["amount"] = amount
        payload["currency"] = _required(row, "currency")
        if not re.fullmatch("[A-Z]{3}", payload["currency"]):
            raise ValueError("currency must be a three-letter currency code")
    db.execute("INSERT OR IGNORE INTO event(source_id,source_event_id,security_id) VALUES (?,?,?)",
               (source_id, source_event_id, security_id))
    event = db.execute("SELECT id,security_id FROM event WHERE source_id=? AND source_event_id=?",
                       (source_id, source_event_id)).fetchone()
    if event["security_id"] != security_id:
        raise ValueError(f"source event changed security: {source_event_id}")
    previous = db.execute("""SELECT * FROM event_version WHERE event_id=?
                             ORDER BY version DESC LIMIT 1""", (event["id"],)).fetchone()
    if previous and payload["state"] == "cancelled":
        previous_payload = json.loads(previous["payload"])
        for key in (*_DATE_FIELDS, "component", "amount_basis"):
            if key not in row and key in previous_payload:
                payload[key] = previous_payload[key]
    document_id = _document(db, row["document"], source_id, observed) if row.get("document") else None
    packed = _json(payload)
    if previous and (previous["payload"], previous["published_at"], previous["document_id"]) == (packed, published, document_id):
        return False

    if (kind is None and role == "official" and previous and previous["document_id"]
            and document_id and revision is None
            and not _term_changes(json.loads(previous["payload"]), payload)):
        kind = "report"
    if previous and kind:
        historical = previous
        if kind == "report" and published < previous["published_at"]:
            historical = db.execute("""SELECT * FROM event_version WHERE event_id=? AND published_at<=?
                                       ORDER BY version DESC LIMIT 1""", (event["id"], published)).fetchone()
            if historical is None:
                historical = db.execute("SELECT * FROM event_version WHERE event_id=? AND version=1",
                                        (event["id"],)).fetchone()
        before = json.loads(historical["payload"])
        differences = _term_changes(before, payload, shared_only=True)
        if not differences and (kind == "report" or not _term_changes(before, payload)):
            additions = _term_changes(before, payload)
            supplement = any(v["before"] in (None, "unknown") and v["after"] not in (None, "unknown")
                             for v in additions.values())
            db.execute("""INSERT OR IGNORE INTO event_disclosure VALUES (?,?,?,?,?,?,?)""",
                       (event["id"], historical["version"], document_id, published, observed, packed,
                        "supplement" if supplement else "corroboration"))
            return False
        if kind == "report":
            reason = "unconfirmed_disclosure_change"
            if db.execute("""SELECT 1 FROM revision_conflict WHERE event_id=? AND document_id=?
                            AND published_at=? AND payload=? AND reason=?""",
                          (event["id"], document_id, published, packed, reason)).fetchone():
                return False
            db.execute("""INSERT INTO revision_conflict
                       (event_id,current_version,observed_at,published_at,payload,document_id,reason)
                       VALUES (?,?,?,?,?,?,?)""", (event["id"], historical["version"], observed, published,
                                                     packed, document_id, reason))
            return "conflict"
    if previous and published < previous["published_at"]:
        raise ValueError(f"older publication cannot supersede {source_event_id}")
    if previous:
        previous_revision = json.loads(previous["payload"]).get("source_revision")
        ordered = revision is not None and previous_revision is not None and revision > previous_revision
        same_time = published == previous["published_at"]
        revision_regressed = revision is not None and previous_revision is not None and not ordered
        if (same_time and not ordered) or revision_regressed:
            reason = "source_revision_not_newer" if revision_regressed else "same_publication_time"
            db.execute("""INSERT INTO revision_conflict
                       (event_id,current_version,observed_at,published_at,payload,document_id,reason)
                       VALUES (?,?,?,?,?,?,?)""", (event["id"], previous["version"], observed,
                                                    published, packed, document_id, reason))
            return "conflict"
    if previous and kind == "amendment" and payload["state"] == "announced":
        prior_terms = json.loads(previous["payload"])
        for key in (*_DATE_FIELDS, "component", "amount_basis"):
            if payload.get(key) in (None, "unknown") and prior_terms.get(key) not in (None, "unknown"):
                payload[key] = prior_terms[key]
        packed = _json(payload)
    db.execute("INSERT INTO event_version VALUES (?,?,?,?,?,?)",
               (event["id"], previous["version"] + 1 if previous else 1, observed,
                published, packed, document_id))
    return True


def import_batch(db, batch):
    with db:
        db.execute("BEGIN IMMEDIATE")
        return _import_batch(db, batch)


def _import_batch(db, batch):
    """Apply a batch inside the caller's open write transaction."""
    source_id = _required(batch, "source_id")
    role = _required(batch, "role")
    if role not in ("vendor", "official"):
        raise ValueError("role must be vendor or official")
    authorization = _required(batch, "authorization_ref")
    cursor = _required(batch, "cursor")
    rows = batch["events"]
    if not isinstance(rows, list):
        raise ValueError("events must be an array")
    digest = hashlib.sha256(_json(batch).encode()).hexdigest()
    observed = _now()
    db.execute("INSERT OR IGNORE INTO source(id,role,authorization_ref) VALUES (?,?,?)",
               (source_id, role, authorization))
    source = db.execute("SELECT * FROM source WHERE id=?", (source_id,)).fetchone()
    if (source["role"], source["authorization_ref"]) != (role, authorization):
        raise ValueError("source role or authorization reference changed")
    exists = db.execute("SELECT sha256 FROM import_batch WHERE source_id=? AND cursor=?",
                        (source_id, cursor)).fetchone()
    if exists:
        if exists["sha256"] != digest:
            raise ValueError("cursor already imported with different content")
        return {"source_id": source_id, "cursor": cursor, "versions_added": 0,
                "revision_conflicts_added": 0, "already_imported": True}
    if batch.get("previous_cursor") != source["cursor"]:
        raise ValueError("previous_cursor does not match committed source cursor")
    seen = set()
    added = 0
    conflicts = 0
    for row in rows:
        key = _required(row, "source_event_id")
        if key in seen:
            raise ValueError(f"duplicate event in batch: {key}")
        seen.add(key)
        result = _event(db, source_id, row, observed, role)
        conflicts += result == "conflict"
        added += result is True
    db.execute("INSERT INTO import_batch VALUES (?,?,?,?)", (source_id, cursor, digest, observed))
    db.execute("UPDATE source SET cursor=? WHERE id=?", (cursor, source_id))
    return {"source_id": source_id, "cursor": cursor, "versions_added": added,
            "revision_conflicts_added": conflicts, "already_imported": False}


def _current(db, source, cutoff):
    rows = db.execute("""
        SELECT e.id, e.security_id, e.source_event_id, v.version, v.payload,
               v.published_at, v.observed_at, d.sha256 AS document_sha256,
               coalesce(d.body IS NOT NULL AND d.retain_until>?, 0) AS has_document_body,
               d.retain_until
          FROM event e JOIN event_version v ON v.event_id=e.id
          LEFT JOIN document_version d ON d.id=v.document_id
         WHERE e.source_id=? AND v.version=(
            SELECT max(x.version) FROM event_version x WHERE x.event_id=e.id
              AND x.observed_at<=? AND x.published_at<=?
         )
         ORDER BY e.id
    """, (_now(), source, cutoff, cutoff))
    return [{**dict(row), **json.loads(row["payload"])} for row in rows]


def reconcile(db, vendor_id, official_id, *, as_of=None):
    """Compare one explicitly selected vendor and official feed.

    Matching uses exact dates and known component identity. Amount is checked
    only after a unique mutual match. Ambiguous and shifted events go to review.
    """
    cutoff = _timestamp(as_of) if as_of else _now()
    for source_id, role in ((vendor_id, "vendor"), (official_id, "official")):
        row = db.execute("SELECT role FROM source WHERE id=?", (source_id,)).fetchone()
        if row is None or row["role"] != role:
            raise ValueError(f"expected a registered {role} source: {source_id}")
    vendor, official = _current(db, vendor_id, cutoff), _current(db, official_id, cutoff)

    def public(event):
        return {k: v for k, v in event.items() if k not in ("payload", "id")}

    by_date = defaultdict(list)
    for event in official:
        for key in _DATE_FIELDS:
            if key in event:
                by_date[event["security_id"], key, event[key]].append(event)
    candidates, reverse = {}, {}
    nearby, nearby_reverse = {}, {}
    for a in vendor:
        with_shared_date = {b["id"]: b for key in _DATE_FIELDS if key in a
                            for b in by_date[a["security_id"], key, a[key]]}
        for b in with_shared_date.values():
            if a["component"] == b["component"] or "unknown" in (a["component"], b["component"]):
                nearby.setdefault(a["id"], []).append(b)
                nearby_reverse.setdefault(b["id"], []).append(a)
            if a["component"] == b["component"] and a["component"] != "unknown":
                candidates.setdefault(a["id"], []).append(b)

    findings, paired, seen_official = [], set(), set()
    for a in vendor:
        matches = candidates.get(a["id"], [])
        possible = nearby.get(a["id"], [])
        if (len(matches) == len(possible) == 1
                and len(nearby_reverse[matches[0]["id"]]) == 1):
            b = matches[0]
            paired.add(b["id"])
            keys = ("state",) if a["state"] == b["state"] == "cancelled" else ("state", *_COMPARE_FIELDS)
            diff = {}
            for key in keys:
                before, after = a.get(key), b.get(key)
                if key == "amount" and before is not None and after is not None:
                    equal = Decimal(before) == Decimal(after)
                else:
                    equal = before == after
                if not equal:
                    diff[key] = {"vendor": before, "official": after}
            missing = [key for key in keys if a.get(key) in (None, "unknown")
                       or b.get(key) in (None, "unknown")]
            status = "field_difference" if diff else "incomplete" if missing else "agreement"
            findings.append({"status": status, "vendor": public(a), "official": public(b),
                             "differences": diff, "incomplete_fields": missing})
        elif possible:
            seen_official.update(b["id"] for b in possible)
            findings.append({"status": "ambiguous", "vendor": public(a),
                             "official_candidates": [public(b) for b in possible]})
        else:
            findings.append({"status": "vendor_only", "vendor": public(a)})
    for b in official:
        if b["id"] not in paired and b["id"] not in seen_official:
            findings.append({"status": "official_only", "official": public(b)})
    return {"as_of": cutoff, "vendor_source": vendor_id, "official_source": official_id,
            "counts": dict(Counter(row["status"] for row in findings)), "findings": findings,
            "note": "Feed agreement is not a verification verdict. Unpaired rows are investigation leads."}


def cache_retention_audit(db, caches, parsed_caches=()):
    """Locate residual copies of registered expired originals in explicitly named local stores."""
    from .snapshots import pinned_pair, url_base, version_base
    from .content.parse import parse_cache_key
    cutoff = _now()
    findings = []
    for source,url,sha,until in db.execute("""SELECT source_id,url,sha256,retain_until FROM document_version
            WHERE retain_until<=? ORDER BY url,sha256,source_id""",(cutoff,)):
        copies = set()
        active = db.execute("""SELECT count(*) FROM document_version WHERE url=? AND sha256=?
                               AND retain_until>?""",(url,sha,cutoff)).fetchone()[0]
        for cache in caches:
            base = url_base(cache,url)
            for candidate in (base,version_base(base,sha)):
                body = candidate.with_suffix(".body")
                if body.is_file() and hashlib.sha256(body.read_bytes()).hexdigest()==sha:
                    copies.add(str(body))
            try:
                raw,meta,_ = pinned_pair(cache,url,sha)
            except (OSError, ValueError):
                continue
            key = parse_cache_key(raw,meta)
            for path in parsed_caches:
                artifact = Path(path)/key[:2]/(key+".json")
                if artifact.is_file():
                    copies.add(str(artifact))
        findings.append({"source":source,"url":url,"sha256":sha,"expired_at":until,
                         "other_active_registrations":active,"located_copies":sorted(copies)})
    return {"observed_at":cutoff,"cache_roots":[str(c) for c in caches],"parsed_roots":[str(c) for c in parsed_caches],
            "expired_registrations":len(findings),"registrations_with_copies":sum(bool(f["located_copies"]) for f in findings),
            "findings":findings,"filesystem_deletions":0}


def purge_expired_bodies(db, *, apply=False):
    """Expire bytes only. Preserve hashes, event links and audit metadata."""
    cutoff = _now()
    with db:
        db.execute("BEGIN IMMEDIATE")
        rows = db.execute("""SELECT id,source_id,sha256 FROM document_version
                             WHERE body IS NOT NULL AND retain_until<=? ORDER BY id""", (cutoff,)).fetchall()
        if apply:
            db.executemany("UPDATE document_version SET body=NULL, purged_at=? WHERE id=?",
                           ((cutoff, row["id"]) for row in rows))
    return {"checked_at": cutoff, "applied": apply, "documents": [dict(row) for row in rows]}


def sync_status(db):
    rows = db.execute("""SELECT s.id, s.role, s.authorization_ref, s.cursor,
                                b.observed_at AS last_successful_import_at
                           FROM source s LEFT JOIN import_batch b
                             ON b.source_id=s.id AND b.cursor=s.cursor
                          ORDER BY s.id""")
    return {"sources": [dict(row) for row in rows]}


def event_history(db, source_id, source_event_id, *, as_of=None):
    cutoff = _timestamp(as_of) if as_of else _now()
    event = db.execute("""SELECT e.* FROM event e JOIN source s ON s.id=e.source_id
                          WHERE s.role='official' AND e.source_id=? AND e.source_event_id=?""",
                       (source_id, source_event_id)).fetchone()
    if event is None:
        raise ValueError("unknown official event")
    args = (event["id"], cutoff, cutoff)
    versions, disclosures, conflicts = [], [], []
    previous = {}
    for row in db.execute("""SELECT v.*,d.url,d.sha256 FROM event_version v
                             LEFT JOIN document_version d ON d.id=v.document_id
                             WHERE v.event_id=? AND v.observed_at<=? AND v.published_at<=?
                             ORDER BY v.version""", args):
        item = {k: row[k] for k in ("version", "published_at", "observed_at", "url", "sha256")}
        terms = json.loads(row["payload"])
        kind = "initial" if not versions else "cancelled" if terms["state"] == "cancelled" else "amended"
        versions.append({**item, "kind": kind, "terms": terms,
                         "changes": _term_changes(previous, terms) if versions else {}})
        if item["url"]:
            disclosures.append({**item, "kind": kind})
        previous = terms
    for row in db.execute("""SELECT x.*,d.url,d.sha256 FROM event_disclosure x
                             JOIN document_version d ON d.id=x.document_id
                             WHERE x.event_id=? AND x.observed_at<=? AND x.published_at<=?""", args):
        disclosures.append({**{k: row[k] for k in ("version","kind","published_at","observed_at","url","sha256")},
                            "terms": json.loads(row["payload"])})
    terms_by_version = {v["version"]: v["terms"] for v in versions}
    for row in db.execute("""SELECT c.*,d.url,d.sha256 FROM revision_conflict c
                             LEFT JOIN document_version d ON d.id=c.document_id
                             WHERE c.event_id=? AND c.observed_at<=? AND c.published_at<=?
                             ORDER BY c.published_at,c.id""", args):
        terms = json.loads(row["payload"])
        conflicts.append({**{k: row[k] for k in ("id","current_version","reason","published_at","observed_at","url","sha256")},
                          "terms": terms,
                          "changes": _term_changes(terms_by_version.get(row["current_version"], {}), terms,
                                                   shared_only=row["reason"] == "unconfirmed_disclosure_change")})
    disclosures.sort(key=lambda x: (x["published_at"],x["observed_at"],x["url"]))
    current = versions[-1]["version"] if versions else None
    return {"source_id": source_id, "source_event_id": source_event_id, "security_id": event["security_id"],
            "as_of": cutoff, "first_public_disclosure_at": disclosures[0]["published_at"] if disclosures else None,
            "current_version": current, "versions": versions, "disclosures": disclosures,
            "conflicts": conflicts, "needs_review": any(c["current_version"] == current for c in conflicts)}


def revision_conflicts(db):
    rows = db.execute("""SELECT e.source_id, e.source_event_id, c.*
                           FROM revision_conflict c JOIN event e ON e.id=c.event_id
                          ORDER BY c.id""")
    return {"conflicts": [{**dict(row), "payload": json.loads(row["payload"])} for row in rows]}
