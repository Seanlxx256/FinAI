"""Run vendor-independent US dividend discovery with bounded issuer polling and SEC replay."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime,timezone
import hashlib
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from d2d.net import Fetcher,Recorder
from d2d.snapshots import pinned_pair,atomic_write,preserve,url_base
from d2d.us_discovery import discover
from d2d.us_review import setup,enqueue_discovery
from d2d.us_store import connect

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--watchlist',type=Path,required=True);p.add_argument('--sec-cache',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--start',type=date.fromisoformat,required=True)
    p.add_argument('--end',type=date.fromisoformat,required=True);p.add_argument('--live-ir',action='store_true')
    a=p.parse_args();watch=json.loads(a.watchlist.read_bytes());ids=watch['issuers']
    u=(a.watchlist.parent/'universe.txt').read_bytes()
    if hashlib.sha256(u).hexdigest()!=watch['universe_sha256'] or set(u.decode().split())!=set(ids):raise ValueError('watchlist integrity failure')
    reg=json.loads((a.watchlist.parent/'ir.json').read_bytes())
    if len({urlsplit(reg[t]['ir_home']).hostname for t in ids})!=len(ids):raise ValueError('concurrent IR jobs require distinct origins')
    started=datetime.now(timezone.utc);cache=a.out/'snapshots'
    def one(t):
        rec=Recorder('latest-independent');sec=Fetcher(cache,rec,mode='replay',allowed_hosts={'data.sec.gov','www.sec.gov'},content_parse=True)
        other=(a.sec_cache,ROOT/'data/snapshots');sec.read_only_fallbacks=other
        ir=Fetcher(cache,rec,mode='live' if a.live_ir else 'replay',allowed_hosts={urlsplit(reg[t]['ir_home']).hostname},timeout=6,content_parse=True)
        ir.read_only_fallbacks=other
        report=discover(sec,[t],a.start,a.end,issuer_registry=reg,registered_ciks=ids,ir_fetcher=ir,
                        max_filings=3,max_docs=2,max_ir_links=3,max_ir_pages=2,max_archive_pages=1)
        for proposal in report['securities'][0]['candidates']:
            for folder in (cache,*other):
                try: raw,meta,_=pinned_pair(folder,proposal['url'],proposal['sha256'])
                except (FileNotFoundError,ValueError):continue
                if folder!=cache:
                    base=url_base(cache,proposal['url']);base.parent.mkdir(parents=True,exist_ok=True)
                    preserve(base,raw,meta)
                break
            else:raise ValueError('discovered candidate missing pinned bytes')
        report['mode']='SEC replay plus '+('live issuer polling' if a.live_ir else 'issuer replay')
        atomic_write(a.out/'issuers'/(t+'.json'),json.dumps(report,default=str).encode())
        return report
    with ThreadPoolExecutor(max_workers=4) as pool:reports=list(pool.map(one,ids))
    with connect(a.out/'events.sqlite') as db:
        setup(db)
        for rep in reports:enqueue_discovery(db,rep)
    rows=[rep['securities'][0] for rep in reports];end=datetime.now(timezone.utc)
    summary={'started':started.isoformat(),'ended':end.isoformat(),'wall_seconds':(end-started).total_seconds(),
       'start':str(a.start),'end':str(a.end),'issuers':len(rows),'candidates':sum(len(r['candidates'])for r in rows),
       'with_candidates':sum(bool(r['candidates'])for r in rows),'sec_budget_limited':sum(bool(r['sec'].get('budget_limited'))for r in rows),
       'ir_status':dict(Counter(r['ir'].get('status')for r in rows)), 'run_mode':reports[0]['mode']}
    atomic_write(a.out/'summary.json',json.dumps(summary,indent=2).encode());print(json.dumps(summary))
if __name__=='__main__':main()
