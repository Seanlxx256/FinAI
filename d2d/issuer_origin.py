"""Resolve website leads through a pinned listing-exchange security profile."""
from html.parser import HTMLParser
import json
import re
from urllib.parse import urlsplit

from .content.decode import decode_text, inflate
from .content.parse import parse_document
from .model import SourceType
from .research_tools import action, legal
from .snapshots import pinned_pair
from .sources.sec import ARCHIVE, SecAdapter
from .textutil import parse_date


TOOL = 'confirm_issuer_origin'
FILING_TOOL = 'confirm_issuer_origin_from_filing'
EXCHANGES = {
    'Nasdaq': 'https://www.nasdaq.com/market-activity/stocks/{lower}',
    'NYSE': 'https://www.nyse.com/quote/XNYS:{ticker}',
    'NYSE American': 'https://www.nyse.com/quote/XASE:{ticker}',
}
_LABELS = {'company website','corporate website','issuer website','investor relations website'}
_HOST = re.compile(r'(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}')
_DECLARED_SITE = re.compile(
    r'\b(?:(?:our|the company[’\']s|the registrant[’\']s)\s+|we\s+maintain\s+an?\s+)(?P<label>investor relations website|'
    r'corporate website|website|internet website)\s+(?:is(?: located)? at|is|at)\s+'
    r'(?P<url>(?:https://|www\.)[^\s<>")]{3,300})',re.I)


def _identity(row, cache):
    sec = row['sec']
    if sec.get('status')!='examined' or not sec.get('identity_sha256'):
        return None
    try:
        ticker = row['ticker']
        if not re.fullmatch(r'[A-Z0-9][A-Z0-9.-]{0,11}',ticker):
            return None
        cik = int(sec['cik'])
        url = f'https://data.sec.gov/submissions/CIK{cik:010d}.json'
        raw, meta, _ = pinned_pair(cache,url,sec['identity_sha256'])
        data = json.loads(raw)
        symbols = data['tickers']
        if (meta['http_status']!=200 or int(data['cik'])!=cik or not isinstance(symbols,list)
                or symbols.count(ticker)!=1 or not isinstance(data['name'],str) or not data['name'].strip()):
            return None
        return data,{'url':url,'sha256':sec['identity_sha256']}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return None


def profile_option(row, cache):
    identity = _identity(row,cache)
    if identity:
        data,reference = identity
        exchanges = data.get('exchanges')
        if isinstance(exchanges,list) and len(exchanges)==len(data['tickers']):
            venue=exchanges[data['tickers'].index(row['ticker'])]
            if isinstance(venue,str) and (source:=EXCHANGES.get(venue)):
                url=source.format(ticker=row['ticker'],lower=row['ticker'].lower())
                return action(TOOL,url,'Confirm company website with listing exchange',reference['sha256'],115)
    return None


def filing_option(row,cache,end):
    identity = _identity(row,cache)
    if not identity:
        return None
    data,reference=identity
    try:
        filings=SecAdapter._recent(data)
    except (TypeError,KeyError,IndexError,AttributeError):
        return None
    for f in sorted(filings,key=lambda f:str(f.get('filingDate') or ''),reverse=True):
        day=parse_date(str(f.get('filingDate') or ''))
        accession=f.get('accessionNumber') or ''
        primary=f.get('primaryDocument') or ''
        if (f.get('form') in ('10-K','20-F','40-F') and day and day<=end
                and isinstance(accession,str) and re.fullmatch(r'\d{10}-\d{2}-\d{6}',accession)
                and isinstance(primary,str) and re.fullmatch(r'[A-Za-z0-9_.-]+\.html?',primary,re.I)):
            url=ARCHIVE.format(cik=int(data['cik']),acc=accession.replace('-',''))+primary
            return action(FILING_TOOL,url,'Confirm company website from its SEC annual filing',reference['sha256'],114)
    return None


class ProfileLinks(HTMLParser):
    """Read only anchors and headings from main content, outside navigation."""
    def __init__(self):
        super().__init__()
        self.in_main = False
        self.ignored = []
        self.current = None
        self.headings = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag=='main':
            self.in_main = True
        if tag in ('script','style','template','header','footer','nav','aside'):
            self.ignored.append(tag)
        if self.in_main and not self.ignored and tag in ('h1','a'):
            self.current = (tag,attr,[])

    def handle_data(self, data):
        if self.current and not self.ignored:
            self.current[2].append(data)

    def handle_endtag(self, tag):
        if tag=='main':
            self.in_main = False
        if self.ignored and tag==self.ignored[-1]:
            self.ignored.pop()
        if self.current and self.current[0]==tag:
            _, attr, parts = self.current
            label = ' '.join(' '.join(parts).casefold().split())
            if tag=='h1':
                self.headings.append(label)
            elif label in _LABELS and attr.get('href'):
                self.links.append((label,attr['href']))
            self.current = None


