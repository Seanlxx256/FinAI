"""Preserve source-reported execution periods instead of mixing monthly and quarterly prices."""
import copy,re
from datetime import date
from decimal import Decimal
from .ca_merger_reextract import MONTH,MONTHS

_PERIOD=(r'(?P<period>(?P<m1>'+MONTH+r')\s+(?P<d1>\d{1,2})(?:,\s*(?P<y1>\d{4}))?\s*[-–]\s*'
         r'(?:(?P<m2>'+MONTH+r')\s+)?(?P<d2>\d{1,2}),\s*(?P<y2>\d{4}))')
_ROW=re.compile(_PERIOD+r'\s+(?P<quantity>[\d,]+(?:\.\d+)?)\s+\$\s*(?P<price>[\d,]+(?:\.\d+)?)',re.I)

def execution_period_predictions(prediction,docs,cutoff):
    fields=prediction.get('fields') or {}
    if prediction.get('action_type')!='BUYBACK_OR_TENDER' or str(fields.get('event_stage','')).lower() not in {'execution','executed','completion','completed','settlement'}:
        return [],[]
    anchor=date.fromisoformat(str(cutoff)[:10]);candidates={};audit=[]
    for doc in docs:
        if not doc.get('publication_date') or str(doc['publication_date'])[:10]>anchor.isoformat():continue
        text=doc.get('text') or ''
        header=re.search(r'Total Number of Shares Purchased\s*(?:\(\d+\)\s*)?Average Price Paid per Share',text,re.I)
        if not header:continue
        tail=text[header.end():header.end()+1800]
        total=re.search(r'\bTotal\s+([\d,]+(?:\.\d+)?)\s+',tail,re.I)
        if not total:continue
        table=tail[:total.end()+90]
        # An explicitly reported total-row price already belongs to the primary execution.
        if re.search(r'\bTotal\s+[\d,]+(?:\.\d+)?\s+\$\s*[\d,.]+',table,re.I):continue
        matches=list(_ROW.finditer(tail[:total.start()]))
        if not 1<=len(matches)<=3:continue
        if sum(Decimal(m['quantity'].replace(',','')) for m in matches)!=Decimal(total[1].replace(',','')):continue
        for m in matches:
            try:
                end=date(int(m['y2']),MONTHS[m['m2'][:3].lower()] if m['m2'] else MONTHS[m['m1'][:3].lower()],int(m['d2']))
                start=date(int(m['y1'] or m['y2']),MONTHS[m['m1'][:3].lower()],int(m['d1']))
            except ValueError:continue
            if not (start<=end<=anchor and (end-start).days<=62 and (anchor-end).days<=180):continue
            period={'start':start.isoformat(),'end':end.isoformat()};key=(period['start'],period['end'])
            price='$'+m['price'].replace(',','')+' per share'
            out=copy.deepcopy(prediction);f=out['fields'];f['buyback_price']=price;f['execution_period']=period
            # A quarter-level ratio cannot be silently inherited by a monthly observation.
            f['buyback_ratio']=None
            for k in ('buyback_price','execution_period'):
                out.setdefault('field_status',{})[k]='PRESENT';out.setdefault('field_basis',{})[k]='explicit'
            out.setdefault('field_status',{})['buyback_ratio']='UNRESOLVED'
            out.setdefault('field_basis',{}).pop('buyback_ratio',None);out.setdefault('quotes',{}).pop('buyback_ratio',None)
            out['quotes']['buyback_price']=m.group(0);out['quotes']['execution_period']=m['period']
            out['execution_period_evidence']={'source_url':doc['url'],'source_sha256':doc['sha256'],'source_published_at':doc['publication_date'],'table_header':header.group(0),'row_quote':m.group(0),'quantity_as_reported':m['quantity']}
            candidates.setdefault(key,[]).append(out)
    results=[]
    for key,options in candidates.items():
        if len({p['fields']['buyback_price'] for p in options})!=1:
            audit.append({'function':'execution_period_conflict','execution_period':list(key),'state':'human_review_required'});continue
        out=options[0];results.append(out);proof=out['execution_period_evidence']
        audit.append({'function':'execution_period_prediction','fields':['buyback_price','execution_period'],**proof})
    return results,audit

def clear_unbound_aggregate(prediction,docs,periods):
    if not periods or not (prediction.get('fields') or {}).get('buyback_price'):
        return prediction,[]
    quote=str((prediction.get('quotes') or {}).get('buyback_price') or '')
    grounded=any(quote and re.sub(r'\s+',' ',quote).strip() in re.sub(r'\s+',' ',d.get('text') or '') for d in docs)
    # Keep an independently quoted narrative aggregate, not an EPS/table label.
    if grounded and re.search(r'repurchas',quote,re.I) and re.search(r'average\s+price[^.]{0,50}\$[\d,.]+\s+per\s+share',quote,re.I):
        return prediction,[]
    out=copy.deepcopy(prediction);old=out['fields']['buyback_price'];out['fields']['buyback_price']=None
    out.setdefault('field_status',{})['buyback_price']='UNRESOLVED'
    out.setdefault('field_basis',{}).pop('buyback_price',None);out.setdefault('quotes',{}).pop('buyback_price',None)
    out['case_state']='human_review_required'
    out.setdefault('issues',[]).append('aggregate_buyback_price_not_bound_to_reported_execution_period')
    return out,[{'function':'clear_unbound_aggregate_price','fields':['buyback_price'],'changes':{'buyback_price':{'old':old,'new':None}},'reason':'Only explicitly scoped execution-period prices supported by the reported table; aggregate retained as unresolved.'}]
