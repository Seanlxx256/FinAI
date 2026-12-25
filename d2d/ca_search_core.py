"""Shared, GT-free full search facade over the original discovery/research chain."""
from __future__ import annotations
import copy,json,hashlib
from dataclasses import dataclass
from datetime import datetime,timezone
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit
from . import snapshots
from .net import Fetcher,Recorder,SourceAccessBatch
from .model import SourceType
from .content.decode import inflate,decode_text
from .sources.sec import SecAdapter
from .security_master import defaults,historical_identities,merged_ir_origins
from .ca_official_discovery import make_document,receipt
from .ca_official_policy import SEC_HOSTS,document_issues,field_issues,ROLE_PATTERNS
from .ca_engine_spec import ENGINE_REQUIRED_FIELDS
import re

@dataclass(frozen=True)
class SearchTask:
    ticker:str
    announcement_date:str
    window_start:str
    task_id:str
    cohort:str='shared-core-runtime'
    def as_input(self):return {'ticker':self.ticker,'window_start':self.window_start,'cutoff':self.announcement_date}

class RequestBudget:
    def __init__(self,limit):self.limit=limit;self.used=0;self.exhausted=False
    def reserve(self):
        if self.used>=self.limit:self.exhausted=True;raise RuntimeError('request_budget_exhausted')
        self.used+=1

class BudgetFetcher(Fetcher):
    def __init__(self,*args,budget,**kwargs):super().__init__(*args,**kwargs);self.budget=budget
    def fetch(self,*args,**kwargs):self.budget.reserve();return super().fetch(*args,**kwargs)
    def fetch_json(self,*args,**kwargs):
        result=super().fetch_json(*args,**kwargs)
        if not hasattr(self,'daily_json_reads'):self.daily_json_reads={}
        if isinstance(result[0],dict):self.daily_json_reads[args[0]]=result[0]
        return result

class IssuerRegistry:
    def __init__(self,path):self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
    def load(self):return json.loads(self.path.read_text(encoding='utf-8')) if self.path.exists() else {}
    def record(self,ticker,cik,proofs):
        accepted={}
        for host,proof in proofs.items():
            home=proof.get('home') if isinstance(proof,dict) else None
            if not home or urlsplit(home).scheme!='https' or urlsplit(home).hostname!=host:continue
            if not any(proof.get(k) for k in ('identity_sha256','sha256','profile_sha256')):continue
            accepted[host]=proof
        if not accepted:return
        base=self.path.with_suffix('.registry');base.parent.mkdir(parents=True,exist_ok=True)
        with snapshots.write_lock(base):
            data=self.load();prior=data.get(ticker,{})
            if prior and str(prior.get('cik','')).lstrip('0')!=str(cik).lstrip('0'):raise ValueError('Issuer registry CIK changed; review required')
            data[ticker]=dict(cik=str(cik),origins={**prior.get('origins',{}),**accepted},verified_at=datetime.now(timezone.utc).isoformat())
            snapshots.atomic_write(self.path,json.dumps(data,ensure_ascii=False,indent=2).encode('utf-8'))

def _role_evidence_fragments(text,field,value):
    """Find a role-bearing sentence for a value when the model cited only the value.

    OCC memos and some issuer tables often yield a bare date as the model quote.
    The daily validator deliberately requires role language, so recover the
    sentence from the cited official body while keeping the exact model value.
    """
    pattern=ROLE_PATTERNS.get(field)
    if not pattern:return []
    try:
        from .sources.ca_extract import dates_in
    except Exception:
        dates_in=lambda _text:[]
    date_field=bool(re.search(r'(?:^|_)date$|^(?:halt_start_at|trading_resumption_at|regulatory_suspension_end_at|delisting_effective_date|last_trading_date)$',field))
    fragments=[]
    for match in re.finditer(pattern,text,re.I):
        left=max(text.rfind('. ',0,match.start())+2,text.rfind('\n',0,match.start())+1,match.start()-240)
        ends=[x for x in (text.find('. ',match.end()),text.find('\n',match.end())) if x!=-1]
        right=min(ends)+1 if ends else min(len(text),match.end()+300)
        fragment=text[left:right].strip()
        if not fragment:
            continue
        value_present=str(value) in fragment or (date_field and any(iso==str(value) for _s,_e,iso in dates_in(fragment)))
        if value_present and fragment not in fragments:
            fragments.append(fragment)
    return fragments

