"""Versioned SQLite ground-truth database for corporate-action evaluation.

One store answers three independent questions, each with its own evidence and
denominator:

1. what happened         -> securities, events, event_versions, documents, field_evidence
2. which scope is done   -> coverage_assessments
3. expected claim verdict-> claim_references

Reproducible scoring     -> benchmark_tasks, benchmark_releases
Signoff history          -> reviews

Every imported record starts as a ``candidate`` (pending) with its original
source preserved. Unknown fields stay NULL rather than being defaulted (no
component is NOT ``regular``, a bare ``$`` is NOT ``USD``).
"""

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS securities (
    id TEXT PRIMARY KEY,            -- stable security id, e.g. "US:AAPL:COMMON"
    ticker TEXT NOT NULL,
    exchange TEXT,                  -- MIC, NULL until sourced
    share_class TEXT,               -- NULL = unknown, not "COMMON" by default
    issuer_id TEXT,
    valid_from TEXT,
    valid_to TEXT
);

CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,            -- stable event id; never changes with date/amount
    security_id TEXT NOT NULL REFERENCES securities(id),
    family TEXT NOT NULL,           -- coarse: CASH_DIVIDEND/STOCK_SPLIT/SPIN_OFF/MERGER/...
    component TEXT,                 -- regular/special/supplemental/return_of_capital/forward/reverse/...; NULL = unknown
    declaration_id TEXT,            -- links two components/installments to one announcement
    parent_event_id TEXT,           -- links an installment to its parent event
    state TEXT NOT NULL             -- candidate / signed / rejected
);

CREATE TABLE IF NOT EXISTS event_versions (
    event_id TEXT NOT NULL REFERENCES events(id),
    version INTEGER NOT NULL,
    status TEXT NOT NULL,           -- announced / cancelled / amended
    published_at TEXT,
    observed_at TEXT,
    dates TEXT NOT NULL,            -- JSON {date_role: value}
    terms TEXT NOT NULL,            -- JSON {field: value}; absent fields are absent, not defaults
    change_reason TEXT,             -- amend / correct / cancel
    PRIMARY KEY (event_id, version)
);

CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,            -- sha256 of raw bytes once captured
    url TEXT NOT NULL,
    publisher TEXT,                 -- SEC / issuer / vendor
    source_type TEXT,
    published_at TEXT,
    captured_at TEXT,
    sha256 TEXT,                    -- NULL until the original bytes are pinned
    disclosure_family TEXT,         -- SEC + IR copies of one release share one family
    UNIQUE(url, sha256)
);

CREATE TABLE IF NOT EXISTS field_evidence (
    event_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    field TEXT NOT NULL,
    doc_id TEXT NOT NULL REFERENCES documents(id),
    span_start INTEGER,
    span_end INTEGER,
    quote TEXT,
    association TEXT,               -- which installment/row/component this field belongs to
    PRIMARY KEY (event_id, version, field, doc_id),
    FOREIGN KEY (event_id, version) REFERENCES event_versions(event_id, version)
);

CREATE TABLE IF NOT EXISTS coverage_assessments (
    id TEXT PRIMARY KEY,
    security_id TEXT NOT NULL REFERENCES securities(id),
    family TEXT NOT NULL,
    date_role TEXT NOT NULL,        -- announcement_date / record_date / completion_date / ...
    window_start TEXT NOT NULL,
    window_end TEXT NOT NULL,
    status TEXT NOT NULL,           -- not_checked / checked_with_gaps / checked_has_event / checked_no_event
    checked_sources TEXT,           -- JSON list of actually-checked official directories
    gaps TEXT,                      -- JSON list of access gaps
    reviewed_by TEXT,
    reviewed_at TEXT
);

CREATE TABLE IF NOT EXISTS reviews (
    id TEXT PRIMARY KEY,
    target_type TEXT NOT NULL,      -- event / coverage / claim
    target_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    reviewer TEXT NOT NULL,
    reviewed_at TEXT NOT NULL,
    conclusion TEXT NOT NULL,       -- approved / rejected / needs_more
    reason TEXT NOT NULL,
    evidence_summary TEXT           -- JSON
);

