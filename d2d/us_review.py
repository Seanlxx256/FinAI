"""Review official disclosure candidates and sign them into the US event store."""

import hashlib
import json
import os
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .content.parse import parse_document
from .decision_ops import authorized_reviewer
from .net import normalize_url
from .snapshots import pinned_pair
from .textutil import date_window
from .us_store import _import_batch, _json, _now, _required, _timestamp


_SCHEMA = """
CREATE TABLE IF NOT EXISTS discovery_run (
    id TEXT PRIMARY KEY, queued_at TEXT NOT NULL, coverage TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS discovery_candidate (
    id TEXT PRIMARY KEY, ticker TEXT NOT NULL, url TEXT NOT NULL,
    sha256 TEXT NOT NULL, metadata TEXT NOT NULL, queued_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS discovery_run_candidate (
    run_id TEXT NOT NULL REFERENCES discovery_run(id),
    candidate_id TEXT NOT NULL REFERENCES discovery_candidate(id),
    PRIMARY KEY(run_id,candidate_id)
);
CREATE TABLE IF NOT EXISTS discovery_signoff (
    submission_id TEXT PRIMARY KEY, digest TEXT NOT NULL, reviewer TEXT NOT NULL,
    signed_at TEXT NOT NULL, result TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS discovery_decision (
    candidate_id TEXT PRIMARY KEY REFERENCES discovery_candidate(id),
    submission_id TEXT NOT NULL REFERENCES discovery_signoff(submission_id),
    action TEXT NOT NULL, primary_candidate_id TEXT NOT NULL REFERENCES discovery_candidate(id),
    note TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS discovery_review_evidence (
    candidate_id TEXT NOT NULL REFERENCES discovery_candidate(id),
    event_id INTEGER NOT NULL, version INTEGER NOT NULL, field TEXT NOT NULL,
    span_start INTEGER NOT NULL, span_end INTEGER NOT NULL,
    quote_sha256 TEXT NOT NULL, parser_version TEXT NOT NULL,
    PRIMARY KEY(candidate_id, event_id, version, field),
    FOREIGN KEY(event_id,version) REFERENCES event_version(event_id,version)
);
CREATE TABLE IF NOT EXISTS discovery_signed_event (
    candidate_id TEXT NOT NULL REFERENCES discovery_candidate(id),
    event_id INTEGER NOT NULL, version INTEGER NOT NULL,
    submission_id TEXT NOT NULL REFERENCES discovery_signoff(submission_id), sha256 TEXT NOT NULL,
    FOREIGN KEY(event_id,version) REFERENCES event_version(event_id,version),
    PRIMARY KEY(candidate_id,event_id,version)
);
CREATE TRIGGER IF NOT EXISTS signed_event_no_update BEFORE UPDATE ON discovery_signed_event
BEGIN SELECT RAISE(ABORT,'signed event commitments are immutable'); END;
CREATE TRIGGER IF NOT EXISTS signed_event_no_delete BEFORE DELETE ON discovery_signed_event
BEGIN SELECT RAISE(ABORT,'signed event commitments are immutable'); END;
CREATE TABLE IF NOT EXISTS discovery_disclosure_review (
    candidate_id TEXT NOT NULL REFERENCES discovery_candidate(id),
    event_id INTEGER NOT NULL, version INTEGER NOT NULL,
    document_id INTEGER NOT NULL, published_at TEXT NOT NULL, pins TEXT NOT NULL,
    PRIMARY KEY(candidate_id,event_id,document_id,published_at),
    FOREIGN KEY(event_id,document_id,published_at)
        REFERENCES event_disclosure(event_id,document_id,published_at)
);
CREATE TABLE IF NOT EXISTS discovery_snapshot_location (
    candidate_id TEXT NOT NULL REFERENCES discovery_candidate(id), cache_root TEXT NOT NULL,
    PRIMARY KEY(candidate_id,cache_root)
);
CREATE TABLE IF NOT EXISTS discovery_evaluation_scope (
    candidate_id TEXT PRIMARY KEY REFERENCES discovery_decision(candidate_id),
    parser_version TEXT NOT NULL, retain_until TEXT NOT NULL
);
"""


