"""Paired offline diagnostic from a prior run's successful requests only. No reference labels."""
import argparse
from collections import Counter
from datetime import date, datetime, timedelta
import json
from pathlib import Path

from run_independent_discovery import reference_data, save, discover, Recorder, Fetcher, LIMITS
from d2d.snapshots import url_base, pinned_pair, atomic_write
from d2d.implementation import fingerprint

def run(args):
    base=args.baseline
    ids, homes=reference_data(args.symbols,args.registry)
    if (base/'predictions.sha256').is_file():
        from grade_independent_discovery import read_sealed
        frozen=read_sealed(base/'predictions.json',(base/'predictions.sha256').read_text().strip())
        protocol=read_sealed(base/'protocol.json',frozen['protocol_sha256'])
        if set(protocol['tickers'])!=set(ids):raise ValueError('different replay universe')
        for row in frozen['rows']:
            read_sealed(base/'issuers'/(row['ticker']+'.json'),row['evidence_log_sha256'])
        initial=dict(zip(('start','end'),protocol['window']))
        end=datetime.fromisoformat(protocol['started'])+timedelta(seconds=frozen['summary']['wall_seconds']+0.01)
    else:
        initial=json.loads((base/'summary.json').read_bytes())
        end=datetime.fromisoformat(initial['ended'])
    start, stop = (date.fromisoformat(initial[k]) for k in ('start','end'))
    out=args.out;out.mkdir(parents=True,exist_ok=False)
    cache=out/'snapshots';cache.mkdir()
    counts=Counter(); provenance={}; changes=[]
    for t in ids:
        old=json.loads((base/'issuers'/f'{t}.json').read_bytes())['securities'][0]
        pinned={c['url']:c['sha256'] for c in old['candidates']}
        pinned.update({c['url']:c['sha256'] for c in old['ir'].get('archive_pages',[])})
        for a in old['attempts']:
            if a['outcome'] not in ('OK','CACHED'):continue
            url=a['url']
            if url in provenance:continue
            for src in (base/'snapshots',*args.cache):
                path=url_base(src,url)
                try:
                    sha=pinned.get(url) or json.loads(path.with_suffix('.json').read_bytes())['sha256']
                    body,meta,_=pinned_pair(src,url,sha)
                    if datetime.fromisoformat(meta['fetched_at'])>end:continue
                except (OSError,ValueError,KeyError):continue
                dest=url_base(cache,url)
                atomic_write(dest.with_suffix('.body'),body);save(dest.with_suffix('.json'),meta)
                provenance[url]={'sha256':sha,'old_digest_recorded':url in pinned}
                break
            else:counts['original_success_unavailable']+=1
    for t in ids:
        old=json.loads((base/'issuers'/f'{t}.json').read_bytes())['securities'][0]
        # Separate per-ticker scope. Do not let any new URL become available merely
        # because it was visited in another issuer's log.
        allowed={a['url'] for a in old['attempts'] if a['outcome'] in ('OK','CACHED')}
        class Replay(Fetcher):
            def _read_cache(self,url):
                return super()._read_cache(url) if url in allowed else None
        rec=Recorder('paired-offline')
        reader=Replay(cache,rec,mode='replay',content_parse=True)
        rep=discover(reader,[t],start,stop,issuer_registry=homes,registered_ciks=ids,**LIMITS)
        new=rep['securities'][0]
        save(out/'issuers'/f'{t}.json',rep)
        def short(r):
            return [{k:c[k] for k in ('url','sha256','publication_date','field_suggestions')} for c in r['candidates']]
        changes.append({'ticker':t,'before':short(old),'after':short(new),'review_leads':new['review_leads']})
    save(out/'corpus.json',provenance)
    result={'mode':'paired replay of earlier successful URLs; additional requests have no snapshot',
            'fingerprint':fingerprint(),'tickers':len(ids),'source_urls':len(provenance),
            'unavailable_original_successes':counts['original_success_unavailable'],
            'before_candidates':sum(len(r['before']) for r in changes),
            'after_candidates':sum(len(r['after']) for r in changes),'rows':changes}
    save(out/'comparison.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--symbols',type=Path,required=True);p.add_argument('--registry',type=Path)
    p.add_argument('--baseline',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--cache',action='append',default=[],type=Path)
    run(p.parse_args())
