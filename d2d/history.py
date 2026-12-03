"""A versioned research index. No operation in this module publishes a CA verdict."""
from contextlib import nullcontext
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

DEFAULT_DB = Path("runs/model-local/ca-history.sqlite")
ROLES = ("record_date", "ex_date", "pay_date", "effective_date", "meeting_date",
         "deadline", "trading_date", "distribution_date", "approval_date")
SCHEMA = """
CREATE TABLE IF NOT EXISTS research_version(
 market TEXT NOT NULL, security_id TEXT NOT NULL, event_id TEXT NOT NULL,
 observed_at TEXT NOT NULL, digest TEXT NOT NULL, payload TEXT NOT NULL,
 PRIMARY KEY(market,security_id,event_id,observed_at));
CREATE TRIGGER IF NOT EXISTS research_no_update BEFORE UPDATE ON research_version BEGIN SELECT RAISE(ABORT,'append-only history'); END;
CREATE TRIGGER IF NOT EXISTS research_no_delete BEFORE DELETE ON research_version BEGIN SELECT RAISE(ABORT,'append-only history'); END;
CREATE INDEX IF NOT EXISTS research_by_security ON research_version(market, security_id, observed_at);
"""
def stamp(value):
    t=datetime.fromisoformat(value.replace('Z','+00:00'))
    if t.tzinfo is None:
        raise ValueError("observation needs timezone")
    return t.astimezone(timezone.utc).isoformat(timespec='microseconds')

def day(s):
    if not isinstance(s,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',s):
        raise ValueError("expected YYYY-MM-DD")
    return date.fromisoformat(s).isoformat()

def connect(path, *, readonly=False):
    path=Path(path).resolve()
    if readonly:
        return sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
    path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path,timeout=15)
    db.executescript(SCHEMA)
    return db

def put(db, rows, observed_at, *, _signed_read=False, _in_transaction=False):
    """One transaction. Stable input event IDs link revisions including cancellations."""
    when=stamp(observed_at)
    inserted=0
    with (nullcontext() if _in_transaction else db):
        if not _in_transaction: db.execute('BEGIN IMMEDIATE')
        for row in rows:
            for key in ('market','security_id','ticker','event_id','event_type'):
                if not isinstance(row.get(key),str) or not row[key].strip():
                    raise ValueError('missing '+key)
            if set(row) - {'market','security_id','ticker','event_id','event_type','disclosed_on','dates',
                           'terms','url','source_kind','state','scope','index_sha256','filing_url','locator'}:
                raise ValueError('unexpected research fields')
            if row.get('source_kind') not in ('issuer_research','regulator_research','sec_index','signed_official'):
                raise ValueError('research intake requires issuer/regulator provenance')
            if row.get('source_kind')=='signed_official' and not _signed_read:
                raise ValueError('signed data must come from the official store')
            if row.get('scope') not in ('ca','governance') or row.get('state','active') not in ('active','withdrawn'):
                raise ValueError('invalid scope/state')
            url=urlsplit(row['url'])
            if url.scheme!='https' or not url.hostname or url.username or url.password:
                raise ValueError('invalid source URL')
            if url.hostname=='stockanalysis.com' or url.hostname.endswith('.stockanalysis.com'):
                raise ValueError('vendor alert cannot be official evidence')
            if row['source_kind']=='sec_index' and (url.hostname!='data.sec.gov' or
                   not re.fullmatch('[0-9a-f]{64}',row.get('index_sha256',''))):
                raise ValueError('missing official SEC index provenance')
            day(row['disclosed_on'])
            if not isinstance(row.get('terms'),dict) or not isinstance(row.get('dates'),dict):
                raise ValueError('invalid terms/dates')
            for role,dates in row['dates'].items():
                if role not in ROLES or not isinstance(dates,list) or not dates or len(set(dates))!=len(dates):
                    raise ValueError('invalid date role '+role)
                for d in dates: day(d)
            payload=json.dumps(row,sort_keys=True,separators=(',',':'),ensure_ascii=False)
            sha=hashlib.sha256(payload.encode()).hexdigest()
            key=(row['market'],row['security_id'],row['event_id'])
            exact=db.execute('SELECT digest FROM research_version WHERE market=? AND security_id=? AND event_id=? AND observed_at=?',(*key,when)).fetchone()
            if exact:
                if exact[0]!=sha: raise ValueError('different contents for the same observation instant')
                continue
            old=db.execute('SELECT observed_at,digest FROM research_version WHERE market=? AND security_id=? AND event_id=? ORDER BY observed_at DESC LIMIT 1',key).fetchone()
            if old and old[1]==sha: continue
            if old and old[0]>=when: raise ValueError('out-of-order event revision')
            db.execute('INSERT INTO research_version VALUES (?,?,?,?,?,?)',(*key,when,sha,payload))
            inserted+=1
    return inserted