def setup(db):
    db.executescript(_SCHEMA)


def _digest(data):
    return hashlib.sha256(data).hexdigest()


SIGNED_EVENT_CONTRACT = "us-signed-event-1"


def signed_event_digest(row, candidate_id, submission_id, reviewer, signed_at, pins):
    """Bind the approved normalized terms, source evidence and stable security/event identity."""
    data = {k: row[k] for k in ("source_id", "source_event_id", "security_id", "mic", "share_class",
                                "version", "published_at", "observed_at", "url", "sha256")}
    data.update(contract=SIGNED_EVENT_CONTRACT, candidate_id=candidate_id, submission_id=submission_id,
                reviewer=reviewer, signed_at=signed_at, pins=sorted(pins), terms=json.loads(row["payload"]))
    return _digest(_json(data).encode())


def _sha256(value):
    if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError("expected a lowercase SHA256")
    return value


def enqueue_discovery(db, report):
    """Queue document identities and evidence offsets. Keep source text in snapshots."""
    queued = 0
    skipped = []
    dispositions = []
    run_id = _digest(_json(report).encode())
    coverage = {key: report.get(key) for key in ("start", "end", "mode", "candidate_count")}
    coverage["securities"] = [{key: security.get(key) for key in
                               ("ticker", "sec", "ir", "research_agent", "review_leads",
                                "documents_available", "attempt_counts", "candidate_checks")}
                              for security in report["securities"]]
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT OR IGNORE INTO discovery_run VALUES (?,?,?)",
                   (run_id, _now(), _json(coverage)))
        for security in report["securities"]:
            ticker = _required(security, "ticker").upper()
            for candidate in security["candidates"]:
                reference = {"ticker": ticker, "doc_id": candidate.get("doc_id"),
                             "url": candidate.get("url"), "sha256": candidate.get("sha256")}
                if not candidate.get("sha256") or candidate.get("source_type") not in {"REGULATOR", "ISSUER"}:
                    skipped.append({**reference, "reason": "official document digest required"})
                    dispositions.append({**skipped[-1], "outcome": "skipped"})
                    continue
                digest = _sha256(_required(candidate, "sha256"))
                url = normalize_url(_required(candidate, "url"))
                key = _digest(_json([ticker, url, digest]).encode())
                metadata = {k: candidate.get(k) for k in
                            ("source_type", "accession", "publication_date", "fetched_at", "event_flags", "event_type_hint")}
                metadata["field_suggestions"] = [
                    {k: field.get(k) for k in ("field", "value", "span", "extractor")}
                    for field in candidate.get("field_suggestions", [])
                ]
                metadata["competing_components"] = [
                    {k: component.get(k) for k in
                     ("component", "share_class", "currency_token", "amount", "span", "dates", "quote")}
                    for component in candidate.get("competing_components", [])
                ]
                cursor = db.execute("INSERT OR IGNORE INTO discovery_candidate VALUES (?,?,?,?,?,?)",
                                    (key, ticker, url, digest, _json(metadata), _now()))
                queued += cursor.rowcount
                dispositions.append({**reference, "candidate_id": key,
                                     "outcome": "queued" if cursor.rowcount else "already_queued"})
                db.execute("INSERT OR IGNORE INTO discovery_run_candidate VALUES (?,?)", (run_id, key))
    return {"run_id": run_id, "queued": queued, "skipped": skipped, "dispositions": dispositions}


def list_candidates(db, *, pending_only=True):
    sql = """SELECT c.*, d.action, d.submission_id, d.primary_candidate_id,
                    s.reviewer, s.signed_at
               FROM discovery_candidate c
               LEFT JOIN discovery_decision d ON c.id=d.candidate_id
               LEFT JOIN discovery_signoff s ON s.submission_id=d.submission_id"""
    if pending_only:
        sql += " WHERE d.action IS NULL"
    rows = db.execute(sql + " ORDER BY c.queued_at,c.id")
    return {"candidates": [{**dict(row), "metadata": json.loads(row["metadata"]),
                            "status": row["action"] or "pending"} for row in rows]}


