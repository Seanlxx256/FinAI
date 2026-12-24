"""GT-free daily ledger, per-source coverage and immutable announcement versions."""
from __future__ import annotations
import copy
import hashlib
import json
import sqlite3
import uuid
from datetime import date, timedelta
from .ca_engine_spec import ENGINE_REQUIRED_FIELDS
from .ca_official_policy import document_issues, field_issues, day, ROLE_PATTERNS
import re


def assess_sweep(required_sources: list[str], checks: list[dict], *, pending: int,
                 announcements: int, updates: int) -> dict:
    by_source = {c["source_id"]: c for c in checks}
    gaps = []
    for source in required_sources:
        c = by_source.get(source, {})
        if not c or not all(c.get(k) is True for k in ("success", "window_complete", "pagination_complete", "parse_complete")) or c.get("budget_exhausted"):
            gaps.append(source)
    complete = bool(required_sources) and not gaps and not pending
    coverage = "COMPLETE" if complete else "PARTIAL" if any(c.get("success") for c in checks) else "UNAVAILABLE"
    result = "PENDING_REVIEW" if pending else "EVENT_UPDATED" if updates else "NEW_DISCLOSURE_NO_FIELD_CHANGE" if announcements else "NO_NEW_DISCLOSURE_IN_SCOPE"
    if not complete and result == "NO_NEW_DISCLOSURE_IN_SCOPE":
        result = "CHECK_PARTIAL_NO_NEW_DISCLOSURE_IN_CHECKED_SOURCES"
    if result in {"NO_NEW_DISCLOSURE_IN_SCOPE", "CHECK_PARTIAL_NO_NEW_DISCLOSURE_IN_CHECKED_SOURCES"}:
        message = ("No new disclosure found within the configured scope as of this cutoff."
                   if complete else "Checks partially completed; no new disclosure found in checked sources. Remaining sources require retry.")
    else:
        message = result.replace("_", " ").capitalize() + ("; coverage incomplete." if not complete else ".")
    return dict(coverage_state=coverage, disclosure_result=result, missing_sources=gaps,
                pending_candidates=pending, message=message)


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript("""
    CREATE TABLE IF NOT EXISTS sweep(id TEXT PRIMARY KEY,ticker TEXT,cutoff TEXT,payload TEXT);
    CREATE TABLE IF NOT EXISTS source_check(sweep_id TEXT,source_id TEXT,payload TEXT,PRIMARY KEY(sweep_id,source_id));
    CREATE TABLE IF NOT EXISTS source_watermark(ticker TEXT,source_id TEXT,cutoff TEXT,PRIMARY KEY(ticker,source_id));
    CREATE TABLE IF NOT EXISTS document(id TEXT PRIMARY KEY,payload TEXT);
    CREATE TABLE IF NOT EXISTS event(id TEXT PRIMARY KEY,ticker TEXT,action_type TEXT,latest_version INTEGER);
    CREATE TABLE IF NOT EXISTS event_version(event_id TEXT,version INTEGER,cutoff TEXT,payload TEXT,PRIMARY KEY(event_id,version));
    CREATE TABLE IF NOT EXISTS announcement(id TEXT PRIMARY KEY,event_id TEXT,ticker TEXT,document_id TEXT,cutoff TEXT,status TEXT,payload TEXT);
    CREATE TABLE IF NOT EXISTS field_observation(id TEXT PRIMARY KEY,event_id TEXT,sweep_id TEXT,payload TEXT);
    CREATE TABLE IF NOT EXISTS followup(event_id TEXT PRIMARY KEY,status TEXT,missing TEXT,next_check_after TEXT);
    CREATE TABLE IF NOT EXISTS late_discovery(id TEXT PRIMARY KEY,sweep_id TEXT,payload TEXT);
    CREATE TABLE IF NOT EXISTS document_revision(document_id TEXT PRIMARY KEY,previous_document_id TEXT,known_at TEXT,payload TEXT);
    """)
    return db


def latest_events(db, ticker=None):
    query = "SELECT e.*,v.payload FROM event e JOIN event_version v ON v.event_id=e.id AND v.version=e.latest_version"
    params = ()
    if ticker:
        query += " WHERE e.ticker=?"; params = (ticker,)
    return [dict(json.loads(r["payload"]), event_id=r["id"], version=r["latest_version"]) for r in db.execute(query, params)]


