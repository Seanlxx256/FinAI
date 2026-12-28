"""Local decision history, delivery acknowledgements and correction holds."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
try:
    import pwd
except ImportError:  # Windows: reviewer authorization is Unix-only; import remains usable.
    pwd = None
import sqlite3

from .coordinator import REVIEW_REQUIRED, _SCHEMA, _canonical, _digest
from .net import now_iso
from .publication import _PUBLICATIONS, affected_component


def review_packet(previous, rule, claim):
    from .coordinator import _business_input, _claim_input
    if not previous or previous["status"] != REVIEW_REQUIRED:
        raise ValueError("review packet requires a current hold")
    gate = previous["coordination"]
    terms = {k:rule[k] for k in ("status","fields","evidence","reason_codes","route_version")}
    terms["claim"] = _business_input(_claim_input(claim))
    docs = {d["url"]:d["sha256"] for d in rule["documents"] if d["ok"] and
            d["source_type"] in ("REGULATOR","ISSUER","EXCHANGE")}
    return {"claim_key":gate["claim_key"],"revision":gate["revision"],"tickets":gate["escalation_ids"],
            "recheck_sha256":_digest(terms),"documents":docs,"reviewer":"","reason":"",
            "rechecked_terms":json.loads(_canonical(terms))}


def authorized_reviewer(path, name):
    roster = Path(path).parent / "reviewers.json"
    stat = roster.stat()
    if stat.st_uid not in (0, os.geteuid()) or stat.st_mode & 0o022:
        raise ValueError("reviewer roster requires a trusted local owner and protected write permissions")
    reviewer = pwd.getpwuid(os.geteuid()).pw_name
    authorized = json.loads(roster.read_text())
    if not isinstance(authorized,list) or reviewer not in authorized or reviewer != name:
        raise ValueError("current OS user is not an enrolled reviewer")
    return reviewer


def human_decision(path, claim, status, reviewer, reason):
    """Record an authorized human status change and append it to the journal.

    The prior revision stays as the audit trail of the original status; the new
    revision carries the human's status. The from_status -> to_status transition
    is stored immutably so replays can reconstruct the decision history.
    """
    from .publication import claim_key
    authorized_reviewer(path, reviewer)
    if status not in ("VERIFIED", "INDICATIVE", "BLOCKED"):
        raise ValueError("human decision must produce VERIFIED, INDICATIVE or BLOCKED")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("a human decision requires a rationale")
    key = claim_key(claim)
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=rw", uri=True)) as db, db:
        db.executescript(_SCHEMA + _PUBLICATIONS)
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT revision, payload FROM claim_publication "
                         "WHERE claim_key=? ORDER BY revision DESC LIMIT 1", (key,)).fetchone()
        if row is None:
            raise ValueError("claim has not been published")
        previous = json.loads(row[1])
        from_status = previous["status"]
        if from_status not in ("VERIFIED", "INDICATIVE", "BLOCKED"):
            raise ValueError("a hold is resolved through the review path; human_decision changes a business status")
        if from_status == status:
            raise ValueError("human decision must change the current status")
        revision = row[0] + 1
        decided_at = now_iso()
        gate = dict(previous["coordination"], status=status, revision=revision)
        payload = dict(previous, coordination=gate, status=status,
                       human_decision={"reviewer": reviewer, "reason": reason,
                                       "from_status": from_status, "to_status": status,
                                       "decided_at": decided_at})
        db.execute("INSERT INTO human_decision VALUES (?,?,?,?,?,?,?)",
                   (key, revision, from_status, status, reviewer, reason, decided_at))
        db.execute("INSERT INTO claim_publication VALUES (?,?,?,?,?)",
                   (key, revision, _digest([key, from_status, status, reviewer, reason, decided_at]),
                    decided_at, _canonical(payload)))
        return json.loads(_canonical(payload))


def transition_history(path, claim):
    """List a claim's status chain, marking each human decision with its transition."""
    from .publication import claim_key
    key = claim_key(claim)
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='claim_publication'").fetchone():
            return []
        rows = db.execute("SELECT revision, committed_at, payload FROM claim_publication "
                          "WHERE claim_key=? ORDER BY revision", (key,)).fetchall()
        decisions = {r: (f, t, reviewer, reason, at) for r, f, t, reviewer, reason, at in db.execute(
            "SELECT revision, from_status, to_status, reviewer, reason, decided_at "
            "FROM human_decision WHERE claim_key=?", (key,))} if db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='human_decision'").fetchone() else {}
        result = []
        for revision, committed_at, raw in rows:
            payload = json.loads(raw)
            entry = {"revision": revision, "status": payload["status"], "committed_at": committed_at}
            if revision in decisions:
                f, t, reviewer, reason, at = decisions[revision]
                entry["transition"] = {"from": f, "to": t, "reviewer": reviewer, "reason": reason, "decided_at": at}
            result.append(entry)
        return result


