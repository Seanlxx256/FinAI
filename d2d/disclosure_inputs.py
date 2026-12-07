"""Read publisher-provided navigation and scoped metadata. Never infer a CA from an index."""
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import re
from urllib.parse import urljoin, urldefrag, urlsplit
from xml.etree import ElementTree as ET

from .textutil import date_window, html_to_text

def origin_link(base, href):
    try:
        # A scheme-relative host (e.g. "www.apple.com/path", missing "https://")
        # is an off-site absolute URL, not a relative path. urljoin would silently
        # fold it into the current directory and produce a nonsense same-host URL.
        if href and re.match(r"^(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}(?:/|$)", href, re.I):
            return None
        url = urldefrag(urljoin(base,href)).url
        p = urlsplit(url)
        if p.scheme=='https' and p.netloc==urlsplit(base).netloc and not p.username and not p.password:
            return url
    except ValueError:
        pass
    return None

def exact_day(value):
    try: return datetime.fromisoformat(value.strip()).date()
    except (ValueError,TypeError,AttributeError): pass
    if isinstance(value,str):
        for d,lo,hi in date_window(value.strip()):
            if lo==0 and hi==len(value.strip()): return d
    return None

# Match the date immediately preceding a syndication dateline delimiter. Never
# interpret body dates, last-modified, related stories or a URL as publication.
_WIRE_DATE=re.compile(r'\b([A-Z][a-z]{2,8}\.?\s+\d{1,2},\s+\d{4})\s+(?:/[^/\n]{2,35}/|\((?:BUSINESS WIRE|GLOBE NEWSWIRE)\))\s*[-–—]',re.I)
def dateline_days(markup):
    # Only full paragraph datelines with a leading city. Exclude quotes embedded in news prose.
    result=set()
    for para in re.findall(r'<p\b[^>]*>(.*?)</p\s*>',markup,re.I|re.S):
        s=html_to_text(para)[:230]
        m=_WIRE_DATE.search(s)
        if not m:
            continue
        # Some syndicated releases lead with a newsroom or city-state prefix using mixed case.
        # A publisher-tagged date immediately before the wire name is a stronger dateline cue.
        if re.search(r'<chron\b[^>]*>[^<]{4,35}</chron>\s*(?:</span>\s*)?/[^/]{2,35}/',para,re.I):
            if s[:m.start()].count('.')<=5 and len(s[:m.start()])<=85:
                result.add(exact_day(m.group(1)))

        if m and re.fullmatch(r"[A-Z][A-Z .,'’&/\-]{1,65}(?:,?\s+[A-Za-z.]{2,16})?,\s*",s[:m.start()]):
            result.add(exact_day(m.group(1)))
    return result-{None}

class EntryLinks(HTMLParser):
    def __init__(self, url):
        super().__init__()
        self.url=url
        self.feeds=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='link' and 'alternate' in (a.get('rel') or '').lower().split() and (a.get('type') or '').lower() in ('application/rss+xml','application/atom+xml'):
            if url:=origin_link(self.url,a.get('href') or ''):
                if url!=self.url and url not in self.feeds:self.feeds.append(url)

def feed_entries(raw,base):
    """Return (URL,title,publication day) for same-origin RSS/Atom article entries."""
    if len(raw)>4_000_000 or re.search(br'<!\s*(?:doctype|entity)',raw,re.I):return []
    try: root=ET.fromstring(raw)
    except (ET.ParseError,ValueError): return []
    tag=lambda n:n.tag.split('}')[-1]
    if tag(root) not in ('rss','feed','RDF'):return []
    entries=[]
    for node in root.iter():
        if tag(node) not in ('item','entry'):continue
        url=title=day=None
        for child in node:
            k=tag(child);val=(child.text or '').strip()
            if k=='title':title=val
            if k=='link' and child.get('rel','alternate')=='alternate':
                url=origin_link(base,child.get('href') or val)
            if k in ('pubDate','published'):
                d=exact_day(val)
                if d is None:
                    try:d=parsedate_to_datetime(val).date()
                    except (TypeError,ValueError,OverflowError):pass
                day=d
        if url and title:entries.append((url,title,day))
    return entries

_PREFERRED=re.compile(r'\b(?:preferred (?:stock|shares|securities)|preference shares|depositary shares)\b',re.I)
_COMMON=re.compile(r'\b(?:common (?:stock|shares)|ordinary shares|per common share)\b',re.I)
def preferred_headline(doc):
    # Mixed notices remain in review; general references elsewhere cannot label an event.
    headings=[doc.title or '']
    if doc.snapshot_path:
        from .content.decode import snapshot_markup
        markup=snapshot_markup(doc)
        headings+= [html_to_text(x) for x in re.findall(r'<(?:h1|title)\b[^>]*>(.*?)</(?:h1|title)\s*>',markup,re.I|re.S)]
    if _COMMON.search(doc.text or ''):return False
    return any(len(h)<=350 and re.search(r'\bdividends?\b',h,re.I) and _PREFERRED.search(h) and not _COMMON.search(h) for h in headings)
