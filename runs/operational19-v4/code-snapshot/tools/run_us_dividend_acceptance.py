"""Capture a frozen six-stock cohort and grade only after the predictions are sealed."""
import argparse
from collections import Counter
import getpass
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp

from audit_research_run import audit
from grade_independent_discovery import read_sealed
from score_research_outcomes import score_negative_documents
from d2d.ai.config import configure
from d2d.ai.shared_client import WEB_SEARCH_RESERVATION
from d2d.disclosure_evidence import currency_codes
from d2d.research_resolution import term_equal
from d2d.snapshots import url_base
from d2d.us_review import _read_snapshot

ROOT = Path(__file__).resolve().parents[1]
COHORT = ROOT/'data/watchlists/us-dividend-acceptance-01'
REFERENCES = ROOT/'reports/us-dividend-acceptance-01'
ANCHORS = ('amount','record_date','pay_date')
MODEL_KEY = 'CA_EVIDENCE_MODEL_API_KEY'


def load_protocol():
    registration = json.loads((REFERENCES/'registration.json').read_text())
    for name, expected in registration['files'].items():
        if hashlib.sha256((COHORT/name).read_bytes()).hexdigest()!=expected:
            raise ValueError(f'changed cohort input: {name}')
    return json.loads((COHORT/'protocol.json').read_text()),(COHORT/'universe.txt').read_text().split()


def official_fields(event):
    if set(event.get('issues',()))-{'component_needs_review'}:
        return {}
    fields = {k:v['value'] for k,v in event['fields'].items()
              if k in (*ANCHORS,'ex_date') or k=='currency' and currency_codes(v.get('quote',''))=={v['value']}}
    if proof := event.get('currency_corroboration'):
        fields['currency'] = proof['value']
    if event.get('component_evidence') or event.get('component_corroboration'):
        fields['component'] = event['component']
    for name in ('currency','component'):
        evidence = event.get('official_registry_terms',{}).get(name,{})
        if evidence.get('status')=='supported' and len(evidence['values'])==1 and (
                name not in fields or fields[name]==evidence['values'][0]):
            fields[name] = evidence['values'][0]
    return fields


def score_positive(ref, case, installments, raw_documents=()):
    expected = ref['fields']
    documents = [d for d in case['documents'] if d['publication_date']==ref['published'] and
                 not set(d.get('issues',())) & {'missing_or_changed_evidence','unmatched_document_identity'}]
    known_url = bool(set(raw_documents).intersection(ref['urls'])) or any(d['url'] in ref['urls'] for d in documents)
    aligned = []
    for d in documents:
        for event in d['rule_events']+d['model_events']:
            fields = official_fields(event)
            agreeing = sum(term_equal(k,expected[k],fields.get(k)) for k in ANCHORS)
            same_amount = term_equal('amount',expected['amount'],fields.get('amount'))
            # A single row supplies all scored terms. Shared dates alone
            # cannot separate installments or confirm an alternate URL.
            if (agreeing>=2 and (same_amount or installments==1 and d['url'] in ref['urls'])):
                aligned.append((fields,d))
    event_detected = any(all(term_equal(k,expected[k],values.get(k)) for k in ANCHORS) for values,_ in aligned)
    if aligned:
        fields, doc = max(aligned,key=lambda item:sum(term_equal(k,value,item[0].get(k)) for k,value in expected.items()))
    else:
        fields, doc = {},None
    scores = {k:'missing' if k not in fields else 'matched' if term_equal(k,value,fields[k]) else 'incorrect'
              for k,value in expected.items()}
    for k, value in expected.items():
        if any(k in candidate and not term_equal(k,value,candidate[k]) for candidate,_ in aligned):
            scores[k]='incorrect'
    return dict(id=ref['id'],ticker=ref['ticker'],publication=ref['published'],discovered=known_url or event_detected,
                event_detected=event_detected,reference_url_captured=known_url,
                source=(doc['url'] if doc else None),field_scores=scores,expected=expected,observed=fields)


def captured_reference_urls(run, manifest, eligible):
    """Require an actual, usable snapshot. A search hit and a 200 shell both fail."""
    attempted = {a['url'] for a in manifest['attempts'] if a['outcome'] in ('OK','CACHED')}
    result = set()
    cache = run/'snapshots'
    for url in attempted & eligible:
        try:
            metadata = json.loads(url_base(cache,url).with_suffix('.json').read_bytes())
            _read_snapshot({'url':url,'sha256':metadata['sha256']},cache)
        except (OSError,ValueError,KeyError,TypeError):
            continue
        result.add(url)
    return result


