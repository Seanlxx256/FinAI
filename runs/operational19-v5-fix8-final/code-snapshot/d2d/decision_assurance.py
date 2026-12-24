"""Blinded independent evaluation of frozen, versioned US dividend decisions."""
from collections import Counter
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit

from .batch_audit import digest
from .decision_ops import authorized_reviewer
from .net import now_iso
from .snapshots import atomic_write
from .us_review import _read_snapshot

RELEASE = {"VERIFIED","INDICATIVE"}
STATUSES = RELEASE | {"BLOCKED","REVIEW_REQUIRED","PENDING_EVIDENCE"}
_SCHEMA = """
CREATE TABLE IF NOT EXISTS decision_reference(scope TEXT,claim_key TEXT,revision INTEGER,version INTEGER,
 reviewer TEXT NOT NULL,signed_at TEXT NOT NULL,answer TEXT NOT NULL,PRIMARY KEY(scope,claim_key,revision,version));
CREATE TRIGGER IF NOT EXISTS decision_ref_no_update BEFORE UPDATE ON decision_reference
 BEGIN SELECT RAISE(ABORT,'signed reference is immutable'); END;
CREATE TRIGGER IF NOT EXISTS decision_ref_no_delete BEFORE DELETE ON decision_reference
 BEGIN SELECT RAISE(ABORT,'signed reference is immutable'); END;
"""


def freeze(journal, registry, *, limit=200, identity_cache=None):
    if not 1<=limit<=2000:
        raise ValueError("freeze between 1 and 2000 claims")
    from .sources.sec import TICKER_MAP_URL
    from .snapshots import url_base, pinned_pair
    from .content.decode import inflate
    from collections import defaultdict
    identities = defaultdict(set)
    identity_sha = None
    if identity_cache is not None:
        meta = json.loads(url_base(identity_cache,TICKER_MAP_URL).with_suffix(".json").read_bytes())
        raw,meta,_ = pinned_pair(identity_cache,TICKER_MAP_URL,meta["sha256"])
        if meta.get("http_status")!=200:
            raise ValueError("independent SEC identity map unavailable")
        for entry in json.loads(inflate(raw,meta.get("content_encoding",""))[0]).values():
            identities[entry["ticker"].upper()].add(int(entry["cik_str"]))
        identity_sha = meta["sha256"]
    cases = []
    with closing(sqlite3.connect(Path(journal).resolve().as_uri()+"?mode=ro",uri=True)) as db:
        for key,revision,raw in db.execute("""SELECT p.claim_key,p.revision,p.payload FROM claim_publication p
            WHERE NOT EXISTS (SELECT 1 FROM claim_publication n WHERE n.claim_key=p.claim_key AND n.revision>p.revision)
            ORDER BY p.claim_key LIMIT ?""",(limit,)):
            row = json.loads(raw)
            claim = row["claim"]
            if claim["event_type"]!="CASH_DISTRIBUTION" or any(d.get("is_synthetic") for d in row["documents"]):
                continue
            home = registry.get(claim["ticker"],{}).get("ir_home","")
            known = identities[claim["ticker"]]
            cik = next(iter(known)) if len(known)==1 else None
            cases.append({"claim_key":key,"revision":revision,"payload_sha256":hashlib.sha256(raw.encode()).hexdigest(),
                          "claim":claim,"issuer_archive":home,"cik":str(cik) if cik else None})
    return {"protocol":"us-claim-assurance-1","frozen_at":now_iso(),"selection_limit":limit,"cases":cases,
            "independent_ticker_map_sha256":identity_sha}


def _item(scope,key,revision):
    match = [x for x in scope["cases"] if (x["claim_key"],x["revision"])==(key,revision)]
    if len(match)!=1:
        raise ValueError("review must identify one frozen claim revision")
    return match[0]


def _official(case,url):
    parts = urlsplit(url)
    if parts.scheme!="https" or not parts.hostname or parts.netloc!=parts.hostname:
        return False
    cik = case.get("cik")
    sec = cik and str(cik).isdigit() and parts.netloc=="www.sec.gov" and parts.path.startswith(
        f"/Archives/edgar/data/{int(cik)}/")
    return bool(sec or (case.get("issuer_archive") and parts.netloc==urlsplit(case["issuer_archive"]).netloc))