def pilot_report(db, run_id):
    """A run-scoped review queue and signed evidence manifest for evaluation."""
    run = db.execute("SELECT coverage FROM discovery_run WHERE id=?", (run_id,)).fetchone()
    if run is None:
        raise ValueError(f"unknown discovery run: {run_id}")
    coverage = json.loads(run["coverage"])
    ids = {row[0] for row in db.execute(
        "SELECT candidate_id FROM discovery_run_candidate WHERE run_id=?", (run_id,))}
    queue = []
    for candidate in list_candidates(db, pending_only=False)["candidates"]:
        if candidate["id"] not in ids:
            continue
        meta = candidate.pop("metadata")
        fields = sorted({item["field"] for item in meta["field_suggestions"] if item.get("field")})
        if meta["competing_components"]:
            review = "split_or_confirm_components"
        elif {"distribution_amount", "record_date", "pay_date"}.issubset(fields):
            review = "check_declaration_fields"
        elif fields:
            review = "look_for_missing_event_dates"
        else:
            review = "check_for_declaration"
        queue.append({"id": candidate["id"], "ticker": candidate["ticker"], "url": candidate["url"],
                      "sha256": candidate["sha256"], "status": candidate["status"],
                      "source_type": meta["source_type"], "publication_date": meta["publication_date"],
                      "review_action_hint": review, "suggested_fields": fields,
                      "primary_candidate_id": candidate["primary_candidate_id"]})
    priority = {"split_or_confirm_components": 0, "check_declaration_fields": 1,
                "look_for_missing_event_dates": 2, "check_for_declaration": 3}
    queue.sort(key=lambda item: (item["status"] != "pending", priority[item["review_action_hint"]], item["ticker"], item["url"]))

    # Only signed event versions with indexed citations qualify. Direct official
    # feed imports, rejected candidates and mirrors never add labelled events.
    rows = db.execute("""SELECT e.source_id,e.source_event_id,e.security_id,v.version,v.payload,
                                v.published_at,v.observed_at,r.candidate_id,r.field,r.span_start,
                                r.span_end,r.quote_sha256,r.parser_version,c.sha256,s.reviewer,s.signed_at
                           FROM discovery_review_evidence r
                           JOIN discovery_run_candidate rc ON rc.candidate_id=r.candidate_id
                           JOIN discovery_candidate c ON c.id=r.candidate_id
                           JOIN discovery_decision d ON d.candidate_id=r.candidate_id
                           JOIN discovery_signoff s ON s.submission_id=d.submission_id
                           JOIN event_version v ON v.event_id=r.event_id AND v.version=r.version
                           JOIN event e ON e.id=v.event_id
                          WHERE rc.run_id=? ORDER BY e.id,v.version,r.field""", (run_id,))
    events = {}
    for row in rows:
        key = (row["source_id"], row["source_event_id"], row["version"], row["candidate_id"])
        item = events.setdefault(key, {k: row[k] for k in ("source_id", "source_event_id", "security_id",
                                  "version", "published_at", "observed_at", "candidate_id", "sha256", "reviewer", "signed_at")})
        item.setdefault("label", json.loads(row["payload"]))
        item.setdefault("evidence", {})[row["field"]] = {
            "span": [row["span_start"], row["span_end"]], "quote_sha256": row["quote_sha256"],
            "parser_version": row["parser_version"]}
    evaluation_documents = [dict(row) for row in db.execute("""
        SELECT s.candidate_id, d.action, s.parser_version, s.retain_until
        FROM discovery_evaluation_scope s
        JOIN discovery_decision d ON d.candidate_id=s.candidate_id
        JOIN discovery_run_candidate rc ON rc.candidate_id=s.candidate_id
        WHERE rc.run_id=? ORDER BY s.candidate_id
    """, (run_id,))]
    return {"run_id": run_id, "coverage": coverage, "queued_candidates": len(queue),
            "pending_candidates": sum(row["status"] == "pending" for row in queue),
            "signed_event_versions": len(events), "review_queue": queue,
            "signed_evaluation_manifest": list(events.values()),
            "evaluation_documents": evaluation_documents,
            "evaluation_status": "ready_for_labelled_replay" if events or evaluation_documents else "awaiting_signed_events"}


