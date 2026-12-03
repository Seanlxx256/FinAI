"""Coordinate the current claim result and durably raise evidence-backed disputes."""

from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3

from .model import FieldStatus, Status, _dec_default
from .net import now_iso
from .verify import _values_equal

POLICY = "claim-coordinator-3"
REVIEW_REQUIRED = "REVIEW_REQUIRED"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS escalation (
    id TEXT PRIMARY KEY,
    claim_key TEXT NOT NULL,
    raised_at TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ticket_work(
    seq INTEGER PRIMARY KEY, ticket TEXT NOT NULL, actor TEXT NOT NULL, at TEXT NOT NULL,
    action TEXT NOT NULL, detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS review_resolution (
    ticket TEXT PRIMARY KEY REFERENCES escalation(id), claim_key TEXT NOT NULL, revision INTEGER NOT NULL,
    reviewer TEXT NOT NULL, reason TEXT NOT NULL, decided_at TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS resolution_no_update BEFORE UPDATE ON review_resolution
BEGIN SELECT RAISE(ABORT, 'signed reviews are immutable'); END;
CREATE TRIGGER IF NOT EXISTS resolution_no_delete BEFORE DELETE ON review_resolution
BEGIN SELECT RAISE(ABORT, 'signed reviews are immutable'); END;
CREATE INDEX IF NOT EXISTS escalation_by_claim ON escalation(claim_key);
CREATE INDEX IF NOT EXISTS escalation_by_claim_body
ON escalation(json_remove(json_extract(payload, '$.claim'), '$.case_id'));
CREATE TRIGGER IF NOT EXISTS escalation_no_update BEFORE UPDATE ON escalation
BEGIN SELECT RAISE(ABORT, 'escalations are append-only'); END;
CREATE TRIGGER IF NOT EXISTS escalation_no_delete BEFORE DELETE ON escalation
BEGIN SELECT RAISE(ABORT, 'escalations are append-only'); END;
"""


def _canonical(payload):
    return json.dumps(payload, default=_dec_default, ensure_ascii=False, sort_keys=True)


def _digest(payload):
    return hashlib.sha256(_canonical(payload).encode()).hexdigest()


def _finding(rule, shadow):
    if not shadow or shadow.get("shadow_status") not in Status._value2member_map_:
        return None
    anchored = {e["evidence_id"] for e in shadow.get("ai_evidence", [])
                if e.get("evidence_id") and e.get("sha256") and e.get("quote") and e.get("span")}
    shadow_fields = {field["field_name"]: field for field in shadow.get("shadow_fields", [])}
    grounded = any(anchored.intersection(field["evidence_ids"]) for field in shadow_fields.values())
    if not grounded:
        return None

    differences = []
    for field in rule["fields"]:
        other = shadow_fields.get(field["field_name"])
        if not other or not anchored.intersection(other["evidence_ids"]):
            continue
        if not field["evidence_ids"]:
            continue
        if (not _values_equal(field["found"], other["found"])
                or (field["status"] == FieldStatus.CONFLICT) != (other["status"] == FieldStatus.CONFLICT)):
            differences.append({"field": field["field_name"], "rule": field["found"],
                                "shadow": other["found"], "rule_status": field["status"],
                                "shadow_status": other["status"]})
    if rule["status"] == shadow["shadow_status"] and not differences:
        return None
    return {"rule_status": rule["status"], "shadow_status": shadow["shadow_status"],
            "field_differences": differences}


def _claim_input(claim):
    identity = claim.provenance.get("source_record")
    return {**({"source_record": identity} if identity else {}), "case_id": claim.case_id, "ticker": claim.ticker, "as_of": claim.as_of_date,
            "event_type": claim.event_type, "fields": claim.fields,
            "source_url": claim.source_url, "strict_temporal": claim.strict_temporal}


def _business_input(claim_input):
    return {k: v for k, v in claim_input.items() if k != "case_id"}


def _identity(business_input):
    record = business_input.get("source_record")
    if record is None:
        return business_input
    if (not isinstance(record, dict) or set(record) != {"source", "id", "revision"}
            or any(not isinstance(record[k], str) or not record[k].strip() for k in ("source", "id"))
            or type(record["revision"]) is not int or record["revision"] < 1):
        raise ValueError("source_record requires source, id and a positive integer revision")
    return {"source": record["source"], "record_id": record["id"], "as_of": business_input["as_of"],
            "strict_temporal": business_input["strict_temporal"]}


def _open_ids(db, business_input):
    # Derive identity from the originally recorded claim for both journal
    # versions. Legacy rows and their immutable ticket IDs stay readable.
    key = _digest(_identity(business_input))
    has_resolutions = db.execute("SELECT 1 FROM sqlite_master WHERE name='review_resolution'").fetchone()
    unresolved = " AND id NOT IN (SELECT ticket FROM review_resolution)" if has_resolutions else ""
    rows = db.execute("""SELECT id FROM escalation WHERE (claim_key=? OR
                         json_remove(json_extract(payload, '$.claim'), '$.case_id') = json(?))"""
                      + unresolved + " ORDER BY raised_at,id", (key, _canonical(business_input)))
    return [row[0] for row in rows]


def has_escalation(path, claim):
    path = Path(path).resolve()
    if not path.is_file():
        return False
    business_input = _business_input(_claim_input(claim))
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='escalation'").fetchone():
            return False
        return bool(_open_ids(db, business_input))


def coordinate(path, claim, rule, shadow=None):
    """Return one current state. Replays cannot clear existing human holds."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript(_SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        return _coordinate_locked(db, claim, rule, shadow)


def _coordinate_locked(db, claim, rule, shadow):
    claim_input = _claim_input(claim)
    business_input = _business_input(claim_input)
    key = _digest(_identity(business_input))
    finding = _finding(rule, shadow)
    written = (rule.get("diagnostics") or {}).get("written_amount_conflicts", [])
    if written and rule["status"] != "PENDING_EVIDENCE":
        finding = dict(finding or {}, written_numeric_disagreement=written)
    if not finding and shadow and shadow.get("required_review") and rule["status"] in ("VERIFIED", "INDICATIVE"):
        used_ids = {(eid,field["field_name"]) for field in shadow.get("shadow_fields", [])
                    if field.get("status") in ("SUPPORTED","CONFLICT","DERIVED")
                    for eid in field.get("evidence_ids", [])}
        sources = {(d["doc_id"],d.get("sha256")) for d in rule["documents"]
                   if d.get("ok") and not d.get("is_synthetic")
                   and d.get("source_type") in ("ISSUER","REGULATOR","EXCHANGE")}
        by_doc = {}
        for evidence in shadow.get("ai_evidence", []):
            if ((evidence.get("evidence_id"),evidence.get("field")) in used_ids
                    and (evidence.get("doc_id"),evidence.get("sha256")) in sources
                    and evidence.get("span") and evidence.get("quote")):
                by_doc.setdefault(evidence["doc_id"], set()).add(evidence["field"])
        sampled = shadow.get("success_sample", {}).get("selected")
        complete = bool(by_doc)
        if sampled:
            complete = any("distribution_amount" in fields and fields & {"pay_date","record_date","ex_date"}
                           for fields in by_doc.values())
        policy_docs = {r["doc_id"] for r in shadow.get("routing_policies",[])}
        if policy_docs.difference(by_doc):
            complete = False
        if not complete:
            finding = {"review_incomplete": True, "reasons":shadow.get("skipped_reasons") or
                       ["policy_document_unreviewed" if policy_docs.difference(by_doc) else
                        "sample_needs_amount_and_date" if sampled else "no_comparable_ai_evidence"]}
    result = {"policy": POLICY, "claim_key": key, "status": Status(rule["status"]).value,
              "escalation_ids": []}
    if finding:
        documents = [{k: doc[k] for k in ("doc_id", "url", "sha256", "parser_version", "published_at")}
                     for doc in rule["documents"]]
        rule_audit = {k: rule[k] for k in ("route_version", "reason_codes", "fields", "evidence")}
        rule_audit["documents"] = documents
        shadow_audit = {k: shadow[k] for k in (
            "model_id", "prompt_version", "schema_version", "shadow_reasons",
            "shadow_fields", "evidence_gate", "ai_evidence", "success_sample","routing_policies") if k in (shadow or {})}
        payload = {"claim": claim_input, "policy": POLICY, "finding": finding,
                   "rule": rule_audit, "shadow": shadow_audit}
        db.execute("INSERT OR IGNORE INTO escalation VALUES (?,?,?,?)",
                   (_digest({**payload, "claim": business_input}), key, now_iso(), _canonical(payload)))
    result["escalation_ids"] = _open_ids(db, business_input)
    if result["escalation_ids"]:
        result["status"] = REVIEW_REQUIRED
    return result


def list_escalations(path):
    path = Path(path).resolve()
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        resolved = {row[0]: row[1:] for row in db.execute(
            "SELECT ticket,reviewer,reason,decided_at FROM review_resolution")} if db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='review_resolution'").fetchone() else {}
        reviews = []
        for ticket, raised_at, raw in db.execute(
                "SELECT id,raised_at,payload FROM escalation ORDER BY raised_at,id"):
            payload = json.loads(raw)
            reviews.append({"id": ticket, "claim_key": _digest(_identity(_business_input(payload["claim"]))),
                            "raised_at": raised_at, "status": "RESOLVED" if ticket in resolved else REVIEW_REQUIRED,
                            "resolution": resolved.get(ticket), **payload})
        return reviews
