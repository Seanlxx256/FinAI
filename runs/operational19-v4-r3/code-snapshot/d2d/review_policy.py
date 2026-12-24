"""Versioned, scoped rules that route matching official documents to extra review."""
import json
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from .decision_ops import authorized_reviewer
from .us_store import _json, _now

_SCHEMA = """
CREATE TABLE IF NOT EXISTS policy(id TEXT, version INTEGER, state TEXT, at TEXT, body TEXT,
 PRIMARY KEY(id,version));
CREATE TRIGGER IF NOT EXISTS policy_no_update BEFORE UPDATE ON policy
BEGIN SELECT RAISE(ABORT,'routing history is immutable'); END;
CREATE TRIGGER IF NOT EXISTS policy_no_delete BEFORE DELETE ON policy
BEGIN SELECT RAISE(ABORT,'routing history is immutable'); END;
"""


def success_sample(claim_key, rule_status):
    """Reproduce the operator's sample from the durable claim key across retries."""
    bucket = int(claim_key[:8], 16) % 10
    return {"policy":"us-verified-sample-1", "bucket":bucket, "buckets":10,
            "eligible":rule_status == "VERIFIED", "selected":rule_status == "VERIFIED" and bucket == 0}


def transition(path, action, item):
    name = item["id"]
    if not isinstance(name,str) or not name.strip():
        raise ValueError("rule id required")
    with closing(sqlite3.connect(path)) as db,db:
        db.executescript(_SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT version,state,body FROM policy WHERE id=? ORDER BY version DESC LIMIT 1",(name,)).fetchone()
        version = old[0] if old else 0
        if version != item["expected_version"]:
            raise ValueError("routing proposal version changed")
        if action == "propose":
            if old and old[1]!="retired":
                raise ValueError("retire the previous proposal first")
            body = dict(item)
            if (body["market"]!="US" or body["event_type"]!="CASH_DISTRIBUTION" or
                    not body["host"].strip() or not body["phrase"].strip() or not body["rationale"].strip()
                    or not body.get("example_sha256") or date.fromisoformat(body["expires"])<=date.today()):
                raise ValueError("provide source, phrase, rationale, example and future expiry")
            state = "proposed"
        else:
            authorized_reviewer(path,item["reviewer"])
            if not old or not item["reason"].strip():
                raise ValueError("known proposal and decision rationale required")
            body = json.loads(old[2])
            if action=="activate":
                if old[1]!="proposed" or date.fromisoformat(body["expires"])<=date.today():
                    raise ValueError("proposal unavailable or expired")
                examples = item["validation"]
                if {r["expect_review"] for r in examples}!={True,False}:
                    raise ValueError("both positive and negative independent examples required")
                if len({r["sha256"] for r in examples}) != len(examples):
                    raise ValueError("validation documents must have distinct content hashes")
                import hashlib
                for r in examples:
                    raw = Path(r["document"]).read_bytes()
                    if (type(r["expect_review"]) is not bool or hashlib.sha256(raw).hexdigest()!=r["sha256"]
                            or r["sha256"]==body["example_sha256"]):
                        raise ValueError("invalid or reused validation snapshot")
                    meta = json.loads(Path(r["document"]).with_suffix(".json").read_text())
                    if (meta.get("url"),meta.get("sha256"),meta.get("content_type")) != (r["url"],r["sha256"],r["content_type"]):
                        raise ValueError("validation source metadata does not match capture")
                    from .content.parse import parse_document
                    parsed = parse_document(raw,url=r["url"],content_type=r["content_type"])
                    if not parsed["quality"]["usable"] or _matches(body,r["url"],parsed["text"])!=r["expect_review"]:
                        raise ValueError("validation outcome differs from expected")
                state = "active"
            else:
                if old[1]=="retired":
                    raise ValueError("proposal already retired")
                state = "retired"
            body["decision"] = item
        db.execute("INSERT INTO policy VALUES (?,?,?,?,?)",(name,version+1,state,_now(),_json(body)))
        return {"id":name,"version":version+1,"state":state}


def _matches(rule,url,text):
    return urlsplit(url).hostname==rule["host"].lower() and rule["phrase"].casefold() in text.casefold()


def matches(path,docs):
    if not Path(path).is_file():
        return []
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True)) as db:
        rows = db.execute("""SELECT id,version,body FROM policy p WHERE state='active'
            AND version=(SELECT max(version) FROM policy q WHERE q.id=p.id)""")
        result = []
        for name,v,raw in rows:
            rule = json.loads(raw)
            if date.fromisoformat(rule["expires"])<date.today():
                continue
            for d in docs:
                if d.ok and d.source_type in ("ISSUER","REGULATOR","EXCHANGE") and _matches(rule,d.url,d.text):
                    result.append({"id":name,"version":v,"doc_id":d.doc_id,"sha256":d.sha256})
        return result