def _get(db, candidate_id):
    row = db.execute("SELECT * FROM discovery_candidate WHERE id=?", (candidate_id,)).fetchone()
    if row is None:
        raise ValueError(f"unknown discovery candidate: {candidate_id}")
    return row


def _read_snapshot(candidate, cache_dir, *, raw=None, parse_snapshot=None, recover_immutable=False):
    """Pin evidence to the original bytes. A refreshed URL cannot silently substitute."""
    raw, metadata, _ = pinned_pair(cache_dir, candidate["url"], candidate["sha256"], supplied_raw=raw,
                                   recover_immutable=recover_immutable)
    if (not isinstance(metadata, dict) or metadata.get("url") != candidate["url"]
            or metadata.get("sha256") != candidate["sha256"]
            or not isinstance(metadata.get("content_type", ""), str)
            or not isinstance(metadata.get("content_encoding", ""), str)
            or metadata.get("http_status") is not None and type(metadata["http_status"]) is not int):
        raise ValueError("snapshot sidecar does not match candidate provenance")
    if parse_snapshot is not None:
        parsed, _, _ = parse_snapshot(raw, metadata)
    else:
        parsed = parse_document(raw, url=candidate["url"], content_type=metadata.get("content_type", ""),
                                content_encoding=metadata.get("content_encoding", ""),
                                http_status=metadata.get("http_status"),
                                legacy_sidecar="content_encoding" not in metadata)
    if not parsed["quality"]["usable"] or not parsed["text"]:
        raise ValueError("snapshot has no usable review text")
    return parsed


def evidence_version_matches(parsed, version):
    """Accept older pins against the identical canonical text, never against a changed text format."""
    return version in (parsed["parser_version"], parsed["evidence_text_version"])


def load_review_snapshot(db, candidate_id, cache_dir):
    candidate = _get(db, candidate_id)
    expiry = db.execute("""SELECT min(d.retain_until) FROM discovery_review_evidence r
                             JOIN event_version v ON v.event_id=r.event_id AND v.version=r.version
                             JOIN document_version d ON d.id=v.document_id
                            WHERE r.candidate_id=?""", (candidate_id,)).fetchone()[0]
    if expiry and expiry <= _now():
        raise ValueError("approved document retention has expired")
    scope = db.execute("SELECT parser_version, retain_until FROM discovery_evaluation_scope WHERE candidate_id=?",
                       (candidate_id,)).fetchone()
    if scope and scope["retain_until"] <= _now():
        raise ValueError("evaluation document retention has expired")
    parsed = _read_snapshot(candidate, cache_dir)
    if scope and not evidence_version_matches(parsed, scope["parser_version"]):
        raise ValueError("evaluation document parser changed since signoff")
    return candidate, parsed


def read_document(db, candidate_id, cache_dir, *, offset=0, limit=8000):
    if offset < 0 or not 1 <= limit <= 24000:
        raise ValueError("offset must be nonnegative and limit must be between 1 and 24000")
    candidate, parsed = load_review_snapshot(db, candidate_id, cache_dir)
    text = parsed["text"]
    pins = db.execute("""SELECT e.source_id,e.source_event_id,r.version,r.field,
                                r.span_start,r.span_end,r.quote_sha256,r.parser_version
                           FROM discovery_review_evidence r JOIN event e ON r.event_id=e.id
                          WHERE r.candidate_id=? ORDER BY e.id,r.version,r.field""", (candidate_id,))
    runs = db.execute("""SELECT r.id,r.coverage FROM discovery_run r
                          JOIN discovery_run_candidate c ON c.run_id=r.id
                         WHERE c.candidate_id=? ORDER BY r.queued_at,r.id""", (candidate_id,))
    return {"id": candidate_id, "ticker": candidate["ticker"], "url": candidate["url"],
            "sha256": candidate["sha256"], "parser_version": parsed["parser_version"],
            "offset": offset, "text": text[offset:offset + limit], "text_length": len(text),
            "analysis": json.loads(candidate["metadata"]), "signed_evidence": [dict(row) for row in pins],
            "discovery_runs": [{"id": row["id"], **json.loads(row["coverage"])} for row in runs]}


