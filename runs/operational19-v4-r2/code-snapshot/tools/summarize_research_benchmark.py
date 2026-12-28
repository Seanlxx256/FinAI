"""Reconcile the model comparison and write a report from the two completed local arms."""
import argparse
import hashlib
import json
from pathlib import Path

from benchmark_research_models import REFERENCE
from grade_independent_discovery import read_sealed
from score_research_outcomes import matches
from run_independent_discovery import save

def load(path):
    return json.loads(path.read_bytes())

def arm(root):
    data=load(root/'summary.json')
    docs=load(root/'reading.json')
    routing=read_sealed(root/'routing/comparison.json',(root/'routing/comparison.sha256').read_text().strip())
    route_protocol=load(root/'routing/protocol.json')
    protocol=load(root/'protocol.json')
    bindings={(c['ticker'],d['url'],d['sha256']):d['prompt_sha256'] for c in docs['cases'] for d in c['documents']}
    expected= 'api.openai.com' if data['model']=='gpt-6.1-sol' else 'ollama.local'
    for key in ('reading_usage','routing_usage'):
        usage=data[key]
        events=usage.get('events',[])
        if any(e['provider']!=expected for e in events) or usage['provider_calls']!=len(events):
            raise ValueError('Provider receipt mismatch')
    reading_score=load(root/'reading-score.json')
    if reading_score['reading_sha256']!=hashlib.sha256((root/'reading.json').read_bytes()).hexdigest():
        raise ValueError('Reading artifact digest mismatch')
    return data,docs,routing,bindings,protocol,route_protocol

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('qwen','sol','out'):p.add_argument('--'+name,required=True,type=Path)
    a=p.parse_args()
    qwen,sol=arm(a.qwen),arm(a.sol)
    if qwen[0]['model']!='qwen2.5:3b' or sol[0]['model']!='gpt-6.1-sol':
        raise ValueError('Wrong benchmark model')
    if qwen[3]!=sol[3] or len(qwen[3])!=8:
        raise ValueError('The arms did not see the same eight prompts')
    def common(mapping):
        return {k:v for k,v in mapping.items() if k!='model'}
    if common(qwen[4])!=common(sol[4]) or common(qwen[5])!=common(sol[5]):
        raise ValueError('Protocols differ')
    ref_bytes=REFERENCE.read_bytes()
    urls={(ticker,url) for ticker,url,_ in qwen[3]}
    refs=[r for r in json.loads(ref_bytes) if (r['ticker'],r['url']) in urls]
    result={'reference_sha256':hashlib.sha256(ref_bytes).hexdigest(),
            'evidence':'Eight frozen US dividend candidate documents. Routing uses fixed offline snapshots.',
            'models':{}}
    for data,docs,routing,_,_,_ in (qwen,sol):
        metric=matches(refs,docs['cases'],docs['window'])
        candidates={(r['ticker'],url,sha) for r in routing['rows'] for url,sha in r['candidates']}
        result['models'][data['model']]={
            'reading':docs['counts'],'positive_match':metric,'reading_usage':data['reading_usage'],
            'routing_usage':data['routing_usage'],'routing':{k:v for k,v in routing.items() if k!='rows'},
            'discovered_stocks':len({x[0] for x in candidates}),'candidate_documents':len(candidates),
            'candidate_identities':sorted(candidates),
        }
    save(a.out,result)
    print(a.out)
if __name__=='__main__':
    main()
