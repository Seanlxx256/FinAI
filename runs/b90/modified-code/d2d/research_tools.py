"""Read-only issuer research tools. Navigation artifacts never become CA evidence."""
from datetime import date
from functools import lru_cache
from html.parser import HTMLParser
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from xml.etree import ElementTree as ET

from .content.decode import inflate, decode_text
from .dividend_registry import html_registry_rows, registry_rows
from .disclosure_inputs import exact_day, feed_entries, origin_link, preferred_headline
from .model import SourceDocument, SourceType
from .net import normalize_url, public_location
from .snapshots import pinned_pair
from .sources.issuer import link_date
from .sources.sec import SecAdapter
from .transport import source_opener
from .us_discovery import _candidate, _issuer_publication, _stale_candidate

TYPES={"read_release","search_archive","search_feed","search_sitemap","search_site"}
_NEWS=re.compile(r"\b(?:news(?:room)?|press releases?|financial releases?|media releases?|financial reports?|financial results|investor relations|quarterly results|earnings)\b",re.I)
_RATE=re.compile(r"\b(?:dividends?|distributions?)\b",re.I)
_BACKGROUND=re.compile(r"dividend (?:history|calculator|reinvestment|yield|policy)|(?:historical|past) dividends",re.I)
_DIVIDEND_HISTORY=re.compile(r"\b(?:dividends? (?:and stock |payment )?history|(?:cash )?distribution history|(?:historical|past) dividends)\b",re.I)
DIVIDEND_REGISTRY_READ = 'read_issuer_dividend_registry'
_INVESTOR_FAQ=re.compile(r"\b(?:faq|faqs|frequently asked questions)\b",re.I)
_CURRENT_ARCHIVE = re.compile(r'^(?:latest news|all news|company news|newsroom|press releases|all press releases|investor news)$',re.I)
_SITEMAP_DISCLOSURE = re.compile(r'\b(?:investors?|ir|press|news(?:room)?|dividends?|financial|releases?)\b',re.I)
_SITEMAP_GENERAL = re.compile(r'/(?:[a-z]{2}(?:-[a-z]{2})?/)?sitemap(?:[-_.]?(?:index|\d+))?(?:\.xml)?/?$',re.I)
_ACTION=re.compile(r"\b(?:declar\w+|announc\w+|authori[sz]\w+|quarterly|regular|special|approv\w+|increase\w*|board|payable|cash|results|earnings)\b",re.I)
_DENY_PATH=re.compile(r'/(?:login|logout|signin|subscribe|unsubscribe|cart|checkout|account|auth)(?:[/?]|$)',re.I)
_ASSET=re.compile(r'\.(?:png|gif|svg|jpe?g|zip|exe|js|css|mp[34]|docx?|xlsx?)$',re.I)
_ENTRY_DATE=re.compile(r'^\s*Published(?:\s+on)?\s*:?[ \t]+([^|]+?)(?:\s*\|.*)?$',re.I)

def issuer_fetcher_factories(fetcher):
    """Build the same direct and confirmed-origin transports for all runners."""
    def scoped(allow_proxy):
        @lru_cache(maxsize=None)
        def bind(host):
            return fetcher(allowed_hosts={host},timeout=6,content_parse=True,
                           access_route="issuer-confirmed" if allow_proxy else "issuer-public-direct",
                           opener=source_opener(restrict_redirects=True,public_only=True,
                                                allow_configured_proxy=allow_proxy))
        return bind
    return scoped(False),scoped(True)

def legal(home,url):
    """Constrain both proposed and executed links to the registered publisher."""
    if not isinstance(url,str) or not url or len(url)>2050 or any(ord(c)<32 for c in url):return None
    try:
        u=origin_link(home,url)
        if not u:return None
        p=urlsplit(u)
        if '\\' in u or _DENY_PATH.search(p.path) or _ASSET.search(p.path):return None
        return normalize_url(u)
    except (ValueError,UnicodeError):return None

def action(kind,url,label,source,rank,*,published=None,kind_hint=None):
    key=hashlib.sha256((kind+'\n'+url).encode()).hexdigest()[:16]
    return dict(id=key,tool=kind,url=url,label=' '.join((label or '').split())[:160],
                origin=source,rank=rank,published=published,kind_hint=kind_hint)

class Links(HTMLParser):
    def __init__(self):
        super().__init__();self.items=[];self.anchor=None;self.form=None;self.search=[];self.feeds=[]
        self.article=None;self.dated_articles=[];self.article_copies=[]
        self.in_head=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='head':
            self.in_head=True
        if tag=='link' and self.in_head and a.get('href'):
            rel=(a.get('rel') or '').lower().split()
            media=(a.get('type') or '').lower()
            language=(a.get('hreflang') or '').lower().split('-', 1)[0]
            if 'canonical' in rel or ('alternate' in rel and media=='text/html' and language in ('', 'en')):
                self.article_copies.append((a['href'], 'canonical' if 'canonical' in rel else 'alternate'))
        if tag=='article':
            self.article=([],set())
        if self.article is not None and (a.get('itemprop') or '').lower()=='datepublished':
            if day:=exact_day(a.get('datetime') or a.get('content')):
                self.article[1].add(day)
        if tag=='a' and a.get('href'):self.anchor=[a['href'],a.get('aria-label') or a.get('title') or '']
        if tag=='link' and 'alternate' in (a.get('rel') or '').lower().split() and (a.get('type') or '').lower() in ('application/rss+xml','application/atom+xml') and a.get('href'):
            self.feeds.append(a['href'])
        if tag=='form':
            self.form=(a.get('action') or '',[]) if (a.get('method') or 'get').lower()=='get' else None
        if tag=='input' and self.form is not None:
            name=a.get('name') or ''
            if (a.get('type') or 'text').lower() in ('text','search') and name.lower() in ('q','s','search','query','keyword','keywords','searchtext','searchterm'):
                self.form[1].append(name)
    def handle_data(self,t):
        if self.anchor and len(self.anchor[1])<300:self.anchor[1]+=' '+t
        if self.article is not None and (match:=_ENTRY_DATE.fullmatch(t)):
            if day:=exact_day(match[1]):
                self.article[1].add(day)
    def handle_endtag(self,tag):
        if tag=='head':
            self.in_head=False
        if tag=='a' and self.anchor:
            self.items.append(tuple(self.anchor))
            if self.article is not None:self.article[0].append(self.anchor[0])
            self.anchor=None
        if tag=='article' and self.article is not None:
            hrefs,days=self.article
            if hrefs and days:self.dated_articles.append((hrefs,days))
            self.article=None
        if tag=='form' and self.form is not None:
            if len(self.form[1])==1:self.search.append((self.form[0],self.form[1][0]))
            self.form=None