def query(db, *, market='US', ticker=None, event_type=None, scope='ca', on='disclosed',
          start=None, end=None, latest=False, known_at=None, published_through=None, include_withdrawn=False):
    if on not in ('disclosed','occurs',*ROLES): raise ValueError('unknown date role')
    if start: day(start)
    if end: day(end)
    if start and end and start>end: raise ValueError('date range reversed')
    if published_through: day(published_through)
    where='market=?'
    args=[market]
    if known_at:
        where+=' AND observed_at<=?'
        args.append(stamp(known_at))
    result=[]
    sql=f'''SELECT payload,observed_at FROM (SELECT payload, observed_at, row_number() OVER
            (PARTITION BY market,security_id,event_id ORDER BY observed_at DESC) AS n
            FROM research_version WHERE {where}) WHERE n=1'''
    for payload, observed in db.execute(sql,args):
        row=json.loads(payload)
        if ((row.get('state')=='withdrawn' and (not include_withdrawn or on!='disclosed')) or (scope!='all' and row['scope']!=scope) or
            (ticker and row['ticker']!=ticker) or (event_type and row['event_type']!=event_type) or
            (published_through and row['disclosed_on']>published_through)): continue
        dates=({'disclosed':[row['disclosed_on']]} if on=='disclosed' else
               {k:v for k,v in row['dates'].items() if k!='approval_date'} if on=='occurs' else
               {on:row['dates'].get(on,[])})
        matches={k:[d for d in v if (not start or d>=start) and (not end or d<=end)] for k,v in dates.items()}
        matches={k:v for k,v in matches.items() if v}
        if matches: result.append(dict(row,matched_dates=matches,observed_at=observed))
    if latest:
        # A calendar range restricts qualifying records. All same-day disclosures survive.
        newest={}
        for r in result: newest[r['security_id']]=max(r['disclosed_on'],newest.get(r['security_id'],''))
        result=[r for r in result if r['disclosed_on']==newest[r['security_id']]]
    return sorted(result,key=lambda r:(r['disclosed_on'],r['ticker'],r['event_id']),reverse=True)

def bind_cli(sub):
    p=sub.add_parser('ca-history',help='query source-linked research observations')
    p.add_argument('--db',type=Path,default=DEFAULT_DB)
    p.add_argument('--signed-store',type=Path,help='read current independently signed dividend versions directly from this US monitor events.sqlite')
    p.add_argument('--ticker'); p.add_argument('--type',dest='event_type')
    p.add_argument('--market',default='US')
    p.add_argument('--timezone',help='IANA market timezone for relative dates (US default America/New_York)')
    p.add_argument('--scope',choices=('ca','governance','all'),default='ca')
    p.add_argument('--on',choices=('disclosed','occurs',*ROLES),default='disclosed')
    g=p.add_mutually_exclusive_group();g.add_argument('--today',action='store_true');g.add_argument('--last-days',type=int)
    p.add_argument('--start');p.add_argument('--end');p.add_argument('--latest',action='store_true')
    p.add_argument('--include-withdrawn',action='store_true',help='include withdrawn heads only in disclosure queries')
    p.add_argument('--known-at',help='only versions recorded by this timestamp with timezone')
    p.add_argument('--published-through',help='exclude disclosures after this market date')
    p.set_defaults(fn=run_query)

