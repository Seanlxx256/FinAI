"""Source-only operational corrections. No GT, ticker cases, URLs-to-answers, or network calls."""
from __future__ import annotations
import copy
import re
from datetime import date,timedelta
from urllib.parse import urlsplit

OPS={'DELISTING','TRADING_SUSPENSION'}
MONTHS={v.lower():i for i,v in enumerate(('January','February','March','April','May','June','July','August','September','October','November','December'),1)}
MON=r'(?:January|February|March|April|May|June|July|August|September|October|November|December)'
DATES=re.compile(r'(?P<m>'+MON+r')\s+(?P<d>\d{1,2})(?:st|nd|rd|th)?\s*,?\s*(?P<y>20\d{2})|(?P<d2>\d{1,2})\s+(?P<m2>'+MON+r')\s*,?\s*(?P<y2>20\d{2})|(?P<iso>20\d{2}-\d{2}-\d{2})',re.I)

def _dates(text):
    result=[]
    for m in DATES.finditer(text):
        try:
            value=date.fromisoformat(m['iso']) if m['iso'] else date(int(m['y'] or m['y2']),MONTHS[(m['m'] or m['m2']).lower()],int(m['d'] or m['d2']))
        except ValueError:continue
        result.append((m.start(),m.end(),value.isoformat()))
    return result

def _mask(text):
    # Keep character offsets identical to the pinned source. Abbreviation periods are not sentence endings.
    pattern=r'\b(?:a\.m\.|p\.m\.|U\.K\.|U\.S\.|Inc\.|Ltd\.)'
    return re.sub(pattern,lambda m:m.group().replace('.',' '),text,flags=re.I)

def _sentences(text):
    masked=_mask(text)
    for m in re.finditer(r'[^.!?;]+(?:[.!?;]|$)',masked,re.S):
        if m.group().strip():yield m.start(),m.end(),text[m.start():m.end()],m.group()

def _proof(doc,lo,hi,**extra):
    return {'source_url':doc['url'],'source_sha256':doc['sha256'],
            'document_id':doc.get('document_id') or doc['sha256'],
            'source_published_at':doc['publication_date'],
            'quote':doc['text'][lo:hi],'span':[lo,hi],**extra}

def _effective_candidates(doc):
    text=doc['text'];candidates=[];anchors=[];rules=[]
    for lo,hi,raw,masked in _sentences(text):
        # Start strictly at the delisting/removal role, then stop at this same sentence.
        direct=re.search(r'\b(?:delisting|removal)\b.{0,240}?\b(?:effective|occur|occurs)\b',masked,re.I|re.S)
        if direct:
            found=_dates(raw[direct.end():])
            if found:
                a,b,value=found[0]
                # A new filing, suspension or reporting-obligation role cannot supply the delisting date.
                between=masked[direct.end():direct.end()+a]
                if not re.search(r'\bForm\s+15\b|\bsuspend(?:ed)?\b|\bderegistered\b|reporting obligations',between,re.I):
                    candidates.append({'value':value,'basis':'explicit','proof':_proof(doc,lo+direct.start(),lo+direct.end()+b),
                                       'disclosure_qualifier':'expected_or_announced_schedule'})
        for form in re.finditer(r'\bForm\s+25\b',masked,re.I):
            before=masked[:form.start()];after=masked[form.end():]
            # Only a filing statement can bind a Form-25 filing date. A Form-15 date cannot be borrowed.
            is_filing=bool(re.search(r'\bfile(?:d|s)?\b.{0,70}?$',before,re.I|re.S))
            if not is_filing:continue
            following=[d for d in _dates(raw) if d[0]>=form.end()]
            preceding=[d for d in _dates(raw) if d[1]<=form.start()]
            chosen=None
            for d in following:
                bridge=masked[form.end():d[0]]
                if len(bridge)<=380 and re.search(r'\bon(?:\s+or\s+about)?\s*$',bridge,re.I) and not re.search(r'\bForm\s+(?!25\b)\d+\b',bridge,re.I):
                    chosen=d;break
            if chosen is None and preceding:
                d=preceding[-1];bridge=masked[d[1]:form.start()]
                if len(bridge)<=110 and re.search(r'\bfiled\s+(?:an?\s+|the\s+)?$',bridge,re.I) and not re.search(r'\bForm\s+\d+\b',bridge,re.I):chosen=d
            if chosen:
                conditional=bool(re.search(r'\b(?:expects?|intends?|plans?|anticipated|on or about|will file)\b',masked,re.I))
                anchors.append({'value':chosen[2],'conditional':conditional,'proof':_proof(doc,lo,hi)})
        rule=re.search(r'\b(?:delisting|removal)\b.{0,230}?\beffective\s+(?P<n>\d{1,2}|ten)\s+(?:calendar\s+)?days?\s+after\b.{0,110}?\bForm\s+25\b',masked,re.I|re.S)
        if rule:
            number=10 if rule['n'].lower()=='ten' else int(rule['n'])
            if 1<=number<=31:rules.append({'days':number,'proof':_proof(doc,lo+rule.start(),lo+rule.end())})
    # Keep each derivation inside one document and require an unambiguous anchor/rule pair.
    if len({x['value'] for x in anchors})==1 and len({x['days'] for x in rules})==1:
        anchor=anchors[0];rule=rules[0];value=(date.fromisoformat(anchor['value'])+timedelta(days=rule['days'])).isoformat()
        lo=min(anchor['proof']['span'][0],rule['proof']['span'][0]);hi=max(anchor['proof']['span'][1],rule['proof']['span'][1])
        candidates.append({'value':value,'basis':'calendar_derived',
          'proof':_proof(doc,lo,hi),
          'disclosure_qualifier':'EXPECTED_CONDITIONAL_ON_PLANNED_FILING' if anchor['conditional'] else 'REPORTED_FILING_PLUS_DISCLOSED_INTERVAL',
          'derivation':{'rule_id':'form25_calendar_days_after_v1','form_25_filing_date':anchor['value'],
                        'calendar_days_after':rule['days'],'business_day_roll':False,
                        'anchor_is_planned':anchor['conditional'],'inputs':[anchor['proof'],rule['proof']]}})
    return candidates

