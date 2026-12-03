"""Run twelve historical vendor claims through the operational entry point in replay mode."""
import json,subprocess,sys
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
from d2d.publication import read_current
from d2d.batch_audit import digest
from d2d.sources.vendor import SITE
from d2d.decision_assurance import freeze,score
from d2d.delivery import deliver
from d2d.snapshots import url_base
name=sys.argv[1] if len(sys.argv)>1 else 'claim-replay-final'
if Path(name).name!=name or name in ('.','..'): raise ValueError('supply one experiment name')
root=Path('runs/model-local/us-hour-20261203')/name; root.mkdir(parents=True,exist_ok=True)
out=Path(__file__).resolve().parent/name;out.mkdir(exist_ok=False)
j=root/'decisions.sqlite';rows=[]
registry=json.loads(Path('data/issuers.json').read_bytes())
for ticker in ['AAPL','CVX','JPM','HD','MAIN','PG','KO','O','MSFT','MCD','JNJ','V']:
 url=SITE.format(ticker=ticker.lower());p=url_base('data/snapshots',url).with_suffix('.json')
 result=subprocess.run([sys.executable,'cli.py','run','--ticker',ticker,'--as-of','2026-12-02','--mode','replay','--decisions-db',str(j)],capture_output=True,text=True,timeout=60)
 (root/(ticker+'.log')).write_text(result.stdout+result.stderr)
 if result.returncode:rows.append({'ticker':ticker,'error':result.stderr.splitlines()[-1]});continue
 if result.stdout.startswith('no claim:'): rows.append({'ticker':ticker,'status':'no_claim','reason':result.stdout[:450]});continue
 row=json.JSONDecoder().raw_decode(result.stdout)[0];current=read_current(j,row['claim_key'])
 rows.append({'ticker':ticker,'vendor_url':url,'vendor_sha256':json.loads(p.read_bytes())['sha256'] if p.exists() else None,'claim_key':row['claim_key'],'revision':row['revision'],'status':row['status'],'evidence_count':len(current.get('evidence',[])),'rule_status':current.get('shadow_audit',{}).get('production_status'),'sample':(current.get('shadow_audit') or {}).get('success_sample'),'ticket_count':len(row['escalation_ids'])})
if j.is_file():
 scope=freeze(j,registry,identity_cache=ROOT/"data"/"snapshots");private=root/'blind-claims.json';private.write_text(json.dumps(scope,indent=2)+'\n')
 (out/'blind-index.json').write_text(json.dumps({'registered':len(scope['cases']),'scope_sha256':digest(scope),'local_scope':str(private)},indent=2)+'\n')
 measurement=score(j,root/'independent-reference.sqlite',scope)
 (out/'claim-score.json').write_text(json.dumps(measurement,indent=2)+'\n')
 hand=deliver(j,root/'local-consumer.sqlite','us-cash-pilot')
 again=deliver(j,root/'local-consumer.sqlite','us-cash-pilot')
else:hand=again={}
data={'mode':'as-of replay of public vendor snapshots and official source bytes','network_requests':0,'real_model_calls':0,'date':'2026-12-02','rows':rows,'counts':dict(Counter(r.get('status','error') for r in rows)),'delivery':hand,'repeat_delivery':again}
(out/'results.json').write_text(json.dumps(data,indent=2)+'\n');print(data['counts'])