def signed_review(path, submission, documents):
    """Bind a local operator's approval to the exact official bytes used in recheck."""
    authorized_reviewer(path, submission["reviewer"])
    if not isinstance(submission["reason"], str) or not submission["reason"].strip():
        raise ValueError("review requires a rationale")
    expected = submission["documents"]
    actual = {}
    for doc in documents:
        if not doc["ok"] or doc["source_type"] not in ("REGULATOR", "ISSUER", "EXCHANGE"):
            continue
        if doc.get("is_synthetic"):
            raise ValueError("synthetic documents cannot support human release")
        if hashlib.sha256(Path(doc["snapshot_path"]).read_bytes()).hexdigest() != doc["sha256"]:
            raise ValueError("official snapshot has changed")
        actual[doc["url"]] = doc["sha256"]
    if not actual or actual != expected:
        raise ValueError("reviewed source set differs from the current recheck")
    return {k: submission[k] for k in ("tickets", "revision", "reviewer", "reason", "documents", "claim_key", "recheck_sha256")}


def operate(path, action, *, key=None, consumer=None, revision=None, digest=None, change=None, event_scope=None):
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=rw", uri=True)) as db, db:
        db.executescript(_SCHEMA + _PUBLICATIONS)
        db.execute("BEGIN IMMEDIATE")
        if action == "history":
            return [json.loads(r[0]) for r in db.execute(
                "SELECT payload FROM claim_publication WHERE claim_key=? ORDER BY revision", (key,))]
        if action == "changes":
            return [dict(claim_key=k, revision=v, committed_at=t, status=s) for k,v,t,s in db.execute("""
                SELECT p.claim_key,p.revision,p.committed_at,json_extract(payload,'$.status')
                FROM claim_publication p WHERE NOT EXISTS (SELECT 1 FROM decision_ack a
                WHERE a.consumer=? AND a.claim_key=p.claim_key AND a.revision=p.revision)
                ORDER BY p.rowid LIMIT 500""", (consumer,))]
        if action == "ack":
            if not db.execute("SELECT 1 FROM claim_publication WHERE claim_key=? AND revision=?",
                              (key, revision)).fetchone():
                raise ValueError("unknown decision version")
            db.execute("INSERT OR IGNORE INTO decision_ack VALUES (?,?,?,?)",
                       (consumer, key, revision, now_iso()))
            return {"acknowledged": revision}
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError("provide the exact previous document SHA-256")
        if action == "source-change":
            if not change or not change.strip():
                raise ValueError("source change ID required")
            if event_scope is None:
                db.execute("INSERT OR IGNORE INTO source_change VALUES (?,?,?)",(digest,change,now_iso()))
            else:
                db.execute("INSERT OR IGNORE INTO event_change VALUES (?,?,?)",(digest,change,_canonical(event_scope)))
        affected = []
        for key, revision, raw in db.execute("""SELECT p.claim_key,p.revision,p.payload
                FROM claim_publication p WHERE revision=(SELECT max(q.revision) FROM claim_publication q
                WHERE q.claim_key=p.claim_key) AND EXISTS
                (SELECT 1 FROM json_each(p.payload,'$.documents') WHERE json_extract(value,'$.sha256')=?)""",
                                              (digest,)).fetchall():
            payload = json.loads(raw)
            if event_scope and not affected_component(payload,digest,event_scope):
                continue
            affected.append(key)
            if action == "impact":
                continue
            _freeze(db, payload, {"source_change":change,"old_sha256":digest}, "SOURCE_CHANGE_REQUIRES_REVIEW")
        return {"affected_claims": affected}


