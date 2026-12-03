"""Export the next human and source-acquisition queues from sealed machine outputs."""
import hashlib,json
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]/'runs/model-local'
def load(p,sha):
    data=p.read_bytes()
    if hashlib.sha256(data).hexdigest()!=sha:raise ValueError('changed '+str(p))
    return json.loads(data)
def main():
    src=ROOT/'research50-ticker-replay';cap=(src/'predictions.sha256').read_text().strip()
    pred=load(src/'predictions.json',cap);cases=load(src/'case-results.json',pred['case_results_sha256'])
    extra=ROOT/'research50-supplement-agent';compare=load(extra/'comparison.json',(extra/'comparison.sha256').read_text().strip())
    heads={x['ticker']:x['audit_head'] for x in compare['rows']}
    out={'source_predictions_sha256':cap,'scope':'US cash dividend research, preliminary. No signoffs or formal verdicts.',
         'manual_cases':[],'source_gaps':[]}
    for c in cases:
        t=c['ticker']
        if c['documents']:
            out['manual_cases'].append({k:c[k] for k in ('ticker','window','revision','state','open_review_ids','documents','issues')})
            continue
        r=json.loads((extra/'issuers'/(t+'.json')).read_bytes())['securities'][0]
        if heads[t]!=r['research_agent']['audit_head']:raise ValueError('supplemental audit mismatch')
        stop=r['research_agent']['stop'];out['source_gaps'].append(dict(ticker=t,window=c['window'],stop=stop,
             issuer_status=r['ir']['status'],issuer_reason=r['ir'].get('unavailable_reason'),sec_status=r['sec']['status'],
             audit_head=heads[t],next_step='review_remaining_permitted_archive_pages' if stop=='action_budget' else 'enroll_or_obtain_access_to_an_independent_official_origin'))
    (HERE/'work-queue.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
    print({k:len(out[k]) for k in ('manual_cases','source_gaps')})
if __name__=='__main__':main()