def bind_predictions(predictions,documents,policy,ticker,cutoff):
    """Legacy values are candidates only: rebind every value to a read official body."""
    docs={d['document_id']:d for d in documents};output=[];rejected=[]
    for legacy in predictions:
        action=legacy['action_type']
        fields={};evidence={}
        for name,value in legacy.get('fields',{}).items():
            if value in (None,'',[],{}):continue
            quote=' '.join(str(legacy.get('quotes',{}).get(name) or '').split())
            alternatives=[quote] if quote else []
            if name=='currency' and value=='USD':
                # The existing accepted dollar-symbol derivation may cite the
                # amount quote when the model omitted a separate currency quote.
                amount_quote=' '.join(str(legacy.get('quotes',{}).get('amount_per_share') or '').split())
                if '$' in amount_quote:
                    alternatives.append(amount_quote)
            if name in ('issuer_identity','parent_identity') and isinstance(value,dict):alternatives += [str(v) for v in value.values() if v]
            found=None
            # Restrict evidence to source documents actually cited by this
            # prediction; never borrow an unrelated event's matching number.
            cited = {s.get('url') for s in legacy.get('sources', []) if s.get('url')}
            candidates = [d for d in documents if not cited or d['url'] in cited]
            for doc in candidates:
                def bind_fragment(fragment):
                    lo=doc['text'].find(fragment)
                    if lo<0:return None
                    binding=dict(document_id=doc['document_id'],quote=fragment,span=[lo,lo+len(fragment)],source_url=doc['url'],source_published_at=doc['published_at'],text_sha256=doc['text_sha256'],status=legacy.get('field_status',{}).get(name,'PRESENT'))
                    if name=='currency' and value=='USD' and '$' in fragment and not re.search(r'\bUSD\b',fragment):
                        binding.update(status='DERIVED',derivation={'rule_id':'us_symbol_currency_v1','inputs':[doc['document_id']]})
                    if (name == 'ex_date' and binding['status'] == 'DERIVED'
                            and action == 'REGULAR_CASH_DIVIDEND' and policy.get('workflow_mode') == 'daily'
                            and value == legacy.get('fields', {}).get('record_date')):
                        binding['derivation'] = {'rule_id': 'us_regular_cash_t_plus_1_v1',
                                                 'record_date': value, 'inputs': [doc['document_id']]}
                    issues=field_issues(name,value,binding,docs,ticker,cutoff,policy)
                    return binding if not issues else None
                for fragment in alternatives:
                    found=bind_fragment(fragment)
                    if found:break
                if found:break
                for fragment in _role_evidence_fragments(doc['text'],name,value):
                    found=bind_fragment(fragment)
                    if found:break
                if found:break
            if found:fields[name]=value;evidence[name]=found
            else:rejected.append(dict(action_type=action,field=name,value=value,reason='NO_QUALIFIED_DOCUMENT_BOUND_EVIDENCE'))
        statuses={k:'UNRESOLVED' for k in ENGINE_REQUIRED_FIELDS.get(action,())}
        statuses.update({k:v['status'] for k,v in evidence.items()})
        item=dict(action_type=action,fields=fields,field_status=statuses,field_evidence=evidence,
                  origin='original_full_chain_with_v3_gate',component_key='|'.join(str(fields.get(k) or '') for k in ('record_date','payment_date','transaction_id','event_date')),
                  reviewed_absences={},legacy_case_state=legacy.get('case_state'),raw_prediction=copy.deepcopy(legacy))
        if legacy.get('case_state')=='human_review_required':
            issues=set(legacy.get('issues',[]))-{'terms_incomplete','model_found_event_missing_from_rules'}
            if issues:item['semantic_conflicts']=sorted(issues)
        if evidence:
            item['primary_document_id']=max({e['document_id'] for e in evidence.values()},key=lambda i:(docs[i].get('content_available_at') or docs[i]['published_at'],i))
        # Document-level absence only; no global absence inferred from model output.
        if action in ('SPECIAL_CASH_DIVIDEND','REGULAR_CASH_DIVIDEND') and 'ex_date' not in fields:
            for doc in documents:
                if any(e['document_id']==doc['document_id'] for e in evidence.values()) and not re.search(ROLE_PATTERNS['ex_date'],doc['text'],re.I):
                    item['reviewed_absences']['ex_date']=dict(document_id=doc['document_id'],method='full_document_no_ex_date_role_expression',scope='this_announcement_only')
                    break
        output.append(item)
    return output,rejected

