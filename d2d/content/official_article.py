"""Identify a single fully present press-release body inside otherwise templated publisher navigation."""
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit
import re
from ..textutil import html_to_text

VERSION='public-article-body-1'
VOID={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
_RELATED=re.compile(r'(?:^|[-_ ])(?:related|recommended|carousel|teaser|index-item|sidebar|footer)(?:$|[-_ ])')
_CONTAINER=re.compile(r'(?:^|\s)(?:module-news-details|evergreen-news-details-item|news-detail|press-release|article)(?:$|\s)')
_BODY=re.compile(r'(?:^|\s)(?:article-body|release-body|press-release-body|evergreen-news-body|bw-release-body)(?:$|\s)')
_DATE=re.compile(r'(?:^|\s)(?:article-date|article-time|module_date-text|evergreen-news-date-text|press-release-date)(?:$|\s)')
_PRESS_HEADER={'press-release-page-header','cmp-press-release-page-header','press-release-page-header-contents'}
def same_article(url,identities):
    """An old HTTP canonical is tolerated only if an HTTPS publisher identity corroborates the exact path."""
    if not identities:return False
    seen=[]
    matched=False
    base=urlsplit(url)
    # Treat bare and www-prefixed hosts as the same publisher origin: many
    # sites redirect links to www while the feed/archive emits the bare host.
    def _host(netloc):
        return netloc.lower()[4:] if netloc.lower().startswith('www.') else netloc.lower()
    for value in identities:
        if not value:continue
        try:
            p=urlsplit(urljoin(url,value))
        except ValueError:continue
        if (p.scheme in ('http','https') and not p.username and not p.password
                and _host(p.netloc)==_host(base.netloc)
                and p.path.rstrip('/')==base.path.rstrip('/') and p.query==base.query):
            matched=True
            seen.append(p.scheme)
    # Some CMSs emit two canonicals (a site-wide root plus the article itself);
    # one exact article match is enough for the publisher identity check.
    return matched and ('https' in seen or base.scheme=='https') and base.scheme=='https'

class Article(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.stack=[];self.bodies=[];self.dates=[];self.identities=set()
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);cl=(a.get('class') or '').lower()
        parents=self.stack[-1] if self.stack else {}
        forbidden=bool(parents.get('forbidden') or tag in {'nav','aside','footer','script','style','template','noscript'} or _RELATED.search(cl))
        press_header=(parents.get('press_header') or bool(_PRESS_HEADER.intersection(cl.split()))
                      or (a.get('data-component-name') or '').lower()=='articlehero')
        context=parents.get('context') or press_header or bool(_CONTAINER.search(cl)) or tag=='article'
        body=parents.get('body');day=parents.get('day')
        if tag=='link' and 'canonical' in (a.get('rel') or '').lower().split():self.identities.add(a.get('href') or '')
        if tag=='meta' and (a.get('property') or '').lower()=='og:url':self.identities.add(a.get('content') or '')
        if not forbidden and body is None and ((a.get('itemprop') or '').lower()=='articlebody' or _BODY.search(cl) or context and 'module_body' in cl.split()):
            body=len(self.bodies);self.bodies.append({'markup':[],'paragraphs':0})
        if not forbidden and day is None and context and (
                _DATE.search(cl) or press_header and (tag=='time' or 'date' in cl.split())):
            # A valid machine date corroborates the scoped visible header. Some
            # templates emit invalid timestamp attributes; the visible date
            # remains available to the caller for cross-checking.
            if tag=='time' and (stamp:=a.get('datetime')):
                try:self.dates.append([datetime.fromisoformat(stamp).date().isoformat()])
                except ValueError:pass
            day=len(self.dates);self.dates.append([])
        if body is not None and not forbidden:
            self.bodies[body]['markup'].append(self.get_starttag_text() or '')
            self.bodies[body]['paragraphs']+=tag=='p'
        if tag not in VOID:self.stack.append(dict(tag=tag,forbidden=forbidden,context=context,press_header=press_header,body=body,day=day))
    def handle_startendtag(self,t,a):
        self.handle_starttag(t,a)
        if t not in VOID:self.handle_endtag(t)
    def handle_data(self,data):
        if not self.stack:return
        st=self.stack[-1]
        if not st['forbidden']:
            if st['body'] is not None:self.bodies[st['body']]['markup'].append(data)
            if st['day'] is not None:self.dates[st['day']].append(data)
    def handle_entityref(self,n):self.handle_data('&'+n+';')
    def handle_charref(self,n):self.handle_data('&#'+n+';')
    def handle_endtag(self,t):
        if t in VOID:return
        for i in reversed(range(len(self.stack))):
            st=self.stack[i]
            if st['tag']==t:
                if st['body'] is not None and not st['forbidden']:self.bodies[st['body']]['markup'].append('</'+t+'>')
                del self.stack[i:];break
def analyze(markup,url):
    if not isinstance(markup,str) or len(markup)>2_000_000:return None,[]
    p=Article()
    try:p.feed(markup);p.close()
    except (ValueError,AssertionError):return None,[]
    if not same_article(url,p.identities):return None,[]
    days=[''.join(x).strip() for x in p.dates]
    if len(p.bodies)>1:return None,[]
    if not p.bodies:return None,days
    body=p.bodies[0];raw=''.join(body['markup']);text=html_to_text(raw)
    if (body['paragraphs']<1 or len(text)<150 or re.search(r'\{\{|\}\}|<%|\b(?:lorem ipsum|access denied|verify you are human)\b',text,re.I)
            or len(re.findall(r'[a-zA-Z]{2,}',text))<22):return None,days
    return (raw,text),days