def _evidence_available_date(evidence: dict) -> str | None:
    if not isinstance(evidence, dict):
        return None
    for key in ("source_published_at", "published_at", "source_date"):
        value = str(evidence.get(key) or "")[:10]
        if value:
            return value
    return None


def _is_later_official_revision(old_event: dict | None, field: str, new_evidence: dict) -> bool:
    """Accept a changed value only when the cited official evidence is later.

    This is a controlled revision, not a generic overwrite. The new evidence has
    already passed ``field_issues``; the old event must have its own evidence
    with a strictly earlier available date. Missing/ambiguous evidence and
    semantic conflicts remain pending review.
    """
    if not old_event or not isinstance(new_evidence, dict) or not new_evidence.get("document_id"):
        return False
    old_evidence = (old_event.get("field_evidence") or {}).get(field)
    old_date = _evidence_available_date(old_evidence or {})
    new_date = _evidence_available_date(new_evidence)
    if not old_date or not new_date or new_date <= old_date:
        return False
    # Never auto-replace an association anchor that would identify a different
    # event; link_event would already have rejected a conflicting anchor, but
    # keep the guard explicit here.
    if field in {"record_date", "payment_date", "transaction_id", "election_deadline", "halt_start_at"}:
        return False
    return True


def _proposal_confidence_level(proposal: dict) -> str:
    confidence = proposal.get("confidence")
    if not isinstance(confidence, dict):
        confidence = (proposal.get("raw_prediction") or {}).get("confidence")
    return str((confidence or {}).get("level") or "").upper()


def link_event(events: list[dict], prediction: dict) -> tuple[str | None, bool]:
    """Link on business keys, never amount alone or GT reference IDs."""
    fields = prediction.get("fields", {})
    candidates = []
    for event in events:
        if event["action_type"] != prediction["action_type"]:
            continue
        previous = event["fields"]
        anchors = ("record_date", "payment_date", "transaction_id", "election_deadline")
        if prediction["action_type"] == "TRADING_SUSPENSION":
            anchors = ("halt_start_at",)
        elif prediction["action_type"] == "DELISTING":
            anchors = ("last_trading_date", "delisting_effective_date")
        scope = "affected_market" if prediction["action_type"] == "TRADING_SUSPENSION" else "affected_exchange"
        if prediction["action_type"] in {"TRADING_SUSPENSION", "DELISTING"} and fields.get(scope) and previous.get(scope) and fields[scope] != previous[scope]:
            continue
        matches = [k for k in anchors if fields.get(k) is not None and fields.get(k) == previous.get(k)]
        conflicts = [k for k in anchors if fields.get(k) is not None and previous.get(k) is not None and fields[k] != previous[k]]
        if matches and not conflicts:
            candidates.append(event["event_id"])
    if len(candidates) == 1:
        return candidates[0], False
    if candidates or any(e["action_type"] == prediction["action_type"] and e.get("followup_status") in {"OPEN", "OPEN_REVIEW"} for e in events):
        # A later document with no reliable anchor is ambiguous, not a second event.
        return None, True
    return None, False


def missing_terms(prediction):
    fields = prediction.get("fields", {})
    statuses = prediction.get("field_status", {})
    return [k for k in ENGINE_REQUIRED_FIELDS.get(prediction["action_type"], ())
            if fields.get(k) in (None, "", [], {}) and statuses.get(k) != "NOT_APPLICABLE"]