def _freeze(db, payload, finding, reason):
    gate = payload["coordination"]
    key = gate["claim_key"]
    ticket = _digest([key,finding])
    item = {"claim":payload["claim"],"finding":finding}
    if not db.execute("INSERT OR IGNORE INTO escalation VALUES (?,?,?,?)",
                      (ticket,key,now_iso(),_canonical(item))).rowcount:
        return
    gate["escalation_ids"] = sorted(set(gate["escalation_ids"]+[ticket]))
    gate.update(status=REVIEW_REQUIRED, revision=gate["revision"]+1)
    reasons = payload["reason_codes"] if payload["status"] == REVIEW_REQUIRED else []
    payload.update(status=REVIEW_REQUIRED, fields=[], evidence=[], downstream_impact=None,
                   reason_codes=sorted(set([*reasons,reason])))
    db.execute("INSERT INTO claim_publication VALUES (?,?,?,?,?)",
               (key,gate["revision"],_digest(gate),now_iso(),_canonical(payload)))


def sync_reconciliation(path, events_db, vendor, official):
    from .us_store import reconcile
    with closing(sqlite3.connect(Path(events_db).resolve().as_uri()+"?mode=ro",uri=True)) as events:
        events.row_factory = sqlite3.Row
        events.execute("BEGIN")
        report = reconcile(events,vendor,official)
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript(_SCHEMA+_PUBLICATIONS)
        db.execute("""CREATE TABLE IF NOT EXISTS reconciliation_lead(
            id TEXT PRIMARY KEY, observed_at TEXT NOT NULL, detail TEXT NOT NULL)""")
        db.execute("BEGIN IMMEDIATE")
        affected = set()
        for row in report["findings"]:
            if row["status"]=="agreement":
                continue
            lead = {"vendor_source":vendor,"official_source":official,"finding":row}
            db.execute("INSERT OR IGNORE INTO reconciliation_lead VALUES (?,?,?)",
                       (_digest(lead),now_iso(),_canonical(lead)))
            if row["status"] not in ("field_difference","ambiguous"):
                continue
            for key,raw in db.execute("""SELECT claim_key,payload FROM claim_publication p WHERE
                  revision=(SELECT max(q.revision) FROM claim_publication q WHERE q.claim_key=p.claim_key)
                  AND json_extract(payload,'$.claim.source_record.source')=?
                  AND json_extract(payload,'$.claim.source_record.id')=?""",
                                    (vendor,row["vendor"]["source_event_id"])).fetchall():
                payload = json.loads(raw)
                if row["vendor"]["published_at"][:10] > payload["claim"]["as_of"]:
                    continue
                if any(source["published_at"][:10] > payload["claim"]["as_of"] for source in
                       ([row["official"]] if "official" in row else row.get("official_candidates",[]))):
                    continue
                _freeze(db,payload,{"reconciliation":lead},"RECONCILIATION_REQUIRES_REVIEW")
                affected.add(key)
        return {"counts":report["counts"],"affected_claims":sorted(affected)}


