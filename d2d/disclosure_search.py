"""Optional GDELT document-index search. Results are navigation leads only."""
from datetime import datetime,time,timedelta,timezone
import json
import re
import time as walltime
from urllib.parse import parse_qs,urlencode,urlsplit
from zoneinfo import ZoneInfo
from .content.decode import inflate
from .model import SourceType
from .research_tools import action,classified,legal,ranked
from .snapshots import pinned_pair

HOST='api.gdeltproject.org'
BASE='https://'+HOST+'/api/v2/doc/doc'
def query_url(host,words,start,end):
    if (not re.fullmatch(r'(?=.{1,253}$)[a-z0-9.-]+',host) or not re.fullmatch(r'[a-zA-Z ]{3,80}',words)
            or len(words.split())>8):raise ValueError('invalid search parameters')
    tz=ZoneInfo('America/New_York')
    utc=lambda v: v.astimezone(timezone.utc).strftime('%Y%m%d%H%M%S')
    return BASE+'?'+urlencode(dict(query=f'{words.strip()} domainis:{host}',mode='ArtList',format='json',maxrecords=15,
                               startdatetime=utc(datetime.combine(start,time.min,tz)),
                               enddatetime=utc(datetime.combine(end+timedelta(days=1),time.min,tz)-timedelta(seconds=1)),
                               sort='DateDesc'))

def search_options(host,start,end):
    return [action('search_official_domain',query_url(host,phrase,start,end),'Search '+host+' for '+phrase,
                   'configured GDELT DOC index',rank,kind_hint=host)
            for phrase,rank in [('dividend',77),('quarterly results',54)]]

def refine(spec,words,start,end):
    """The planner supplies ordinary search words. Host, date and provider are fixed by code."""
    if not isinstance(words,str) or not words.strip():return spec
    u=query_url(spec['kind_hint'],words,start,end)
    return action('search_official_domain',u,'Search '+spec['kind_hint']+' for '+words,
                  spec['origin'],spec['rank'],kind_hint=spec['kind_hint'])

def available(fetcher):
    return fetcher is not None and time_left(fetcher)<=0

def time_left(fetcher):
    until=getattr(fetcher,"_research_index_until",0)
    return max(0,until-walltime.monotonic())

def _failed(fetcher,status):
    n=getattr(fetcher,"_research_index_failures",0)+1
    fetcher._research_index_failures=n
    if n>=2 or status in (401,403,429):fetcher._research_index_until=walltime.monotonic()+900

def execute_index(spec,homes,fetcher,start,end):
    url=spec['url'];host=spec['kind_hint']
    if host not in homes:raise ValueError('search outside registered scope')
    raw_query=parse_qs(urlsplit(url).query).get('query',[''])[0]
    suffix=' domainis:'+host
    if not raw_query.endswith(suffix) or url!=query_url(host,raw_query[:-len(suffix)],start,end):
        raise ValueError('unapproved search endpoint')
    if not available(fetcher):return dict(url=url,sha256=None,outcome='index_cooldown',options=[],candidate=None,lead=None)
    doc=fetcher.fetch(url,source_type=SourceType.VENDOR,step='research_search_index')
    obs=dict(url=url,sha256=doc.sha256 or None,outcome=doc.error or 'index_unavailable',options=[],candidate=None,lead=None)
    if not doc.ok or not doc.sha256:
        _failed(fetcher,doc.http_status)
        return obs
    raw,_,_=pinned_pair(fetcher.cache_dir,url,doc.sha256)
    try:
        data=json.loads(inflate(raw,max_bytes=2_000_000)[0])
        if not isinstance(data,dict) or not isinstance(data.get('articles'),list):raise ValueError('index payload')
    except (ValueError,TypeError,RecursionError):
        obs['outcome']='unusable_search_response';_failed(fetcher,doc.http_status);return obs
    fetcher._research_index_failures=0
    for hit in data['articles'][:15]:
        if not isinstance(hit,dict) or not isinstance(hit.get('title'),str) or not isinstance(hit.get('url'),str):continue
        if urlsplit(hit['url']).netloc!=host or not (target:=legal(homes[host],hit['url'])):continue
        # The search service's seen date and snippet cannot establish any event fact or publication day.
        opt=classified(target,hit['title'],doc.sha256,start,end)
        if opt:obs['options'].append(opt)
    obs.update(outcome='search_results' if obs['options'] else 'no_eligible_search_results',options=ranked(obs['options']))
    return obs
