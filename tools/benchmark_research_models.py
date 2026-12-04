"""Compare two explicitly selected providers on the sealed US dividend development material."""
import argparse
from collections import Counter
import hashlib
import json
import time
from types import SimpleNamespace
from pathlib import Path
from urllib.parse import urlsplit

from run_independent_discovery import ROOT, save
from audit_research_run import costs
from compare_research_paths import run as compare_paths
from grade_independent_discovery import read_sealed
from score_research_outcomes import matches
from d2d.ai.config import configure
from d2d.ai.local_client import LocalResearchClient
from d2d.ai.references import build_reference_prompt
from d2d.ai.chunks import select_chunks
from d2d.ai.shared_client import SharedClient
from d2d.ai.usage import scope
from d2d.batch_audit import digest
from d2d.implementation import fingerprint
from d2d.model import SourceDocument, SourceType
from d2d.research_resolution import grounded_rows
from d2d.us_batch import _live_model, _read_snapshot

RUNS = ROOT / 'runs/model-local'
DOCUMENTS = RUNS / 'research50-ticker-replay'
BASELINE = RUNS / 'research50-base'
CORPUS = RUNS / 'research50-paired-corpus'
REFERENCE = ROOT / 'reports/jglo-us-46/latest-2026-12-03/issuer-observations.json'

def read_documents(root, model, capture=DOCUMENTS, reference=REFERENCE):
    started = time.monotonic()
    seal = (capture/'predictions.sha256').read_text().strip()
    predictions = read_sealed(capture/'predictions.json', seal)
    policy = read_sealed(capture/'protocol.json', predictions['protocol_sha256'])
    rows = [r for r in predictions['rows'] if r['candidates']]
    count = sum(len(r['candidates']) for r in rows)
    if not 1 <= count <= 8 or (capture == DOCUMENTS and count != 8):
        raise ValueError('the reading benchmark requires one to eight sealed official candidates')
    worker = SharedClient(root/'reading.sqlite', model, 8, 48_000)
    cases = []
    counts = Counter()
    for row in rows:
        ticker = row['ticker']
        documents = []
        for c in row['candidates']:
            sha, url, day = c['sha256'], c['url'], c['publication_date']
            if c['source_type'] not in ('ISSUER','REGULATOR','EXCHANGE'):
                raise ValueError('the benchmark accepts only official candidate documents')
            parsed = _read_snapshot({'url': url, 'sha256': sha}, capture/'snapshots')
            doc = SourceDocument(sha,url,SourceType(c['source_type']),'',200,True,
                                 sha256=sha,text=parsed['text'],published_at=day)
            chunks = select_chunks(doc.text,doc.doc_id)
            system,user,sources,omitted = build_reference_prompt(doc,chunks,parsed['tables'])
            bundle = dict(system=system,user=user,sources=list(sources.values()))
            with scope(task='benchmark-document-reading',task_id=root.name,tickers=[ticker],document_id=sha):
                try:
                    result = _live_model(bundle,worker,40)
                except OSError as exc:
                    result = {'provider_failure':str(exc)}
            returned = result.get('model_id')
            if returned and returned != model.model_id and not returned.startswith(model.model_id+'-'):
                raise ValueError('provider returned a different model')
            events = grounded_rows(result.get('events',[]),doc.text) if result.get('schema_ok') else []
            counts['schema_accepted_documents'] += bool(result.get('schema_ok') and not result.get('errors'))
            counts['documents_with_grounded_event'] += any(e['fields'] and not e['issues'] for e in events)
            counts['fully_grounded_events'] += sum(
                not e['issues'] and {'amount','currency','record_date','pay_date'}<=e['fields'].keys() for e in events)
            documents.append(dict(url=url,sha256=sha,publication_date=day,model_events=events,rule_events=[],
                                  prompt_sha256=digest([system,user]),references=len(sources),omitted_rows=omitted,
                                  reply={k:v for k,v in result.items() if k!='events'}))
        cases.append(dict(ticker=ticker,documents=documents))
    usage = costs(root/'reading.sqlite',model.usage_store.path)
    frozen = dict(source_predictions_sha256=seal,window=policy['window'],counts=counts,cases=cases,usage=usage,
                  wall_seconds=round(time.monotonic()-started,2))
    reading_hash = save(root/'reading.json',frozen)
    if reference is None:
        print(f'Reading results saved in {root}',flush=True)
        return counts,usage,{}
    ref_bytes = reference.read_bytes()
    urls = {(c['ticker'], d['url']) for c in cases for d in c['documents']}
    refs = [ref for ref in json.loads(ref_bytes) if (ref['ticker'],ref['url']) in urls]
    score = matches(refs,cases,policy['window'])
    save(root/'reading-score.json',dict(reading_sha256=reading_hash,
         reference_sha256=hashlib.sha256(ref_bytes).hexdigest(),**score))
    print(f'Reading results saved in {root}',flush=True)
    return counts,usage,score

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--arm',choices=('qwen','sol'),required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--reading-only',action='store_true',help='read the eight original documents without re-running routing')
    p.add_argument('--capture',type=Path,help='another sealed captured cohort of at most eight candidates')
    a = p.parse_args()
    if a.capture and not a.reading_only:
        p.error('--capture requires --reading-only')
    if a.capture and not a.capture.resolve().is_relative_to((ROOT/'runs').resolve()):
        p.error('--capture must be a sealed project run')
    if a.arm == 'qwen':
        model = LocalResearchClient('qwen2.5:3b')
    else:
        model,status = configure(ROOT/'.env.ca-evidence')
        if not model or model.model_id!='gpt-6.1-sol' or urlsplit(model.endpoint).hostname!='api.openai.com' or model.profile!='completion_tokens':
            raise SystemExit('The benchmark requires an OpenAI gpt-6.1-sol client with completion_tokens.')
    root = a.out.resolve()
    root.mkdir(parents=True,exist_ok=False)
    save(root/'protocol.json',dict(model=model.model_id,implementation=fingerprint(),reading_calls=8,
         reading_token_budget=48_000,planner_calls=0 if a.reading_only else 18,
         planner_token_budget=0 if a.reading_only else 72_000,tools='offline recorded issuer sources'))
    counts,reading_usage,score = read_documents(root,model,a.capture or DOCUMENTS,None if a.capture else REFERENCE)
    if a.reading_only:
        save(root/'summary.json',dict(reading=counts,reading_score={k:v for k,v in score.items() if k!='rows'},
             reading_usage=reading_usage,model=model.model_id))
        return
    compare_paths(SimpleNamespace(capture=BASELINE,out=root/'routing',symbols=None,local_model=None,
        max_model_calls=27,max_model_tokens=108_000,policy='agent',fill_missing=False,
        extra_corpus=[CORPUS/'supplement',CORPUS/'early']),model_client=model)
    routing = costs(root/'routing/budget.sqlite',model.usage_store.path)
    save(root/'summary.json',dict(reading=counts,reading_score={k:v for k,v in score.items() if k!='rows'},
         reading_usage=reading_usage,routing_usage=routing,model=model.model_id))
    print(f'Completed {model.model_id}: {root}',flush=True)

if __name__=='__main__':
    main()
