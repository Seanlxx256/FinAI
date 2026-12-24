"""A versioned research index. No operation in this module publishes a CA verdict."""
from contextlib import nullcontext
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from zoneinfo import ZoneInfo

from .provenance import official_reference_host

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
            host=official_reference_host(row['url'])
            if row['source_kind']=='sec_index' and (host!='data.sec.gov' or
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
    if published_through:
        # Select eligible versions before taking the latest head: a disclosure that
        # was later revised past the cutoff must not erase the qualifying older version.
        where+=" AND json_extract(payload,'$.disclosed_on')<=?"
        args.append(published_through)
    result=[]
    sql=f'''SELECT payload,observed_at FROM (SELECT payload, observed_at, row_number() OVER
            (PARTITION BY market,security_id,event_id ORDER BY observed_at DESC) AS n
            FROM research_version WHERE {where}) WHERE n=1'''
    for payload, observed in db.execute(sql,args):
        row=json.loads(payload)
        if ((row.get('state')=='withdrawn' and (not include_withdrawn or on!='disclosed')) or (scope!='all' and row['scope']!=scope) or
            (ticker and row['ticker']!=ticker) or (event_type and row['event_type']!=event_type)): continue
        dates=({'disclosed':[row['disclosed_on']]} if on=='disclosed' else
               {k:v for k,v in row['dates'].items() if k!='approval_date'} if on=='occurs' else
               {on:row['dates'].get(on,[])})
        matches={k:[d for d in v if (not start or d>=start) and (not end or d<=end)] for k,v in dates.items()}
        matches={k:v for k,v in matches.items() if v}
        if matches: result.append(dict(row,matched_dates=matches,observed_at=observed))
    if latest:
        # `latest` means "latest disclosure" for disclosure/occurs queries, and
        # "latest matched date" for a specific date role such as pay_date.
        def latest_date(r):
            return r['disclosed_on'] if on in ('disclosed','occurs') else max(r['matched_dates'].get(on,['']))
        newest={}
        for r in result: newest[r['security_id']]=max(latest_date(r),newest.get(r['security_id'],''))
        result=[r for r in result if latest_date(r)==newest[r['security_id']]]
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
    """Project the same eligible official heads that feed the formal report and export."""
    from .official_release import load_release
    result = load_release(path, as_of=known_at, heads_only=True)
    mem = sqlite3.connect(':memory:')
    try:
        mem.executescript(SCHEMA)
        for row in result["heads"]:
            if not row["eligible"]:
                continue
            terms = row["terms"]
            disclosed = datetime.fromisoformat(row["published_at"]).astimezone(ZoneInfo("America/New_York")).date()
            item = dict(market="US", security_id=row["security_id"], ticker=row["ticker"],
                        event_id=json.dumps([row["source_id"], row["source_event_id"]]),
                        event_type="cash_dividend", disclosed_on=disclosed.isoformat(), scope="ca",
                        url=row["source_url"], source_kind="signed_official",
                        state="withdrawn" if terms["state"] == "cancelled" else "active",
                        dates={k:[terms[k]] for k in ROLES if terms.get(k)},
                        terms=dict(terms, source_version=row["version"], signed_by=row["reviewer"],
                                   signed_at=row["signed_at"], evidence=row["evidence"]))
            put(mem, [item], max(stamp(row["observed_at"]), stamp(row["signed_at"])), _signed_read=True)
    except BaseException:
        mem.close()
        raise
    return mem