def grade(run, ledger, protocol, tickers):
    evidence = audit(run,ledger)
    frozen = read_sealed(run/'predictions.json',evidence['predictions_sha256'])
    actual = read_sealed(run/'protocol.json',evidence['protocol_sha256'])
    if actual['window']!=protocol['window'] or actual['tickers']!=tickers or actual['query']!=protocol['query']:
        raise ValueError('capture does not match the frozen cohort and query')
    caps = protocol['acquisition']
    groups = {'limits':('max_filings','max_docs','max_ir_pages','max_ir_links','max_archive_pages'),
              'research_limits':('max_actions','max_plans','max_seconds')}
    model_caps = {'model_calls_cap':'max_model_calls','model_token_cap':'max_model_tokens',
                  'planner_calls_cap':'planner_max_calls','planner_tokens_cap':'planner_max_tokens'}
    if (actual['research_rounds']!=caps['research_rounds'] or any(
            actual[group][key]!=caps['max_research_'+key[4:] if group=='research_limits' else key]
            for group, keys in groups.items() for key in keys)
            or any(actual.get(key)!=caps[protocol_key] for key,protocol_key in model_caps.items())):
        raise ValueError('capture budgets differ from the frozen protocol')
    cases = {c['ticker']:c for c in read_sealed(run/'case-results.json',frozen['case_results_sha256'])}
    ref_sha = (REFERENCES/'reference.sha256').read_text().strip()
    ref = read_sealed(REFERENCES/'reference.json',ref_sha)
    negative_path = REFERENCES/'negative-documents.json'
    negative_sha = negative_path.with_suffix('.sha256').read_text().strip()
    read_sealed(negative_path,negative_sha)
    negatives = score_negative_documents(run,negative_path)
    if negatives['reference_sha256']!=negative_sha:
        raise ValueError('negative reference changed during evaluation')
    counts = Counter((r['ticker'],r['published']) for r in ref['positives'])
    manifests = {item['ticker']:read_sealed(run/'issuers'/f"{item['ticker']}.json",item['evidence_log_sha256'])['securities'][0]
                 for item in frozen['rows']}
    captured = {t:captured_reference_urls(run,manifests[t],{url for r in ref['positives'] if r['ticker']==t for url in r['urls']})
                for t in tickers}
    positive = [score_positive(r,cases[r['ticker']],counts[r['ticker'],r['published']],captured[r['ticker']])
                for r in ref['positives']]
    terms = Counter(v for row in positive for v in row['field_scores'].values())
    publications = {(p['ticker'],p['publication']) for p in positive}
    reached = {(p['ticker'],p['publication']) for p in positive if p['discovered']}
    discovery = len(reached)/len(publications)
    event_recall = sum(p['event_detected'] for p in positive)/len(positive)
    recall = terms['matched']/terms.total()
    no_event_windows = []
    for negative in ref['negative_windows']:
        case = cases[negative['ticker']]
        proposed = any(e.get('fields') for d in case['documents'] for e in d['rule_events']+d['model_events'])
        no_event_windows.append({**negative,'status':'proposed_event' if proposed else 'no_candidate_event',
                                 'scope_complete':case['scope_complete'],'case_state':case['state']})
    limits = protocol['gates']
    gates = {
        'publication_discovery': discovery>=limits['minimum_reference_discovery_rate'],
        'event_discovery': event_recall>=limits['minimum_reference_discovery_rate'],
        'field_recall': recall>=limits['minimum_expected_field_recall'],
        'anchored_field_errors': terms['incorrect']<=limits['maximum_incorrect_anchored_fields'],
        'negative_documents': negatives['wrong_event_emitted']<=limits['maximum_false_positive_negative_documents']
          and (limits['allow_unexamined_negative_documents'] or negatives['evaluated']==len(negatives['rows'])),
        'negative_windows': all(not (r['status']=='proposed_event') and r['scope_complete'] for r in no_event_windows),
        'separate_publication_authority': evidence['official_verdicts_issued']==0,
        'independent_reference_review': not limits['require_independent_reference_review_for_pass']
          or ref['review_status']=='independently_reviewed',
        'openai_usage_receipts': actual['expected_model']==protocol['model']
          and evidence['usage']['provider_calls']>0 and evidence['flow'].get('openai_web_search_calls',0)>0,
    }
    return dict(status='passed' if all(gates.values()) else 'not_passed',gates=gates,
                reference_sha256=ref_sha,reference_status=ref['review_status'],
                discovery_rate=discovery,reference_events_recall=event_recall,
                expected_field_recall=recall,field_counts=dict(terms),
                production_verdict_accuracy=None,positives=positive,negative_documents=negatives,
                negative_windows=no_event_windows,audit=evidence,
                source_readiness={t:{'sec':manifests[t]['sec'].get('status'),'issuer':manifests[t]['ir'].get('status')}
                                  for t in tickers})


