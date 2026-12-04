"""Read-only issuer research tools. Navigation artifacts never become CA evidence."""
from datetime import date
from html.parser import HTMLParser
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from xml.etree import ElementTree as ET

from .content.decode import inflate, decode_text
from .disclosure_inputs import exact_day, feed_entries, origin_link, preferred_headline
from .model import SourceDocument, SourceType
from .net import normalize_url, public_location
from .snapshots import pinned_pair
from .sources.issuer import link_date
from .us_discovery import _candidate, _issuer_publication

TYPES={"read_release","search_archive","search_feed","search_sitemap","search_site"}
_NEWS=re.compile(r"\b(?:news(?:room)?|press releases?|financial releases?|media releases?|financial reports?|investor relations|quarterly results|earnings)\b",re.I)
_RATE=re.compile(r"\b(?:dividends?|distributions?)\b",re.I)
_BACKGROUND=re.compile(r"dividend (?:history|calculator|reinvestment|yield|policy)|(?:historical|past) dividends",re.I)
_DIVIDEND_HISTORY=re.compile(r"\b(?:dividends? (?:and stock )?history|(?:historical|past) dividends)\b",re.I)
_INVESTOR_FAQ=re.compile(r"\b(?:faq|faqs|frequently asked questions)\b",re.I)
_ACTION=re.compile(r"\b(?:declar\w+|announc\w+|authori[sz]\w+|quarterly|regular|special|approv\w+|increase\w*|board|payable|cash|results|earnings)\b",re.I)
_DENY_PATH=re.compile(r'/(?:login|logout|signin|subscribe|unsubscribe|cart|checkout|account|auth)(?:[/?]|$)',re.I)
_ASSET=re.compile(r'\.(?:png|gif|svg|jpe?g|zip|exe|js|css|mp[34]|docx?|xlsx?)$',re.I)
_ENTRY_DATE=re.compile(r'^\s*Published(?:\s+on)?\s*:?[ \t]+([^|]+?)(?:\s*\|.*)?$',re.I)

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
        self.article=None;self.dated_articles=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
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
            if (a.get('type') or 'text').lower() in ('text','search') and name.lower() in ('q','s','search','query','keyword','keywords','searchtext'):
                self.form[1].append(name)
    def handle_data(self,t):
        if self.anchor and len(self.anchor[1])<300:self.anchor[1]+=' '+t
        if self.article is not None and (match:=_ENTRY_DATE.fullmatch(t)):
            if day:=exact_day(match[1]):
                self.article[1].add(day)
    def handle_endtag(self,tag):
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

def classified(url,label,source,start,end,*,published=None,sitemap=False):
    words=terms(url,label)
    if not words:return None
    if not sitemap and (_DIVIDEND_HISTORY.search(words) or
                        (_INVESTOR_FAQ.search(words) and re.search(r'\binvestors?\b',words))):
        return action('search_archive',url,'Investor FAQ or dividend history',source,79)
    if _BACKGROUND.search(words):
        return action('search_archive',url,'Issuer dividend history; look for original release links',source,44)
    # The URL can prioritize where to look. It cannot supply a publication date.
    hint=link_date(url,label)
    hints=[str(y) for y in range(start.year,end.year+1)]
    if published and not start<=date.fromisoformat(published)<=end:return None
    bonus=8 if hint and start<=hint<=end else 4 if any(y in words for y in hints) else 0
    if hint and not start<=hint<=end:bonus=-42
    if sitemap:
        priority=65 if _NEWS.search(words) or 'post' in words or 'release' in words else 35
        return action('search_sitemap',url,label,source,priority+bonus)
    if _RATE.search(words):
        rank=95 if _ACTION.search(words) else 55
        if re.search(r'\b(?:preferred|preference|depositary)\b',words):rank-=32
        return action('read_release',url,label,source,rank+bonus,published=published)
    if _NEWS.search(words):
        if re.search(r"\b(?:conference calls?|webcasts?|to announce|will (?:announce|release|report)|date of release|contact|faq)\b",words):
            return None
        article=(bool(hint) or bool(re.search(r'\b(?:reports|announces|releases|posts)\b.*\b(?:earnings|results)\b',words))
                 or bool(re.search(r'/news-(?:details|release[s]?)/.+/.+',urlsplit(url).path,re.I)))
        return action('read_release' if article else 'search_archive',url,label,source,69+bonus if article else 59+bonus,
                      published=published)
    return None