def run_query(args):
    start,end=args.start,args.end
    if args.today or args.last_days is not None:
        if start or end or (args.last_days is not None and args.last_days<1):
            raise ValueError('choose a positive relative range or explicit dates')
        tz=args.timezone or ('America/New_York' if args.market=='US' else None)
        if not tz: raise ValueError('specify the exchange timezone for relative dates')
        anchor=(datetime.fromisoformat(stamp(args.known_at)) if args.known_at else datetime.now(timezone.utc)).astimezone(ZoneInfo(tz)).date()
        end=str(anchor);start=str(anchor-timedelta(days=(args.last_days or 1)-1))
    db=signed_view(args.signed_store,args.known_at) if args.signed_store else connect(args.db,readonly=True)
    try:
        rows=query(db,market=args.market,ticker=args.ticker,event_type=args.event_type,scope=args.scope,
                   on=args.on,start=start,end=end,latest=args.latest,known_at=args.known_at,published_through=args.published_through,include_withdrawn=getattr(args,'include_withdrawn',False))
    finally: db.close()
    print(json.dumps({'source':('signed_official_versions' if args.signed_store else 'research_observations'),'start':start,'end':end,'on':args.on,'count':len(rows),'completeness':'not_established','zero_means':'no matching recorded events in this view','records':rows},ensure_ascii=False,indent=2))

def signed_view(path,known_at=None):
    """Read the authoritative US store on demand. A superseding unsigned head is withheld."""
    src=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)
    mem=sqlite3.connect(':memory:');mem.executescript(SCHEMA)
    cutoff=stamp(known_at) if known_at else '9999'
    try:
        # Pin the version before joining evidence. Never revive an older signed version
        # after an unsigned correction, cancellation or loss of evidence at the current head.
        src.row_factory=sqlite3.Row
        rows=src.execute("""WITH heads AS (
          SELECT v.*,row_number() OVER(PARTITION BY event_id ORDER BY version DESC) n
          FROM event_version v WHERE v.observed_at<=? AND v.published_at<=?)
          SELECT e.security_id,e.source_id,e.source_event_id,h.published_at,h.observed_at,h.payload,h.version,
                 c.url,c.ticker,c.sha256,s.reviewer,s.signed_at,r.field,r.quote_sha256
          FROM heads h JOIN event e ON e.id=h.event_id
          JOIN source a ON a.id=e.source_id AND a.role='official'
          JOIN discovery_review_evidence r ON r.event_id=e.id AND r.version=h.version
          JOIN discovery_candidate c ON c.id=r.candidate_id
          JOIN discovery_decision d ON d.candidate_id=c.id
          JOIN discovery_signoff s ON s.submission_id=d.submission_id
          WHERE h.n=1 AND s.signed_at<=?
          ORDER BY e.id,c.id,r.field""",(cutoff,cutoff,cutoff))
        grouped={}
        for r in rows:
            key=(r['source_id'],r['source_event_id'])
            if key not in grouped:grouped[key]=(r,[])
            grouped[key][1].append({'field':r['field'],'quote_sha256':r['quote_sha256'],'document_sha256':r['sha256'],'url':r['url']})
        for key,(r,refs) in grouped.items():
            terms=json.loads(r['payload'])

            # Publication in the event store is an instant. Use the market day.
            d=datetime.fromisoformat(r['published_at']).astimezone(ZoneInfo('America/New_York')).date().isoformat()
            row=dict(market='US',security_id=r['security_id'],ticker=r['ticker'],event_id=json.dumps(key),
                event_type='cash_dividend',disclosed_on=d,scope='ca',url=r['url'],source_kind='signed_official',
                state='withdrawn' if terms['state']=='cancelled' else 'active',
                dates={k:[terms[k]] for k in ROLES if terms.get(k)},
                terms=dict(terms,source_version=r['version'],signed_by=r['reviewer'],evidence=refs))
            put(mem,[row],max(stamp(r['observed_at']),stamp(r['signed_at'])),_signed_read=True)
    except BaseException:
        mem.close()
        raise
    finally:src.close()
    return mem