def capture(mode, protocol, tickers):
    env = os.environ.copy()
    flags = ['--model','off','--research-policy','rules','--web-search','off']
    if mode=='openai':
        required_search_tokens=WEB_SEARCH_RESERVATION*len(tickers)
        configured_tokens=protocol['acquisition'].get('planner_max_tokens',required_search_tokens)
        if configured_tokens<required_search_tokens:
            raise ValueError(f'This frozen budget cannot reserve one search per ticker. Use an explicit '
                             f'--web-search-budget with at least {required_search_tokens} tokens for a new run.')
        if not env.get(MODEL_KEY,'').strip() and sys.stdin.isatty():
            env[MODEL_KEY]=getpass.getpass('OpenAI API key: ').strip()
        if not env.get(MODEL_KEY,'').strip():
            raise ValueError('OpenAI API key is required. No paid request was started.')
        env.update(CA_EVIDENCE_MODEL_ID=protocol['model'],
                   CA_EVIDENCE_MODEL_ENDPOINT='https://api.openai.com/v1/chat/completions',
                   CA_EVIDENCE_MODEL_PROFILE='completion_tokens',
                   CA_EVIDENCE_MODEL_TRANSPORT='macos_curl' if sys.platform=='darwin' else 'python',
                   CA_EVIDENCE_MODEL_PRICES=str(ROOT/'data/model-prices.json'))
        env.pop('BRAVE_SEARCH_API_KEY',None)
        flags=['--model','required','--research-policy','agent','--web-search','openai',
               '--expected-model',protocol['model']]
    base = ROOT/'runs/model-local'
    base.mkdir(parents=True,exist_ok=True)
    folder = Path(mkdtemp(prefix=f'us-dividend-acceptance-{mode}.',dir=base))
    protocol_bytes=(json.dumps(protocol,indent=2)+'\n').encode()
    (folder/'acceptance-protocol.json').write_bytes(protocol_bytes)
    (folder/'acceptance-protocol.sha256').write_text(hashlib.sha256(protocol_bytes).hexdigest()+'\n')
    ledger = folder/'llm-usage.sqlite'
    env['CA_EVIDENCE_MODEL_USAGE_DB']=str(ledger)
    if mode=='openai':
        # The loader only accepts a private regular file. An empty one keeps
        # this run on the terminal environment and contains no credentials.
        config = folder/'model.env'
        config.touch(mode=0o600,exist_ok=False)
        flags.extend(('--model-env',str(config)))
    run = folder/'capture'
    start,end = protocol['window']
    cmd=[sys.executable,str(ROOT/'tools/run_independent_discovery.py'),'--start',start,'--end',end,
         '--query',protocol['query'],'--out',str(run),'--progress',*flags]
    for ticker in tickers:
        cmd.extend(('--ticker',ticker))
    for key,value in protocol['acquisition'].items():
        cmd.extend(('--'+key.replace('_','-'),str(value)))
    print(f'Log: {folder/"run.log"}',flush=True)
    with (folder/'run.log').open('x') as log:
        if mode=='openai':
            client, status = configure(config,environ=env)
            print(json.dumps({'stage':'model_configuration',**status}),file=log,flush=True)
            if client is None:
                raise ValueError(f'Model configuration {status["configuration"]}. See {log.name}')
        subprocess.run(cmd,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
    return run,ledger


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes=parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--openai',action='store_true')
    modes.add_argument('--rules',action='store_true')
    modes.add_argument('--grade-run',type=Path,help='grade a capture sealed under the frozen protocol')
    parser.add_argument('--web-search-budget',type=int,
                        help='explicit research token budget for a new OpenAI run, retaining the original document-review allowance')
    args=parser.parse_args()
    os.umask(0o077)
    protocol,tickers=load_protocol()
    try:
        if args.web_search_budget is not None:
            if not args.openai or args.web_search_budget<WEB_SEARCH_RESERVATION*len(tickers):
                raise ValueError('OpenAI research budget must cover one reserved search per ticker')
            caps=protocol['acquisition']
            caps['max_model_tokens']+=args.web_search_budget-caps['planner_max_tokens']
            caps['planner_max_tokens']=args.web_search_budget
        if args.grade_run:
            run=args.grade_run.resolve()
            ledger=run.parent/'llm-usage.sqlite'
            registered=run.parent/'acceptance-protocol.json'
            if registered.exists():
                saved=read_sealed(registered,registered.with_suffix('.sha256').read_text().strip())
                frozen_caps=protocol['acquisition']
                revised_caps=saved['acquisition']
                revised=dict(frozen_caps,planner_max_tokens=revised_caps['planner_max_tokens'],
                             max_model_tokens=frozen_caps['max_model_tokens']+revised_caps['planner_max_tokens']
                             -frozen_caps['planner_max_tokens'])
                if saved!={**protocol,'acquisition':revised}:
                    raise ValueError('saved acceptance protocol differs from the frozen scope')
                protocol=saved
        else:
            run,ledger=capture('openai' if args.openai else 'rules',protocol,tickers)
    except subprocess.CalledProcessError as exc:
        run_dir = Path(exc.cmd[exc.cmd.index('--out')+1]).parent
        parser.exit(2,f'Capture stopped with exit code {exc.returncode}. See {run_dir/"run.log"}\n')
    except ValueError as exc:
        parser.exit(2,f'{exc}\n')
    result=grade(run,ledger,protocol,tickers)
    out=run.parent/'acceptance.json'
    with out.open('x') as stream:
        json.dump(result,stream,indent=2)
    print(out)
    return 0 if result['status']=='passed' else 1


if __name__=='__main__':
    sys.exit(main())
