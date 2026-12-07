"""Read independently approved official event versions and per-component publication holds."""
from collections import defaultdict
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3

from .content.parse import parse_document
from .provenance import official_reference_host
from .us_review import SIGNED_EVENT_CONTRACT, _pins, _read_snapshot, evidence_version_matches, signed_event_digest
from .us_store import _json, _now, _timestamp

_PIN_TABLES = {"discovery_review_evidence", "discovery_candidate", "discovery_decision", "discovery_signoff"}
_DATES = {"record_date", "ex_date", "pay_date"}


def _terms(raw):
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    except (TypeError, ValueError):
        pass
    return {}


def _retained(until, purged, cutoff):
    try:
        return not purged and _timestamp(until) > cutoff
    except (ValueError, TypeError):
        return False


def _original(db, directory, candidate, roots, document_id, cache):
    """Read one authenticated copy; cache parsed text only for this projection."""
    key = (document_id, candidate["url"], candidate["sha256"], tuple(roots))
    if key not in cache:
        parsed = None
        for root in roots:
            try:
                parsed = _read_snapshot(candidate, directory / root, recover_immutable=True)
                break
            except (OSError, ValueError, TypeError, KeyError):
                continue
        if parsed is None:
            # Raw-feed documents can retain the signed original in the event store itself.
            body = db.execute("SELECT body FROM document_version WHERE id=?", (document_id,)).fetchone()[0]
            if isinstance(body, bytes) and hashlib.sha256(body).hexdigest() == candidate["sha256"]:
                p = parse_document(body, url=candidate["url"])
                if p["quality"]["usable"] and p["text"]:
                    parsed = p
        cache[key] = parsed
    return cache[key]


def _proof(terms, pins, parsed, event):
    required = {"state", "security_id", "component", "published_at"}
    if terms["state"] == "announced":
        required |= {"amount", "currency", "amount_basis"} | (_DATES & set(terms))
    refs = []
    evidence = {}
    for r in pins:
        field, a, b = r["field"], r["span_start"], r["span_end"]
        if (type(a) is not int or type(b) is not int or field in evidence
                or not evidence_version_matches(parsed, r["parser_version"])
                or not 0 <= a < b <= len(parsed["text"])):
            return None
        quote = parsed["text"][a:b]
        if not quote.strip() or hashlib.sha256(quote.encode()).hexdigest() != r["quote_sha256"]:
            return None
        evidence[field] = {"span": [a,b], "quote": quote}
        refs.append({"field": field, "quote_sha256": r["quote_sha256"], "document_sha256": event["document_sha256"],
                     "url": event["source_url"], "span": [a, b], "parser_version": r["parser_version"]})
    if not required <= evidence.keys():
        return None
    signed = dict(terms, security_id=event["security_id"], published_at=event["published_at"])
    if signed["state"] == "cancelled":
        for date_role in _DATES - evidence.keys():
            signed.pop(date_role, None)
    try:
        # Reapply the same semantic checks that signed the event, including amount, currency and date roles.
        _pins(signed, evidence, parsed)
    except (TypeError, ValueError, KeyError):
        return None
    return refs