def terms(url,label):
    return re.sub(r'[^a-z0-9]+',' ',(urlsplit(url).path+' '+label).lower()).strip()

def sitemap_option(url,label,source):
    path = urlsplit(url).path
    if _SITEMAP_DISCLOSURE.search(terms(url,label)):
        return action('search_sitemap',url,label,source,88)
    if _SITEMAP_GENERAL.fullmatch(path):
        return action('search_sitemap',url,label,source,46)
    return None


def _is_non_dividend(profile):
    return profile is not None and (getattr(profile, "strict_required", False) or getattr(profile, "action_type", None) != "REGULAR_CASH_DIVIDEND")


def ca_reviewable(text, profile=None):
    if not _is_non_dividend(profile):
        return reviewable(text)
    return bool(profile.passage_anchor_rx().search(text or ""))


def _ca_candidate(doc, profile, ticker="", anchor=None):
    if not _is_non_dividend(profile):
        return _candidate(doc)
    if not doc.ok or not (doc.text or "").strip():
        return None
    from .ca_profiles import rule_field_suggestions
    day = doc.published_at or anchor
    suggestions = rule_field_suggestions(profile, doc.text, ticker, day)
    if not suggestions:
        return None
    return {
        "status": "needs_event_review",
        "doc_id": doc.doc_id,
        "source_type": doc.source_type.value,
        "url": doc.url,
        "sha256": doc.sha256,
        "accession": doc.accession or None,
        "form": doc.form or None,
        "publication_date": day,
        "fetched_at": doc.fetched_at,
        "event_type_hint": profile.action_type,
        "event_flags": [],
        "competing_components": [],
        "field_suggestions": suggestions,
    }


def classified(url,label,source,start,end,*,published=None,sitemap=False,profile=None):
    if sitemap:
        return sitemap_option(url,label,source)
    words=terms(url,label)
    if not words:return None
    path = urlsplit(url).path.lower()
    if re.search(r"/rss/[^/]*(?:pressrelease|news)[^/]*", path) or ("rss" in words and "feed" in words):
        return action("search_feed" if path.endswith((".aspx", ".xml")) and "/rss/" in path else "search_archive",
                      url, label or "Publisher news feed", source, 113)
    if re.search(r"\bsubscribe\b", words) and re.search(r"\bnews\b", words):
        return action("search_archive", url, label or "Publisher subscription and feed links", source, 90)
    if not _is_non_dividend(profile):
        if not sitemap and (_DIVIDEND_HISTORY.search(words) or
                            (_INVESTOR_FAQ.search(words) and re.search(r'\binvestors?\b',words))):
            return action('search_archive',url,'Investor FAQ or dividend history',source,79)
        if _BACKGROUND.search(words):
            return action('search_archive',url,'Issuer dividend history; look for original release links',source,44)
    if not sitemap and _CURRENT_ARCHIVE.fullmatch(' '.join(label.split())):
        return action('search_archive',url,label,source,108)
    # The URL can prioritize where to look. It cannot supply a publication date.
    hint=link_date(url,label)
    hints=[str(y) for y in range(start.year,end.year+1)]
    if published and not start<=date.fromisoformat(published)<=end:return None
    bonus=8 if hint and start<=hint<=end else 4 if any(y in words for y in hints) else 0
    if hint and not start<=hint<=end:bonus=-42
    anchor_rx = profile.link_anchor_rx() if _is_non_dividend(profile) else _RATE
    action_rx = profile.link_action_rx() if _is_non_dividend(profile) else _ACTION
    if anchor_rx.search(words):
        rank=95 if action_rx.search(words) else 55
        if not _is_non_dividend(profile) and re.search(r'\b(?:preferred|preference|depositary)\b',words):rank-=32
        candidate = action('read_release',url,label,source,rank+bonus,published=published)
        if hint:
            candidate['url_date_hint'] = hint.isoformat()
        return candidate
    if _NEWS.search(words):
        if re.search(r"\b(?:conference calls?|webcasts?|to announce|will (?:announce|release|report)|date of release|contact|faq)\b",words):
            return None
        article=(bool(hint) or bool(re.search(r'\b(?:reports|announces|releases|posts)\b.*\b(?:earnings|results)\b',words))
                 or bool(re.search(
                     r'/(?:news|investor-news)-(?:details|release[s]?)/.+/.+'
                     r'|/press-releases?/.+/.+', urlsplit(url).path, re.I)))
        candidate = action('read_release' if article else 'search_archive',url,label,source,
                           69+bonus if article else 59+bonus,published=published)
        if article and hint:
            candidate['url_date_hint'] = hint.isoformat()
        return candidate
    return None

