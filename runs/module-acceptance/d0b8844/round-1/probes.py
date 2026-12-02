"""Run from the repository root. All journals, test rosters and signoffs are temporary."""
import hashlib
import json
import os
from pathlib import Path
import pwd
import subprocess
import sys
import tempfile
from datetime import date
from unittest.mock import patch

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
from d2d.us_monitor import tick
from d2d.review_policy import transition, matches
from types import SimpleNamespace

def write(path, value):
    path.write_text(json.dumps(value))
    return path

def cli(*args, ok=True):
    p = subprocess.run([sys.executable, 'cli.py', *map(str,args)], capture_output=True,text=True)
    if ok and p.returncode:
        raise RuntimeError(p.stderr)
    if not ok:
        return {"exit":p.returncode, "reason":p.stderr.strip().splitlines()[-1] if p.stderr else ""}
    return json.JSONDecoder().raw_decode(p.stdout)[0]

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

with tempfile.TemporaryDirectory() as directory:
    tmp = Path(directory)
    actor = pwd.getpwuid(os.geteuid()).pw_name
    write(tmp/'reviewers.json',[actor])
    results = {}
    db = tmp/'cases.sqlite'
    def run(*args):
        return cli('run','--mode','replay','--no-learn','--decisions-db',db,*args)
    ticker = run('--ticker','AAPL','--as-of','2026-11-28')
    v = cli('current-decision','--db',db,'--claim-key',ticker['claim_key'])
    record = dict(v['claim'],as_of_date=v['claim']['as_of'])
    record['claim_provenance']={'source_record':{'source':'test-vendor','id':'acceptance','revision':1}}
    f = write(tmp/'claim.json',record)
    held = run('--claim-file',f)
    packet = run('--claim-file',f,'--prepare-review')
    packet.update(reviewer='unregistered-test-user',reason='acceptance fixture only')
    sig = write(tmp/'review.json',packet)
    denied = cli('run','--mode','replay','--no-learn','--decisions-db',db,'--claim-file',f,'--signed-review',sig,ok=False)
    packet['reviewer']=actor
    write(sig,packet)
    signed=run('--claim-file',f,'--signed-review',sig)
    key=signed['claim_key']
    published=cli('current-decision','--db',db,'--claim-key',key)
    edoc=next(d for d in published['documents'] if any(e['doc_id']==d['doc_id'] for e in published['evidence']))
    def ops(*args):
        return cli('decision-ops','--db',db,*args)
    impact=ops('source-change','--sha256',edoc['sha256'],'--change-id','round1-correction')
    current=cli('current-decision','--db',db,'--claim-key',key)
    stale=cli('run','--mode','replay','--no-learn','--decisions-db',db,'--claim-file',f,'--signed-review',sig,ok=False)
    changes=ops('changes','--consumer','acceptance')
    for row in changes: ops('ack','--consumer','acceptance','--claim-key',row['claim_key'],'--revision',row['revision'])
    results['case_lifecycle']={'ticker_result':ticker['status'],'ticker_shadow_present':'shadow_audit' in v,
        'file_result':held['status'],'file_hold_reasons':held['reasons'],'ticker_strict_temporal':v['claim']['strict_temporal'],
        'file_strict_temporal':published['claim']['strict_temporal'],'same_terms':published['claim']['fields']==v['claim']['fields'],
        'denied':denied,'signed':signed['status'],'post_correction':current['status'],'history':[x['status'] for x in ops('history','--claim-key',key)],
        'stale_signoff':stale,'unacknowledged_after_ack':len(ops('changes','--consumer','acceptance')),'affected':len(impact['affected_claims'])}

    # Exercise the actual HTTP response builder, with a memory transport and no listener.
    from contextlib import redirect_stdout
    from io import BytesIO, StringIO
    from unittest.mock import MagicMock
    from d2d.decision_ops import dashboard
    responses=[]
    def serve():
        for target in ('/','/unknown'):
            request=MagicMock()
            request.makefile.return_value=BytesIO(f'GET {target} HTTP/1.0\r\n\r\n'.encode())
            handler(request,('127.0.0.1',1),MagicMock())
            responses.append(b''.join(c.args[0] for c in request.sendall.call_args_list).decode())
    with patch('http.server.ThreadingHTTPServer') as server:
        def make_server(address,handler_class):
            global handler
            handler=handler_class
            h=MagicMock()
            h.__enter__.return_value.serve_forever.side_effect=serve
            return h
        server.side_effect=make_server
        with redirect_stdout(StringIO()):
            dashboard(db,0)
    results['web_response']={'home':responses[0].splitlines()[0],'held_visible':'REVIEW_REQUIRED' in responses[0],
                             'unknown':responses[1].splitlines()[0],'no_store':'Cache-Control: no-store' in responses[0]}

    # Can a pre-window directory support a signed "no events" answer?
    cohort_path=ROOT/'implementation_handoff/us_forward_discovery/cohort.json'
    cohort=json.loads(cohort_path.read_text())
    w=cohort['windows'][0]; cik=cohort['issuers']['ACN']
    url=f'https://data.sec.gov/submissions/CIK{cik:010d}.json'
    cache=tmp/'cache'; key=digest(url.encode()); base=cache/key[:2]/key;base.parent.mkdir(parents=True)
    raw=json.dumps({'cik':cik,'filings':{'recent':{'form':['8-K'],'filingDate':['2026-10-01']}}}).encode()
    base.with_suffix('.body').write_bytes(raw)
    write(base.with_suffix('.json'),{'url':url,'http_status':200,'sha256':digest(raw),'fetched_at':'2026-10-02T00:00:00Z'})
    answer={'window':w['id'],'ticker':'ACN','reviewer':actor,'scope':'SEC current reports','gaps':[],'events':[],
            'expected_version':0,'inventory':[{'url':url,'sha256':digest(raw)}]}
    ref=tmp/'reference.sqlite'; ap=write(tmp/'answer.json',answer)
    signed=cli('us-coverage','--db',ref,'sign','--answer',ap,'--cache',cache,ok=False)
    batch=tmp/'pending.sqlite'
    cli('us-batch','--db',batch,'init','--ticker','ACN','--start',w['start'],'--end',w['end'])
    sc=cli('us-coverage','--db',ref,'score','--batch',batch)
    results['reference_and_unrun_batch']={'window':w,'snapshot':'2026-10-02','sign_exit':signed,'scored_windows':sc['scored'],
        'batch_work_slices_run':0,'scored_rows':[r for r in sc['windows'] if r['status']=='scored']}

    days=[]
    def discovery(fetcher,tickers,start,end,**kwargs):
        days.append([tickers[0],str(end)])
        return {'start':str(start),'end':str(end),'mode':'live','candidate_count':0,'securities':[{
                'ticker':tickers[0],'sec':{'status':'examined'},'ir':{},'candidates':[],'attempts':[],'documents_available':0}]}
    with patch('d2d.us_monitor.discover',side_effect=discovery):
        day=date(2026,11,4)
        tick(tmp/'watch',['AAPL','MSFT'],day,through=day,max_jobs=1)
        tick(tmp/'watch',['AAPL'],day,through=day,max_jobs=1)
    results['watchlist_shrink']={'second_requested_universe':['AAPL'],'processed_by_call':days}

    policy=tmp/'policy.sqlite'
    body=b'<html><body><article>'+b'The company announced a special distribution to shareholders. '*30+b'</article></body></html>'
    doc=tmp/'policy.html';doc.write_bytes(body)
    proposal={'id':'risk','market':'US','event_type':'CASH_DISTRIBUTION','host':'issuer.test','phrase':'special distribution',
              'example_sha256':'a'*64,'rationale':'acceptance','expected_version':0,'expires':'2099-01-01'}
    transition(policy,'propose',proposal)
    examples=[{'document':str(doc),'url':'https://'+host+'/release','sha256':digest(body),'content_type':'text/html','expect_review':label}
              for host,label in [('issuer.test',True),('other.test',False)]]
    decision={'id':'risk','expected_version':1,'reviewer':actor,'reason':'fixture only','validation':examples}
    active=transition(policy,'activate',decision)
    probe=SimpleNamespace(ok=True,source_type='ISSUER',url=examples[0]['url'],text=body.decode(),doc_id='test',sha256=digest(body))
    before=bool(matches(policy,[probe]))
    transition(policy,'retire',dict(decision,expected_version=2))
    results['policy']={'different_validation_hashes':len({x['sha256'] for x in examples}),'activation':active['state'],
                       'matched_before_retire':before,'matched_after_retire':bool(matches(policy,[probe]))}
    print(json.dumps(results,indent=2))
