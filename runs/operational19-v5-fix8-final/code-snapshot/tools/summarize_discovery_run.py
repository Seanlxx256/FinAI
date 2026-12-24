"""Attribute acquisition gaps by issuer from a sealed project run, without external labels."""
import argparse
from collections import Counter
import json
from pathlib import Path
from grade_independent_discovery import read_sealed

def summarize(root):
    frozen=read_sealed(root/'predictions.json',(root/'predictions.sha256').read_text().strip())
    research=read_sealed(root/'research.json',frozen['research_sha256'])
    by_ticker={r['ticker']:r for r in research['coverage']}
    model_rows={m['digest']:m for m in research['model']}
    review={}
    for d in research['documents']:
        route=(d.get('result') or {}).get('model_route')
        if not route:continue
        job=model_rows.get(d['digest'],{})
        for t in {x['ticker'] for x in d['links']}:
            review.setdefault(t,[]).append(dict(digest=d['digest'],reason=route,
                    state=job.get('status','model_not_enabled'),usage_basis=(job.get('result') or {}).get('usage_basis')))
    step_outcomes=Counter(); issuer_reasons=Counter(); issuer_rows=[]
    for pred in frozen['rows']:
        t=pred['ticker']
        row=read_sealed(root/'issuers'/f'{t}.json',pred['evidence_log_sha256'])['securities'][0]
        reasons=set()
        for x in row['attempts']:
            step, outcome=x['step'],x['outcome']
            step_outcomes[step,outcome]+=1
            if outcome not in ('OK','CACHED'):reasons.add(step+'/'+outcome)
        for k in ('budget_limited','archive_page_limit_reached','archive_page_gaps'):
            if row['sec'].get(k):reasons.add('sec/'+k)
        if row['ir'].get('budget_limited'):reasons.add('ir/budget_limited')
        if row['ir'].get('unresolved_navigation'):reasons.add('ir/unresolved_navigation')
        if row['ir'].get('zero_links_reason'):reasons.add('ir/'+row['ir']['zero_links_reason'])
        for x in row.get('review_leads',[]):reasons.add('lead/'+x['reason'])
        for v in row['ir'].get('unresolved_articles',[]):
            if v['reason'] in ('publisher_identity_mismatch','publisher_dates_disagree','publication_metadata_invalid'):
                reasons.add('article/'+v['reason'])
        issuer_rows.append(dict(ticker=t,candidate_documents=len(row['candidates']),coverage=by_ticker[t]['discovery_outcome'],
             scope_gaps=by_ticker[t].get('coverage_gaps',[]),model_reviews=review.get(t,[]),diagnostics=sorted(reasons)))
        issuer_reasons.update(reasons)
    return dict(predictions_sha256=(root/'predictions.sha256').read_text().strip(),
                acquisition={step:dict(sorted((out,n) for (s,out),n in step_outcomes.items() if s==step))
                             for step in sorted({s for s,_ in step_outcomes})},
                tickers_by_diagnostic=dict(issuer_reasons.most_common()),issuers=issuer_rows)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path);a=p.parse_args()
    report=summarize(a.run)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open('x') as f:json.dump(report,f,indent=2)