def markup_options(raw,url,home,start,end,source,*,profile=None):
    raw,_,_=inflate(raw,max_bytes=10_000_000)
    if len(raw)>10_000_000:return []
    parser=Links();parser.feed(decode_text(raw,'')['text']);items=[]
    listing_dates={}
    for hrefs,days in parser.dated_articles:
        targets={legal(home,origin_link(url,href)) for href in hrefs}-{None}
        if len(targets)==1:
            listing_dates.setdefault(targets.pop(),set()).update(days)
    for href,label in parser.items:
        target=legal(home,origin_link(url,href))
        if target and target!=url:
            v=classified(target,' '.join(label.split())[:180],source,start,end,profile=profile)
            dates=listing_dates.get(target,set())
            if v and v['tool']=='read_release' and len(dates)==1:
                day=next(iter(dates))
                if not start<=day<=end:continue
                v['rank']+=24
                v['timing_hint']='publisher listing '+day.isoformat()
                v['listing_date']=day.isoformat()
            if v:items.append(v)
    # Search routes embedded in publisher JavaScript are navigation evidence.
    # Use only observed same-origin search paths and a single literal query key.
    primary_query = profile.site_search_queries[0] if _is_non_dividend(profile) and profile.site_search_queries else "dividend"
    markup = decode_text(raw, '')['text']
    for match in re.finditer(r"""["'](/search-results(?:/default\.aspx)?\?SearchTerm=)["']""", markup):
        target = legal(home, urljoin(url, match[1] + urlencode({"q": primary_query}).split("=", 1)[1]))
        if target:
            items.append(action("search_site", target, "Search issuer news for " + primary_query,
                                source, 115))
    for href in parser.feeds:
        if (target:=legal(home,origin_link(url,href))) and 'comments' not in urlsplit(target).path.split('/'):
            items.append(action('search_feed',target,'Publisher feed',source,82))
    if not _is_non_dividend(profile):
        items.extend(linked_dividend_registries(raw,url,source))
    site_queries = ([(q, 87 if idx == 0 else 64) for idx, q in enumerate(profile.site_search_queries[:2])]
                    if _is_non_dividend(profile) and profile.site_search_queries
                    else [('dividend',87),('quarterly results',64)])
    for href,key in parser.search:
        target=legal(home,origin_link(url,href or url))
        if not target:continue
        p=urlsplit(target)
        if p.query or not (re.search(r'search',p.path,re.I) or (p.path in ('','/') and key.lower()=='s')):continue
        for query,rank in site_queries:
            target=urlunsplit((p.scheme,p.netloc,p.path,urlencode({key:query}),''))
            items.append(action('search_site',target,'Search issuer site for '+query,source,rank))
    return items

def xml_options(raw,url,home,start,end,source,*,profile=None):
    raw,_,_=inflate(raw,max_bytes=10_000_000)
    if len(raw)>10_000_000 or re.search(br'<!\s*(?:DOCTYPE|ENTITY)',raw,re.I):return [],'unusable_xml'
    try:root=ET.fromstring(raw)
    except (ET.ParseError,ValueError):return [],'unusable_xml'
    name=lambda e:e.tag.rsplit('}',1)[-1]
    items=[]
    if name(root) in ('feed','rss','RDF'):
        for href,title,day in feed_entries(raw,url):
            if target:=legal(home,href):
                v=classified(target,title,source,start,end,published=day.isoformat() if day else None,profile=profile)
                if v:items.append(v)
        return items,'publisher_feed'
    if name(root) not in ('sitemapindex','urlset'):return [],'not_publisher_index'
    for child in root:
        if name(child) not in ('sitemap','url'):continue
        href=next(((n.text or '').strip() for n in child if name(n)=='loc'),'')
        if not href or not (target:=legal(home,origin_link(url,href))):continue
        # lastmod may describe a later edit; never use it as the declaration date.
        title=next((node.text or '' for node in child.iter() if name(node)=='title'),'')
        v=classified(target,title,source,start,end,sitemap=name(child)=='sitemap',profile=profile)
        if v:
            modified=next((exact_day((n.text or '').strip()) for n in child if name(n)=='lastmod'),None)
            if modified and name(child)=='url':
                v['timing_hint']='index modified '+modified.isoformat()
                v['rank']+=22 if start<=modified<=end else -21 if modified<start else 0
            items.append(v)
    return items,'publisher_sitemap'

def ranked(options):
    dedup={}
    for x in options:
        previous=dedup.get(x['id']) if x else None
        if x and (not previous or (x['rank'],bool(x['label']))>(previous['rank'],bool(previous['label']))):dedup[x['id']]=x
    return sorted(dedup.values(),key=lambda x:(-x['rank'],
                   -(exact_day(x.get('listing_date') or x.get('search_date_hint') or x.get('url_date_hint'))
                     or date.min).toordinal(),
                   x.get('search_rank',0),x['url'],x['id']))[:160]

def redirect_option(url,error,home,tool,label):
    if not isinstance(error,str):return None
    m=re.fullmatch(r'http (?:301|302|303|307|308) same-origin location (\S+)',error)
    target=public_location(url,m[1]) if m else None
    if not target or not legal(home,target):return None
    return action(tool,target,label,'recorded publisher HTTP redirect from '+url,92)


def article_copy_options(raw, url, home, label, sha, start, end):
    """Read document-level same-origin HTML links from a captured release shell."""
    parser = Links()
    parser.feed(decode_text(inflate(raw, max_bytes=5_000_000)[0], '')['text'])
    options = []
    for href, relation in parser.article_copies:
        target = legal(home, origin_link(url, href))
        if not target or target == url:
            continue
        # Require an article path even if the template attaches other alternate
        # representations to a generic landing page.
        candidate = classified(target, '', sha, start, end)
        if not candidate or candidate['tool'] != 'read_release':
            continue
        options.append({**action('read_release', target, label, sha, 117 if relation=='canonical' else 116),
                        'copy_of': url, 'copy_relation': relation})
    return ranked(options)[:2]


def _linked_https(base, href):
    try:
        target = urljoin(base, href)
        parts = urlsplit(target)
        if re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}', parts.netloc):
            return legal(target,target)
    except ValueError:
        return None
    return None