def sync_official_versions(path, events_db):
    """Replay signed event revisions; correction tickets are idempotent across stores."""
    affected = set()
    unlinked = []
    with closing(sqlite3.connect(Path(events_db).resolve().as_uri()+"?mode=ro",uri=True)) as events:
        rows = events.execute("""
            SELECT e.source_id,e.source_event_id,v.version,old.sha256,p.payload,e.security_id,v.payload
            FROM event_version v JOIN event e ON e.id=v.event_id
            JOIN source s ON s.id=e.source_id AND s.role='official'
            JOIN event_version p ON p.event_id=v.event_id AND p.version=v.version-1
            LEFT JOIN document_version old ON old.id=p.document_id
            ORDER BY e.id,v.version""")
        for source, event, version, old, prior, security, replacement in rows:
            change = _canonical([source,event,version])
            if old:
                others = events.execute("""SELECT DISTINCT e.id,e.security_id,v.payload FROM event e
                    JOIN event_version v ON v.event_id=e.id JOIN document_version d ON d.id=v.document_id
                    WHERE e.source_id=? AND e.source_event_id<>? AND d.sha256=?""",(source,event,old))
                others = list(others)
                same_security = all(sid == security for _, sid, _ in others)
                components = {json.loads(prior)["component"], json.loads(replacement)["component"]}
                scope = {"components": sorted(components),
                         "siblings": [json.loads(body) for _, _, body in others] if same_security else []}
                result = operate(path,"source-change",digest=old,change=change,event_scope=scope)
                affected.update(result["affected_claims"])
            else:
                unlinked.append({"source":source,"event":event,"version":version})
        # A same-publication-time conflict adds a revision_conflict row, not a new version.
        # Freeze claims bound to the contested signed version so a frozen official event
        # cannot leave its supplier claim silently VERIFIED.
        conflicts = events.execute("""
            SELECT e.source_id,e.source_event_id,c.current_version,c.payload,e.security_id,
                   v.payload AS prior_payload, d.sha256 AS old_sha256
            FROM revision_conflict c JOIN event e ON e.id=c.event_id
            JOIN source s ON s.id=e.source_id AND s.role='official'
            JOIN event_version v ON v.event_id=c.event_id AND v.version=c.current_version
            LEFT JOIN document_version d ON d.id=v.document_id
            ORDER BY c.id""")
        for source, event, version, replacement, security, prior, old in conflicts:
            change = _canonical(["conflict", source, event, version])
            if old:
                others = events.execute("""SELECT DISTINCT e.id,e.security_id,v.payload FROM event e
                    JOIN event_version v ON v.event_id=e.id JOIN document_version d ON d.id=v.document_id
                    WHERE e.source_id=? AND e.source_event_id<>? AND d.sha256=?""",(source,event,old))
                others = list(others)
                same_security = all(sid == security for _, sid, _ in others)
                try:
                    components = {json.loads(prior).get("component"), json.loads(replacement).get("component")}
                except (TypeError, ValueError):
                    components = set()
                scope = {"components": sorted(components),
                         "siblings": [json.loads(body) for _, _, body in others] if same_security else []}
                result = operate(path,"source-change",digest=old,change=change,event_scope=scope)
                affected.update(result["affected_claims"])
            else:
                unlinked.append({"source":source,"event":event,"version":version,"kind":"conflict"})
    return {"affected_claims":sorted(affected),"missing_document_links":unlinked}

def sync_research_holds(path,events_db):
    """Propagate directly related investigation disputes into the sole claim publication gate."""
    from .research_resolution import current_cases
    from .publication import matching_research_issues
    from .batch_audit import digest as issue_digest
    reasons={'rule_model_conflict','model_found_event_missing_from_rules','model_omitted_rule_event',
             'official_terms_conflict','official_currency_conflict'}
    rows=[]
    with closing(sqlite3.connect(Path(events_db).resolve().as_uri()+"?mode=ro",uri=True)) as src:
        src.execute('BEGIN')
        for case in current_cases(src):
            for issue,reason,raw,state in src.execute('SELECT issue_id,reason,detail,state FROM research_human_hold WHERE case_id=?',(case['case_id'],)):
                if reason not in reasons:continue
                detail=json.loads(raw)
                if issue_digest(detail)!=issue:raise ValueError('research hold hash mismatch')
                hashes=set(detail.get('documents',[]))|({detail['sha256']} if detail.get('sha256') else set())
                terms=set()
                for d in case['documents']:
                    if d['sha256'] not in hashes:continue
                    for e in d.get('rule_events',[])+d.get('model_events',[]):
                        f=e['fields']
                        if all(f.get(k,{}).get('value') for k in ('record_date','pay_date')):
                            terms.add((f['record_date']['value'],f['pay_date']['value']))
                obj=dict(case_id=case['case_id'],reason=reason,documents=sorted(hashes),dated_events=sorted(terms))
                rows.append((_digest([case['case_id'],issue]),case['ticker'],state,_canonical(obj)))
    if not rows:return dict(objections=0,affected_claims=[])
    affected=set()
    with closing(sqlite3.connect(path)) as db,db:
        db.executescript(_SCHEMA+_PUBLICATIONS);db.execute('BEGIN IMMEDIATE')
        db.executemany('INSERT OR REPLACE INTO research_objection VALUES (?,?,?,?)',rows)
        for ticker in sorted({r[1] for r in rows}):
            for key,raw in db.execute("""SELECT claim_key,payload FROM claim_publication p WHERE
                revision=(SELECT max(q.revision) FROM claim_publication q WHERE q.claim_key=p.claim_key)
                AND json_extract(payload,'$.claim.ticker')=?""",(ticker,)).fetchall():
                payload=json.loads(raw)
                for finding in matching_research_issues(db,payload['claim'],payload['documents']):
                    _freeze(db,payload,finding,'RESEARCH_DISAGREEMENT_REQUIRES_REVIEW');affected.add(key)
    return dict(objections=len(rows),affected_claims=sorted(affected))