def _pins(event, evidence, parsed):
    fields = {"state", "security_id", "component", "published_at"}
    if event.get("state") == "announced":
        fields.update(("amount", "currency", "amount_basis"))
    fields.update(key for key in ("record_date", "ex_date", "pay_date") if event.get(key) is not None)
    if not isinstance(evidence, dict) or fields != set(evidence):
        raise ValueError(f"evidence fields must be exactly: {', '.join(sorted(fields))}")
    text = parsed["text"]
    pins = []
    for field, item in evidence.items():
        span = item["span"]
        if not isinstance(span, list) or len(span) != 2 or not all(type(n) is int for n in span):
            raise ValueError(f"invalid source span for {field}")
        start, end = span
        if not 0 <= start < end <= len(text):
            raise ValueError(f"source span outside document for {field}")
        quote = text[start:end]
        if not quote.strip() or item.get("quote") != quote:
            raise ValueError(f"quote does not match the pinned document for {field}")
        if field=="currency":
            from .disclosure_evidence import currency_codes
            if currency_codes(quote) != {event[field]}:
                raise ValueError("review quote names no currency, a different currency, or multiple currencies")
        if field in ("component","amount") and event.get("component") in ("regular","special","supplemental"):
            components = {word.lower() for word in re.findall(r"\b(regular|special|supplemental)\b",quote,re.I)}
            if components and components != {event["component"]}:
                raise ValueError("review quote names a different or ambiguous dividend component")
        if field in ("record_date", "ex_date", "pay_date"):
            dates = date_window(quote)
            if event[field] not in {d.isoformat() for d, _, _ in dates}:
                raise ValueError(f"review quote does not contain the signed date for {field}")
            roles = set()
            prior = 0
            for day, begin, finish in sorted(dates,key=lambda t:t[1]):
                if day.isoformat() == event[field]:
                    prefix = quote[prior:begin]
                    labels = list(re.finditer(r"\b(record|payable|payment|paid|ex[- ]dividend|ex[- ]date)\b",
                                              prefix,re.I))
                    if labels:
                        marker = labels[-1].group().lower()
                        if marker.startswith("ex"):
                            roles.add("ex_date")
                        else:
                            roles.add("record_date" if marker=="record" else "pay_date")
                prior = finish
            if roles and field not in roles:
                raise ValueError(f"reviewed date is attributed to a different role than {field}")
        if field == "amount":
            written = re.findall(r"(?<![\w.,-])(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?![\w.,])", quote)
            try:
                supported = Decimal(event[field]) in {Decimal(value) for value in written}
            except (InvalidOperation, TypeError):
                supported = False
            if not supported:
                raise ValueError("review quote does not contain the signed amount")
        pins.append((field, start, end, _digest(quote.encode()), parsed["parser_version"]))
    return pins


def _require_component_binding(event, evidence):
    """A component-specific value must be attributable to this event's component.

    A bare amount like ``0.30`` on a page that also announces a different component
    cannot be signed as this component's amount merely because the number is present.
    The reviewer either cites a span whose text names the component, or records an
    explicit ``component`` binding on the value's evidence.
    """
    component = event.get("component")
    if component not in ("regular", "special", "supplemental"):
        return
    for field in ("amount", "amount_basis"):
        item = evidence.get(field)
        if item is None:
            continue
        quote = item.get("quote", "")
        named = {word.lower() for word in re.findall(r"\b(regular|special|supplemental)\b", quote, re.I)}
        if named:
            if named != {component}:
                raise ValueError(f"{field} review quote names a different or ambiguous dividend component")
        elif item.get("component") != component:
            raise ValueError(f"{field} evidence is not bound to the signed component")