CREATE TABLE IF NOT EXISTS claim_references (
    id TEXT,
    source TEXT NOT NULL,           -- vendor name
    source_event_id TEXT NOT NULL,
    claim_version INTEGER NOT NULL,
    event_id TEXT,                  -- corresponding ground-truth event; NULL if unmatched
    field_differences TEXT,         -- JSON
    expected_verdict TEXT NOT NULL, -- VERIFIED / INDICATIVE / BLOCKED / PENDING_EVIDENCE
    PRIMARY KEY (source, source_event_id, claim_version)
);

CREATE TABLE IF NOT EXISTS benchmark_tasks (
    id TEXT PRIMARY KEY,
    task_type TEXT NOT NULL,        -- give_text / give_ticker / t1_single_day
    input TEXT NOT NULL,            -- JSON
    scoring_rules TEXT NOT NULL,    -- JSON
    frozen_at TEXT
);

CREATE TABLE IF NOT EXISTS benchmark_releases (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES benchmark_tasks(id),
    release_version INTEGER NOT NULL,
    reference_events TEXT NOT NULL,   -- JSON [{event_id, version}]
    document_manifest TEXT NOT NULL,  -- JSON [doc ids]
    checksum TEXT NOT NULL,
    frozen_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ev_security ON events(security_id);
CREATE INDEX IF NOT EXISTS evv_event ON event_versions(event_id);
CREATE INDEX IF NOT EXISTS fe_event ON field_evidence(event_id, version);
CREATE INDEX IF NOT EXISTS cov_security ON coverage_assessments(security_id, family);
CREATE INDEX IF NOT EXISTS rev_target ON reviews(target_type, target_id);
CREATE INDEX IF NOT EXISTS cr_event ON claim_references(event_id);
"""

# Coarse family for a raw event family, plus how to derive a component when the
# source does not state one (the component is left NULL otherwise).
_FAMILY_COMPONENT = {
    "CASH_DIVIDEND": ("CASH_DIVIDEND", None),
    "STOCK_SPLIT": ("STOCK_SPLIT", None),
    "SPIN_OFF": ("SPIN_OFF", None),
    "CASH_MERGER": ("MERGER", None),
    "MERGER": ("MERGER", None),
    "OUT_OF_SCOPE": ("OTHER_CORPORATE_ACTION", None),
    "OTHER_CORPORATE_ACTION": ("OTHER_CORPORATE_ACTION", None),
}


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path):
    """Open the ground-truth store and ensure the schema exists."""
    path = Path(path)
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path))
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    return db


def _security_id(ticker):
    # A single US common listing per ticker for now; share_class/exchange are
    # sourced (and multi-class/multi-listing handled) later.
    return f"US:{ticker}:COMMON"


def _split_component(terms):
    ratio = terms.get("new_per_old")
    if isinstance(ratio, dict) and "new" in ratio and "old" in ratio:
        try:
            return "forward" if int(ratio["new"]) > int(ratio["old"]) else "reverse"
        except (TypeError, ValueError):
            return None
    return None


def _event_identity(record):
    family = record["family"]
    coarse, _ = _FAMILY_COMPONENT.get(family, ("OTHER_CORPORATE_ACTION", None))
    component = record.get("component")
    if coarse == "STOCK_SPLIT" and component is None:
        component = _split_component(record.get("terms") or {})
    return _security_id(record["ticker"]), coarse, component


def _candidate_content(record):
    dates = record.get("dates") or {}
    terms = record.get("terms") or {}
    state = terms.get("transaction_status")
    status = "pending" if state == "pending" else "announced"
    if state and state != "completed":
        dates = {role: value for role, value in dates.items() if role != "completion_date"}
    return dates, terms, status


def import_event(db, record):
    """Insert a candidate and its first version. An existing ID is unchanged."""
    sec, coarse, component = _event_identity(record)
    dates, terms, status = _candidate_content(record)
    db.execute(
        "INSERT OR IGNORE INTO securities (id, ticker) VALUES (?, ?)", (sec, record["ticker"]))

    db.execute(
        "INSERT OR IGNORE INTO events (id, security_id, family, component, declaration_id, parent_event_id, state) "
        "VALUES (?, ?, ?, ?, ?, ?, 'candidate')",
        (record["event_id"], sec, coarse, component, record.get("declaration_id"), record.get("parent_event_id")))

    db.execute(
        "INSERT OR IGNORE INTO event_versions "
        "(event_id, version, status, dates, terms, observed_at, published_at) "
        "VALUES (?, 1, ?, ?, ?, ?, ?)",
        (record["event_id"], status, _json_object(dates), _json_object(terms),
         record.get("source", {}).get("observed_on"), record.get("source", {}).get("public_date")))

    # The source document is registered but not yet pinned: sha256 stays NULL
    # until a reviewer captures the original bytes.
    url = (record.get("source") or {}).get("source_url")
    if url:
        db.execute(
            "INSERT OR IGNORE INTO documents (id, url, source_type, published_at) "
            "VALUES (?, ?, 'ISSUER', ?)",
            (f"doc:{record['event_id']}", url,
             (record.get("source") or {}).get("public_date")))
    return record["event_id"]


def import_events(db, records):
    """Import a list of candidate records; returns the number newly inserted."""
    before = db.execute("SELECT count(*) AS n FROM events").fetchone()["n"]
    for record in records:
        import_event(db, record)
    db.commit()
    after = db.execute("SELECT count(*) AS n FROM events").fetchone()["n"]
    return after - before


def import_from_file(db, path):
    """Import data/ground-truth-46.json into the store."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return import_events(db, payload["events"])


def _json_object(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def refresh_unsigned_candidates(db, records):
    """Append corrected heads from the source feed and preserve prior versions."""
    refreshed = 0
    with db:
        db.execute("BEGIN IMMEDIATE")
        for record in records:
            event_id = record["event_id"]
            current = db.execute(
                """SELECT e.*, v.version, v.dates, v.terms, v.status, v.published_at,
                          COALESCE(version_doc.url, initial_doc.url) AS source_url
                   FROM events e JOIN event_versions v ON v.event_id=e.id
                   LEFT JOIN documents version_doc ON version_doc.id='doc:'||e.id||':v'||v.version
                   LEFT JOIN documents initial_doc ON initial_doc.id='doc:'||e.id
                                               AND initial_doc.published_at IS v.published_at
                   WHERE e.id=? AND e.state='candidate'
                     AND NOT EXISTS(SELECT 1 FROM reviews r WHERE r.target_type='event' AND r.target_id=e.id)
                     AND NOT EXISTS(SELECT 1 FROM field_evidence f WHERE f.event_id=e.id)
                   ORDER BY v.version DESC LIMIT 1""", (event_id,)).fetchone()
            if current is None:
                continue
            sec, family, component = _event_identity(record)
            if (sec, family) != (current["security_id"], current["family"]):
                raise ValueError(f"candidate identity changed: {event_id}")
            dates, terms, status = _candidate_content(record)
            source = record.get("source") or {}
            published = source.get("public_date")
            declaration, parent = record.get("declaration_id"), record.get("parent_event_id")
            url = source.get("source_url")
            if (dates, terms, status, component, declaration, parent, published, url) == (
                    json.loads(current["dates"]), json.loads(current["terms"]), current["status"],
                    current["component"], current["declaration_id"], current["parent_event_id"],
                    current["published_at"], current["source_url"]):
                continue
            db.execute(
                """INSERT INTO event_versions
                   (event_id, version, status, published_at, observed_at, dates, terms, change_reason)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 'candidate_source_correction')""",
                (event_id, current["version"] + 1, status, published, source.get("observed_on"),
                 _json_object(dates), _json_object(terms)))
            db.execute("UPDATE events SET component=?, declaration_id=?, parent_event_id=? WHERE id=?",
                       (component, declaration, parent, event_id))
            if url:
                db.execute("""INSERT INTO documents (id, url, source_type, published_at)
                              VALUES (?, ?, 'ISSUER', ?)""",
                           (f"doc:{event_id}:v{current['version'] + 1}", url, published))
            refreshed += 1
    return refreshed


def what_happened(db, ticker=None, family=None):
    """Events (latest version) with their terms, optionally filtered."""
    sql = ("SELECT e.id, e.security_id, e.family, e.component, e.state, e.declaration_id, e.parent_event_id, "
           "v.version, v.status, v.dates, v.terms, v.change_reason "
           "FROM events e JOIN event_versions v ON v.event_id = e.id "
           "WHERE v.version = (SELECT max(version) FROM event_versions w WHERE w.event_id = e.id)")
    args = []
    if ticker:
        sql += " AND e.security_id = ?"
        args.append(_security_id(ticker))
    if family:
        sql += " AND e.family = ?"
        args.append(family)
    rows = []
    for row in db.execute(sql + " ORDER BY e.id", args):
        item = dict(row)
        item["dates"] = json.loads(item["dates"])
        item["terms"] = json.loads(item["terms"])
        rows.append(item)
    return rows


def counts(db):
    """Diagnostic counts of the store."""
    out = {}
    for table in ("securities", "events", "event_versions", "documents",
                  "coverage_assessments", "reviews", "claim_references",
                  "benchmark_tasks", "benchmark_releases"):
        out[table] = db.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"]
    return out


def _version_fingerprint(version, dates, terms):
    return hashlib.sha256(
        json.dumps([version, dates, terms], sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def authorized_reviewer(roster_path, reviewer):
    """Validate a reviewer against a roster file (a JSON list of allowed names)."""
    roster = json.loads(Path(roster_path).read_text(encoding="utf-8"))
    if not isinstance(roster, list) or reviewer not in roster:
        raise ValueError(f"reviewer {reviewer!r} is not in the roster")


def sign_event(db, event_id, reviewer, original_sha256, *, citations=None, note="",
               roster_path=None):
    """Record a signoff bound to the event's current version.

    The signoff becomes ``stale`` if the version's dates/terms change later,
    because the stored fingerprint no longer matches. ``original_sha256`` must be
    a real 64-hex digest; ``citations`` are the field-level references.
    """
    if roster_path is not None:
        authorized_reviewer(roster_path, reviewer)
    if not re.fullmatch(r"[0-9a-f]{64}", original_sha256 or ""):
        raise ValueError("original_sha256 must be a 64-character lowercase hex digest")
    if citations is not None and not isinstance(citations, list):
        raise ValueError("citations must be a list of field citations")
    row = db.execute(
        "SELECT e.id, v.version, v.dates, v.terms FROM events e "
        "JOIN event_versions v ON v.event_id = e.id "
        "WHERE e.id = ? ORDER BY v.version DESC LIMIT 1", (event_id,)).fetchone()
    if row is None:
        raise ValueError(f"unknown event: {event_id}")
    version = row["version"]
    dates = json.loads(row["dates"])
    terms = json.loads(row["terms"])
    fingerprint = _version_fingerprint(version, dates, terms)
    summary = {"original_sha256": original_sha256, "citations": citations or [],
               "fingerprint": fingerprint}
    review_id = hashlib.sha256(
        json.dumps([event_id, version, reviewer, fingerprint], sort_keys=True).encode()
    ).hexdigest()[:16]
    db.execute(
        "INSERT OR REPLACE INTO reviews "
        "(id, target_type, target_id, version, reviewer, reviewed_at, conclusion, reason, evidence_summary) "
        "VALUES (?, 'event', ?, ?, ?, ?, 'approved', ?, ?)",
        (review_id, event_id, version, reviewer, _now(), note,
         json.dumps(summary, sort_keys=True, ensure_ascii=False)))
    db.commit()
    return review_id


def signoff_state(db, event_id):
    """Return the signoff state for an event: unsigned / signed / stale."""
    review = db.execute(
        "SELECT version, evidence_summary FROM reviews "
        "WHERE target_type='event' AND target_id=? "
        "ORDER BY version DESC LIMIT 1", (event_id,)).fetchone()
    if review is None:
        return "unsigned"
    current = db.execute(
        "SELECT version, dates, terms FROM event_versions WHERE event_id=? "
        "ORDER BY version DESC LIMIT 1", (event_id,)).fetchone()
    if current is None:
        return "unsigned"
    summary = json.loads(review["evidence_summary"])
    fingerprint = _version_fingerprint(
        current["version"], json.loads(current["dates"]), json.loads(current["terms"]))
    if fingerprint != summary.get("fingerprint"):
        return "stale"
    return "signed"


COVERAGE_STATUSES = ("not_checked", "checked_with_gaps", "checked_has_event", "checked_no_event")


def sign_coverage(db, security_id, family, date_role, window_start, window_end, status,
                  reviewer, *, checked_sources=None, gaps=None, roster_path=None):
    """Record a coverage assessment for one (security, family, window) cell.

    Only ``checked_no_event`` is a window-level negative, and it requires the
    actually-checked official sources with no recorded access gap.
    """
    if roster_path is not None:
        authorized_reviewer(roster_path, reviewer)
    if status not in COVERAGE_STATUSES:
        raise ValueError(f"status must be one of {COVERAGE_STATUSES}")
    checked_sources = checked_sources or []
    gaps = gaps or []
    if status == "not_checked" and checked_sources:
        raise ValueError("not_checked cannot list checked sources")
    if status != "not_checked" and not checked_sources:
        raise ValueError(f"{status} requires the actually-checked official sources")
    if status == "checked_with_gaps" and not gaps:
        raise ValueError("checked_with_gaps requires recorded access gaps")
    if status == "checked_no_event" and gaps:
        raise ValueError("checked_no_event cannot also have access gaps")
    cid = hashlib.sha256(
        json.dumps([security_id, family, date_role, window_start, window_end], sort_keys=True).encode()
    ).hexdigest()[:16]
    db.execute(
        "INSERT OR REPLACE INTO coverage_assessments "
        "(id, security_id, family, date_role, window_start, window_end, status, "
        " checked_sources, gaps, reviewed_by, reviewed_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (cid, security_id, family, date_role, window_start, window_end, status,
         json.dumps(checked_sources, sort_keys=True), json.dumps(gaps, sort_keys=True),
         reviewer, _now()))
    db.commit()
    return cid


def coverage_state(db, security_id, family, window_start, window_end):
    """The current coverage status for a cell, or 'not_checked' if unrecorded."""
    row = db.execute(
        "SELECT status FROM coverage_assessments "
        "WHERE security_id=? AND family=? AND window_start=? AND window_end=? "
        "ORDER BY reviewed_at DESC LIMIT 1",
        (security_id, family, window_start, window_end)).fetchone()
    return row["status"] if row else "not_checked"


def bind_claim(db, source, source_event_id, claim_version, expected_verdict, *,
               event_id=None, fields=None, field_differences=None):
    """Bind a supplier claim (and its expected verdict) to a ground-truth event.

    ``expected_verdict`` belongs to THIS claim only; a signed event or another
    claim's VERIFIED does not endorse it.
    """
    if expected_verdict not in ("VERIFIED", "INDICATIVE", "BLOCKED", "PENDING_EVIDENCE", "REVIEW_REQUIRED"):
        raise ValueError(f"unknown expected verdict: {expected_verdict}")
    db.execute(
        "INSERT OR REPLACE INTO claim_references "
        "(id, source, source_event_id, claim_version, event_id, field_differences, expected_verdict) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (f"{source}:{source_event_id}:{claim_version}", source, source_event_id,
         claim_version, event_id,
         json.dumps(field_differences or {}, sort_keys=True, ensure_ascii=False),
         expected_verdict))
    db.commit()


def expected_verdict(db, source, source_event_id, claim_version=1):
    """The expected verdict for one supplier claim (None if unrecorded)."""
    row = db.execute(
        "SELECT expected_verdict FROM claim_references "
        "WHERE source=? AND source_event_id=? AND claim_version=?",
        (source, source_event_id, claim_version)).fetchone()
    return row["expected_verdict"] if row else None


def add_field_evidence(db, event_id, version, field, doc_id, span, quote, *, association=None):
    """Pin one field to a document span/quote. Idempotent per (event, version, field)."""
    if not isinstance(span, (list, tuple)) or len(span) != 2:
        raise ValueError("span must be a [start, end] pair")
    db.execute(
        "INSERT OR IGNORE INTO field_evidence "
        "(event_id, version, field, doc_id, span_start, span_end, quote, association) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (event_id, version, field, doc_id, span[0], span[1], quote, association))
    db.commit()


def field_evidence_for(db, event_id, version=None):
    """The field citations pinned for an event version."""
    if version is None:
        version = db.execute(
            "SELECT max(version) AS v FROM event_versions WHERE event_id=?", (event_id,)).fetchone()["v"]
    rows = db.execute(
        "SELECT field, doc_id, span_start, span_end, quote, association "
        "FROM field_evidence WHERE event_id=? AND version=? ORDER BY field",
        (event_id, version)).fetchall()
    return [dict(r) for r in rows]


def create_benchmark_task(db, task_id, task_type, input, scoring_rules):
    """Register a scoring task (give_text / give_ticker / t1_single_day)."""
    if task_type not in ("give_text", "give_ticker", "t1_single_day"):
        raise ValueError(f"unknown task type: {task_type}")
    db.execute(
        "INSERT OR REPLACE INTO benchmark_tasks (id, task_type, input, scoring_rules, frozen_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (task_id, task_type, json.dumps(input, sort_keys=True, ensure_ascii=False),
         json.dumps(scoring_rules, sort_keys=True, ensure_ascii=False), _now()))
    db.commit()


def freeze_release(db, task_id, release_version, reference_events, document_manifest):
    """Freeze a reference release with a content checksum for reproducible scoring."""
    checksum = hashlib.sha256(
        json.dumps([task_id, release_version, reference_events, document_manifest],
                   sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    db.execute(
        "INSERT OR REPLACE INTO benchmark_releases "
        "(id, task_id, release_version, reference_events, document_manifest, checksum, frozen_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (f"{task_id}:{release_version}", task_id, release_version,
         json.dumps(reference_events, sort_keys=True, ensure_ascii=False),
         json.dumps(document_manifest, sort_keys=True, ensure_ascii=False),
         checksum, _now()))
    db.commit()
    return checksum


def release_checksum(db, task_id, release_version):
    row = db.execute(
        "SELECT checksum FROM benchmark_releases WHERE task_id=? AND release_version=?",
        (task_id, release_version)).fetchone()
    return row["checksum"] if row else None


_IDENTITY_DATES = ("announcement_date", "record_date", "payment_date", "completion_date",
                   "effective_date", "legal_effective_date", "scheduled_trade_date",
                   "market_effective_date", "distribution_date")
_DISTINGUISHERS = ("announcement_date", "record_date", "payment_date", "installment_number", "component", "amount_per_share")


def _benchmark_fields(event):
    dates = dict(event.get("dates") or {})
    terms = dict(event.get("terms") or {})
    for alias, role in (("publication_date", "announcement_date"), ("pay_date", "payment_date")):
        if alias in dates:
            value = dates.pop(alias)
            if role in dates and dates[role] != value:
                raise ValueError(f"conflicting {alias} and {role}")
            dates[role] = value
    if "amount" in terms and "amount_per_share" not in terms:
        terms["amount_per_share"] = terms.pop("amount")
    if (component := event.get("component")) not in (None, "unknown"):
        terms["component"] = component
    return dates, terms


def _field_equal(field, expected, actual):
    if field.endswith("_per_share"):
        try:
            amount = Decimal(str(expected))
            return amount.is_finite() and amount == Decimal(str(actual))
        except (InvalidOperation, ValueError):
            return False
    return expected == actual


def _in_benchmark_window(event, task_input):
    role = task_input.get("date_role")
    start, end = task_input.get("start"), task_input.get("end")
    if not role or not (start or end):
        return True
    role = {"publication_date": "announcement_date", "pay_date": "payment_date"}.get(role, role)
    if role == "completion_date" and event["status"] == "pending":
        return False
    value = event["dates"].get(role)
    if not value:
        return False
    return date.fromisoformat(start or "0001-01-01") <= date.fromisoformat(value) <= date.fromisoformat(end or "9999-12-31")


def _pair_weight(ref, agent, *, discriminators):
    rd, rt = ref["dates"], ref["terms"]
    ad, at = agent["dates"], agent["terms"]
    matching_dates = {role for role in _IDENTITY_DATES if rd.get(role) and rd[role] == ad.get(role)}
    if not matching_dates:
        return 0
    # An explicitly different public declaration now represents another event.
    if rd.get("announcement_date") and ad.get("announcement_date") and "announcement_date" not in matching_dates:
        return 0
    expected, actual = rd | rt, ad | at
    common = [f for f in _DISTINGUISHERS if expected.get(f) is not None and actual.get(f) is not None]
    matches = {f for f in common if _field_equal(f, expected[f], actual[f])}
    if discriminators and not matches.intersection(discriminators):
        return 0
    return 1 + len(matching_dates) + 3 * len(matches) - min(len(common) - len(matches), 1)


def _match_group(reference, pool):
    """Consume a prediction once; identical duplicates remain extra."""
    values = [ref["dates"] | ref["terms"] for ref in reference]
    discriminators = set()
    for field in _DISTINGUISHERS:
        known = [row[field] for row in values if row.get(field) is not None]
        if known and any(not _field_equal(field, known[0], value) for value in known[1:]):
            discriminators.add(field)
    remaining = dict(enumerate(pool))
    matches = []
    # Give the strongest independently aligned pair first use of a prediction.
    while reference and remaining:
        pairs = [(_pair_weight(ref, agent, discriminators=discriminators), i, j)
                 for i, ref in enumerate(reference) for j, agent in remaining.items()]
        strength, i, j = max(pairs, key=lambda pair: pair[0])
        if strength <= 0:
            break
        contenders = {r for w, r, p in pairs if p == j and w == strength}
        if len(contenders) > 1:
            # A shared date/amount with no remaining way to identify the row
            # cannot turn an ambiguous prediction into a correct installment.
            del remaining[j]
            continue
        matches.append((reference.pop(i), remaining.pop(j)))
    return matches


def score_benchmark(db, task_id, release_version, agent_events):
    """Score normalized Agent output against a frozen set of known events."""
    row = db.execute(
        """SELECT r.reference_events, t.input FROM benchmark_releases r
           JOIN benchmark_tasks t ON t.id=r.task_id WHERE r.task_id=? AND r.release_version=?""",
        (task_id, release_version)).fetchone()
    if row is None:
        raise ValueError(f"unknown release {task_id}:{release_version}")
    task_input = json.loads(row["input"])
    reference = []
    for item in json.loads(row["reference_events"]):
        rec = db.execute(
            """SELECT e.security_id, e.family, e.component, e.declaration_id, v.status, v.dates, v.terms
               FROM events e JOIN event_versions v ON v.event_id=e.id AND v.version=? WHERE e.id=?""",
            (item["version"], item["event_id"])).fetchone()
        if rec is None:
            raise ValueError(f"release reference is missing: {item['event_id']}")
        normalized = dict(rec, event_id=item["event_id"], dates=json.loads(rec["dates"]), terms=json.loads(rec["terms"]))
        normalized["dates"], normalized["terms"] = _benchmark_fields(normalized)
        if _in_benchmark_window(normalized, task_input):
            reference.append(normalized)

    matches = []
    pending_refs = {}
    predictions = {}
    for event in reference:
        pending_refs.setdefault((event["security_id"], event["family"]), []).append(event)
    for event in agent_events:
        dates, terms = _benchmark_fields(event)
        family, _ = _FAMILY_COMPONENT.get(event.get("family"), (event.get("family"), None))
        predictions.setdefault((event.get("security_id"), family), []).append({"dates": dates, "terms": terms})
    for identity, refs in pending_refs.items():
        matches.extend(_match_group(list(refs), predictions.get(identity, [])))

    field_scores = []
    matched_ids = {r["event_id"] for r, _ in matches}
    for ref, agent in matches:
        expected = ref["dates"] | ref["terms"]
        actual = agent["dates"] | agent["terms"]
        for field, value in expected.items():
            if value is not None:
                field_scores.append(_field_equal(field, value, actual.get(field)))
    declarations = {r["declaration_id"] or r["event_id"] for r in reference}
    hit_declarations = {r["declaration_id"] or r["event_id"] for r, _ in matches}
    count = len(reference)
    missed = [r["event_id"] for r in reference if r["event_id"] not in matched_ids]
    return {"reference_events": count, "matched_events": len(matches),
            "missed_events": len(missed), "extra_events": len(agent_events) - len(matches),
            "event_recall": len(matches) / count if count else None,
            "field_accuracy": sum(field_scores) / len(field_scores) if field_scores else None,
            "field_count": len(field_scores), "missed_event_ids": missed,
            "reference_declarations": len(declarations), "matched_declarations": len(hit_declarations)}