def run_sweep(db, *, ticker: str, cutoff: str, documents: list[dict], checks: list[dict],
              policy: dict, extractor, sweep_id=None) -> dict:
    """Extractor receives only accepted documents + ticker/date, never GT or future docs."""
    ticker = ticker.upper()
    sweep_id = sweep_id or str(uuid.uuid4())
    existing = db.execute("SELECT payload FROM sweep WHERE id=?", (sweep_id,)).fetchone()
    if existing:
        return json.loads(existing[0])
    newest = db.execute("SELECT MAX(cutoff) FROM sweep WHERE ticker=?", (ticker,)).fetchone()[0]
    if newest and cutoff < newest:
        raise ValueError("Cannot rewrite a past sweep; replay into an independent ledger")
    raw, accepted, rejected, pending, announcements, updates = [], [], [], 0, 0, 0
    announcement_groups = set()
    receipts = copy.deepcopy(checks)
    valid_documents={d['document_id']:d for d in documents if not document_issues(d,ticker,cutoff,policy)}
    def mark_gap(source_id, reason):
        for receipt in receipts:
            if receipt["source_id"] == source_id:
                receipt["parse_complete"] = False
                receipt.setdefault("issues", []).append(reason)
    with db:
        for document in documents:
            issues = document_issues(document, ticker, cutoff, policy)
            if issues:
                rejected.append(dict(document_id=document.get("document_id"), issues=issues))
                mark_gap(document.get("source_id"), ",".join(issues))
                pending += 1
                continue
            doc_id = document["document_id"]
            is_new_document = db.execute("SELECT 1 FROM document WHERE id=?", (doc_id,)).fetchone() is None
            if is_new_document:
                prior=[json.loads(r['payload']) for r in db.execute('SELECT payload FROM document')]
                prior=[d for d in prior if d.get('url')==document.get('url') and d['document_id']!=doc_id]
                if prior:
                    previous=prior[-1]
                    revision=dict(url=document['url'],old_hash=previous.get('raw_sha256'),new_hash=document.get('raw_sha256'),
                        public_updated_at=document.get('public_updated_at'),first_seen_at=document.get('first_seen_at'),known_at=cutoff)
                    db.execute('INSERT INTO document_revision VALUES (?,?,?,?)',(doc_id,previous['document_id'],cutoff,json.dumps(revision)))
            db.execute("INSERT OR IGNORE INTO document VALUES (?,?)", (doc_id, json.dumps(document)))
            previous_mark = db.execute("SELECT cutoff FROM source_watermark WHERE ticker=? AND source_id=?", (ticker, document.get("source_id", ""))).fetchone()
            if is_new_document and previous_mark and day(document["published_at"]) < day(previous_mark[0]):
                detail = dict(ticker=ticker, document_id=doc_id, published_at=document["published_at"],
                              first_seen_at=cutoff, prior_cutoff=previous_mark[0],
                              classification="late_observation_requires_availability_and_sla_review")
                db.execute("INSERT INTO late_discovery VALUES (?,?,?)", (str(uuid.uuid4()), sweep_id, json.dumps(detail)))
            proposals = extractor(ticker=ticker, cutoff=cutoff, documents=[document])
            for index, proposal in enumerate(proposals):
                action = proposal.get("action_type")
                if action not in ENGINE_REQUIRED_FIELDS:
                    pending += 1
                    rejected.append(dict(document_id=doc_id,issues=["unknown_action_type"]))
                    continue
                raw.append(copy.deepcopy(proposal))
                observation = copy.deepcopy(proposal)
                fields, statuses, evidence = {}, {}, {}
                field_rejections = []
                for field, value in proposal.get("fields", {}).items():
                    if value in (None, "", [], {}):
                        continue
                    binding = proposal.get("field_evidence", {}).get(field, {})
                    errors = field_issues(field, value, binding, valid_documents, ticker, cutoff, policy)
                    if errors:
                        field_rejections.append(dict(field=field, value=value, issues=errors))
                    else:
                        fields[field] = value
                        statuses[field] = binding.get("status", "PRESENT")
                        evidence[field] = binding
                for field in ENGINE_REQUIRED_FIELDS.get(action, ()):
                    if field not in fields:
                        statuses[field] = "UNRESOLVED"
                for field, review in proposal.get("reviewed_absences", {}).items():
                    if (field not in fields and field == "ex_date"
                            and action in {"SPECIAL_CASH_DIVIDEND", "REGULAR_CASH_DIVIDEND"}
                            and review.get("document_id") == doc_id
                            and review.get("method") == "full_document_no_ex_date_role_expression"
                            and not re.search(ROLE_PATTERNS[field],document["text"],re.I)):
                        statuses[field] = "NOT_DISCLOSED_AT_ANNOUNCEMENT"
                observation.update(fields=fields, field_status=statuses, field_evidence=evidence,
                                   rejected_fields=field_rejections)
                accepted.append(observation)
                signature = proposal.get("component_key") or str(index)
                ann_id = hashlib.sha256(f"{ticker}|{doc_id}|{action}|{signature}".encode()).hexdigest()
                old_announcement = db.execute("SELECT status FROM announcement WHERE id=?", (ann_id,)).fetchone()
                if old_announcement and old_announcement[0] == "APPLIED":
                    continue
                event_id, ambiguous = link_event(latest_events(db, ticker), observation)
                if ambiguous or not fields:
                    pending += 1
                    db.execute("INSERT OR REPLACE INTO announcement VALUES (?,?,?,?,?,?,?)",
                               (ann_id, None, ticker, doc_id, cutoff, "PENDING_REVIEW", json.dumps(observation)))
                    continue
                event_id = event_id or str(uuid.uuid4())
                old_event = next((e for e in latest_events(db, ticker) if e["event_id"] == event_id), None)
                merged = copy.deepcopy(old_event or dict(action_type=action, fields={}, field_status={}, field_evidence={}))
                conflicts = []
                auto_revisions = []
                for field, value in fields.items():
                    old_value = merged["fields"].get(field)
                    allowed_transition = (field == "status" and old_value in {"announced","declared","pending","approved"}
                                          and value in {"effective","completed","paid","cancelled","withdrawn"})
                    if old_value is not None and old_value != value and not allowed_transition:
                        if not _is_later_official_revision(old_event, field, evidence.get(field) or {}):
                            conflicts.append(field)
                            continue
                        previous_evidence = ((old_event or {}).get("field_evidence") or {}).get(field)
                        merged.setdefault("field_revisions", {})[field] = {
                            "previous": old_value,
                            "new": value,
                            "previous_evidence": copy.deepcopy(previous_evidence),
                            "evidence": copy.deepcopy(evidence[field]),
                            "known_at": cutoff,
                            "reason": "later_official_evidence",
                        }
                        auto_revisions.append({"field": field, "previous": old_value, "new": value,
                                               "new_source_date": _evidence_available_date(evidence[field])})
                        pending_revisions = merged.get("pending_revisions") or {}
                        pending_revisions.pop(field, None)
                        if pending_revisions:
                            merged["pending_revisions"] = pending_revisions
                        else:
                            merged.pop("pending_revisions", None)
                    merged["fields"][field] = value
                    merged["field_status"][field] = statuses[field]
                    merged["field_evidence"][field] = evidence[field]
                for field, status in statuses.items():
                    if field not in merged["fields"]:
                        merged["field_status"][field] = status
                if auto_revisions:
                    observation["auto_revisions"] = auto_revisions
                if conflicts:
                    pending += 1
                    db.execute("INSERT OR REPLACE INTO announcement VALUES (?,?,?,?,?,?,?)",
                               (ann_id, event_id, ticker, doc_id, cutoff, "PENDING_REVIEW", json.dumps(dict(observation, conflicts=conflicts))))
                    merged['pending_revisions']={field:{'current':(old_event or {}).get('fields',{}).get(field),
                        'candidate':fields[field],'evidence':evidence[field]} for field in conflicts}
                else:
                    # Pending revisions are current-state bookkeeping, not a
                    # permanent review latch. A clean later sweep clears them.
                    merged.pop('pending_revisions', None)
                missing = missing_terms(merged)
                semantic = list(proposal.get('semantic_conflicts') or [])
                previous_semantic = list(merged.get('semantic_conflicts') or [])
                warnings = list(merged.get('review_warnings') or [])
                low_confidence = _proposal_confidence_level(proposal) == 'LOW'
                unresolved_semantic = list(semantic) if (semantic and (missing or conflicts or low_confidence)) else []
                if semantic and not unresolved_semantic:
                    warnings.extend(semantic)
                if not semantic and previous_semantic:
                    # The earlier semantic objection is no longer present in
                    # the current evidence; keep it as an audit warning, not a
                    # blocking review.
                    warnings.extend(previous_semantic)
                review_reasons = []
                if missing:
                    review_reasons.append('missing_required_fields')
                if conflicts:
                    review_reasons.append('field_conflict')
                if unresolved_semantic:
                    review_reasons.append('semantic_conflict')
                if low_confidence:
                    review_reasons.append('low_confidence')
                if unresolved_semantic:
                    pending += 1
                    merged['semantic_conflicts'] = unresolved_semantic
                else:
                    merged.pop('semantic_conflicts', None)
                if warnings:
                    merged['review_warnings'] = sorted(set(warnings))
                else:
                    merged.pop('review_warnings', None)
                if review_reasons:
                    merged['review_status'] = 'PENDING_REVIEW'
                    merged['review_reasons'] = review_reasons
                    merged['review_confidence'] = _proposal_confidence_level(proposal) or None
                else:
                    merged.pop('review_status', None)
                    merged.pop('review_reasons', None)
                    merged.pop('review_confidence', None)
                terminal = merged["fields"].get("status") in {"cancelled", "withdrawn"}
                needs_review = merged.get('review_status') == 'PENDING_REVIEW'
                merged.update(ticker=ticker, followup_status="CLOSED_TERMINAL" if terminal else "OPEN_REVIEW" if needs_review else "OPEN" if missing else "COMPLETE",
                              missing_required=missing, known_at=cutoff, last_announcement_id=ann_id,
                              downstream_ready=not missing and merged.get("review_status") != "PENDING_REVIEW")
                review_changed = old_event is not None and any(
                    merged.get(key) != old_event.get(key)
                    for key in ("review_status", "semantic_conflicts", "pending_revisions", "field_revisions",
                                "review_reasons", "review_warnings", "review_confidence")
                )
                changed = (old_event is None or merged["fields"] != old_event["fields"]
                           or merged["field_status"] != old_event["field_status"] or review_changed)
                version = (old_event["version"] if old_event else 0) + (1 if changed else 0)
                if changed:
                    db.execute("INSERT OR REPLACE INTO event VALUES (?,?,?,?)", (event_id,ticker,action,version))
                    db.execute("INSERT INTO event_version VALUES (?,?,?,?)", (event_id,version,cutoff,json.dumps(merged)))
                    updates += 1
                db.execute("INSERT INTO field_observation VALUES (?,?,?,?)", (str(uuid.uuid4()),event_id,sweep_id,json.dumps(observation)))
                db.execute("INSERT OR REPLACE INTO announcement VALUES (?,?,?,?,?,?,?)", (ann_id,event_id,ticker,doc_id,cutoff,"PARTIALLY_APPLIED" if conflicts else "APPLIED",json.dumps(observation)))
                interval = int(policy.get('daily', {}).get('followup_interval_days', 1))
                if interval < 1:
                    raise ValueError('followup_interval_days must be positive')
                next_check = (date.fromisoformat(day(cutoff)) + timedelta(days=interval)).isoformat() if (missing or needs_review) and not terminal else None
                db.execute("INSERT OR REPLACE INTO followup VALUES (?,?,?,?)", (event_id,merged["followup_status"],json.dumps(missing),next_check))
                announcement_groups.add((event_id,document.get("announcement_group",doc_id),signature))
        announcements = len(announcement_groups)
        verdict = assess_sweep(policy["required_sources"], receipts, pending=pending, announcements=announcements, updates=updates)
        result = dict(sweep_id=sweep_id,ticker=ticker,cutoff=cutoff,policy_version=policy["version"],events_as_of=latest_events(db,ticker),
                      **verdict,documents_checked=len(documents),new_announcements=announcements,
                      event_updates=updates,raw_predictions=raw,accepted_predictions=accepted,
                      rejected_documents=rejected,source_checks=receipts)
        for receipt in receipts:
            db.execute("INSERT INTO source_check VALUES (?,?,?)", (sweep_id,receipt["source_id"],json.dumps(receipt)))
            if not pending and receipt["source_id"] not in verdict["missing_sources"]:
                db.execute("INSERT INTO source_watermark VALUES (?,?,?) ON CONFLICT(ticker,source_id) DO UPDATE SET cutoff=MAX(cutoff,excluded.cutoff)", (ticker,receipt["source_id"],cutoff))
        db.execute("INSERT INTO sweep VALUES (?,?,?,?)", (sweep_id,ticker,cutoff,json.dumps(result)))
    return result
