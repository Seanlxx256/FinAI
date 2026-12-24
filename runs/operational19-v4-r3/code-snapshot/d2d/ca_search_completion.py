"""GT-free field-source continuation; no model prompts or extraction rules here."""
import copy
from .ca_engine_spec import ENGINE_REQUIRED_FIELDS
from .ca_official_policy import document_issues,field_issues

def field_requests(ticker,cutoff,documents,proposals,policy,events=()):
    by_id={d['document_id']:d for d in documents};requests=[]
    for candidate in [*proposals,*events]:
        action=candidate['action_type'];fields=candidate.get('fields',{});good={}
        for name,value in fields.items():
            if candidate in events or not field_issues(name,value,candidate.get('field_evidence',{}).get(name,{}),by_id,ticker,cutoff,policy):good[name]=value
        missing=[k for k in ENGINE_REQUIRED_FIELDS.get(action,()) if good.get(k) in (None,'',[],{})]
        if missing:requests.append(dict(action_type=action,missing_fields=missing))
    return requests

def combine_receipts(primary,extra):
    """A failed supplementary source never gets hidden by a successful base receipt."""
    output=copy.deepcopy(primary);by={c['source_id']:c for c in output}
    for c in extra:
        if c['source_id'] not in by:
            item=copy.deepcopy(c);output.append(item);by[c['source_id']]=item;continue
        item=by[c['source_id']]
        for key in ('success','window_complete','pagination_complete','parse_complete'):item[key]=item.get(key) is True and c.get(key) is True
        item['budget_exhausted']=bool(item.get('budget_exhausted') or c.get('budget_exhausted'))
        item.setdefault('supplement_checks',[]).append(c)
    return output
