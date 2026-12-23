"""Recover empty discovery through an issuer identity's independently proven origin."""
from datetime import date
from urllib.parse import urlsplit
from .issuer_origin import filing_option,execute_profile
from .research_agent import registered_websites
from .ca_blind_router import _issuer_links_capture,_issuer_q4_capture

def recover_empty_capture(capture,*,cache,sec_fetcher,issuer_factory,cutoff,max_docs,current_home=''):
    if capture.get('docs'):return capture,None
    anchor=date.fromisoformat(str(cutoff)[:10])
    row=capture['report']['securities'][0]
    audit={'status':'NO_CONFIRMED_ORIGIN','scope':'empty announcement capture only'}
    row['origin_recovery']=audit
    origins=registered_websites(row,cache)
    if not origins:
        option=filing_option(row,cache,anchor)
        if option:
            audit['identity_confirmation_tool']=option
            confirmed=execute_profile(option,row,sec_fetcher,end=anchor)
            audit['confirmation_outcome']=confirmed.get('outcome')
            origins=confirmed.get('confirmed_origins',{})
    candidates=sorted(origins.values(),key=lambda p:('investor' not in p.get('source_label',''),p.get('home','')))
    for proof in candidates[:1]:
        home=proof.get('home','')
        if not home or home.rstrip('/')==current_home.rstrip('/'):continue
        fetcher=issuer_factory(urlsplit(home).netloc)
        docs,dated_articles=_issuer_q4_capture(fetcher,cache,home,anchor,window_days=0)
        meta={'status':'examined','dated_articles':dated_articles,'q4_checked':True}
        if not docs:
            docs,meta=_issuer_links_capture(fetcher,{'ir_home':home},anchor,anchor,anchor,max_ir_links=max_docs,max_ir_pages=2)
            meta={**meta,'q4_checked':True}
        # A current or undated page must never be relabeled as an old release.
        dated={d['url']:str(d.get('published') or '')[:10] for d in meta.get('dated_articles',[]) if d.get('url')}
        eligible=[d for d in docs if dated.get(d['url'])==anchor.isoformat()]
        audit.update(status='FOUND' if eligible else 'CONFIRMED_ORIGIN_NO_DATED_RELEASE',origin_proof=proof,home=home,source_receipt=meta,rejected_unproven=len(docs)-len(eligible))
        if eligible:
            capture['docs'].extend(eligible)
            capture['discovery']='ISSUER_IR_ORIGIN_RECOVERY'
            return capture,home
    return capture,None