def _market_candidate(doc):
    url=urlsplit(doc['url']);text=doc['text'];flat=' '.join(text.split())
    if url.scheme!='https' or url.hostname not in {'sec.gov','www.sec.gov'} or not url.path.startswith('/files/litigation/suspensions/'):
        return None
    if not re.search(r'SECURITIES AND EXCHANGE COMMISSION',flat,re.I) or not re.search(r'Section\s+12\s*\(k\)',flat,re.I):return None
    operative=re.search(r'trading\s+in\s+the\s+securities\s+of.{0,130}?is\s+suspended\s+for\s+the\s+period',text,re.I|re.S)
    if not operative:return None
    return {'value':'US securities markets','basis':'regulatory_scope_normalized',
            'proof':_proof(doc,operative.start(),min(operative.end()+180,len(text))),
            'normalization_rule_id':'sec12k_trading_scope_v1'}

def repair_operational(prediction,documents,*,cutoff):
    """Consume only previously read, pinned, as-of documents. Return prediction + immutable change audit."""
    action=str((prediction or {}).get('action_type') or '').upper()
    if action not in OPS:return prediction,[]
    out=copy.deepcopy(prediction);observations=[];audit=[]
    for doc in documents:
        published=str(doc.get('publication_date') or '')[:10]
        if not published or published>str(cutoff)[:10] or not doc.get('sha256') or not doc.get('url') or not doc.get('text'):continue
        if action=='DELISTING':
            url=urlsplit(doc['url'])
            # New correction authority is limited to the SEC original documents tested here.
            # Other source paths retain their existing model/research decisions unchanged.
            if url.scheme!='https' or url.hostname not in {'sec.gov','www.sec.gov'} or not url.path.startswith('/Archives/edgar/data/'):continue
            observations.extend(_effective_candidates(doc))
        else:
            candidate=_market_candidate(doc)
            if candidate:observations.append(candidate)
    if not observations:return out,[]
    key='delisting_effective_date' if action=='DELISTING' else 'affected_market'
    if len({o['value'] for o in observations})!=1:
        out.setdefault('operational_conflicts',[]).append({'field':key,'candidates':observations})
        out['case_state']='human_review_required'
        return out,[{'function':'operational_source_conflict','field':key,'decision':'PENDING_REVIEW','candidates':observations}]
    chosen=next((o for o in observations if o['basis']=='explicit'),observations[0])
    before=out.setdefault('fields',{}).get(key);old_status=out.get('field_status',{}).get(key)
    out['fields'][key]=chosen['value']
    if action=='DELISTING':out['fields']['effective_date']=chosen['value']
    out.setdefault('field_status',{})[key]='DERIVED' if chosen['basis']=='calendar_derived' else 'PRESENT'
    out.setdefault('field_basis',{})[key]=chosen['basis']
    out.setdefault('quotes',{})[key]=chosen['proof']['quote']
    out.setdefault('field_evidence',{})[key]=chosen['proof']
    if action=='DELISTING':
        out['field_status']['effective_date']=out['field_status'][key]
        out['field_basis']['effective_date']=chosen['basis']
        out['quotes']['effective_date']=chosen['proof']['quote']
        out['field_evidence']['effective_date']=copy.deepcopy(chosen['proof'])
    else:
        out['fields']['market']=chosen['value']
        out['field_status']['market']='PRESENT'
        out['field_basis']['market']=chosen['basis']
        out['quotes']['market']=chosen['proof']['quote']
        out['field_evidence']['market']=copy.deepcopy(chosen['proof'])
    if chosen.get('derivation'):out.setdefault('field_derivations',{})[key]=chosen['derivation']
    if chosen.get('disclosure_qualifier'):out.setdefault('field_disclosure_qualifiers',{})[key]=chosen['disclosure_qualifier']
    if chosen.get('normalization_rule_id'):out.setdefault('field_normalizations',{})[key]=chosen['normalization_rule_id']
    required=('delisting_effective_date',) if action=='DELISTING' else ('halt_start_at','trading_resumption_at','affected_market','issuer_identity')
    derived=sorted(k for k in required if out.get('field_status',{}).get(k)=='DERIVED')
    out['direct_evidence']=not bool(derived);out['evidence_authority']='includes_derived' if derived else 'direct_only'
    if isinstance(out.get('confidence'),dict):
        out['confidence'].update(direct_evidence=not bool(derived),evidence_authority=out['evidence_authority'],derived_fields=derived)
        if derived:out['confidence']['level']='MEDIUM'
    entry={'function':'operational_source_reextract_v5','field':key,'old':before,'new':chosen['value'],
           'fields':[key],'source_url':chosen['proof']['source_url'],'source_sha256':chosen['proof']['source_sha256'],
           'source_published_at':chosen['proof']['source_published_at'],'changes':{key:{'old':before,'new':chosen['value']}},
           'old_status':old_status,'new_status':out['field_status'][key],'basis':chosen['basis'],
           'source':chosen['proof'],'derivation':chosen.get('derivation'),
           'reason':'Bind date to delisting role and disclosed Form-25 rule' if action=='DELISTING' else 'SEC 12(k) market scope; issuer security name is not a market'}
    if before!=chosen['value'] or old_status!=out['field_status'][key]:audit.append(entry)
    out.setdefault('operational_repair_evidence',[]).append(entry)
    return out,audit