def load_release(database, *, source=None, as_of=None, heads_only=False):
    """Return the visible head and exact-version evidence in a single read-only DB snapshot.

    The internal readers may inspect held records for operations. Only eligible rows,
    and only their signed terms, are permitted in formal event outputs.
    """
    database = Path(database).resolve()
    now = _now()
    cutoff = _timestamp(as_of) if as_of is not None else now
    prefix = "" if source is None else " AND e.source_id=?"
    source_args = () if source is None else (source,)
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        if source is not None and not db.execute("SELECT 1 FROM source WHERE id=? AND role='official'", (source,)).fetchone():
            raise ValueError(f"expected a registered official source: {source}")
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
        # Select heads before inspecting evidence; an old signed event must never replace an unsigned head.
        visible = f"""SELECT e.id,e.source_id,e.source_event_id,e.security_id,sec.mic,sec.share_class,v.version,v.observed_at,v.published_at,
                       v.payload,doc.id AS document_id,doc.url,doc.sha256,doc.retain_until,doc.purged_at,
                       max(v.version) OVER (PARTITION BY e.id) AS head
                  FROM event_version v JOIN event e ON e.id=v.event_id JOIN source s ON s.id=e.source_id
                  LEFT JOIN security sec ON sec.id=e.security_id
                  LEFT JOIN document_version doc ON doc.id=v.document_id AND doc.source_id=e.source_id
                 WHERE s.role='official' AND v.observed_at<=? AND v.published_at<=?{prefix}"""
        sql = "SELECT * FROM (" + visible + ")" + (" WHERE version=head" if heads_only else "") + " ORDER BY id,version"
        versions, heads, detail = {}, [], {}
        for r in db.execute(sql, (cutoff, cutoff, *source_args)):
            key = (r["id"], r["version"])
            row = {k: r[k] for k in ("id","source_id","source_event_id","security_id","version","published_at","observed_at")}
            row.update(terms=_terms(r["payload"]), source_url=r["url"], document_sha256=r["sha256"],
                       reviewer=None, signed_at=None, ticker=None, evidence=[], eligible=False, reasons=[], conflicts=[])
            versions[key], detail[key] = row, r
            if r["head"] == r["version"]:
                heads.append(row)
        for c in db.execute(f"""SELECT c.*,doc.url FROM revision_conflict c JOIN event e ON e.id=c.event_id
                          LEFT JOIN document_version doc ON doc.id=c.document_id
                         WHERE c.observed_at<=? AND c.published_at<=?{prefix} ORDER BY c.id""", (cutoff,cutoff,*source_args)):
            row = versions.get((c["event_id"],c["current_version"]))
            if row is not None:
                row["conflicts"].append({"id":c["id"],"reason":c["reason"],"terms":_terms(c["payload"]),
                                         "source_url":c["url"],"observed_at":c["observed_at"],"published_at":c["published_at"]})
        pins = defaultdict(lambda: defaultdict(list))
        roots = defaultdict(list)
        if _PIN_TABLES <= tables:
            commitments = "discovery_signed_event" in tables
            binding = ("LEFT JOIN discovery_signed_event m ON m.candidate_id=r.candidate_id AND m.event_id=r.event_id "
                       "AND m.version=r.version AND m.submission_id=s.submission_id") if commitments else ""
            for p in db.execute(f"""SELECT r.*,c.url,c.sha256,c.ticker,s.reviewer,s.signed_at,s.submission_id,s.result,
                     {"m.sha256" if commitments else "NULL"} AS signature_digest
                     FROM discovery_review_evidence r JOIN event e ON r.event_id=e.id
                     JOIN discovery_candidate c ON c.id=r.candidate_id
                     JOIN discovery_decision d ON d.candidate_id=c.id AND d.action='approve' AND d.primary_candidate_id=c.id
                     JOIN discovery_signoff s ON s.submission_id=d.submission_id {binding}
                    WHERE s.signed_at<=?{prefix} ORDER BY r.candidate_id,r.field""", (cutoff,*source_args)):
                key = p["event_id"], p["version"]
                if key in versions:
                    pins[key][p["candidate_id"]].append(p)
            if "discovery_snapshot_location" in tables:
                for r in db.execute("SELECT candidate_id,cache_root FROM discovery_snapshot_location ORDER BY candidate_id,cache_root"):
                    roots[r[0]].append(r[1])
        # Keep at most one source document in memory; announcements often cover multiple components.
        parsed_cache = {}
        last_doc = None
        for key in sorted(versions, key=lambda k: detail[k]["document_id"] or 0):
            event = versions[key]
            doc_id = detail[key]["document_id"]
            if doc_id != last_doc:
                parsed_cache.clear()
                last_doc = doc_id
            r = detail[key]
            why = event["reasons"]
            if event["conflicts"]:
                why.append("revision_conflict")
            valid_state = event["terms"].get("state") in ("announced", "cancelled")
            if not valid_state:
                why.append("invalid_event_payload")
            if not r["document_id"]:
                why.append("missing_original")
            elif not _retained(r["retain_until"], r["purged_at"], max(now, cutoff)):
                # Historical reporting must not read past the current permission to retain the source.
                why.append("original_retention_expired")
            if not pins[key]:
                why.append("missing_signoff")
            if not valid_state or not pins[key] or not r["document_id"] or "original_retention_expired" in why:
                continue
            failure = "evidence_document_mismatch"
            for cid, group in pins[key].items():
                # Each valid candidate must independently cover this one event version.
                c = group[0]
                try:
                    official_reference_host(c["url"])
                except ValueError:
                    failure = "ineligible_official_source"
                    continue
                if ((c["url"], c["sha256"]) != (r["url"], r["sha256"])
                        or hashlib.sha256(_json([c["ticker"], c["url"], c["sha256"]]).encode()).hexdigest() != cid):
                    continue
                try:
                    policy = json.loads(c["result"]).get("event_commitment")
                    if policy is not None or c["signature_digest"] is not None:
                        signed_pins = [(p["field"], p["span_start"], p["span_end"], p["quote_sha256"], p["parser_version"])
                                       for p in group]
                        if (policy != SIGNED_EVENT_CONTRACT or c["signature_digest"] != signed_event_digest(
                                r, cid, c["submission_id"], c["reviewer"], c["signed_at"], signed_pins)):
                            failure = "signed_terms_mismatch"
                            continue
                except (ValueError, TypeError, AttributeError):
                    failure = "signed_terms_mismatch"
                    continue
                parsed = _original(db, database.parent, c, roots[cid] or ["snapshots"], r["document_id"], parsed_cache)
                if parsed is None:
                    failure = "missing_original"
                    continue
                refs = _proof(event["terms"], group, parsed, event)
                if refs is None:
                    failure = "incomplete_or_invalid_evidence"
                    continue
                event.update(reviewer=c["reviewer"],signed_at=c["signed_at"],ticker=c["ticker"],evidence=refs)
                if event["terms"]["state"] == "cancelled":
                    # Intake can inherit dates and basis. Only publish explicitly pinned cancellation fields.
                    allowed = {ref["field"] for ref in refs} | {"source_revision"}
                    event["terms"] = {k:v for k,v in event["terms"].items() if k in allowed}
                event["eligible"] = not why
                break
            else:
                why.append(failure)
    return {"cutoff":cutoff,"heads":heads,"versions":versions}
