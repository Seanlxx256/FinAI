"""Operational CA field aliases, with no invented resumption or price factor."""
import copy
REQUIRED={'DELISTING':('last_trading_date','delisting_effective_date','affected_exchange','issuer_identity'),
          'TRADING_SUSPENSION':('halt_start_at','trading_resumption_at','affected_market','issuer_identity')}
ALIASES={'DELISTING':{'delisting_effective_date':'effective_date','affected_exchange':'exchange'},
         'TRADING_SUSPENSION':{'halt_start_at':'suspension_start','regulatory_suspension_end_at':'suspension_end','affected_market':'market'}}

def normalize_operational(prediction,not_disclosed=()):
    out=copy.deepcopy(prediction);action=out['action_type'];fields=out.setdefault('fields',{});quotes=out.setdefault('quotes',{})
    for canonical,legacy in ALIASES.get(action,{}).items():
        if fields.get(canonical) is None and fields.get(legacy) is not None:
            fields[canonical]=fields[legacy]
            if quotes.get(legacy):quotes[canonical]=quotes[legacy]
    out['price_adjustment_effect']='TRADING_STATUS_ONLY'
    out['date_precision']={k:'day' if isinstance(v,str) and len(v)==10 else 'timestamp' for k,v in fields.items() if k.endswith('_at') and v}
    return out

def archive_contract(reference):
    action=reference['action_type'];old=reference.get('archive_fields',{});statuses=reference.get('archive_field_status',{});out={}
    for field in REQUIRED[action]:
        original=ALIASES[action].get(field,field)
        if field=='issuer_identity':
            out[field]={'value':{'ticker':reference['ticker'],**({'cik':reference['cik']} if reference.get('cik') else {})},'status':'PRESENT','basis':'existing_security_identity'};continue
        value=old.get(original)
        status='PRESENT' if value is not None else 'NOT_DISCLOSED_AT_ANNOUNCEMENT' if statuses.get(original)=='not_disclosed_at_announcement' else 'UNRESOLVED'
        out[field]={'value':value,'status':status,'inherited_from':original,'source_url':reference.get('source',{}).get('url')}
        if value is not None and field.endswith('_at'):out[field]['precision']='day' if len(str(value))==10 else 'timestamp'
    return out


def extract_operational_fields(action, text, original):
    """Role-bound dates and exchange scope; other nine extractors are untouched."""
    import re
    from .sources.ca_extract import dates_in
    out = dict(original)
    roles = ({"last_trading_date": r"(?:last|final)\s+(?:(?:day|date)\s+of\s+)?trading|last\s+trading\s+(?:day|date)",
              "effective_date": r"(?:delisting|removal|cancellation)[^.]{0,90}?effective|effective[^.]{0,60}?(?:delisting|removal|cancellation)"}
             if action == "DELISTING" else
             {"suspension_start": r"(?:for\s+the\s+period[^.]{0,60}?)?from[^.]{0,70}?(?:on\s+)?(?=[A-Z][a-z]+\s+\d)",
              "suspension_end": r"through|until",
              "trading_resumption_at": r"(?:trading[^.]{0,40}?(?:resume[sd]?|reopen[sed]*))|(?:resumption\s+of\s+trading)"})
    # Remove the legacy first-two-dates fallback: a document heading is not a start date.
    for key in roles: out.pop(key, None)
    for key, pattern in roles.items():
        for match in re.finditer(pattern, text, re.I):
            clause = text[match.start():match.end()+160]
            dates = list(dates_in(clause))
            if dates:
                out[key] = dates[0][2]
                break
    if action == "DELISTING":
        # The affected listing can be ASX/LSE even when Nasdaq is also mentioned.
        names = r"NYSE American|New York Stock Exchange|NYSE|Nasdaq|Australian Securities Exchange|ASX|London Stock Exchange|LSE|Cboe|TSX"
        candidates=[]
        for m in re.finditer(names,text,re.I):
            left = text.rfind(".", 0, m.start()) + 1
            right = text.find(".", m.end())
            section=text[max(left,m.start()-100):min(right if right>=0 else len(text),m.end()+100)]
            if re.search(r"delist|remov|cancel",section,re.I):
                candidates.append(m.group())
        mapping={"australian securities exchange":"ASX","london stock exchange":"LSE","new york stock exchange":"NYSE"}
        normalized={mapping.get(x.lower(),x.upper() if x.lower() in {"asx","lse","nyse","tsx"} else x) for x in candidates}
        out.pop("exchange",None)
        if len(normalized)==1:out["exchange"]=normalized.pop()
    return normalize_operational({"action_type":action,"fields":out})["fields"]


def family_model_client(shared, action, directory):
    """New operational research cannot consume other families' model allowance."""
    if shared is None or action not in REQUIRED:
        return shared
    from .ai.shared_client import SharedClient
    from pathlib import Path
    return SharedClient(Path(directory) / (action + "-model-budget.sqlite"),
                        shared.client, calls=shared.calls, tokens=shared.tokens)
