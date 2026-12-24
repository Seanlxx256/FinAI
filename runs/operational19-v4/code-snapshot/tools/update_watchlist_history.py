"""Index a fixed universe's captured SEC directories and optional curated observations."""
import argparse
from datetime import date,datetime,timedelta,timezone
import hashlib
import json
from pathlib import Path
import re
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from d2d.history import connect, put, DEFAULT_DB
from d2d.snapshots import url_base, pinned_pair, atomic_write
from d2d.content.decode import inflate

def collect(watch,captures,end,days,records,gov):
    ids=watch['issuers']
    start=end-timedelta(days=days-1)
    rows=[];coverage={}
    for ticker,cik in ids.items():
        u=f'https://data.sec.gov/submissions/CIK{cik:010d}.json'
        try:
            side=json.loads(url_base(captures,u).with_suffix('.json').read_bytes())
            raw,meta,_=pinned_pair(captures,u,side['sha256'])
            sub=json.loads(inflate(raw)[0])
            if int(sub['cik'])!=cik or meta['http_status']!=200:raise ValueError('SEC identity or status mismatch')
            recent=sub['filings']['recent']
            dates=recent['filingDate'];seen=0
            if len({len(recent[k]) for k in ('form','items','filingDate','accessionNumber','primaryDocument')})!=1:
                raise ValueError('unaligned filing index')
            for i,d in enumerate(dates):
                if not str(start)<=d<=str(end) or recent['form'][i]!='8-K' or '5.07' not in recent['items'][i].split(','):continue
                a=recent['accessionNumber'][i];doc=recent['primaryDocument'][i]
                if not re.fullmatch(r'\d{10}-\d{2}-\d{6}',a) or '/' in doc or '..' in doc:raise ValueError('invalid accession or document')
                rows.append(dict(ticker=ticker,event_id='8k-'+a,event_type='vote_results_filing',disclosed_on=d,dates={},terms={'item':'5.07','form':'8-K'},scope='governance',source_kind='sec_index',index_sha256=side['sha256'],url=u,filing_url=f'https://www.sec.gov/Archives/edgar/data/{cik}/{a.replace("-","")}/{doc}'))
                seen+=1
            coverage[ticker]={'index':u,'sha256':side['sha256'],'fetched_at':meta['fetched_at'],'oldest_recent':min(dates),'recent_spans_start':min(dates)<=str(start),'vote_filings':seen}
        except (OSError,ValueError,KeyError,TypeError) as exc:
            coverage[ticker]={'index':u,'error':str(exc)}
    for row in records:
        if row['disclosed_on']<=str(end):rows.append(dict(row,scope='ca'))
    for g in gov:
        if g['filed']<=str(end):
            event='annual_meeting' if g['ticker']=='TSLA' and g['category']=='股东大会' else 'shareholder_deadline'
            role='meeting_date' if event=='annual_meeting' else 'deadline'
            rows.append(dict(ticker=g['ticker'],event_id=event+'-'+g['day'],event_type=event,
                disclosed_on=g['filed'],dates={role:[g['day']]},terms={'description':g['description']},
                url=g['sec'],scope='governance',source_kind='regulator_research',locator=g['section']))
    for r in rows:
        r.update(market='US',security_id=f"US:{ids[r['ticker']]}:{r['ticker']}")
    return rows,coverage

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--watchlist',type=Path,required=True);p.add_argument('--snapshots',type=Path,required=True)
    p.add_argument('--through',type=date.fromisoformat,required=True);p.add_argument('--days',type=int,default=365)
    p.add_argument('--research-observed-at',help='original timezone-aware observation time of the curated batch');p.add_argument('--observations',type=Path);p.add_argument('--governance',type=Path);p.add_argument('--db',type=Path,default=DEFAULT_DB)
    p.add_argument('--log',type=Path,required=True);a=p.parse_args()
    if a.days<1:raise ValueError('days must be positive')
    start=datetime.now(timezone.utc)
    w=json.loads(a.watchlist.read_bytes())
    universe=(a.watchlist.parent/'universe.txt').read_bytes()
    if hashlib.sha256(universe).hexdigest()!=w['universe_sha256'] or set(universe.decode().split())!=set(w['issuers']):raise ValueError('watchlist integrity check failed')
    rows,cov=collect(w,a.snapshots,a.through,a.days,
       json.loads(a.observations.read_bytes()) if a.observations else [],json.loads(a.governance.read_bytes())['events'] if a.governance else [])
    if (a.observations or a.governance) and not a.research_observed_at:
        raise ValueError('supply the original --research-observed-at for curated observations')
    db=connect(a.db)
    try:
        added=0
        for ticker,report in cov.items():
            if 'fetched_at' in report:
                added+=put(db,[x for x in rows if x['ticker']==ticker and x['source_kind']=='sec_index'],report['fetched_at'])
        if a.observations or a.governance:
            added+=put(db,[x for x in rows if x['source_kind']!='sec_index'],a.research_observed_at)
    finally:db.close()
    out={'started':start.isoformat(),'finished':datetime.now(timezone.utc).isoformat(),'source_through':str(a.through),'index_days':a.days,'source_records':len(rows),'inserted_versions':added,'coverage':cov}
    atomic_write(a.log,json.dumps(out,ensure_ascii=False,indent=2).encode())
    print(f'{len(rows)} research records, {added} new versions, {sum("error" in c for c in cov.values())} index errors')
if __name__=='__main__':main()