def markup_options(raw,url,home,start,end,source):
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
            v=classified(target,' '.join(label.split())[:180],source,start,end)
            dates=listing_dates.get(target,set())
            if v and v['tool']=='read_release' and len(dates)==1:
                day=next(iter(dates))
                if not start<=day<=end:continue
                v['rank']+=24
                v['timing_hint']='publisher listing '+day.isoformat()
                v['listing_date']=day.isoformat()
            if v:items.append(v)
    for href in parser.feeds:
        if target:=legal(home,origin_link(url,href)):
            items.append(action('search_feed',target,'Publisher feed',source,82))
    for href,key in parser.search:
        target=legal(home,origin_link(url,href or url))
        if not target:continue
        p=urlsplit(target)
        if p.query or not (re.search(r'search',p.path,re.I) or (p.path in ('','/') and key.lower()=='s')):continue
        for query,rank in [('dividend',87),('quarterly results',64)]:
            target=urlunsplit((p.scheme,p.netloc,p.path,urlencode({key:query}),''))
            items.append(action('search_site',target,'Search issuer site for '+query,source,rank))
    return items

def xml_options(raw,url,home,start,end,source):
    raw,_,_=inflate(raw,max_bytes=10_000_000)
    if len(raw)>10_000_000 or re.search(br'<!\s*(?:DOCTYPE|ENTITY)',raw,re.I):return [],'unusable_xml'
    try:root=ET.fromstring(raw)
    except (ET.ParseError,ValueError):return [],'unusable_xml'
    name=lambda e:e.tag.rsplit('}',1)[-1]
    items=[]
    if name(root) in ('feed','rss','RDF'):
        for href,title,day in feed_entries(raw,url):
            if target:=legal(home,href):
                v=classified(target,title,source,start,end,published=day.isoformat() if day else None)
                if v:items.append(v)
        return items,'publisher_feed'
    if name(root) not in ('sitemapindex','urlset'):return [],'not_publisher_index'
    for child in root:
        if name(child) not in ('sitemap','url'):continue
        href=next(((n.text or '').strip() for n in child if name(n)=='loc'),'')
        if not href or not (target:=legal(home,origin_link(url,href))):continue
        # lastmod may describe a later edit; never use it as the declaration date.
        title=next((node.text or '' for node in child.iter() if name(node)=='title'),'')
        v=classified(target,title,source,start,end,sitemap=name(child)=='sitemap')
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
    return sorted(dedup.values(),key=lambda x:(-x['rank'],-(exact_day(x.get('listing_date')) or date.min).toordinal(),
                                               x['url'],x['id']))[:160]

def redirect_option(url,error,home,tool,label):
    if not isinstance(error,str):return None
    m=re.fullmatch(r'http (?:301|302|303|307|308) same-origin location (\S+)',error)
    target=public_location(url,m[1]) if m else None
    if not target or not legal(home,target):return None
    return action(tool,target,label,'recorded publisher HTTP redirect from '+url,92)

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

def inspect_pinned(spec,home,cache,start,end,model,ticker,case_id):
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
    if not reviewable(text):return obs
    doc=SourceDocument(SourceDocument.make_id(url,raw),url,SourceType.ISSUER,meta['fetched_at'],meta['http_status'],True,text=text,snapshot_path=str(snapshot))
    if preferred_headline(doc):return obs
    item=dict(url=url,sha256=sha,publication_date=day.isoformat(),field_suggestions=[])
    read=semantic_check(model,ticker,case_id,item,text)
    obs.update(context_assessment=read,outcome='model_passage_'+read.get('kind',read['status']))
    if read['status']=='grounded_proposal' and read['kind']=='current':
        item.update(status='needs_event_review',doc_id=doc.doc_id,source_type=SourceType.ISSUER.value,
            accession=None,fetched_at=doc.fetched_at,event_type_hint='cash_dividend',
            event_flags=['model_only_research_proposal'],competing_components=[],discovery_context=read)
        obs.update(candidate=item,outcome='model_challenges_rule_exclusion')
    return obs

