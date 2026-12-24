"""Daily-only adapters; never change the standalone announcement contract."""
from datetime import date
from urllib.parse import urlsplit
from .sources.sec import score_document


def certify_sec_capture(capture, reads):
    """Certify a bounded filing scope only from successful actual JSON reads.

    A budget cap or an unread filing index cannot become a completed scan.
    This says nothing about the completeness of issuer websites.
    """
    row = capture['report']['securities'][0]
    sec = row['sec']
    start, end = capture['start'], capture['end']
    profiles = [p for u, p in reads.items() if '/submissions/CIK' in u
                and '-submissions-' not in u and isinstance(p, dict)]
    profile = next((p for p in profiles if str(p.get('cik', '')).lstrip('0') == str(sec.get('cik', '')).lstrip('0')), None)
    listing_ok = sec.get('status') == 'examined' and profile is not None
    if profile:
        for segment in profile.get('filings', {}).get('files', []):
            if segment.get('filingFrom', '') <= end and segment.get('filingTo', '9999') >= start:
                url = 'https://data.sec.gov/submissions/' + segment.get('name', '')
                page = reads.get(url)
                if not isinstance(page, dict) or not isinstance(page.get('form'), list):
                    listing_ok = False
    selected = [f for f in sec.get('filings', []) if f.get('selected')]
    full_listing = listing_ok and not sec.get('budget_limited')
    bodies_ok = True
    expected_documents = 0
    seen = {d.get('url') for d in capture['docs'] if d.get('text')}
    for filing in selected:
        acc = filing['accession'].replace('-', '')
        base = f"https://www.sec.gov/Archives/edgar/data/{int(sec['cik'])}/{acc}/"
        listing = reads.get(base + 'index.json')
        if not isinstance(listing, dict):
            full_listing = False
            bodies_ok = False
            continue
        names = [i.get('name', '') for i in listing.get('directory', {}).get('item', [])]
        qualified = [n for n in names if score_document(n, filing.get('primary_document'), include_generic_exhibits=True) >= 0]
        expected_documents += len(qualified)
        if len(qualified) > sec.get('max_documents_per_filing', 0):
            full_listing = False
        if any(base + n not in seen for n in qualified):
            bodies_ok = False
    sec.update(window_complete=bool(full_listing), pagination_complete=bool(listing_ok),
               parse_complete=bool(bodies_ok), expected_documents=expected_documents,
               coverage_scope='Configured EDGAR CA form set; all qualified documents in selected filings',
               coverage_note='Certified from actual submission/archive/index reads and document caps')
    return sec


def resolve_capture_days(task, capture, **kwargs):
    """Resolve newly observed publication days independently, newest first.

    This prevents a wide daily catch-up window from merging yesterday's
    estimate with today's update before the version ledger can reconcile it.
    """
    import copy
    import dataclasses
    from tools.run_ca_blind_agent import _run_one_task
    groups={}
    for document in capture['docs']:
        groups.setdefault(str(document['filed'])[:10],[]).append(document)
    results=[]
    for day,documents in sorted(groups.items(),reverse=True):
        child=dataclasses.replace(task,announcement_date=day,window_start=day,task_id=task.task_id+'-'+day)
        prepared={**capture,'docs':documents,'start':day,'end':day,'announcement_date':day}
        args=copy.copy(kwargs['args']);args.daily_prepared_capture=prepared
        args.observed_url_updates=[]
        results.append(_run_one_task(child,**{**kwargs,'args':args}))
    return dict(task_id=task.task_id,input=task.as_input(),cohort=task.cohort,
                discovery=capture['discovery'],company_name=capture['company_name'],
                window=[capture['start'],capture['end']],core_source_row=capture['report']['securities'][0],
                core_origin_proofs=capture.get('origin_proofs',{}),
                core_source_confirmations=[c for r in results for c in r.get('core_source_confirmations',[])],
                documents=[d for r in results for d in r.get('documents',[])],
                cases=[c for r in results for c in r.get('cases',[])],
                predictions=[p for r in results for p in r.get('predictions',[])],
                family_runs=[f for r in results for f in r.get('family_runs',[])],
                publication_day_runs=[{'input':r['input'],'routing':r['routing']} for r in results])



def model_health(path):
    """Separate a successful model run from a transport-degraded fallback."""
    import sqlite3
    from pathlib import Path
    if not Path(path).exists():
        return {'status':'NOT_REQUESTED','succeeded':0,'failed':0,'error_kinds':{}}
    with sqlite3.connect(path) as db:
        rows=db.execute('SELECT state,error_kind,count(*) FROM llm_event GROUP BY state,error_kind').fetchall()
    succeeded=sum(n for state,error,n in rows if state=='succeeded')
    failed=sum(n for state,error,n in rows if state=='failed')
    errors={error:n for state,error,n in rows if state=='failed' and error}
    status='DEGRADED' if failed else 'HEALTHY' if succeeded else 'NOT_REQUESTED'
    return {'status':status,'succeeded':succeeded,'failed':failed,'error_kinds':errors}


