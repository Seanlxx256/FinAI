"""Execute only ticker/interval runtime jobs; GT evaluation is a separate process."""
import concurrent.futures
import hashlib
import json
from pathlib import Path
import subprocess
import time
import sys
import argparse
import os
from datetime import datetime,timezone

ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--run-name',required=True)
parser.add_argument('--config',type=Path,default=ROOT/'config/ca-daily-small-v1',
                    help='Daily queue config directory (default: config/ca-daily-small-v1)')
parser.add_argument('--model-env',type=Path)
parser.add_argument('--print-plan',action='store_true',help='Show non-secret jobs/settings without network calls or creating a run')
args=parser.parse_args()
if not args.run_name or Path(args.run_name).name!=args.run_name:
    parser.error('--run-name must be a directory name within runs/')
OUT=ROOT/'runs'/args.run_name
CONFIG=args.config if args.config.is_absolute() else ROOT/args.config
JOBS=json.loads((CONFIG/'runtime-jobs.json').read_text(encoding='utf-8'))
SETTINGS=json.loads((CONFIG/'runtime-settings.json').read_text(encoding='utf-8'))
BUDGETS=SETTINGS['budgets_per_check']
if args.print_plan:
    print(json.dumps({'runtime_jobs':JOBS,'settings':SETTINGS},indent=2))
    raise SystemExit(0)
OUT.mkdir(exist_ok=False)
PY=sys.executable
os.environ['CA_EVIDENCE_MODEL_TRANSPORT']=SETTINGS['model_transport']
files=['tools/run_ca_workflow.py','tools/run_ca_blind_agent.py','d2d/ca_daily_runtime.py',
       'd2d/ca_search_core.py','d2d/ca_blind_router.py','d2d/ca_workflow.py','d2d/ca_official_policy.py',
       'd2d/ca_profiles.py','d2d/research_agent.py','d2d/research_tools.py','d2d/ca_runtime_reextract.py',
       'd2d/ca_source_reextract.py','d2d/ca_merger_context_reextract.py',
       'd2d/ca_exchange_notices.py','d2d/ca_prediction_repair.py']
manifest={'kind':'LIVE_DAILY_CONTINUOUS_SEARCH','started_at':datetime.now(timezone.utc).isoformat(),
          'selection':f'{len(JOBS)} source-reviewed lifecycle cases from the pre-registered daily queue; no holdout performance claim.',
          'queue_config':str(CONFIG.relative_to(ROOT)) if CONFIG.resolve().is_relative_to(ROOT.resolve()) else str(CONFIG),
          'runtime_jobs':JOBS,'runtime_inputs_contain_gt':False,'code_sha256':{f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in files},
          'model':SETTINGS['model_id'],'model_transport':SETTINGS['model_transport'],'budgets_per_check':BUDGETS,
          'workers':2}
(OUT/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')

def run(job):
    target=OUT/job['ticker'];target.mkdir()
    cmd=[PY,str(ROOT/'tools/run_ca_workflow.py'),'daily','--ticker',job['ticker'],'--start',job['start'],'--end',job['end'],
         '--policy',str(CONFIG/'policy.json'),'--live','--model','required','--model-env',str(args.model_env or ROOT/'.env.ca-evidence'),
         '--max-model-calls',str(BUDGETS['model_calls']),'--max-model-tokens',str(BUDGETS['model_tokens']),'--max-research-actions',str(BUDGETS['research_actions']),'--max-research-plans',str(BUDGETS['research_plans']),'--max-research-seconds',str(BUDGETS['research_seconds']),
         '--max-requests',str(BUDGETS['requests']),'--out',str(target)]
    t=time.time()
    try:
        p=subprocess.run(cmd,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8',errors='replace',timeout=1800)
        (target/'process.log').write_text(p.stdout,encoding='utf-8')
        status='COMPLETED' if p.returncode==0 else 'FAILED'
        error=p.stdout[-1400:] if p.returncode else ''
    except subprocess.TimeoutExpired as e:
        status='TIMEOUT';error='1800-second process limit'
        output=e.stdout or b''
        if isinstance(output,bytes):output=output.decode('utf-8','replace')
        (target/'process.log').write_text(output,encoding='utf-8')
    result={**job,'status':status,'error':error,'seconds':round(time.time()-t,2),'out':str(target)}
    (target/'execution.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    return result

results=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    futures=[pool.submit(run,j) for j in JOBS]
    for f in concurrent.futures.as_completed(futures):
        result=f.result();results.append(result)
        with (OUT/'progress.jsonl').open('a',encoding='utf-8') as out:out.write(json.dumps(result)+'\n')
        print(json.dumps(result),flush=True)
(OUT/'execution-summary.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
