"""Replay both registered US November windows from the official snapshot cache hierarchy."""
import sys,json,hashlib,sqlite3
from contextlib import closing
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from d2d import us_batch, forward_coverage
from collections import Counter
name=sys.argv[1] if len(sys.argv)>1 else "final-windows"
if Path(name).name!=name or name in (".",".."):raise ValueError("use a new experiment name")
p=Path('runs/module-acceptance/us-hour-20261203');out=p/name;out.mkdir(parents=True,exist_ok=False)
work=Path('runs/model-local/us-hour-20261203')/name;work.mkdir(parents=True,exist_ok=False)
pack=Path('runs/module-acceptance/forward-refill'); cohort=Path('implementation_handoff/us_forward_discovery/cohort.json')
reg=json.loads((pack/'followup/issuer-registry.json').read_bytes())
reg['GILD']['ir_home']='https://investors.gilead.com/news/default.aspx'
(out/'issuer-registry.json').write_text(json.dumps(reg,indent=2)+'\n'); scope=json.loads(cohort.read_bytes())
dbs=[];runs=[];caches=[p/'verified-source-capture/snapshots',pack/'snapshots',Path('data/snapshots')]
caches[:0]=list(map(Path,sys.argv[2:])) if len(sys.argv)>2 else [p/"additional-refill/snapshots",p/"audited-refill/snapshots"]
for w in scope['windows']:
 db=work/(w['id']+'.sqlite');dbs.append(db)
 us_batch.initialize(db,list(scope['issuers']),w['start'],w['end'],caches,cohort=cohort,issuer_registry=out/'issuer-registry.json')
 while True:
  r=us_batch.run(db,max_jobs=80)
  if r['stop_reason']=='idle':break
  if r['stop_reason'] not in ('time_limit','job_limit'):raise ValueError(r['stop_reason'])
 archived=out/(w['id']+'.sqlite')
 with closing(sqlite3.connect(db)) as source, closing(sqlite3.connect(archived)) as target:
  source.backup(target)
 x=us_batch.report(archived)
 if x['audit']['status'] != 'verified':raise ValueError('archived ledger did not verify')
 runs.append({'window':w,'audit':{k:v for k,v in x['audit'].items() if k!='entries'},'real_model_calls':x['real_model_calls'],'summary':x['summary'],'db':str(archived),'implementation_sha256':x['config']['implementation_sha256'],'windows':[{'ticker':z['ticker'],'sec_status':z.get('sec',{}).get('status'),'ir':z.get('ir',{}),'gaps':z.get('coverage_gaps',[]),'candidates':z['candidate_links']} for z in x['coverage']],'documents':[{k:v for k,v in d.items() if k in ('digest','links','status')} for d in x['documents']]})
 print(w['id'],len(x['documents']),flush=True)
scores=forward_coverage.score('runs/us-monitor/reference.sqlite',scope,hashlib.sha256(cohort.read_bytes()).hexdigest(),dbs)
(out/'coverage.json').write_text(json.dumps(scores,indent=2)+'\n')
(out/'batches.json').write_text(json.dumps(runs,indent=2)+'\n')
print(scores['status_counts'],scores['end_to_end'])