def linked_news_sites(raw, url):
    """Follow named corporate navigation to a direct sibling of a registered www origin."""
    host = urlsplit(url).netloc
    if not re.fullmatch(r'www\.[a-z0-9-]+\.(?:com|org|net)', host):
        return {}
    parent = host.removeprefix('www.')
    parser = Links()
    # `raw` can already be decoded text (the caller may pass a cached body);
    # decode_text only accepts bytes, so normalise instead of crashing the run.
    _body = inflate(raw, max_bytes=5_000_000)[0]
    if isinstance(_body, str):
        _text = _body
    else:
        _text = decode_text(_body, '')['text']
    parser.feed(_text)
    sites = {}
    for href, label in parser.items:
        label = ' '.join(label.casefold().split())
        if label not in ('company news','newsroom','press releases','investor relations','investor news'):
            continue
        if not (target := _linked_https(url,href)):
            continue
        sibling = urlsplit(target).netloc
        if sibling != host and sibling.endswith('.'+parent) and sibling.count('.')==host.count('.'):
            sites.setdefault(sibling,normalize_url(urlunsplit(urlsplit(target)._replace(query=''))))
    return sites


def linked_dividend_registries(raw, parent, sha):
    """A workbook must be directly advertised by the issuer on its dividend history page."""
    host = urlsplit(parent).netloc
    if not _DIVIDEND_HISTORY.search(terms(parent,'')):
        return []
    domain = host.removeprefix('www.')
    sibling_ok = re.fullmatch(r'[a-z0-9-]+\.(?:com|org|net)', domain)
    parser = Links()
    parser.feed(decode_text(inflate(raw,max_bytes=5_000_000)[0],'')['text'])
    matches = set()
    for href, label in parser.items:
        if not href or len(href)>1800 or re.search(r'[\x00-\x20\\]',href):
            continue
        try:
            target = urljoin(parent,href)
            parts = urlsplit(target)
        except ValueError:
            continue
        target_host = parts.netloc
        if (parts.scheme != 'https' or parts.query or parts.fragment
                or _DENY_PATH.search(parts.path) or '\\' in target):
            continue
        related = target_host == host or (sibling_ok and target_host.endswith('.'+domain)
                                           and target_host.count('.') == domain.count('.')+1)
        if (related and _DIVIDEND_HISTORY.search(terms(target,label)) and
                re.search(r'\.xlsx\b', parts.path+' '+label, re.I)):
            matches.add(normalize_url(target))
    return [
        {**action(DIVIDEND_REGISTRY_READ,url,'Read issuer dividend history workbook',sha,125),
         'registry_parent':parent}
        for url in sorted(matches)[:3]
    ]


def reproduce_dividend_registry(cache, ref):
    if ref.get('format')=='html_table':
        if not _DIVIDEND_HISTORY.search(terms(ref['url'],'')):
            raise ValueError('URL is not an issuer dividend history page')
        body, meta, _ = pinned_pair(cache,ref['url'],ref['sha256'])
        if meta.get('http_status') != 200:
            raise ValueError('incomplete dividend registry response')
        from .content.parse import parse_document
        return html_registry_rows(parse_document(
            body,url=ref['url'],content_type=meta.get('content_type',''),
            content_encoding=meta.get('content_encoding',''),http_status=200))
    parent = ref['parent']
    raw, _, _ = pinned_pair(cache,parent['url'],parent['sha256'])
    if not any(option['url']==ref['url'] for option in linked_dividend_registries(raw,parent['url'],parent['sha256'])):
        raise ValueError('registry lacks a direct link from the pinned dividend history page')
    body, meta, _ = pinned_pair(cache,ref['url'],ref['sha256'])
    if meta.get('http_status') != 200:
        raise ValueError('incomplete dividend registry response')
    return registry_rows(inflate(body,max_bytes=2_000_000)[0])


def _registry_candidate(doc, rows, start, end):
    """A candidate from the xlsx/registry row dated inside the window."""
    from datetime import date
    window_row, best_day = None, None
    for row in rows:
        identity = row.get("identity", {})
        for key in ("announcement", "record_date"):
            value = identity.get(key)
            if not value:
                continue
            try:
                day = date.fromisoformat(value)
            except ValueError:
                continue
            if start <= day <= end and (best_day is None or day > best_day):
                best_day, window_row = day, row
            break
    if window_row is None:
        return None
    identity = window_row["identity"]
    suggestions = []
    for src, dst in (("amount", "distribution_amount"), ("record_date", "record_date"),
                     ("pay_date", "pay_date")):
        if identity.get(src):
            cell = window_row.get("cells", {}).get(src, {})
            suggestions.append({"field": dst, "value": identity[src],
                                "quote": cell.get("value") or identity[src],
                                "span": [], "extractor": "registry_v2"})
    for currency in window_row.get("currencies", []):
        suggestions.append({"field": "currency", "value": currency, "quote": currency,
                            "span": [], "extractor": "registry_v2"})
        break
    return {
        "status": "needs_event_review",
        "doc_id": doc.doc_id, "source_type": doc.source_type.value,
        "url": doc.url, "sha256": doc.sha256, "accession": doc.accession or None,
        "publication_date": identity.get("announcement") or identity.get("record_date"),
        "fetched_at": doc.fetched_at,
        "event_type_hint": "CASH_DISTRIBUTION", "event_flags": ["DIVIDEND_REGISTRY"],
        "competing_components": [
            {"quote": "", "span": [], "amount": r["identity"].get("amount"),
             "dates": {k: r["identity"][k] for k in ("record_date", "pay_date", "ex_date")
                       if k in r["identity"]}}
            for r in rows if r.get("identity", {}).get("amount")
        ],
        "field_suggestions": suggestions,
    }


