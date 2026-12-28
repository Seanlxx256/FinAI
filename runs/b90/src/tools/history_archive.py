"""Export or restore the research index with digest and original observation instants."""
import argparse
from collections import defaultdict
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from d2d.history import connect,put,DEFAULT_DB
from d2d.snapshots import atomic_write
def archive(mode,path,db_path):
    with closing(connect(db_path,readonly=mode=='export')) as db:
        if mode=='export':
            versions=[dict(observed_at=t,sha256=h,payload=json.loads(s))for t,h,s in db.execute(
                'SELECT observed_at,digest,payload FROM research_version ORDER BY observed_at,market,security_id,event_id')]
            atomic_write(path,json.dumps({'format':1,'versions':versions},ensure_ascii=False,indent=2).encode())
            return len(versions)
        bundle=json.loads(path.read_bytes())
        if bundle['format']!=1:raise ValueError('unknown archive format')
        groups=defaultdict(list)
        for v in bundle['versions']:
            data=json.dumps(v['payload'],sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
            if hashlib.sha256(data).hexdigest()!=v['sha256']:raise ValueError('altered archive record')
            groups[v['observed_at']].append(v['payload'])
        with db:
            db.execute('BEGIN IMMEDIATE')
            return sum(put(db,groups[t],t,_in_transaction=True)for t in sorted(groups))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=['export','restore']);p.add_argument('file',type=Path);p.add_argument('--db',type=Path,default=DEFAULT_DB)
    a=p.parse_args();print(archive(a.mode,a.file,a.db))
