"""Check one OpenAI web search, then compare two isolated US dividend research versions."""
import argparse
from datetime import date, datetime, timezone
import fcntl
import getpass
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

from audit_research_run import audit
from grade_independent_discovery import read_sealed
from score_research_outcomes import score, score_negative_documents
from d2d.ai.config import configure
from d2d.ai.usage import report
from d2d.disclosure_search import execute_openai_web, web_option

ROOT = Path(__file__).resolve().parents[1]
COHORT = ROOT / 'data/watchlists/us-dividend-origin-holdout'
REFERENCE = ROOT / 'reports/us-dividend-origin-holdout/reference.json'
NEGATIVE = REFERENCE.with_name('negative-documents.json')
SOURCE_PATHS = ('cli.py', 'd2d', 'tools/run_independent_discovery.py',
                'data/security_master', 'data/model-prices.json')
MODEL_KEY = 'CA_EVIDENCE_MODEL_API_KEY'
BASELINE_PATCH = ROOT / 'tools/us_dividend_openai_baseline.patch'
COMMON_SEARCH_FILES = ('d2d/ai/client.py','d2d/ai/usage.py','d2d/disclosure_search.py')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    from d2d.snapshots import atomic_write
    atomic_write(path, (json.dumps(value, ensure_ascii=False, indent=2)+'\n').encode())


def export_sources(path, revision):
    path.mkdir()
    if revision:
        archive = subprocess.check_output(['git','archive',revision,*SOURCE_PATHS], cwd=ROOT)
        from io import BytesIO
        with tarfile.open(fileobj=BytesIO(archive)) as stream:
            stream.extractall(path, filter='data')
    else:
        for name in SOURCE_PATHS:
            source = ROOT/name
            target = path/name
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source,target,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
            else:
                shutil.copyfile(source,target)


def backport_openai_search(baseline, challenger):
    # Stop Git discovery above the exported directory so the patch never
    # targets the parent project's working tree.
    env = {**os.environ, 'GIT_CEILING_DIRECTORIES':str(baseline.parent)}
    env.pop('GIT_DIR',None)
    env.pop('GIT_WORK_TREE',None)
    for flags in (['--check'], []):
        subprocess.run(['git','apply','--unidiff-zero',*flags,str(BASELINE_PATCH)],
                       cwd=baseline,env=env,check=True)
    for path in COMMON_SEARCH_FILES:
        shutil.copyfile(challenger/path,baseline/path)


def smoke(folder, plan, env):
    checked = folder/'smoke.json'
    if checked.is_file():
        result = read_sealed(checked,(folder/'smoke.sha256').read_text().strip())
        if result['passed']:
            return True
    ledger = folder/'smoke-llm-usage.sqlite'
    client, config = configure(environ={**env,'CA_EVIDENCE_MODEL_USAGE_DB':str(ledger)})
    if client is None:
        with (folder/'smoke.log').open('a') as log:
            print(json.dumps(config),file=log)
        return False
    ticker = plan['smoke_ticker']
    start,end = map(date.fromisoformat,plan['window'])
    spec = web_option(ticker,start,end,'Microsoft quarterly cash dividend official announcement',openai=True)
    homes = {'news.microsoft.com':'https://news.microsoft.com/',
             'www.microsoft.com':'https://www.microsoft.com/',
             'www.sec.gov':'https://www.sec.gov/'}
    result = execute_openai_web(spec,homes,client.web_search_client(),ticker,'openai-holdout-smoke',start,end,45)
    event_id = result.get('usage_event_id')
    receipts = report(ledger,group='events',event_id=event_id)['rows'] if event_id else []
    [receipt] = receipts if len(receipts)==1 else [None]
    passed = bool(any('search_rank' in item for item in result['options']) and result['web_search_calls'] and receipt
                  and receipt['state']=='succeeded' and receipt['basis']=='reported'
                  and receipt['requested_model']==plan['model'] and receipt['task']=='research-web-search'
                  and receipt['provider']=='api.openai.com' and receipt['tickers']==[ticker]
                  and receipt['web_search_calls']==result['web_search_calls'] and receipt['estimated_cost_usd'] is not None
                  and (receipt['returned_model']==plan['model'] or
                       (receipt['returned_model'] or '').startswith(plan['model']+'-')))
    record = dict(passed=passed,ticker=ticker,configuration=config,observation=result,usage=receipt)
    with (folder/'smoke.log').open('a') as log:
        print(json.dumps(record,ensure_ascii=False),file=log)
    write(checked,record)
    (folder/'smoke.sha256').write_text(digest(checked)+'\n')
    return passed