def enrich_business_anchors(predictions, documents):
    """Keep explicit record/payment dates for association, outside required scoring.

    Reuse the existing date extractor on already-read, cited short releases.
    Never import its ex-date derivation for a special dividend.
    """
    import copy
    from decimal import Decimal, InvalidOperation
    from .ca_regular_cash_reextract import extract_regular_cash_fields
    output=copy.deepcopy(predictions)
    for prediction in output:
        if prediction.get('action_type') not in {'SPECIAL_CASH_DIVIDEND','REGULAR_CASH_DIVIDEND'}:
            continue
        fields=prediction.get('fields',{})
        cited={s.get('url') for s in prediction.get('sources',[])}
        for document in documents:
            text=document['text']
            if document['url'] not in cited or len(text)>30000:
                continue
            ext,quotes,_,_=extract_regular_cash_fields(text)
            try:
                same_amount=Decimal(str(ext.get('amount_per_share')))==Decimal(str(fields.get('amount_per_share')))
            except InvalidOperation:
                same_amount=False
            if not same_amount:
                continue
            for field in ('record_date','payment_date'):
                if not ext.get(field) or (fields.get(field) and fields[field]!=ext[field]):
                    continue
                # A model may correctly return the date but quote only the date
                # token. Reuse the existing extractor's role-bearing context;
                # do not turn that missing context into a missing date value.
                fields[field]=ext[field]
                prediction.setdefault('quotes',{})[field]=quotes[field]
                prediction.setdefault('field_status',{})[field]='PRESENT'
                prediction.setdefault('field_basis',{})[field]='explicit'
                prediction.setdefault('daily_anchor_extraction',[]).append(field)
    return output


class NativeHTTPSReader:
    """Verified Windows-native GET transport, inside Fetcher/robots policy.

    No redirects, no curl configuration files, no disabled certificate checks.
    HTTP errors return through urllib so existing access rules remain in force.
    """
    def __init__(self,cache,allowed_hosts):
        from pathlib import Path
        self.directory=Path(cache)/'native-http-tmp'
        self.directory.mkdir(parents=True,exist_ok=True)
        self.allowed_hosts=set(allowed_hosts)

    def __call__(self,request,timeout=15):
        import io,re,subprocess,tempfile,urllib.error,urllib.response
        from pathlib import Path
        from urllib.parse import urlsplit
        from email.parser import BytesParser
        url=request.full_url if hasattr(request,'full_url') else str(request)
        target=urlsplit(url)
        if target.scheme!='https' or target.hostname not in self.allowed_hosts or target.username or target.password or target.port not in (None,443):
            raise ValueError('Native source destination is not an approved HTTPS host')
        method=request.get_method() if hasattr(request,'get_method') else 'GET'
        if method!='GET':raise ValueError('Native source transport supports GET only')
        seconds=max(0.1,min(float(timeout or 15),30))
        with tempfile.TemporaryDirectory(dir=self.directory) as folder:
            body=Path(folder)/'body';headers=Path(folder)/'headers'
            cmd=['C:/Windows/System32/curl.exe','--disable','--silent','--show-error',
                 '--proto','=https','--max-redirs','0','--connect-timeout',str(min(8,seconds)),
                 '--max-time',str(seconds),'--max-filesize','5000000',
                 '--dump-header',str(headers),'--output',str(body),'--write-out','%{http_code}']
            for key,value in (request.header_items() if hasattr(request,'header_items') else []):
                if any(c in str(key)+str(value) for c in ('\r','\n')):raise ValueError('Invalid HTTP header')
                cmd.extend(['--header',str(key)+': '+str(value)])
            cmd.append(url)
            response=subprocess.run(cmd,capture_output=True,timeout=seconds+2)
            if response.returncode:
                raise urllib.error.URLError('native_source_transport_'+str(response.returncode))
            status=int(response.stdout.strip())
            raw_headers=headers.read_bytes() if headers.exists() else b''
            blocks=re.split(br'(?m)^HTTP/[^\r\n]+\r?\n',raw_headers)
            parsed=BytesParser().parsebytes(blocks[-1])
            payload=body.read_bytes() if body.exists() else b''
        if status>=300:
            raise urllib.error.HTTPError(url,status,'Native source HTTP response',parsed,io.BytesIO(payload))
        return urllib.response.addinfourl(io.BytesIO(payload),parsed,url,status)