def execute_dividend_registry(spec, home, fetcher, start=None, end=None):
    parent, sha, url = spec['registry_parent'],spec['origin'],spec['url']
    if legal(home,parent)!=parent:
        raise ValueError('registry referring page is outside the issuer scope')
    raw, _, _ = pinned_pair(fetcher.cache_dir,parent,sha)
    if spec not in linked_dividend_registries(raw,parent,sha):
        raise ValueError('unapproved issuer workbook')
    doc = fetcher.fetch(url,source_type=SourceType.ISSUER,step='research_read_issuer_dividend_registry')
    obs = dict(url=url,sha256=doc.sha256 or None,options=[],candidate=None,lead=None,
               outcome=doc.error or 'issuer_dividend_registry_unusable')
    if doc.ok and doc.sha256:
        ref = dict(url=url,sha256=doc.sha256,parent=dict(url=parent,sha256=sha))
        try:
            rows = reproduce_dividend_registry(fetcher.cache_dir,ref)
        except ValueError as exc:
            obs['registry_parse_error'] = str(exc)
        else:
            obs.update(outcome='issuer_dividend_registry',dividend_registry=ref,registry_rows=len(rows))
            if start is not None and end is not None and (cand := _registry_candidate(doc, rows, start, end)):
                obs.update(candidate=cand)
    return obs


def linked_release_pdf(raw, url, sha, start, end):
    """Allow only a uniquely identified PDF explicitly offered for this article."""
    day, _ = _issuer_publication(raw,url)
    if not day or not start <= day <= end:
        return None
    path = urlsplit(url).path.rstrip('/')
    stem = re.sub(r'/(?:default|index)\.[a-z]+$', '', path, flags=re.I).rsplit('/',1)[-1].lower()
    if len(stem) < 16 or not _RATE.search(stem.replace('-',' ')):
        return None
    parser = Links()
    parser.feed(decode_text(inflate(raw,max_bytes=5_000_000)[0],'')['text'])
    matches = set()
    for href, label in parser.items:
        if not re.search(r'\b(?:download|pdf)\b',label,re.I) or not (target:=_linked_https(url,href)):
            continue
        filename = urlsplit(target).path.rsplit('/',1)[-1].lower()
        if filename in (stem+'.pdf', f'{stem}-{day.year}.pdf'):
            matches.add(target)
    if len(matches)!=1:
        return None
    target = matches.pop()
    return {**action('read_linked_release_pdf',target,'Download issuer-linked announcement PDF',sha,118,
                     published=day.isoformat()),'copy_of':url,'copy_relation':'issuer_download'}


def execute_linked_release_pdf(spec, home, fetcher, start, end):
    parent, sha = spec['copy_of'], spec['origin']
    if legal(home,parent)!=parent:
        raise ValueError('PDF referring page is outside the issuer scope')
    raw, _, _ = pinned_pair(fetcher.cache_dir,parent,sha)
    if linked_release_pdf(raw,parent,sha,start,end)!=spec:
        raise ValueError('PDF is not the unique issuer-linked announcement')
    url = spec['url']
    doc = fetcher.fetch(url,source_type=SourceType.ISSUER,step='research_read_linked_release_pdf')
    obs = dict(url=url,sha256=doc.sha256 or None,options=[],candidate=None,lead=None,
               outcome=doc.error or 'linked_pdf_unusable',
               issuer_link=dict(url=parent,sha256=sha,publication_date=spec['published']))
    if not doc.ok or not doc.sha256:
        return obs
    body, _, _ = pinned_pair(fetcher.cache_dir,url,doc.sha256)
    if not inflate(body,max_bytes=10_000_000)[0].startswith(b'%PDF-'):
        return obs
    if (candidate:=_candidate(doc)) and not preferred_headline(doc):
        candidate['publication_date']=spec['published']
        candidate['issuer_publication_reference']=obs['issuer_link']
        obs.update(candidate=candidate,outcome='official_candidate',publication_basis='dated issuer page linked this PDF')
    return obs


def sec_release_options(hits,row,cache,start,end,*,profile=None):
    """Bind search URLs to the issuer's exact SEC filing metadata before use."""
    identity = row['sec']
    if identity.get('status')!='examined' or not identity.get('identity_sha256') or cache is None:
        return []
    sha = identity['identity_sha256']
    try:
        cik = int(identity['cik'])
        identity_url = f'https://data.sec.gov/submissions/CIK{cik:010d}.json'
        raw,_,_ = pinned_pair(cache,identity_url,sha)
        profile_json = json.loads(raw)
        if (str(profile_json['cik']).lstrip('0')!=str(cik) or not isinstance(profile_json['tickers'],list)
                or row['ticker'] not in profile_json['tickers']):
            return []
        filings = {f['accessionNumber'].replace('-',''):f for f in SecAdapter._recent(profile_json)}
    except (AttributeError, IndexError, KeyError, OSError, TypeError, ValueError):
        return []
    allowed_forms = (set(profile.sec_forms) if _is_non_dividend(profile)
                     else {'8-K','8-K/A','6-K','6-K/A','10-Q','10-Q/A'})
    pattern = re.compile(rf'/Archives/edgar/data/{cik}/(\d{{18}})/([A-Za-z0-9_.-]+\.(?:html?|pdf))',re.I)
    results = []
    for hit in hits:
        url = hit.get('normalized_url')
        if not url:
            continue
        parts = urlsplit(url)
        found = pattern.fullmatch(parts.path)
        if parts.scheme!='https' or parts.netloc!='www.sec.gov' or parts.query or parts.fragment or not found:
            continue
        filing = filings.get(found[1],{})
        day = exact_day(filing.get('filingDate'))
        if not day or not start<=day<=end or filing.get('form') not in allowed_forms:
            continue
        results.append({**action('read_indexed_sec_release',url,'Read SEC filing or exhibit',sha,109,published=str(day)),
                        'filing':filing,'sec_identity_url':identity_url})
    return ranked(results)