def sign_discovery(db, submission, cache_dir):
    """Commit decisions, event versions and evidence references as one transaction."""
    submission_id = _required(submission, "submission_id")
    store_path = next(row[2] for row in db.execute("PRAGMA database_list") if row[1] == "main")
    if not store_path:
        raise ValueError("discovery signoff requires a persistent event store and its reviewer roster")
    reviewer = authorized_reviewer(store_path, _required(submission, "reviewer"))
    source_id = _required(submission, "source_id")
    authorization = _required(submission, "authorization_ref")
    decisions = submission["decisions"]
    if not isinstance(decisions, list) or not decisions:
        raise ValueError("signoff requires one or more decisions")
    digest = _digest(_json(submission).encode())
    # Keep only a relocation-friendly pointer. The original bytes remain in the approved cache.
    cache_root = os.path.relpath(Path(cache_dir).resolve(), Path(store_path).resolve().parent)
    with db:
        db.execute("BEGIN IMMEDIATE")
        prior = db.execute("SELECT digest,result FROM discovery_signoff WHERE submission_id=?",
                           (submission_id,)).fetchone()
        if prior:
            if prior["digest"] != digest:
                raise ValueError("submission ID already signed with different content")
            # An authorized replay can rebind a migrated store to identical approved originals.
            for candidate in db.execute("""SELECT c.* FROM discovery_candidate c
                      JOIN discovery_decision d ON d.candidate_id=c.id
                      WHERE d.submission_id=? AND d.action='approve'""", (submission_id,)):
                if not db.execute("""SELECT 1 FROM discovery_snapshot_location
                          WHERE candidate_id=? AND cache_root=?""", (candidate["id"], cache_root)).fetchone():
                    load_review_snapshot(db, candidate["id"], cache_dir)
                    db.execute("INSERT INTO discovery_snapshot_location VALUES (?,?)", (candidate["id"], cache_root))
            return {**json.loads(prior["result"]), "already_signed": True}
        events, links, pin_rows, scope_rows, seen = [], [], [], [], set()
        for decision in decisions:
            candidate = _get(db, _required(decision, "candidate_id"))
            key = candidate["id"]
            action = _required(decision, "action")
            note = _required(decision, "note")
            if action not in {"approve", "insufficient", "out_of_scope", "no_new_dividend"}:
                raise ValueError("action must be approve, insufficient, out_of_scope or no_new_dividend")
            complete = decision.get("evaluation_complete", False)
            if type(complete) is not bool or (complete and action != "approve"):
                raise ValueError("evaluation_complete requires an approval of all in-scope events")
            complete = complete or action == "no_new_dividend"
            related = decision.get("mirror_ids", [])
            approved = decision.get("events", [])
            if not isinstance(related, list) or not isinstance(approved, list):
                raise ValueError("mirror_ids and events must be arrays")
            if action != "approve" and (related or approved):
                raise ValueError("only approval can link mirrors or import events")
            for other_id in [key, *related]:
                other = _get(db, other_id)
                if other["ticker"] != candidate["ticker"]:
                    raise ValueError("mirrored candidates must name the same ticker")
                if other_id in seen or db.execute(
                        "SELECT 1 FROM discovery_decision WHERE candidate_id=?", (other_id,)).fetchone():
                    raise ValueError(f"candidate already included or signed: {other_id}")
                seen.add(other_id)
                links.append((other_id, action if other_id == key else "mirror", key, note))
            if action != "approve" and not complete:
                continue
            if action == "approve" and not approved:
                raise ValueError("approval must contain at least one reviewed event")
            retained_until = _timestamp(_required(decision, "retain_until"))
            parsed = _read_snapshot(candidate, cache_dir)
            if not evidence_version_matches(parsed, _required(decision, "parser_version")):
                raise ValueError("parser version changed since review; reopen the candidate document")
            if complete:
                scope_rows.append((key, parsed["parser_version"], retained_until))
            for item in approved:
                event = dict(item["event"])
                if "document" in event:
                    raise ValueError("official document is supplied by the candidate")
                pins = _pins(event, item["evidence"], parsed)
                _require_component_binding(event, item["evidence"])
                event["document"] = {"url": candidate["url"], "sha256": candidate["sha256"],
                                     "retain_until": retained_until}
                events.append(event)
                pin_rows.append((key, event["source_event_id"], _timestamp(event["published_at"]), pins))

        imported = None
        if events:
            source = db.execute("SELECT cursor FROM source WHERE id=?", (source_id,)).fetchone()
            imported = _import_batch(db, {"source_id": source_id, "role": "official",
                                         "authorization_ref": authorization, "cursor": f"review:{submission_id}",
                                         "previous_cursor": source["cursor"] if source else None, "events": events})
            if imported["revision_conflicts_added"]:
                raise ValueError("signoff conflicts with an existing revision; supply a proven publication time or source revision")
        result = {"submission_id": submission_id, "reviewer": reviewer, "already_signed": False,
                  "decisions": len(links), "reviewed_events": len(events), "official_import": imported,
                  "event_commitment": SIGNED_EVENT_CONTRACT}
        signed_at = _now()
        db.execute("INSERT INTO discovery_signoff VALUES (?,?,?,?,?)",
                   (submission_id, digest, reviewer, signed_at, _json(result)))
        db.executemany("INSERT INTO discovery_decision VALUES (?,?,?,?,?)",
                       ((candidate_id, submission_id, action, primary, note)
                        for candidate_id, action, primary, note in links))
        db.executemany("INSERT OR IGNORE INTO discovery_snapshot_location VALUES (?,?)",
                       ((candidate_id, cache_root) for candidate_id, _, _, _ in pin_rows))
        db.executemany("INSERT INTO discovery_evaluation_scope VALUES (?,?,?)", scope_rows)
        for candidate_id, event_key, published, pins in pin_rows:
            supplemental = db.execute("""SELECT x.* FROM event_disclosure x
                                         JOIN event e ON e.id=x.event_id
                                         JOIN document_version d ON d.id=x.document_id
                                         JOIN discovery_candidate c ON c.url=d.url AND c.sha256=d.sha256
                                         WHERE e.source_id=? AND e.source_event_id=?
                                         AND c.id=? AND x.published_at=?""",
                                      (source_id, event_key, candidate_id, published)).fetchone()
            if supplemental:
                db.execute("INSERT INTO discovery_disclosure_review VALUES (?,?,?,?,?,?)",
                           (candidate_id, supplemental["event_id"], supplemental["version"],
                            supplemental["document_id"], published, _json(pins)))
                continue
            version = db.execute("""SELECT e.id,e.source_id,e.source_event_id,e.security_id,sec.mic,sec.share_class,
                                           v.version,v.payload,v.published_at,v.observed_at,doc.url,doc.sha256
                                      FROM event e JOIN event_version v ON v.event_id=e.id
                                      JOIN security sec ON sec.id=e.security_id
                                      JOIN document_version doc ON doc.id=v.document_id AND doc.source_id=e.source_id
                                     WHERE e.source_id=? AND e.source_event_id=? ORDER BY v.version DESC LIMIT 1""",
                                 (source_id, event_key)).fetchone()
            db.execute("INSERT INTO discovery_signed_event VALUES (?,?,?,?,?)",
                       (candidate_id, version["id"], version["version"], submission_id,
                        signed_event_digest(version, candidate_id, submission_id, reviewer, signed_at, pins)))
            db.executemany("INSERT INTO discovery_review_evidence VALUES (?,?,?,?,?,?,?,?)",
                           ((candidate_id, version["id"], version["version"], *pin) for pin in pins))
    return result
