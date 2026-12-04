"""Optional disclosure search providers. Results are navigation leads only."""
from datetime import datetime,time,timedelta,timezone
import json
import re
import time as walltime
from urllib.parse import parse_qs,urlencode,urlsplit
from zoneinfo import ZoneInfo
from .content.decode import inflate
from .model import SourceType
from .research_tools import action,classified,legal,ranked
from .snapshots import pinned_pair, preserve, url_base
from .transport import source_opener

HOST='api.gdeltproject.org'
BASE='https://'+HOST+'/api/v2/doc/doc'
BRAVE_HOST = 'api.search.brave.com'
BRAVE_PATH = '/res/v1/web/search'
BRAVE_BASE = f'https://{BRAVE_HOST}{BRAVE_PATH}'
WEB_ACTION = 'search_disclosure_web'


def brave_opener(api_key):
    """Send the credential only to the fixed search endpoint, without redirects."""
    open_url = source_opener(restrict_redirects=True)

    def send(request, *, timeout):
        url = urlsplit(request.full_url)
        if (url.scheme, url.netloc, url.path) == ('https', BRAVE_HOST, BRAVE_PATH):
            request.add_unredirected_header('X-Subscription-Token', api_key)
        return open_url(request, timeout=timeout)

    return send


def _web_url(ticker, hint, start, end):
    if not re.fullmatch(r'[A-Z][A-Z0-9.-]{0,11}', ticker):
        raise ValueError('invalid search ticker')
    if not re.fullmatch(r'[A-Za-z0-9 ]{3,100}', hint) or not 1 <= len(hint.split()) <= 12:
        raise ValueError('invalid disclosure search terms')
    return BRAVE_BASE + '?' + urlencode(dict(q=f'{ticker} {hint}', count=12,
                                             freshness=f'{start}to{end}'))


def web_option(ticker, start, end, hint='investor relations cash dividend announcement'):
    return action(WEB_ACTION, _web_url(ticker, hint, start, end), 'Search the web for ' + hint,
                  'Brave Search', 98, kind_hint=ticker)


def refine_web(spec, hint, start, end):
    return {**spec, **web_option(spec['kind_hint'], start, end, hint), 'rank': spec['rank']}


def execute_web(spec, homes, fetcher, ticker, start, end):
    url = spec['url']
    query = parse_qs(urlsplit(url).query).get('q', [''])[0]
    prefix = ticker + ' '
    if (spec['kind_hint'] != ticker or not query.startswith(prefix)
            or url != _web_url(ticker, query[len(prefix):], start, end)):
        raise ValueError('unapproved disclosure search')
    obs = dict(url=url, sha256=None, outcome='index_cooldown', options=[], candidate=None,
               lead=None, provider='brave', unregistered_leads=[])
    if not available(fetcher):
        return obs
    doc = fetcher.fetch(url, source_type=SourceType.VENDOR, step='research_search_web')
    obs.update(sha256=doc.sha256 or None, outcome=doc.error or 'index_unavailable')
    if not doc.ok or not doc.sha256:
        _failed(fetcher, doc.http_status)
        return obs
    raw, meta, _ = pinned_pair(fetcher.cache_dir, url, doc.sha256)
    if fetcher.mode != 'replay':
        preserve(url_base(fetcher.cache_dir, url), raw, meta)
    try:
        data = json.loads(inflate(raw, max_bytes=2_000_000)[0])
        if not isinstance(data, dict):
            raise ValueError('index payload')
        results = data.get('web', {}).get('results', [])
        if not isinstance(results, list):
            raise ValueError('index hits')
    except (AttributeError, ValueError, TypeError, RecursionError):
        obs['outcome'] = 'unusable_search_response'
        _failed(fetcher, doc.http_status)
        return obs
    fetcher._research_index_failures = 0
    for position, hit in enumerate(results[:12], 1):
        if not isinstance(hit, dict) or not isinstance(hit.get('title'), str):
            continue
        target = hit.get('url')
        if not isinstance(target, str):
            continue
        try:
            host = urlsplit(target).netloc
            target = legal(homes.get(host, target), target)
        except ValueError:
            continue
        if not target:
            continue
        option = classified(target, hit['title'], doc.sha256, start, end)
        if not option:
            continue
        if host in homes:
            obs['options'].append({**option, 'search_rank': position})
        else:
            obs['unregistered_leads'].append(dict(url=target, label=option['label'], search_rank=position))
    obs['options'] = ranked(obs['options'])
    obs['outcome'] = ('search_results' if obs['options'] else
                      'unregistered_origin_leads' if obs['unregistered_leads'] else 'no_eligible_search_results')
    return obs
def query_url(host,words,start,end):
    if (not re.fullmatch(r'(?=.{1,253}$)[a-z0-9.-]+',host) or not re.fullmatch(r'[a-zA-Z0-9 ]{3,80}',words)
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

def publisher_search_option(name,start,end):
    """Use regulator identity words to scope a search for issuer-attributed releases."""
    suffixes={"inc","incorporated","corp","corporation","company","limited","ltd","plc","llc","co"}
    words=[word for word in re.findall(r"[A-Za-z]{2,}",name) if word.casefold() not in suffixes][:4]
    if not words:
        return None
    query=" ".join([*words,"quarterly","results"])
    if len(query)>80:
        return None
    return action("search_publisher_index",query_url("www.nasdaq.com",query,start,end),
                  "Locate issuer releases on the Nasdaq index","configured GDELT DOC index",78,kind_hint="www.nasdaq.com")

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

def execute_index(spec,homes,fetcher,start,end,*,attributed=False):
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
        try:
            target=legal(homes[host],hit['url']) if urlsplit(hit['url']).netloc==host else None
        except ValueError:
            continue
        if not target:continue
        if attributed:
            from .release_recovery import release_url
            if release_url(target):
                opt=classified(target,hit['title'],doc.sha256,start,end)
                if opt:
                    obs['options'].append(action("read_attributed_release",target,hit['title'],doc.sha256,opt['rank']))
            continue
        # The search service's seen date and snippet cannot establish any event fact or publication day.
        opt=classified(target,hit['title'],doc.sha256,start,end)
        if opt:obs['options'].append(opt)
    obs.update(outcome='search_results' if obs['options'] else 'no_eligible_search_results',options=ranked(obs['options']))
    return obs
