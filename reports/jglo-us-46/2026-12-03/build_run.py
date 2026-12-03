from datetime import date,datetime
import sys, json, hashlib, sqlite3
from pathlib import Path
from collections import Counter
root=Path.cwd()
sys.path.insert(0,str(root))
from d2d.content.decode import inflate,decode_text
from tools.check_watchlist_calendar import review
p=root/'runs/model-local/jglo-us-46/20261203-intraday'
rp=root/'reports/jglo-us-46/2026-12-03'
wp=root/'data/watchlists/jglo-us-46'
def j(f):return json.loads(f.read_bytes())
def snap(url):
 k=hashlib.sha256(url.encode()).hexdigest()
 b=p/'snapshots'/k[:2]/k
 h=j(b.with_suffix('.json'));raw=b.with_suffix('.body').read_bytes();assert hashlib.sha256(raw).hexdigest()==h['sha256']
 return h,raw
w=j(wp/'watchlist.json');gov={e['ticker']:e for e in j(rp/'governance.json')['events']};web={i['ticker']:i for i in j(rp/'web-checks.json')['securities']};rlist=[]; times=[]
day=date(2026,12,3)
for co in w['securities']:
 t=co['ticker'];ph={k:j(p/k/(t+'.json')) for k in ['sec','vendor','prior','ir','proxy']+(['evidence'] if t in gov else [])}
 sec=ph['sec'];ir=ph['ir'];ve=ph['vendor'];pr=ph['proxy']
 su=sec['attempts'][0]['url'];sm,sraw=snap(su);sub=json.loads(inflate(sraw)[0]); assert int(sub['cik'])==co['cik']
 all_forms=[fo for fo,fd in zip(sub['filings']['recent']['form'],sub['filings']['recent']['filingDate']) if fd==str(day)]
 vm,vraw=snap(ve['url']); assert vm['sha256']==ve['sha256']
 check=review(decode_text(inflate(vraw)[0])['text'],day,ve)
 times.extend((datetime.fromisoformat(x['started_utc']),datetime.fromisoformat(x['ended_utc'])) for x in ph.values())
 cand=[dict(url=c['url'],sha256=c['sha256'],reason={'LOW':'dated May 29, 2026; prior dividend','MS':'preferred shares, not common stock','UNH':'2025 disclosure'}[t]) for c in ir['candidates']]
 assert not sec['candidates'] and not ve['matches'] and not all_forms
 rlist.append(dict(**co,new_candidates_after_review=0,dividend_dates_today=0,formal_verdict=None,governance=gov.get(t),
    sec_url=su,sec_sha256=sm['sha256'],sec_latest_filing=max(sub['filings']['recent']['filingDate']),sec_forms_today=all_forms,
    ir_url=j(wp/'ir.json')[t]['ir_home'],ir_result=ir['index'],web_observations=web[t],raw_candidates=cand,
    vendor_url=ve['url'],vendor_sha256=ve['sha256'],vendor_rows=ve['parsed_rows'],vendor_check=check,
    proxy_result=pr.get('status'),prior_full_text=ph['prior']['index_ok'],local_official_copy=ph.get('evidence',{}).get('sha256') or None,
    input_tokens=0,output_tokens=0,estimated_usd=0,completed_phase_seconds=round(sum(v['elapsed_s'] for v in ph.values()),3),
    measurements={k:{q:v[q] for q in ('started_utc','ended_utc','elapsed_s','attempts')} for k,v in ph.items()}))
start=min(x for x,_ in times);end=max(y for _,y in times)
with sqlite3.connect('file:'+str(root/'runs/model-local/llm-usage.sqlite')+'?mode=ro',uri=True) as db:
 ledger=db.execute('select count(*) from llm_event where julianday(started)>=julianday(?) and julianday(started)<=julianday(?)',(start.isoformat(),end.isoformat())).fetchone()[0]
assert ledger==0
summary=dict(date=str(day),timezone='America/New_York',window='intraday, not a closed-day monitor',
 measurement_begin=start.isoformat(),measurement_end=end.isoformat(),elapsed_seconds=round((end-start).total_seconds(),3),
 first_task_clock_utc='2026-12-03T05:43:57+00:00',first_report_check_utc='2026-12-03T05:56:00+00:00',research_to_first_checked_report_seconds=723,tickers=len(rlist),sec_indices=len(rlist),sec_file_date_today=sum(map(lambda v:len(v['sec_forms_today']),rlist)),
 ir_read=sum(r['ir_result']['status']=='examined' for r in rlist),raw_candidates=sum(len(r['raw_candidates']) for r in rlist),
 cash_dividend_claims=0,formal_verdicts={'VERIFIED':0,'INDICATIVE':0,'BLOCKED':0,'PENDING_EVIDENCE':0},
 governance_issuer_schedules=len(gov),official_mirror_hashes=sum(bool(r['local_official_copy']) for r in rlist),
 vendor_table_rows=sum(r['vendor_rows'] for r in rlist),vendor_with_rows=sum(r['vendor_rows']>0 for r in rlist),
 vendor_no_history=sum(r['vendor_check']['explicit_no_history'] for r in rlist),vendor_agree=sum(r['vendor_check']['agreement'] for r in rlist),
 true_accuracy=None,labeled_stock_days=0,project_llm_ledger_events_in_interval=ledger,project_input_tokens=0,project_output_tokens=0,estimated_usd=0,
 codex_usage=None,phases={k:{'jobs':sum(k in r['measurements'] for r in rlist),'start':min(r['measurements'][k]['started_utc'] for r in rlist if k in r['measurements']),'end':max(r['measurements'][k]['ended_utc'] for r in rlist if k in r['measurements'])} for k in ('sec','ir','vendor','prior','proxy','evidence')},
 method='EDGAR live per CIK; IR dividend candidate discovery; all published vendor rows checked for ex, record and payment date. Earlier filings checked separately via public proxy materials and supplemental search. Rights milestones grouped by issuer and day. Formal dividend gate not applicable without a target claim; no signed independent full-market event truth. Live model was not invoked. Per-ticker seconds sum terminal phase measurements, not assistant time. Source screens were collected at different times.',
 limitations=['38 automatic IR homepages unavailable. Alternative indexed issuer pages can lag and are not a complete disclosure inventory.','SEC full-text automation was not available. A literal date scan of selected proxy statements does not cover all filings or action types. Web fallback does not preserve the complete SEC document bytes.','Existing closed-day monitor cursor was not advanced. No scheduled repeats were created.'])
(rp/'run.json').write_text(json.dumps({'summary':summary,'securities':rlist},indent=2,ensure_ascii=False)+'\n')
print({k:v for k,v in summary.items() if k not in ('phases','method','limitations')})