def command(source, output, cohort, plan):
    start,end = plan['window']
    command_line = [sys.executable, str(source/'tools/run_independent_discovery.py'),
                    '--symbols',str(cohort/'universe.txt'),'--start',start,'--end',end,
                    '--query','latest-known','--out',str(output),'--progress',
                    '--research-policy','agent','--model','required','--expected-model',plan['model']]
    flags = ('web_search','search_index','research_rounds','max_research_actions','max_research_plans',
             'max_research_seconds','max_model_calls','max_model_tokens','planner_max_calls',
             'planner_max_tokens','max_filings','max_docs','max_ir_pages','max_ir_links','max_archive_pages')
    for key in flags:
        command_line.extend(['--'+key.replace('_','-'),str(plan[key])])
    if (output/'protocol.json').is_file():
        command_line.append('--resume')
    return command_line


def run_arm(folder, arm, plan, env):
    output = folder/arm
    ledger = folder/f'{arm}-llm-usage.sqlite'
    if not (output/'predictions.sha256').is_file():
        source = folder/'versions'/arm
        with (folder/f'{arm}.log').open('a') as log:
            subprocess.run(command(source,output,folder/'cohort',plan),cwd=source,
                           env={**env,'CA_EVIDENCE_MODEL_USAGE_DB':str(ledger)},
                           stdout=log,stderr=subprocess.STDOUT,check=True)
    result = audit(output,ledger)
    protocol = read_sealed(output/'protocol.json',result['protocol_sha256'])
    settings = dict(window=plan['window'], policy='agent', tickers=(folder/'cohort/universe.txt').read_text().split(),
                    limits={key:plan[key] for key in ('max_filings','max_docs','max_ir_pages','max_ir_links','max_archive_pages')},
                    research_limits={key:plan['max_research_'+key.removeprefix('max_')]
                                     for key in ('max_actions','max_plans','max_seconds')},
                    search_index=plan['search_index'], web_search=plan['web_search'], live_model_id=plan['model'],
                    model_calls_cap=plan['max_model_calls'],model_token_cap=plan['max_model_tokens'],
                    planner_calls_cap=plan['planner_max_calls'],planner_tokens_cap=plan['planner_max_tokens'],
                    research_rounds=plan['research_rounds'])
    settings['research_policy'] = settings.pop('policy')
    if any(protocol.get(key)!=value for key,value in settings.items()):
        raise ValueError(f'{arm} does not match the registered budget or scope')
    write(folder/f'{arm}-audit.json',result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument('--plan',action='store_true')
    choice.add_argument('--smoke-only',action='store_true')
    choice.add_argument('--resume',type=Path)
    args = parser.parse_args()
    cohort_plan = json.loads((COHORT/'protocol.json').read_text())
    signature = {p.name:digest(p) for p in (COHORT/'protocol.json',COHORT/'universe.txt')}
    if args.plan:
        print(json.dumps(dict(cohort=(COHORT/'universe.txt').read_text().split(),hashes=signature,
                              **cohort_plan),indent=2))
        return
    reference_hashes = {path.name:path.with_suffix('.sha256').read_text().strip()
                        for path in (REFERENCE,NEGATIVE)}
    registration = dict(cohort=signature, reference=reference_hashes, baseline_patch=digest(BASELINE_PATCH))
    env = os.environ.copy()
    env.pop('BRAVE_SEARCH_API_KEY',None)
    if not env.get(MODEL_KEY,'').strip() and sys.stdin.isatty():
        env[MODEL_KEY] = getpass.getpass('OpenAI API key: ').strip()
    if not env.get(MODEL_KEY,'').strip():
        parser.exit(2,'OpenAI API key is required. No paid request was started.\n')
    env.update(CA_EVIDENCE_MODEL_ID=cohort_plan['model'],
               CA_EVIDENCE_MODEL_ENDPOINT='https://api.openai.com/v1/chat/completions',
               CA_EVIDENCE_MODEL_PROFILE='completion_tokens',
               CA_EVIDENCE_MODEL_TRANSPORT='macos_curl' if sys.platform=='darwin' else 'python',
               CA_EVIDENCE_MODEL_PRICES=str(ROOT/'data/model-prices.json'))
    os.umask(0o077)
    folder = args.resume.resolve() if args.resume else (ROOT/'runs/model-local'/
        ('us-origin-holdout-openai-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')))
    if not args.resume:
        (folder/'versions').mkdir(parents=True)
        shutil.copytree(COHORT,folder/'cohort')
        export_sources(folder/'versions/baseline',cohort_plan['baseline_commit'])
        export_sources(folder/'versions/challenger',None)
        backport_openai_search(folder/'versions/baseline',folder/'versions/challenger')
        write(folder/'registration.json',registration)
    if (json.loads((folder/'registration.json').read_text()) != registration
            or any(digest(folder/'cohort'/name)!=sha for name,sha in signature.items())):
        parser.exit(2,'Registered inputs changed; use a fresh comparison.\n')
    with (folder/'comparison.lock').open('a') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            parser.exit(2,f'Comparison is already running in {folder}.\n')
        evaluate(folder,cohort_plan,env,reference_hashes,registration,parser,args.smoke_only)