def execute_indexed_sec_release(spec,row,fetcher,start,end,*,profile=None):
    if sec_release_options([{'normalized_url':spec['url']}],row,fetcher.cache_dir,start,end,profile=profile)!=[spec]:
        raise ValueError('SEC search URL is not bound to a scoped filing')
    filing = spec['filing']
    doc = fetcher.fetch(spec['url'],source_type=SourceType.REGULATOR,step='research_read_indexed_sec_release',
                        published_at=spec['published'],form=filing['form'],items=filing.get('items') or '',
                        accession=filing['accessionNumber'])
    if _is_non_dividend(profile):
        candidate = _ca_candidate(doc, profile, ticker=row.get('ticker', ''), anchor=spec['published'])
        miss_outcome = f'no_{profile.profile_key}_evidence'
    else:
        candidate = _candidate(doc) if not preferred_headline(doc) else None
        miss_outcome = 'no_dividend_evidence'
    return dict(url=doc.url,sha256=doc.sha256 or None,options=[],candidate=candidate,lead=None,
                outcome='official_candidate' if candidate else doc.error or miss_outcome,
                sec_identity=dict(url=spec['sec_identity_url'],sha256=spec['origin']))


def reread_option(url,sha,day):
    opt=action('inspect_primary_passage',url,'Inspect original wording the rules did not select',sha,91,published=day)
    opt['snapshot_sha256']=sha
    return opt

def reviewable(text):
    return bool(re.search(r'\b(?:dividends?|distributions?|cash payout|return of capital)\b',text,re.I)
                and re.search(r'\b(?:shares?|stockholders?|shareholders?|board|directors)\b',text,re.I))

def assess_candidate(candidate, cache):
    """Reuse the batch grounder immediately, from the exact captured official bytes."""
    from .ai.references import prepare_reference_input, rule_reference_reviews
    from .us_review import _read_snapshot

    url,sha,day=(candidate[k] for k in ('url','sha256','publication_date'))
    base=dict(url=url,sha256=sha,publication_date=day)
    if cache is None or candidate.get('source_type') not in (SourceType.REGULATOR.value,SourceType.ISSUER.value):
        return dict(base,status='unavailable',events=[])
    try:
        parsed=_read_snapshot(candidate,cache)
    except (OSError,ValueError,KeyError,TypeError):
        return dict(base,status='unavailable',events=[])
    doc=SourceDocument(sha,url,SourceType(candidate['source_type']),"",200,True,
                       sha256=sha,text=parsed['text'],published_at=day)
    prepared=prepare_reference_input(doc,None,parsed['tables'])
    traces=[]
    events=rule_reference_reviews(prepared,day,diagnostics=traces)
    return dict(base,status='assessed',events=[
        dict(component=e['component'],fields={k:v['value'] for k,v in e['field_evidence'].items()},
             class_scope=(e.get('class_scope') or {}).get('quote'),
             binding_errors=sorted(set(e.get('field_errors',{}).values()) |
                                   set(e.get('grounding_rejections',[]))))
        for e in events], unbound_declaration=any(t['declaration']['recognized'] for t in traces) and not events)

def inspect_pinned(spec,home,cache,start,end,model,ticker,case_id,*,profile=None):
    from .research_resolution import semantic_check
    url,sha,day=spec['url'],spec['snapshot_sha256'],exact_day(spec.get('published'))
    obs=dict(url=url,sha256=sha,outcome='no_eligible_passage',options=[],candidate=None,lead=None)
    if not model or legal(home,url)!=url or not day or not start<=day<=end:return obs
    from .content.parse import parse_document
    raw,meta,snapshot=pinned_pair(cache,url,sha)
    parsed=parse_document(raw,url=url,content_type=meta.get('content_type',''),content_encoding=meta.get('content_encoding',''),
                          http_status=meta.get('http_status'),legacy_sidecar='content_encoding' not in meta)
    if parsed['quality_status']!='ok':return obs
    text=parsed['text']
    if not ca_reviewable(text, profile):return obs
    doc=SourceDocument(SourceDocument.make_id(url,raw),url,SourceType.ISSUER,meta['fetched_at'],meta['http_status'],True,text=text,snapshot_path=str(snapshot))
    if not _is_non_dividend(profile) and preferred_headline(doc):return obs
    item=dict(url=url,sha256=sha,publication_date=day.isoformat(),field_suggestions=[])
    if _is_non_dividend(profile):
        from .ca_resolution import ca_semantic_check
        read = ca_semantic_check(model, ticker, case_id, item, text, profile)
        event_hint = profile.action_type
    else:
        read=semantic_check(model,ticker,case_id,item,text)
        event_hint = 'cash_dividend'
    obs.update(context_assessment=read,outcome='model_passage_'+read.get('kind',read['status']))
    if read['status']=='grounded_proposal' and read['kind']=='current':
        if _is_non_dividend(profile):
            item['field_suggestions'] = [
                {'field': k, 'value': detail['value'], 'quote': detail['quote'],
                 'span': detail['span'], 'extractor': 'model_passage_v1'}
                for k, detail in (read.get('proposed_terms') or {}).items()
            ]
        item.update(status='needs_event_review',doc_id=doc.doc_id,source_type=SourceType.ISSUER.value,
            accession=None,fetched_at=doc.fetched_at,event_type_hint=event_hint,
            event_flags=['model_only_research_proposal'],competing_components=[],discovery_context=read)
        obs.update(candidate=item,outcome='model_challenges_rule_exclusion')
    return obs

