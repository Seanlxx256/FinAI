"""Bind merger identity aliases and signing dates to already-read source clauses."""
import copy,re
from .ca_merger_reextract import DATE,_iso

def repair_merger_context(prediction,docs,cutoff):
    if prediction.get('action_type')!='MERGER_AND_ACQUISITION':return prediction,[]
    out=copy.deepcopy(prediction);audit=[];aliases={};signings=[]
    for d in docs:
        text=d.get('text') or ''
        for m in re.finditer(r"([A-Z][A-Za-z0-9& .'’-]{1,70}?(?:,\s*)?(?:Inc\.|Corporation|Corp\.))\s*\(\s*[“\"']([^”\"']{2,50})[”\"']\s*\)",text):
            aliases.setdefault(m.group(2).lower(),[]).append((m.group(1).strip(),d,m.group(0)))
        for m in re.finditer(r'On\s+('+DATE+r')[^.]{0,180}?entered\s+into\s+an?\s+Agreement\s+and\s+Plan\s+of\s+Merger',text,re.I):
            day=_iso(m.group(1))
            if day==str(cutoff)[:10]:signings.append((day,d,m.group(0)))
    def update(key,value,d,quote):
        old=copy.deepcopy(out['fields'].get(key));out['fields'][key]=value
        out.setdefault('field_status',{})[key]='PRESENT';out.setdefault('field_basis',{})[key]='explicit'
        out.setdefault('quotes',{})[key]=quote
        audit.append(dict(function='repair_merger_context',fields=[key],source_url=d['url'],source_sha256=d['sha256'],source_published_at=d['publication_date'],quote=quote,changes={key:dict(old=old,new=value)}))
    for key in ('acquirer_identity','target_identity','receiving_security'):
        current=(out.get('fields') or {}).get(key)
        if not isinstance(current,str):continue
        candidates=aliases.get(current.strip().lower(),[])
        if len({c[0] for c in candidates})==1:
            name,d,q=candidates[0]
            if name!=current:update(key,name,d,q)
    currency=(out.get('fields') or {}).get('receiving_currency')
    security=(out.get('fields') or {}).get('receiving_security')
    if currency and not re.fullmatch(r'[A-Z]{3}',str(currency)) and isinstance(security,str) and out['fields'].get('stock_term'):
        # An equity label is not a currency. Use only this recipient issuer's
        # explicitly named US listing as contextual currency evidence.
        for d in docs:
            m=re.search(re.escape(security)+r'[^;\n]{0,90}?\(Nasdaq:\s*[A-Z.]+\)',d.get('text') or '',re.I)
            if m:
                update('receiving_currency','USD',d,m.group(0))
                out['field_status']['receiving_currency']='DERIVED'
                out['field_basis']['receiving_currency']='context_derived'
                break
    dates=(out.get('fields') or {}).get('event_dates')
    if signings and isinstance(dates,dict):
        day,d,q=signings[0]
        if dates.get('announcement_date')!=day:update('event_dates',{**dates,'announcement_date':day},d,q)
    return out,audit