def overview(path):
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='claim_publication'").fetchone():
            return []
        rows = db.execute("""SELECT claim_key,revision,committed_at,json_extract(payload,'$.claim.ticker'),
                                      json_extract(payload,'$.status')
            FROM claim_publication p WHERE revision=(SELECT max(q.revision) FROM claim_publication q
            WHERE p.claim_key=q.claim_key) ORDER BY committed_at DESC""")
        return [dict(claim_key=k,revision=v,committed_at=t,ticker=s,status=st) for k,v,t,s,st in rows]


def _decision_detail(payload):
    from html import escape
    from urllib.parse import urlsplit
    def safe_url(url):
        url = url or ""
        if urlsplit(url).scheme=="https" and urlsplit(url).hostname:
            return '<a rel="noreferrer" href="'+escape(url,quote=True)+'">'+escape(url)+'</a>'
        return escape(url)
    def html(value):
        return escape(str(value)) if value is not None else "—"
    claim, gate = payload["claim"],payload["coordination"]
    fields = {f["field_name"]:f for f in payload.get("fields",[])}
    table = []
    for name,value in claim.get("fields",{}).items():
        field = fields.get(name,{})
        table.append("<tr><td>"+html(name)+"</td><td>"+html(value)+"</td><td>"+html(field.get("found"))+
                     "</td><td>"+html(field.get("status"))+"</td></tr>")
    documents = {d["doc_id"]:d for d in payload.get("documents",[])}
    quotes = []
    for item in payload.get("evidence",[]):
        doc = documents.get(item.get("doc_id"),{})
        quotes.append("<li><strong>"+html(item.get("field_name"))+"</strong> "+html(item.get("quote"))+
                      "<br>"+safe_url(doc.get("url"))+"<br><code>"+html(doc.get("sha256"))+"</code></li>")
    sample = (payload.get("shadow_audit") or {}).get("success_sample") or {}
    if gate["status"]=="REVIEW_REQUIRED":
        message = "<p>Publication is on hold. A reviewer must resolve the open case.</p>"
    elif gate["status"]=="PENDING_EVIDENCE":
        message = "<p>Comparable official evidence is still missing.</p>"
    else:
        message = ""
    review = html(", ".join(payload.get("reason_codes",[]))) or "—"
    return ("<a href='/'>All decisions</a><h1>"+html(claim["ticker"])+" · "+html(gate["status"])+"</h1>"+
            "<p>Revision "+html(gate["revision"])+" · As of "+html(claim["as_of"])+"</p>"+message+
            "<p>Vendor claim "+safe_url(claim.get("source_url"))+"</p>"+
            "<table><tr><th>Field</th><th>Vendor value</th><th>Official value</th><th>Comparison</th></tr>"+
            "".join(table)+"</table><h2>Evidence</h2>"+("<ul>"+"".join(quotes)+"</ul>" if quotes else
            "<p>No field evidence has been released for this revision.</p>")+"<h2>Review</h2><p>"+review+"</p>"+
            ("<p>Success sample · "+("selected" if sample.get("selected") else "not selected")+"</p>" if sample.get("eligible") else "")+
            "".join("<p>Review ticket <code>"+html(x)+"</code></p>" for x in gate.get("escalation_ids",[])))


