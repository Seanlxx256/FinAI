"""Replay vendor claims through the original coordinator with separately pinned issuer documents."""
import argparse
from collections import Counter
from contextlib import redirect_stdout
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from urllib.parse import urldefrag, urlsplit
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import cli
from d2d.model import SourceDocument, SourceType
from d2d.snapshots import pinned_pair, atomic_write
from d2d.us_review import _read_snapshot
from tools.capture_jglo_history import PACK, OUT

def evidence(ticker, asof, log, seeds):
    # Only use an exact URL from the dated, operator-selected issuer pack. Mutable
    # tables and JavaScript shells are searchable leads, never injected as notices.
    docs=[]
    for row in log:
        url=row['url']
        if row['ticker']!=ticker or not row.get('ok') or row.get('quality')!='ok': continue
        scoped=[s for s in seeds if s['ticker']==ticker and urldefrag(s['url']).url==url]
        days={s['disclosed_on'] for s in scoped}
        if len(days)!=1 or next(iter(days))>asof or row['fetched_at'][:10]>asof: continue
        if any(x in url.lower() for x in ('general-information','dividend-history','/faqs')):continue
        raw,meta,original=pinned_pair(OUT/'snapshots',url,row['sha256'])
        parsed=_read_snapshot(row,OUT/'snapshots',raw=raw)
        if meta['http_status']!=200: continue
        source=SourceType.REGULATOR if urlsplit(url).hostname=='www.sec.gov' else SourceType.ISSUER
        docs.append(SourceDocument(SourceDocument.make_id(url,raw),url,source,meta['fetched_at'],200,True,
          sha256=row['sha256'],snapshot_path=str(original),published_at=next(iter(days)),
          text=parsed['text'],parser_version=parsed['parser_version'],content_quality=parsed['quality_status']))
    independent=ROOT/'runs/model-local/jglo-independent-90d'
    manifest=independent/'issuers'/(ticker+'.json')
    if manifest.exists():
        manifest_data=json.loads(manifest.read_bytes())
        if manifest_data['end']>asof:raise ValueError('future discovery batch')
        for sec in manifest_data['securities']:
            if sec['ticker']!=ticker: raise ValueError('wrong issuer in discovery manifest')
            for c in sec['candidates']:
                url,sha=c['url'],c['sha256']
                if not c.get('publication_date') or c['publication_date'][:10]>asof: continue
                if (url,sha) in {(d.url,d.sha256) for d in docs}:continue
                raw,m,original=pinned_pair(independent/'snapshots',url,sha)
                if m['fetched_at'][:10]>asof or m['http_status']!=200:continue
                parsed=_read_snapshot(c,independent/'snapshots',raw=raw)
                docs.append(SourceDocument(SourceDocument.make_id(url,raw),url,SourceType(c['source_type']),
                    m['fetched_at'],200,True,sha256=sha,snapshot_path=str(original),
                    published_at=c['publication_date'],accession=c.get('accession') or '',
                    text=parsed['text'],parser_version=parsed['parser_version'],content_quality=parsed['quality_status']))
    return docs

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--ticker')
    parser.add_argument('--audit-model',action='store_true')
    parser.add_argument('--model-env',type=Path)
    args=parser.parse_args()
    if args.audit_model and not args.ticker:parser.error('a live audit must specify one ticker')
    started=datetime.now(timezone.utc)
    seeds=json.loads((PACK/'issuer-observations.json').read_bytes())
    log=json.loads((OUT/'capture-log.json').read_bytes())['documents']
    out=ROOT/'runs/model-local'/('jglo-latest-review' if args.audit_model else 'jglo-latest-enriched')
    results=[]
    for claim in sorted((PACK/'claims').glob('*.json')):
        t=claim.stem
        if args.ticker and args.ticker!=t:continue
        folder=out/t;folder.mkdir(parents=True,exist_ok=True)
        c=json.loads(claim.read_bytes())
        docs=evidence(t,c['as_of_date'],log,seeds)
        journal_folder=ROOT/'runs/model-local/jglo-latest-enriched'/t
        journal_folder.mkdir(parents=True,exist_ok=True)
        if not args.audit_model and (ROOT/'runs/model-local/jglo-latest-review'/t/'audit.json').exists():
            existing=json.loads((journal_folder/(c['case_id']+'__'+cli.CANDIDATE+'.json')).read_bytes())
            results.append({'ticker':t,'capture_count':len(docs),'status':existing['coordination']['status'],'case_id':c['case_id']})
            continue
        a=SimpleNamespace(case=None,claim_file=claim,live_model=args.audit_model,audit_model=args.audit_model,
           model_env=args.model_env,mode='replay',decisions_db=journal_folder/'decisions.sqlite',route=cli.CANDIDATE,
           issuer_registry=ROOT/'data/watchlists/jglo-us-46/ir.json',no_learn=True,research_documents=docs,usage_task="latest-ca-audit" if args.audit_model else "latest-ca-rules")
        if args.audit_model:
            dividends=[r for r in seeds if r['ticker']==t and r['event_type']=='cash_dividend' and r['disclosed_on']<=c['as_of_date']]
            if not dividends:raise ValueError('no official dividend observation for this audit')
            latest=max(r['disclosed_on'] for r in dividends)
            a.audit_primary_urls={urldefrag(r['url']).url for r in dividends if r['disclosed_on']==latest}
            a.model_client=cli._configured_model(args.model_env)
        with (folder/('run-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.log')).open('w') as f, redirect_stdout(f):cli.cmd_run(a)
        case=json.loads((journal_folder/(c['case_id']+'__'+cli.CANDIDATE+'.json')).read_bytes())
        results.append({'ticker':t,'capture_count':len(docs),'status':case['coordination']['status'],'case_id':c['case_id']})
    if not results:raise ValueError('no vendor claim for requested ticker')
    ended=datetime.now(timezone.utc)
    record={'start':started.isoformat(),'end':ended.isoformat(),'seconds':(ended-started).total_seconds(),'results':results}
    if args.audit_model:
        record['ledger_path']=str(a.model_client.usage_store.path.resolve())
        record['decision_journal']=str(a.decisions_db.resolve())
    atomic_write(out/('batch.json' if not args.ticker else args.ticker+'/audit.json'),json.dumps(record,indent=2).encode())
    print('Saved',out,dict(Counter(r['status'] for r in results)))
if __name__=='__main__':main()