class SharedSearchCore:
    mode='live_original_full_chain'
    def __init__(self,cache_dir,policy,*,model=None,max_requests=80,max_actions=12,max_plans=5,max_seconds=90,backend=None,user_agent=None):
        self.cache=Path(cache_dir);self.cache.mkdir(parents=True,exist_ok=True);self.policy=copy.deepcopy(policy);self.model=model
        self.max_requests=max_requests;self.max_actions=max_actions;self.max_plans=max_plans;self.max_seconds=max_seconds;self.backend=backend
        self.user_agent=user_agent
        self.registry=IssuerRegistry(self.cache/'issuer-registry.json')
    def search(self,ticker,start,cutoff,*,out_dir,track_updates=False,known_versions=(),observed_documents=None):
        if len(cutoff)!=10:raise ValueError('Shared legacy chain supports day cutoffs; intraday cutoff requires a timestamp-aware adapter')
        ticker=ticker.upper();issuer=self.policy.get('issuers',{}).get(ticker,{})
        ids,homes=defaults();ids.update(historical_identities());homes.update(merged_ir_origins())
        if issuer.get('cik'):ids[ticker]=issuer['cik']
        saved=self.registry.load().get(ticker,{})
        if saved and str(saved['cik']).lstrip('0')==str(ids.get(ticker,'')).lstrip('0'):
            entry=homes.setdefault(ticker,{})
            entry.setdefault('ir_home',next(iter(saved['origins'].values()))['home'])
        budget=RequestBudget(self.max_requests);batch=SourceAccessBatch()
        native_sources=track_updates and self.policy.get('daily',{}).get('source_transport')=='windows_curl'
        from .ca_daily_runtime import NativeHTTPSReader
        opener=NativeHTTPSReader(self.cache,SEC_HOSTS) if native_sources else None
        fetcher=BudgetFetcher(self.cache,Recorder('shared-ca-sec'),budget=budget,allowed_hosts=set(SEC_HOSTS),content_parse=True,access_batch=batch,user_agent=self.user_agent,opener=opener)
        # The same verified transport is used by normal sources and robots.
        def issuer_fetcher(*args,**kw):
            if native_sources:kw['opener']=NativeHTTPSReader(self.cache,kw.get('allowed_hosts',set()))
            return BudgetFetcher(*args,budget=budget,user_agent=self.user_agent,**kw)
        watch_path=self.cache/'active-urls.json'
        watch=json.loads(watch_path.read_text(encoding='utf-8')) if watch_path.exists() else {}
        observed=list(observed_documents or []);watch_issues=[]
        if track_updates:
            if len(watch.get(ticker,[]))>50:watch_issues.append(dict(reason='ACTIVE_URL_WATCH_LIMIT_REACHED',remaining=len(watch[ticker])-50))
            for old in watch.get(ticker,[])[:50]:
                if old['source_id']=='sec':continue
                host=urlsplit(old['url']).hostname
                allowed=set(saved.get('origins',{}))|{urlsplit(u).hostname for u in [homes.get(ticker,{}).get('ir_home')] if u}
                if host not in allowed:continue
                try:
                    f=issuer_fetcher(self.cache,Recorder('daily-active-url'),allowed_hosts={host},content_parse=True,access_batch=batch,max_age_hours=0)
                    doc=f.fetch(old['url'],source_type=SourceType.ISSUER,step='revisit_active_official_url',published_at=old['published_at'])
                    if not doc.ok:watch_issues.append(dict(url=old['url'],reason=doc.error));continue
                    if doc.sha256!=old['sha256']:
                        if doc.fetched_at[:10]>cutoff:
                            watch_issues.append(dict(url=old['url'],reason='UPDATED_BODY_FIRST_OBSERVED_AFTER_CUTOFF'));continue
                        observed.append(dict(doc_id=doc.doc_id,url=doc.url,sha256=doc.sha256,text=doc.text,form='ISSUER_CONTENT_REVISION',
                            filed=doc.fetched_at[:10],public_published_at=old['published_at'],content_available_at=doc.fetched_at,source_type='ISSUER',title='Observed official page revision'))
                except Exception as exc:watch_issues.append(dict(url=old['url'],reason=str(exc)))
        fetcher.daily_issuer_factory = lambda host: issuer_fetcher(self.cache,Recorder('daily-issuer-origin'),allowed_hosts={host},content_parse=True,access_batch=batch)
        args=SimpleNamespace(daily_runtime=track_updates,daily_known_versions=set(known_versions),shared_core_v4=False,issuer_fetcher_class=issuer_fetcher,observed_url_updates=observed,lookback_days=0,lookahead_days=0,max_filings=8,max_docs=12,no_12k=not issuer.get("operational_monitoring",False),no_issuer_q4=False,max_families=11,
            max_research_actions=self.max_actions,max_research_plans=self.max_plans,max_research_seconds=self.max_seconds,review_candidates=True,step_critic=False,skip_research=False,no_semantic_check=False)
        task=SearchTask(ticker,cutoff,start,f'{ticker}-{start}-{cutoff}')
        from tools import run_ca_blind_agent as original
        backend=self.backend or original._run_one_task
        web_model=None
        if self.model is not None and self.policy.get('daily',{}).get('web_search'):
            factory=getattr(getattr(self.model,'client',None),'web_search_client',None)
            if callable(factory):
                from .ai.shared_client import SharedClient
                try:
                    web_model=SharedClient(self.model.path,factory(),self.model.calls,self.model.tokens)
                except Exception:
                    web_model=None
        try:
            raw=backend(task,sec_fetcher=fetcher,sec_adapter=SecAdapter(fetcher),titles={},builtin_ciks=ids,builtin_homes=homes,shared_model=self.model,web_model=web_model,cache_dir=self.cache,out_dir=Path(out_dir),access_batch=batch,args=args)
        except RuntimeError as exc:
            if not budget.exhausted:raise
            raw=dict(documents=[],cases=[],predictions=[],family_runs=[],core_source_row={},core_error=str(exc))
        proofs=raw.get('core_origin_proofs',{})
        if ticker not in ids and raw.get('core_source_row',{}).get('sec',{}).get('cik'):ids[ticker]=raw['core_source_row']['sec']['cik']
        for confirmation in raw.get('core_source_confirmations',[]):
            for check in confirmation.get('checks',[]):
                for host,proof in check.get('confirmed_origins',{}).items():
                    if isinstance(proof,dict):proofs[host]={**proof,'sha256':check.get('sha256')}
        self.registry.record(ticker,ids.get(ticker,''),proofs)
        verified=self.registry.load().get(ticker,{}).get('origins',{})
        entry=homes.get(ticker,{})
        hosts={urlsplit(u).hostname for u in [entry.get('ir_home'),*entry.get('official_archives',[])] if u}
        hosts.update(verified);runtime=copy.deepcopy(self.policy)
        runtime.setdefault('issuers',{}).setdefault(ticker,{}).update(name=raw.get('company_name') or issuer.get('name') or ticker,cik=ids.get(ticker),market='US',currency='USD',approved_hosts=sorted(hosts|set(issuer.get('approved_hosts',[]))))
        runtime['required_sources']=['sec','issuer_official']
        # Daily can accept approved exchange/OCC documents as supplementary
        # evidence without changing the announcement-run coverage contract.
        if track_updates and self.policy.get('exchange_hosts'):
            runtime.setdefault('allowed_sources', [])
            if 'exchange_official' not in runtime['allowed_sources']:
                runtime['allowed_sources'].append('exchange_official')
        runtime['workflow_mode']='daily' if track_updates else 'announcement'
        sources=list(raw.get('documents',[]))
        for case in raw.get('cases',[]):sources.extend(case.get('documents',[]))
        documents=[];seen=set();rejected=list(watch_issues)
        for source in sources:
            url=source.get('url');sha=source.get('sha256');published=source.get('publication_date') or source.get('filed')
            if not url or not sha or not published or not start<=published[:10]<=cutoff:continue
            if (url,sha) in seen:continue
            seen.add((url,sha))
            try:
                body,meta,_=snapshots.pinned_pair(self.cache,url,sha,recover_immutable=True)
                inflated,_,_=inflate(body,meta.get('content_encoding',''),max_bytes=5_000_000)
                decoded=decode_text(inflated,meta.get('content_type',''))['text'].encode('utf-8')
                host=urlsplit(url).hostname or ''
                if host in SEC_HOSTS:
                    sid='sec'
                elif source.get('source_type')=='EXCHANGE' or host in set(self.policy.get('exchange_hosts', [])):
                    sid='exchange_official'
                else:
                    sid='issuer_official'
                doc=make_document(ticker=ticker,url=url,raw=decoded,published_at=published,source_id=sid,actual_url=meta.get('actual_url') or url,first_seen_at=meta.get('fetched_at'),form=source.get('form') or '8-K')
                from .content.parse import parse_document
                parsed_doc=parse_document(inflated,content_type=meta.get('content_type',''),content_encoding=meta.get('content_encoding',''),http_status=meta.get('http_status'),legacy_sidecar='content_encoding' not in meta)
                canonical = " ".join(str(parsed_doc.get('text') or '').split())
                # make_document conservatively marks all PDF bytes as unparsed
                # because it reads raw bytes. Here the versioned parser has
                # already produced text, so use the parser's actual quality.
                doc.update(text=canonical, text_sha256=hashlib.sha256(canonical.encode()).hexdigest(),
                           raw_sha256=sha, document_id=hashlib.sha256((url+sha).encode()).hexdigest(), transport_sha256=sha,
                           parse_complete=bool(parsed_doc.get('quality_status')=='ok' and len(canonical)>80),
                           content_quality=parsed_doc.get('quality_status') or '',
                           quality_reasons=list((parsed_doc.get('quality') or {}).get('reasons') or []))
                if source.get('content_available_at'):
                    doc.update(content_available_at=source['content_available_at'],published_at=source.get('public_published_at') or published,public_updated_at=None,availability_basis='changed_body_first_observed')
                issues=document_issues(doc,ticker,cutoff,runtime)
                if issues:rejected.append(dict(url=url,issues=issues));continue
                documents.append(doc)
            except (OSError,ValueError) as exc:rejected.append(dict(url=url,issues=[str(exc)]))
        known={d['url']:dict(url=d['url'],sha256=d['raw_sha256'],published_at=d['published_at'],source_id=d['source_id']) for d in documents}
        watch[ticker]=list({**{d['url']:d for d in watch.get(ticker,[])},**known}.values())
        snapshots.atomic_write(watch_path,json.dumps(watch,ensure_ascii=False,indent=2).encode('utf-8'))
        predictions=raw.get('predictions',[])
        if track_updates:
            from .ca_daily_runtime import enrich_business_anchors
            predictions=enrich_business_anchors(predictions,documents)
        proposals,field_rejections=bind_predictions(predictions,documents,runtime,ticker,cutoff)
        source_row=raw.get('core_source_row',{});checks=[]
        for sid,block in [('sec',source_row.get('sec',{})),('issuer_official',source_row.get('ir',{}))]:
            success=block.get('status') in ('examined','ok')
            # Old capture's "examined" is not proof of exhaustive pagination.
            complete=block.get('window_complete') is True and block.get('pagination_complete') is True
            checks.append(receipt(sid,success=success,window_complete=complete,pagination_complete=block.get('pagination_complete') is True,
                parse_complete=success and not rejected,budget_exhausted=budget.exhausted,scope_basis='original_full_chain_bounded_capture',
                missing_origin=sid=='issuer_official' and not hosts,details=block))
        missing=sorted({k for p in proposals for k in ENGINE_REQUIRED_FIELDS.get(p['action_type'],()) if p['fields'].get(k) in (None,'',[],{})})
        research_limited=bool(missing and (self.max_actions==0 or any(r.get('research_actions',0)>=self.max_actions for r in raw.get('family_runs',[]))))
        if budget.exhausted or research_limited:stop='BUDGET_EXHAUSTED'
        elif rejected or field_rejections or any(c.get('state')=='human_review_required' for c in raw.get('cases',[])):stop='PENDING_REVIEW'
        elif proposals and not missing:stop='REQUIRED_COMPLETE'
        elif any(not c['success'] for c in checks):stop='SOURCE_BLOCKED'
        else:stop='SEARCH_SCOPE_COMPLETED_WITH_UNRESOLVED_FIELDS' if all(c['window_complete'] and c['pagination_complete'] and c['parse_complete'] for c in checks) else 'PENDING_REVIEW'
        return dict(documents=documents,proposals=proposals,policy=runtime,source_checks=checks,stop_reason=stop,missing_fields=missing,
            requests_used=budget.used,request_budget=self.max_requests,field_rejections=field_rejections,rejected_documents=rejected,original_chain=raw,
            model_planning_contract='original-profile-contract',run_mode=self.mode)