def dashboard(path, port):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from html import escape
    import re
    from .publication import read_current

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            route = self.path.split("?")[0]
            detail = re.fullmatch(r"/case/([0-9a-f]{64})",route)
            try:
                if detail:
                    case = read_current(path,detail[1])
                    if case is None:
                        self.send_error(404)
                        return
                    content = _decision_detail(case)
                elif route=="/":
                    cells = []
                    for row in overview(path):
                        key=escape(row["claim_key"],quote=True)
                        cells.append('<tr><td><a href="/case/'+key+'">'+escape(str(row["ticker"]))+'</a></td>'+
                                     "".join("<td>"+escape(str(row[k]))+"</td>" for k in
                                             ("status","revision","committed_at"))+"</tr>")
                    content = ("<h1>Current claim decisions</h1><table><tr><th>Security</th><th>Decision</th>"
                               "<th>Revision</th><th>Committed (UTC)</th></tr>"+"".join(cells)+"</table>")
                else:
                    self.send_error(404)
                    return
            except sqlite3.Error:
                self.send_error(503,"Decision journal unavailable")
                return
            page = ("<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width, initial-scale=1'>"
                    "<title>Current claim decisions</title><style>body{font:16px system-ui;margin:4%;color:#193c32;max-width:76rem}"
                    "td,th{padding:.65em;text-align:left;border-bottom:1px solid #ddd}table{border-collapse:collapse}"
                    "a,code{overflow-wrap:anywhere}li{margin-bottom:1em}</style>"+content+"</html>").encode()
            self.send_response(200)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(page)))
            self.end_headers()
            self.wfile.write(page)
    with ThreadingHTTPServer(("127.0.0.1",port),Handler) as server:
        print(f"Current decisions: http://127.0.0.1:{server.server_port}/",flush=True)
        server.serve_forever()


def import_observations(path, directory):
    """Preserve provenance of pre-journal exports without making them current decisions."""
    directory = Path(directory).resolve(strict=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS historical_observation(
            digest TEXT PRIMARY KEY, path TEXT NOT NULL, case_id TEXT NOT NULL,
            imported_at TEXT NOT NULL, payload TEXT NOT NULL)""")
        imported, skipped = 0, []
        for file in sorted(directory.glob("*.json")):
            try:
                raw = file.read_bytes()
                item = json.loads(raw)
                if not isinstance(item,dict) or not item.get("case_id") or not isinstance(item.get("fields"),list):
                    raise ValueError("not a claim result")
                imported += db.execute("INSERT OR IGNORE INTO historical_observation VALUES (?,?,?,?,?)",
                                       (hashlib.sha256(raw).hexdigest(),str(file),item["case_id"],now_iso(),raw.decode())).rowcount
            except (OSError,ValueError,TypeError) as exc:
                skipped.append({"file":file.name,"reason":str(exc)})
        return {"imported":imported,"skipped":skipped,"current_decisions_changed":0}


def ticket_action(path, submission):
    actor = authorized_reviewer(path,submission["reviewer"])
    action, ticket = submission["action"], submission["ticket"]
    if action not in {"claim","request_evidence","request_split","handoff"} or not submission["reason"].strip():
        raise ValueError("provide a supported action and rationale")
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=rw",uri=True)) as db,db:
        db.executescript(_SCHEMA+_PUBLICATIONS)
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT payload FROM claim_publication WHERE claim_key=? ORDER BY revision DESC LIMIT 1",
                         (submission["claim_key"],)).fetchone()
        if not row:
            raise ValueError("unknown claim")
        gate = json.loads(row[0])["coordination"]
        if gate["revision"]!=submission["revision"] or ticket not in gate["escalation_ids"]:
            raise ValueError("ticket does not belong to this open revision")
        owner = db.execute("SELECT actor FROM ticket_work WHERE ticket=? AND action='claim' ORDER BY seq DESC LIMIT 1",
                           (ticket,)).fetchone()
        if owner and owner[0]!=actor:
            raise ValueError("ticket belongs to another operator")
        if action=="handoff":
            target = submission["to"]
            if target not in json.loads((Path(path).parent/"reviewers.json").read_text()):
                raise ValueError("target reviewer is not enrolled")
        db.execute("INSERT INTO ticket_work(ticket,actor,at,action,detail) VALUES (?,?,?,?,?)",
                   (ticket,actor,now_iso(),action,_canonical(submission)))
        if action=="handoff":
            db.execute("INSERT INTO ticket_work(ticket,actor,at,action,detail) VALUES (?,?,?,?,?)",
                       (ticket,target,now_iso(),"claim",_canonical(submission)))
        return {"ticket":ticket,"action":action,"status":REVIEW_REQUIRED}