def initial_options(row,home,start,end,cache,fetcher):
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
        words=terms(u,'')
        strong=bool(re.search(r"\b(?:investors?|ir|financial|dividends?|news|releases?|press)\b",words))
        root_map=urlsplit(u).path.count('/')<=1
        rank=88 if strong else 65 if root_map else 28
        items.append(action('search_sitemap',u,'Publisher sitemap '+urlsplit(u).path[-80:],'publisher robots.txt',rank))
    items=ranked(items)[:12]
    known={(c['url'],c['sha256']) for c in row.get('candidates',[])+row.get('review_leads',[])}
    for c in row['ir'].get('dated_articles',[]):
        if not c.get('in_window') or (c['url'],c['sha256']) in known or legal(home,c['url'])!=c['url']:continue
        try:
            from .research_resolution import pinned_text
            if reviewable(pinned_text(cache,c['url'],c['sha256'])):
                items.append(reread_option(c['url'],c['sha256'],c['published']))
        except (OSError,TypeError,ValueError,KeyError):continue
    for attempt in row['attempts']:
        if attempt.get('step') in ('official_ir_home','official_ir_archive_page'):
            lead=redirect_option(attempt.get('url',''),attempt.get('detail'),home,'search_archive','Publisher redirected its archive')
            if lead:items.append(lead)
    items.append(action('search_sitemap',origin+'/sitemap.xml','Find publisher sitemap','standard publisher index',46))
    for page in row['ir'].get('archive_pages',[]):
        try:
            body,_,_=pinned_pair(cache,page['url'],page['sha256'])
            items.extend(markup_options(body,page['url'],home,start,end,page['sha256']))
        except (OSError,ValueError,TypeError):continue
    return ranked(items)

def execute(spec,home,fetcher,start,end):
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
        options,obs['outcome']=xml_options(raw,url,home,start,end,doc.sha256)
        obs['options']=ranked(options);return obs
    if kind in ('search_site','search_archive'):
        if doc.content_quality not in ('','ok','js_shell','template_shell'):return obs
        options=markup_options(raw,url,home,start,end,doc.sha256)
        if kind=='search_archive' and not any(item['tool']=='read_release' for item in options):
            for sitemap in fetcher.robots.advertised_sitemaps(url)[:12]:
                if target:=legal(home,sitemap):
                    options.append(action('search_sitemap',target,'Read publisher-advertised sitemap',
                                          'publisher robots.txt',80))
        obs['options']=ranked(options);obs['outcome']='publisher_links'
        return obs
    if doc.content_quality not in ('','ok'):return obs
    cand=_candidate(doc)
    day,basis=_issuer_publication(raw,url)
    feed_day=exact_day(spec.get('published'))
    if day and feed_day and day!=feed_day:day,basis=None,'publisher_dates_disagree'
    elif day is None and basis is None and feed_day:day,basis=feed_day,'publisher feed entry'
    if not cand:
        if day and start<=day<=end and not preferred_headline(doc) and reviewable(doc.text):
            obs['options']=[reread_option(url,doc.sha256,day.isoformat())]
        obs['outcome']='no_dividend_evidence';return obs
    reason=('different_security_class' if preferred_headline(doc) else (basis or 'publication_date_unresolved') if not day
            else 'outside_disclosure_window' if not start<=day<=end else None)
    if reason:
        obs.update(outcome=reason,lead=dict(url=url,sha256=doc.sha256,doc_id=doc.doc_id,reason=reason))
    else:
        cand['publication_date']=day.isoformat()
        obs.update(outcome='official_candidate',candidate=cand,publication_basis=basis)
    return obs