def sign(db_path,scope,answer,caches):
    reviewer = authorized_reviewer(db_path,answer["reviewer"])
    key,revision = answer["claim_key"],answer["revision"]
    case = _item(scope,key,revision)
    if answer.get("scope_sha256")!=digest(scope):
        raise ValueError("review must bind the frozen scope digest")
    status = answer.get("expected_status")
    if status not in STATUSES | {"UNASSESSABLE"} or not str(answer.get("reason","")).strip():
        raise ValueError("expected status and an independent rationale are required")
    assessments = answer.get("comparisons")
    if not isinstance(assessments,list):
        raise ValueError("supply reviewed field comparisons")
    comparable = set()
    parsed = {}
    for field in assessments:
        name = field.get("field")
        if name not in case["claim"]["fields"] or field.get("claimed")!=case["claim"]["fields"][name]:
            raise ValueError("comparison must cite the frozen claim field and value")
        url,sha = field["url"],field["sha256"]
        if not _official(case,url) or field["result"] not in ("supported","conflict","inconclusive"):
            raise ValueError("invalid independent source or comparison result")
        from datetime import date
        if date.fromisoformat(field["published_at"])>date.fromisoformat(case["claim"]["as_of"]):
            raise ValueError("future disclosure cannot support an as-of reference")
        if (url,sha) not in parsed:
            for cache in caches:
                try:
                    parsed[url,sha] = _read_snapshot({"url":url,"sha256":sha},cache)
                    break
                except (OSError,ValueError):
                    continue
            else:
                raise ValueError("independent official snapshot unavailable")
        text = parsed[url,sha]["text"]
        span = field.get("span")
        if (not isinstance(span,list) or len(span)!=2 or any(type(n) is not int for n in span)
                or not 0<=span[0]<span[1]<=len(text) or not field.get("quote","").strip()
                or text[span[0]:span[1]]!=field["quote"]):
            raise ValueError("independent comparison quote does not match its pinned span")
        if field["result"]!="inconclusive":
            comparable.add(name)
    if status in RELEASE | {"BLOCKED"} and not comparable:
        raise ValueError("a reference verdict requires a comparable official field")
    if status=="VERIFIED":
        critical = {f for f,v in case["claim"]["fields"].items() if v is not None and f in
                    {"distribution_amount","currency","record_date","ex_date","pay_date"}}
        supported = {f["field"] for f in assessments if f["result"]=="supported"}
        if not critical or not critical<=supported or any(f["result"]=="conflict" for f in assessments):
            raise ValueError("verified reference requires affirmative independent support for each critical term")
    if status in ("PENDING_EVIDENCE","UNASSESSABLE") and not answer.get("coverage_gaps"):
        raise ValueError("describe the independent source coverage gap")
    raw = json.dumps(answer,sort_keys=True,separators=(",",":"))
    scope_id = digest(scope)
    with closing(sqlite3.connect(db_path)) as db, db:
        db.executescript(_SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute("""SELECT version,answer FROM decision_reference WHERE scope=? AND claim_key=?
            AND revision=? ORDER BY version DESC LIMIT 1""",(scope_id,key,revision)).fetchone()
        if previous and previous[1]==raw:
            return {"version":previous[0],"already_signed":True}
        version = previous[0] if previous else 0
        if answer.get("expected_reference_version")!=version:
            raise ValueError("independent reference changed; reread before signing")
        db.execute("INSERT INTO decision_reference VALUES(?,?,?,?,?,?,?)",
                   (scope_id,key,revision,version+1,reviewer,now_iso(),raw))
    return {"version":version+1,"already_signed":False}


def score(journal,reference,scope):
    if Path(reference).resolve()==Path(journal).resolve():
        raise ValueError("use separate production and reference journals")
    labels = {}
    if Path(reference).is_file():
        with closing(sqlite3.connect(Path(reference).resolve().as_uri()+"?mode=ro",uri=True)) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='decision_reference'").fetchone():
                for k,r,body in db.execute("SELECT claim_key,revision,answer FROM decision_reference WHERE scope=? ORDER BY version",
                                          (digest(scope),)):
                    labels[k,r] = json.loads(body)["expected_status"]
    matrix = Counter()
    unchecked = Counter()
    rows = []
    with closing(sqlite3.connect(Path(journal).resolve().as_uri()+"?mode=ro",uri=True)) as db:
        for case in scope["cases"]:
            key,r = case["claim_key"],case["revision"]
            row = db.execute("SELECT payload FROM claim_publication WHERE claim_key=? AND revision=?",(key,r)).fetchone()
            if not row or hashlib.sha256(row[0].encode()).hexdigest()!=case["payload_sha256"]:
                raise ValueError("frozen production revision is missing or changed")
            actual = json.loads(row[0])["coordination"]["status"]
            expected = labels.get((key,r),"unsigned")
            if expected in STATUSES:
                matrix[actual,expected] += 1
            else:
                unchecked[expected] += 1
            rows.append({"claim_key":key,"revision":r,"actual":actual,"reference":expected})
    def rate(denominator,numerator):
        return {"numerator":numerator,"denominator":denominator,"rate":numerator/denominator if denominator else None}
    releases = sum(n for (a,_),n in matrix.items() if a in RELEASE)
    holds = sum(n for (a,_),n in matrix.items() if a=="REVIEW_REQUIRED")
    return {"registered":len(scope["cases"]),"scored":sum(matrix.values()),"unscored":dict(unchecked),
            "actual_vs_reference":[{"actual":a,"reference":e,"count":n} for (a,e),n in sorted(matrix.items())],
            "release_without_reference_support":rate(releases,sum(n for (a,e),n in matrix.items() if a in RELEASE and e not in RELEASE)),
            "human_hold_on_reference_releasable":rate(holds,sum(n for (a,e),n in matrix.items() if a=="REVIEW_REQUIRED" and e in RELEASE)),
            "verified_on_reference_indicative":sum(n for (a,e),n in matrix.items() if a=="VERIFIED" and e=="INDICATIVE"),
            "cases":rows}


def command(args):
    if args.action=="freeze":
        if args.scope.exists():
            raise ValueError("use a new path for the frozen scope")
        scope=freeze(args.journal,json.loads(args.registry.read_bytes()),limit=args.limit,identity_cache=args.identity_cache)
        atomic_write(args.scope,(json.dumps(scope,indent=2)+"\n").encode())
        print(json.dumps({"registered":len(scope["cases"]),"scope_sha256":digest(scope)}))
        return
    scope=json.loads(args.scope.read_bytes())
    if args.action=="sign" and Path(args.journal).resolve()==Path(args.reference).resolve():
        raise ValueError("use separate production and reference journals")
    result = (sign(args.reference,scope,json.loads(args.answer.read_bytes()),args.cache) if args.action=="sign"
              else score(args.journal,args.reference,scope))
    print(json.dumps(result,indent=2))