def initial_options(row,home,start,end,cache,fetcher,*,profile=None):
    if not home or not fetcher:return []
    # A denied/challenged host is not an invitation to try neighboring paths.
    if any(a['step']=='official_ir_home' and (a['outcome'] in ('ACCESS_DENIED','ROBOTS_DISALLOWED')
           or a.get('http_status') in (401,403,429)) for a in row['attempts']):return []
    if row['ir'].get('unavailable_reason') in ('access_challenge','error_page'):return []
    parts=urlsplit(home);origin=urlunsplit((parts.scheme,parts.netloc,'','',''))
    index_urls=fetcher.robots.advertised_sitemaps(home) if fetcher else []
    items=[]
    for href in index_urls:
        u=legal(home,href)
        if not u:continue
        if option:=sitemap_option(u,urlsplit(u).path[-80:],'publisher robots.txt'):
            items.append(option)
    items=ranked(items)[:12]
    known={(c['url'],c['sha256']) for c in row.get('candidates',[])+row.get('review_leads',[])}
    for c in row['ir'].get('dated_articles',[]):
        if not c.get('in_window') or (c['url'],c['sha256']) in known or legal(home,c['url'])!=c['url']:continue
        try:
            from .research_resolution import pinned_text
            if ca_reviewable(pinned_text(cache,c['url'],c['sha256']), profile):
                if not _is_non_dividend(profile) and re.search(r'/(?:dividend-history|dividend_history)(?:/|$|\\.)',
                             urlsplit(c['url']).path, re.I):
                    items.append(action('search_archive',c['url'],
                                        'Issuer dividend history navigation',
                                        'standard publisher index',100))
                else:
                    items.append(reread_option(c['url'],c['sha256'],c['published']))
        except (OSError,TypeError,ValueError,KeyError):continue
    for attempt in row['attempts']:
        if attempt.get('step') in ('official_ir_home','official_ir_archive_page','official_ir_root','official_ir_announcement'):
            metadata = attempt.get('document') or {}
            if attempt.get('http_status') == 200 and metadata.get('sha256'):
                try:
                    raw, _, _ = pinned_pair(cache,attempt['url'],metadata['sha256'])
                    items.extend(markup_options(raw,attempt['url'],home,start,end,metadata['sha256'],profile=profile))
                except (OSError,ValueError,KeyError,TypeError):
                    pass
        if attempt.get('step') in ('official_ir_home','official_ir_archive_page','official_ir_root','official_ir_announcement'):
            lead=redirect_option(attempt.get('url',''),attempt.get('detail'),home,'search_archive','Publisher redirected its archive')
            if lead:items.append(lead)
    items.append(action('search_sitemap',origin+'/sitemap.xml','Find publisher sitemap','standard publisher index',46))
    for page in row['ir'].get('archive_pages',[]):
        try:
            body,_,_=pinned_pair(cache,page['url'],page['sha256'])
            items.extend(markup_options(body,page['url'],home,start,end,page['sha256'],profile=profile))
        except (OSError,ValueError,TypeError):continue
    return ranked(items)

def _table_candidate(doc, start, end):
    """A candidate built from the dividend-history row dated inside the window.

    The grid lists many quarters, so ``extract_dividend_table`` cannot select one
    without an anchor. Pick the row by its declaration/record date and expose all
    rows as competing components for downstream review.
    """
    from .content.decode import snapshot_markup
    from .content.tables import extract_tables
    from .dividend_tables import dividend_table_rows
    from .embedded import recover_html
    from .textutil import html_to_text
    raw = snapshot_markup(doc)
    if not raw:
        return None
    text = doc.text
    rows = list(dividend_table_rows(text, extract_tables(raw, text)))
    if not rows:
        # JS-rendered page: recover the table from the embedded JSON payload and
        # run the same table parser over the recovered markup.
        rec_html = recover_html(raw)
        if rec_html:
            text = html_to_text(rec_html)
            rows = list(dividend_table_rows(text, extract_tables(rec_html, text)))
    if not rows:
        return None
    # The current dividend is the most recently declared row inside the window,
    # not the first grid row (grids may be sorted ascending).
    window_row, best_day = None, None
    for row in rows:
        decl = (row["fields"].get("declaration_date") or {}).get("value")
        record = (row["fields"].get("record_date") or {}).get("value")
        day = decl or record
        if day is not None and start <= day <= end and (best_day is None or day > best_day):
            best_day, window_row = day, row
    if window_row is None:
        return None
    fields = window_row["fields"]
    decl = (fields.get("declaration_date") or {}).get("value")
    record = (fields.get("record_date") or {}).get("value")
    # Let downstream date-window checks see the row's date even though the page
    # itself carries no publication date.
    doc.published_at = (decl or record).isoformat()
    # Expose every ground-truth field the row states: the declaration date is
    # the announcement date, and an ex-date is a field of its own.
    _NAMES = {"declaration_date": "announcement_date"}
    suggestions = [
        {"field": _NAMES.get(key, key), "value": str(field["value"]),
         "quote": field.get("raw") or window_row["quote"], "span": list(window_row["span"]),
         "extractor": "table_amount_v2" if key == "distribution_amount" else "table_date_v2"}
        for key, field in fields.items()
        if _NAMES.get(key, key) in ("distribution_amount", "record_date", "pay_date",
                                    "currency", "announcement_date", "ex_date")
    ]
    return {
        "status": "needs_event_review",
        "doc_id": doc.doc_id, "source_type": doc.source_type.value,
        "url": doc.url, "sha256": doc.sha256, "accession": doc.accession or None,
        "publication_date": (decl or record).isoformat(),
        "fetched_at": doc.fetched_at,
        "event_type_hint": "CASH_DISTRIBUTION", "event_flags": ["DIVIDEND_TABLE"],
        "competing_components": [
            {"quote": r["quote"], "span": r["span"],
             "amount": str(r["fields"]["distribution_amount"]["value"]),
             "dates": {k: f["value"].isoformat() for k, f in r["fields"].items()
                       if k in ("record_date", "pay_date", "ex_date")}}
            for r in rows if "distribution_amount" in r["fields"]
        ],
        "field_suggestions": suggestions,
    }