def evaluate(folder,cohort_plan,env,reference_hashes,registration,parser,smoke_only):
    print(f'Run directory: {folder}',flush=True)
    print(f'Testing {cohort_plan["smoke_ticker"]} OpenAI web search. Log: {folder/"smoke.log"}',flush=True)
    if not smoke(folder,cohort_plan,env):
        parser.exit(1,f'OpenAI web search did not pass. Compare runs were not started. See {folder/"smoke.log"}\n')
    print('OpenAI web search passed.',flush=True)
    if smoke_only:
        return
    arms = ('baseline','challenger')
    audits = {}
    for arm in arms:
        print(f'Running {arm}. Log: {folder/(arm+".log")}',flush=True)
        try:
            audits[arm] = run_arm(folder,arm,cohort_plan,env)
        except subprocess.CalledProcessError as exc:
            parser.exit(exc.returncode if exc.returncode>0 else 1,
                        f'{arm} stopped. See {folder/(arm+".log")}\n')
    # The reference is first opened after both predictions and evidence audits seal.
    reference_sha = reference_hashes[REFERENCE.name]
    read_sealed(REFERENCE,reference_sha)
    negative_sha = reference_hashes[NEGATIVE.name]
    read_sealed(NEGATIVE,negative_sha)
    scores = {arm:score(folder/arm,REFERENCE) for arm in arms}
    negatives = {arm:score_negative_documents(folder/arm,NEGATIVE) for arm in arms}
    if any(outcome['reference_sha256']!=reference_sha for outcome in scores.values()):
        raise ValueError('reference changed during scoring')
    if any(outcome['reference_sha256']!=negative_sha for outcome in negatives.values()):
        raise ValueError('negative reference changed during scoring')
    write(folder/'comparison.json',dict(registration=registration,reference_sha256=reference_sha,
                                      scores=scores,negative_documents=negatives,audits=audits))
    print(folder/'comparison.json')


if __name__ == '__main__':
    main()