def _words(value):
    return re.findall(r'[a-z0-9]+',value.casefold())


def _public_target(href):
    try:
        parts=urlsplit(href)
        target=legal(href,href)
        if (parts.scheme=='https' and target and _HOST.fullmatch(parts.netloc)
                and not (parts.query or parts.fragment or parts.netloc.endswith(('.local','.localhost','.internal')))
                and parts.netloc not in ('www.nasdaq.com','www.nyse.com','www.sec.gov','data.sec.gov')):
            return target
    except ValueError:
        pass
    return None


def pinned_origins(cache, row, url, sha, end=None):
    identity = _identity(row,cache)
    profile=profile_option(row,cache)
    filing=filing_option(row,cache,end) if end is not None else None
    if not identity or url not in {x['url'] for x in (profile,filing) if x}:
        return {}
    data, reference = identity
    raw, meta, _ = pinned_pair(cache,url,sha)
    max_bytes=8_000_000 if filing and url==filing['url'] else 3_000_000
    if meta['http_status']!=200 or len(raw)>max_bytes:
        return {}
    parsed = parse_document(raw,url=url,content_type=meta.get('content_type',''),
                            content_encoding=meta.get('content_encoding',''),http_status=200)
    if parsed['format']!='html' or parsed['quality_status']!='ok':
        return {}
    if filing and url==filing['url']:
        matches={}
        for m in _DECLARED_SITE.finditer(parsed['text']):
            value=m['url'].rstrip('.,;:')
            target=_public_target('https://'+value if value.lower().startswith('www.') else value)
            if target:
                host=urlsplit(target).netloc
                matches.setdefault(host,dict(home=target,source_label=m['label'].lower(),
                    profile_url=url,profile_sha256=sha,security_identity=reference,
                    quote=m.group(),span=list(m.span())))
        # A unique explicitly designated IR site outranks a corporate subsite
        # (for example sustainability). Conflicting IR domains still require review.
        investor={h:p for h,p in matches.items() if p['source_label']=='investor relations website'}
        if investor:
            return investor if len(investor)==1 else {}
        return matches if len(matches)==1 else {}
    body, _, _ = inflate(raw,meta.get('content_encoding',''),max_bytes=3_000_000)
    parser = ProfileLinks()
    parser.feed(decode_text(body,meta.get('content_type',''))['text'])
    issuer = _words(data['name'])
    ticker = row['ticker'].lower()
    if len(parser.headings)!=1 or _words(parser.headings[0])[:len(issuer)]!=issuer or not re.search(
            rf'\(\s*{re.escape(ticker)}\s*\)\s*$',parser.headings[0]):
        return {}
    by_label = {}
    for label, href in parser.links:
        if target:=_public_target(href):
            by_label.setdefault(label,set()).add(target)
    if any(len(targets)>1 for targets in by_label.values()):
        return {}
    companies = set().union(*(targets for label,targets in by_label.items() if label!='investor relations website'))
    if len(companies)>1:
        return {}
    origins = {}
    for label, targets in sorted(by_label.items()):
        home, = targets
        origins[urlsplit(home).netloc] = dict(home=home,source_label=label,profile_url=url,profile_sha256=sha,
                                              security_identity=reference)
    return origins


def execute_profile(spec, row, fetcher, end=None):
    from_filing=spec['tool']==FILING_TOOL
    expected=filing_option(row,fetcher.cache_dir,end) if from_filing else profile_option(row,fetcher.cache_dir)
    if spec!=expected:
        raise ValueError('exchange profile does not match the pinned issuer identity')
    url = spec['url']
    doc = fetcher.fetch(url,source_type=SourceType.REGULATOR if from_filing else SourceType.EXCHANGE,
                        step='research_'+spec['tool'])
    obs = dict(url=url,sha256=doc.sha256 or None,outcome=doc.error or 'issuer_origin_unconfirmed',
               options=[],candidate=None,lead=None,origin_profile={'url':url,'sha256':doc.sha256 or None})
    if doc.ok and doc.sha256:
        origins = pinned_origins(fetcher.cache_dir,row,url,doc.sha256,end)
        if origins:
            obs.update(outcome='issuer_origin_confirmed',confirmed_origins=origins)
    return obs