def execute(spec,home,fetcher,start,end,*,profile=None,ticker=''):
    url=spec['url'];kind=spec['tool']
    if kind not in TYPES or legal(home,url)!=url:raise ValueError("out-of-scope tool action")
    doc=fetcher.fetch(url,source_type=SourceType.ISSUER,step='research_'+kind,title=spec['label'])
    obs={'url':url,'sha256':doc.sha256 or None,'outcome':doc.error or doc.content_quality or ('ok' if doc.ok else 'unavailable'),
         'options':[],'candidate':None,'lead':None}
    if doc.http_status in (301,302,303,307,308):
        lead=redirect_option(url,doc.error,home,kind,'Publisher redirected '+spec['label'])
        if lead:
            lead['published']=spec.get('published')
            obs.update(options=[lead],outcome='publisher_redirect')
        return obs
    if not doc.ok or not doc.snapshot_path or doc.content_quality in ('access_challenge','error_page','http_error'):
        return obs
    # Validate captured bytes against their durable transport sidecar before use.
    raw,_,_=pinned_pair(fetcher.cache_dir,url,doc.sha256)
    if kind in ('search_sitemap','search_feed'):
        options,obs['outcome']=xml_options(raw,url,home,start,end,doc.sha256,profile=profile)
        obs['options']=ranked(options);return obs
    if kind in ('search_site','search_archive'):
        if doc.content_quality not in ('','ok','js_shell','template_shell'):return obs
        options=markup_options(raw,url,home,start,end,doc.sha256,profile=profile)
        if kind=='search_archive' and not any(item['tool']=='read_release' for item in options):
            for sitemap in fetcher.robots.advertised_sitemaps(url)[:12]:
                if (target:=legal(home,sitemap)) and (option:=sitemap_option(target,'','publisher robots.txt')):
                    options.append(option)
        obs['options']=ranked(options);obs['outcome']='publisher_links'
        if not _is_non_dividend(profile) and kind=='search_archive' and _DIVIDEND_HISTORY.search(terms(url,'')):
            ref=dict(url=url,sha256=doc.sha256,format='html_table')
            if rows:=reproduce_dividend_registry(fetcher.cache_dir,ref):
                obs.update(dividend_registry=ref,registry_rows=len(rows))
            news_indexes=[
                item for item in options
                if item.get('tool')=='search_archive'
                and re.search(r'/(?:investor-news|news|press-releases?)(?:/|$)',
                              urlsplit(item.get('url') or '').path, re.I)]
            if news_indexes:
                for item in news_indexes:
                    item['rank']=max(item.get('rank',0),130)
                obs['options']=ranked(options)
                obs['outcome']='publisher_links'
                obs['history_navigation_only']=True
                return obs
            if doc.content_quality in ('', 'ok') and (cand := _table_candidate(doc, start, end)):
                obs.update(outcome='official_candidate', candidate=cand)
        return obs
    if doc.content_quality in ('js_shell', 'template_shell'):
        obs['options'] = article_copy_options(raw,url,home,spec['label'],doc.sha256,start,end)
        if option:=linked_release_pdf(raw,url,doc.sha256,start,end):
            obs['options'].append(option)
    if doc.content_quality not in ('','ok'):return obs
    cand = _ca_candidate(doc, profile, ticker=ticker, anchor=spec.get('published')) if _is_non_dividend(profile) else _candidate(doc)
    if (not _is_non_dividend(profile) and not cand and doc.ok and doc.content_quality in ('', 'ok')
            and reviewable(doc.text) and re.search(r'\bper\s+share\b', doc.text, re.I)):
        cand = {
            "status": "needs_event_review", "doc_id": doc.doc_id,
            "source_type": doc.source_type.value, "url": doc.url,
            "sha256": doc.sha256, "accession": doc.accession or None,
            "publication_date": doc.published_at, "fetched_at": doc.fetched_at,
            "event_type_hint": "CASH_DIVIDEND", "event_flags": [],
            "competing_components": [], "field_suggestions": [],
        }
    day,basis=_issuer_publication(raw,url)
    if day is None and not basis:
        hinted = exact_day(spec.get('url_date_hint') or spec.get('published'))
        if hinted and start <= hinted <= end:
            day, basis = hinted, 'search/archive URL date hint'
    feed_day=exact_day(spec.get('published'))
    if day and feed_day and day!=feed_day:day,basis=None,'publisher_dates_disagree'
    elif day is None and basis is None and feed_day:day,basis=feed_day,'publisher feed entry'
    if day:
        fetcher.recorder.attempts[-1].document['published'] = day.isoformat()
    if _is_non_dividend(profile):
        from .ca_profiles import required_fields_complete
        missing_req = cand is not None and not required_fields_complete(profile, [cand])
        if not cand or missing_req:
            if day and start<=day<=end and ca_reviewable(doc.text, profile):
                obs['options']=[reread_option(url,doc.sha256,day.isoformat())]
            if not cand:
                obs['outcome']=f'no_{profile.profile_key}_evidence';return obs
        reason=((basis or 'publication_date_unresolved') if not day
                else 'outside_disclosure_window' if not start<=day<=end else None)
    else:
        missing_amount = cand is not None and not any(
            s.get("field") == "distribution_amount" for s in cand.get("field_suggestions", []))
        if not cand or missing_amount:
            if day and start<=day<=end and not preferred_headline(doc) and reviewable(doc.text):
                obs['options']=[reread_option(url,doc.sha256,day.isoformat())]
            if not cand:
                obs['outcome']='no_dividend_evidence';return obs
        reason=('different_security_class' if preferred_headline(doc) else (basis or 'publication_date_unresolved') if not day
                else 'outside_disclosure_window' if not start<=day<=end else 'stale_event_dates' if _stale_candidate(cand,start) else None)
    if reason:
        obs.update(outcome=reason,lead=dict(url=url,sha256=doc.sha256,doc_id=doc.doc_id,reason=reason))
    else:
        cand['publication_date']=day.isoformat()
        obs.update(outcome='official_candidate',candidate=cand,publication_basis=basis)
    return obs
