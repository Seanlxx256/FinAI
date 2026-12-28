"""Discover US disclosure candidates without a vendor claim or an expected amount."""

from collections import Counter
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path
import re
import json
from html import unescape
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urldefrag, urljoin, urlsplit

from .content.decode import decode_text, inflate
from .content.official_article import analyze as analyze_article, same_article
from .disclosure_inputs import EntryLinks, dateline_days, exact_day, feed_entries, preferred_headline
from .extract import classify_event, extract_from_document, has_distribution_content
from .model import SourceType
from .net import Fetcher
from .sources.issuer import link_date, rank_links
from .sources.sec import SecAdapter
from .textutil import date_window
from .us_event import competing_dividends


# Periodic reports carry the dividend note (declared rate and, for many
# issuers, the record/pay dates); excluding them left AXP/SCHW's 10-Q unread.
_FORMS = {"8-K", "8-K/A", "6-K", "6-K/A",
          "10-Q", "10-Q/A", "10-K", "10-K/A", "20-F", "40-F",
          "DEF 14A", "DEFA14A"}


def live_sec_fetcher(cache_dir, recorder, *, access_batch=None):
    return Fetcher(cache_dir, recorder,
                   allowed_hosts={"www.sec.gov", "data.sec.gov"}, content_parse=True, access_batch=access_batch)


class _PublicationMarkup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.identities = set()
        self.declared = set()
        self.times = set()
        self.visible = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        prop = (attrs.get("property") or attrs.get("itemprop") or attrs.get("name") or "").lower()
        if tag == "link" and "canonical" in (attrs.get("rel") or "").lower().split():
            self.identities.add(attrs.get("href") or "")
        if tag == "meta" and prop == "og:url":
            self.identities.add(attrs.get("content") or "")
        if prop in {"datepublished", "article:published_time", "articledate", "dc.date.issued", "dcterms.issued"}:
            self.declared.add(attrs.get("content") or attrs.get("datetime") or "")
        if tag == "time" and attrs.get("datetime"):
            self.times.add(attrs["datetime"])

    def handle_data(self, data):
        if re.search(r"^\s*(?:released|published)\s+",data,re.I):
            self.visible.extend(d for d, _, _ in date_window(data))


def _issuer_publication(raw, url):
    """Return one unambiguous publisher date, with the exact basis used."""
    raw, _, _ = inflate(raw)
    days = set()
    for block in re.findall(rb"""<script\b[^>]*\btype=["']application/ld\+json["'][^>]*>(.*?)</script\s*>""",
                            raw, re.I | re.S):
        try:
            data = json.loads(block)
        except (ValueError, UnicodeError):
            continue
        nodes = data if isinstance(data, list) else [data]
        if isinstance(data,dict) and isinstance(data.get("@graph"),list):
            nodes = [*nodes,*data["@graph"]]
        for item in nodes:
            if not isinstance(item, dict) or item.get("@type") != "NewsArticle" or item.get("url") != url:
                continue
            try:
                days.add(datetime.fromisoformat(item["datePublished"]).date())
            except (KeyError, ValueError, TypeError):
                return None, "publication_metadata_invalid"
    parser = _PublicationMarkup()
    markup = decode_text(raw, "")["text"]
    try:parser.feed(markup);parser.close()
    except (ValueError,AssertionError):return None,"publication_metadata_invalid"
    basis = "NewsArticle.datePublished" if days else None
    if parser.identities and not same_article(url,parser.identities):
        return None, "publisher_identity_mismatch"
    if parser.identities and same_article(url,parser.identities):
        explicit = {exact_day(value) for value in parser.declared}
        if None in explicit: return None, "publication_metadata_invalid"
        corroborated = {exact_day(value) for value in parser.times} & set(parser.visible)
        _, visible_header = analyze_article(markup,url)
        header_days = {exact_day(v) for v in visible_header if v}
        if None in header_days:return None,"publication_metadata_invalid"
        wire = dateline_days(markup)
        # Some issuer CMSs wrap each dateline element in its own span.
        for paragraph in re.findall(r"<p\b[^>]*>(.{1,420}?)</p>", markup, re.I | re.S):
            if "/PRNewswire/" not in paragraph:
                continue
            dateline = re.sub(r"<[^>]+>", " ", paragraph.split("/PRNewswire/", 1)[0])
            dates = {day for day, _, _ in date_window(dateline) if day}
            if len(dates) == 1:
                wire = set(wire) | dates
            break
        days.update(explicit | corroborated | wire | header_days)
        basis = basis or ("publisher.datePublished" if explicit else "publisher article date header" if header_days else "publisher dateline" if wire else "time.datetime + visible release date")
        # Some issuer CMSs put the release date only in a hero element with a
        # "date"/"publish" class (e.g. <p class="...-hero-date">Nov. 23, 2026</p>).
        if not days:
            fallback = set()
            for match in re.finditer(r'<[^>]+class=["\'][^"\']*(?:date|publish|dateline)[^"\']*["\'][^>]*>(.*?)</[^>]+>',
                                     markup, re.I | re.S):
                label = re.sub(r"<[^>]+>", " ", match.group(1))
                fallback |= {day for day, _, _ in date_window(label) if day}
            if len(fallback) == 1:
                days.update(fallback)
                basis = "publisher date class"
        if not days:
            # CMS metadata/comment dates (e.g. "ITEMDATE: 2026-10-09 16:30:00").
            meta_days = set()
            for rx in (r"ITEMDATE:\s*(20\d\d-\d{1,2}-\d{1,2})",
                       r'"datePublished"\s*:\s*"(20\d\d-\d{1,2}-\d{1,2})',
                       r'property=["\']article:published_time["\'][^>]*content=["\'](20\d\d-\d{1,2}-\d{1,2})'):
                for match in re.finditer(rx, markup, re.I):
                    try:
                        meta_days.add(date.fromisoformat(match.group(1)))
                    except ValueError:
                        pass
            if len(meta_days) == 1:
                days.update(meta_days)
                basis = "publisher metadata date"
        if not days:
            # Last resort: a dateline date near the top of the visible release.
            body = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", markup, flags=re.I | re.S)
            head = re.sub(r"<[^>]+>", " ", body)
            head = re.sub(r"\s+", " ", head)[:2500]
            fallback = {day for day, _, _ in date_window(head) if day}
            if len(fallback) == 1:
                days.update(fallback)
                basis = "publisher visible dateline"
    return (next(iter(days)), basis) if len(days) == 1 else (None, "publisher_dates_disagree" if days else None)


def _issuer_publication_day(raw, url):
    return _issuer_publication(raw,url)[0]


def _archive_position(url):
    parts = urlsplit(url)
    path = parts.path.rstrip("/")
    query = []
    number = None
    match = re.search(r"/page/([0-9]{1,6})$", path, re.I)
    if match:
        path, number = path[:match.start()], int(match.group(1))
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        if key.lower() in {"page", "paged", "pagenumber"} and re.fullmatch(r"[0-9]{1,6}", value):
            number = int(value)
        else:
            query.append((key, value))
    return (parts.scheme, parts.netloc, path, tuple(sorted(query))), number


class _ArchiveNavigation(HTMLParser):
    """Only follow publisher-linked pagination on the current HTTPS archive."""
    def __init__(self, url):
        super().__init__()
        self.url = url
        self.position, self.number = _archive_position(url)
        self.pages = set()
        self.forward = []
        self.cards = []
        self.link_days = {}
        self.page_sizes = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("li", "article", "tr"):
            self.cards.append((tag, set(), set()))
        if self.cards and attrs.get("datetime"):
            try:
                day = date.fromisoformat(attrs["datetime"][:10])
                self.cards[-1][2].add(day)
            except ValueError:
                pass
        if tag not in ("a", "link") or not attrs.get("href"):
            return
        try:
            url = urldefrag(urljoin(self.url, attrs["href"])).url
            position, number = _archive_position(url)
        except ValueError:
            return
        if self.cards and tag == "a":
            self.cards[-1][1].add(url)
        if position[:2] != self.position[:2] or position[0] != "https":
            return
        rel = (attrs.get("rel") or "").lower().split()
        controls = dict(parse_qsl(urlsplit(url).query, keep_blank_values=True))
        if (controls and set(controls) <= {'o','l'}
                and all(re.fullmatch(r'[0-9]{1,6}',v) for v in controls.values())
                and re.search(r'(?:news|press|release|archive)',urlsplit(url).path,re.I)):
            self.pages.add(url)
            if 'l' in controls and 0 < int(controls['l']) <= 100 and int(controls.get('o','0')) == 0:
                self.page_sizes.append((int(controls['l']),url))
            return
        numbered = position == self.position and number is not None
        if not numbered and "next" not in rel:
            return
        self.pages.add(url)
        if url != self.url and (not numbered or self.number is None or number > self.number):
            self.forward.append(("next" not in rel, number if number is not None else 0, url))

    def handle_endtag(self, tag):
        if not self.cards or self.cards[-1][0] != tag:
            return
        _, links, days = self.cards.pop()
        if len(days) == 1:
            for link in links:
                self.link_days.setdefault(link, set()).update(days)


_ARCHIVED_PAGE_DATE_RX = re.compile(
    r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
    r"\s+\d{1,2},\s+20\d\d")


def _cdx_with_retry(pattern, *, limit=200, live=True, attempts=3):
    """The archive index intermittently answers with an empty list (observed
    BMY: 10 captures one minute, 0 the next), so retry before concluding the
    release was never captured."""
    from .wayback import cdx as _cdx
    import time as _time
    for _ in range(max(1, attempts)):
        try:
            found = _cdx(pattern, limit=limit, cache_only=not live)
        except Exception:
            found = []
        if found:
            return found
        _time.sleep(2.0)
    return []


def _archived_document(href, start, end):
    """An archived release as a SourceDocument, for the article-fetch fallback."""
    from .wayback import lookup, text
    snapshot = lookup(href, start.isoformat())
    if not snapshot:
        return None
    archived = text(snapshot["url"])
    if not archived or not (archived.get("text") or "").strip():
        return None
    from .model import SourceDocument
    from .textutil import parse_date
    published = None
    match = _ARCHIVED_PAGE_DATE_RX.search(archived["text"])
    if match:
        day = parse_date(match.group(0))
        if day and start <= day <= end:
            published = day.isoformat()
    return SourceDocument(
        doc_id=SourceDocument.make_id(href, archived["text"].encode()),
        url=href, source_type=SourceType.ISSUER, fetched_at="",
        http_status=200, ok=True, sha256=archived["sha256"], snapshot_path="",
        published_at=published, text=archived["text"], content_quality="ok", error="")


_ARCHIVE_URL_RX = re.compile(r"^https?://web\.archive\.org/web/\d+(?:[a-z]{2}_)?/(https?://.+)$", re.I)


def _unarchive(href):
    """Wayback rewrites links to web.archive.org/web/<ts>/<original>; undo that
    so the link points at the issuer again and passes the same-host filter."""
    match = _ARCHIVE_URL_RX.match(href or "")
    return match.group(1) if match else href


def _archived_home_markup(home, start, max_drift_days=120):
    """The issuer's own home page from the archive, for link discovery.

    A deep entry page may only be captured years out of range, while the site
    root has a capture near the window, so both are tried and a capture too far
    from the window is rejected rather than used as stale evidence.
    """
    from datetime import date as _date, datetime as _datetime
    from .wayback import html, lookup
    parts = urlsplit(home)
    root = f"{parts.scheme}://{parts.netloc}/"
    seen = []
    for candidate in ([root, home] if root != home else [home]):
        if candidate in seen:
            continue
        seen.append(candidate)
        snapshot = lookup(candidate, start.isoformat())
        if not snapshot:
            continue
        try:
            captured = _datetime.strptime((snapshot.get("timestamp") or "")[:8], "%Y%m%d").date()
        except ValueError:
            continue
        if abs((captured - start).days) > max_drift_days:
            continue
        page = html(snapshot["url"])
        if page:
            return page
    return None


def _links(fetcher, entry, start, end, limit, *, max_pages=3, approved_live=False, announcement=None):
    """Use separate bounded budgets for archive pages and article reads."""
    result = {"scope":"configured issuer archive and same-host articles", "complete":False,
              "archive_pages":[], "archive_stop":None}
    home = entry.get("ir_home")
    if not home:
        return [], {**result, "status":"not_configured"}
    if fetcher.mode != "replay" and not approved_live:
        return [], {**result, "status":"requires_historical_snapshot_replay"}
    url = home
    visited, navigation, ranked_urls = set(), set(), set()
    links = {}
    # The task supplies the announcement date, and many issuers put it in the
    # article URL, so the archive index can name the release directly instead of
    # hoping a home-page capture predates it.
    if announcement:
        from .research_tools import legal
        from .wayback import cdx
        _host = urlsplit(home).netloc
        # A live CDX query costs one request and is the only way a dated
        # release URL surfaces when the archive cache was never warmed.
        _live_cdx = __import__("os").environ.get("CA_EVIDENCE_CDX") == "1"
        _found = cdx(f"https://{_host}/{announcement}*", limit=20, cache_only=not _live_cdx)
        # Press releases live on a newsroom host that can be a different domain
        # entirely (BMY: news.bms.com, while the registry home is
        # bristolmyers.com). Discover those hosts from the archived IR page and
        # query the index on each of them.
        if not _found:
            try:
                _markup = _archived_home_markup(home, start)
                if isinstance(_markup, str) and _markup:
                    from .research_tools import linked_news_sites
                    for _news_host in list(linked_news_sites(_markup, home))[:4]:
                        # CDX only matches prefixes, so a leading wildcard
                        # ("*2026-09-16*") yields nothing; list the newsroom
                        # prefix and keep the captures from the announcement month.
                        for _pattern in (f"https://{_news_host}/news*",
                                         f"https://{_news_host}/*"):
                            _more = _cdx_with_retry(_pattern, limit=200, live=_live_cdx)
                            _month = str(announcement)[:7]
                            _monthly = [u for u in _more if _month in u] if _more else []
                            if _monthly:
                                _more = _monthly
                            elif _more:
                                _more = []
                            if _more:
                                _found = list(_found) + list(_more)
                                break
                        if _found:
                            break
            except Exception:
                pass
        result["cdx_urls"] = _found[:10]
        for _url in _found:
            if _url in links or _url in visited or _url in navigation:
                continue
            if legal(home, _url) != _url:
                continue
            # Rank it as the dated announcement it is, otherwise it sorts after
            # the dated articles and the article budget never reaches it.
            try:
                _stamp = date.fromisoformat(str(announcement))
            except ValueError:
                _stamp = None
            _rank = ((_stamp is None, -30, -_stamp.toordinal() if _stamp else 0, _url))
            links[_url] = (_rank, "archived dated article")
            ranked_urls.add(_url)

    alternate_feeds = []
    feed_dates = {}
    hubs = set()
    listing_dates = {}
    navigation_only = {"template_shell", "js_shell"}
    same_host = set()
    while url:
        visited.add(url)
        doc = fetcher.fetch(url, source_type=SourceType.ISSUER,
                            step="official_ir_home" if url == home else "official_ir_archive_page")
        # A same-origin redirect (e.g. issuer IR home -> /investor-relations) is a
        # normal landing, not an unavailable home. Follow it once.
        if url == home and not doc.ok:
            m = re.fullmatch(r"http (?:301|302|303|307|308) same-origin location (\S+)", doc.error or "")
            if m and m.group(1) not in visited:
                url = m.group(1)
                continue
        if not doc.ok or not doc.snapshot_path or doc.content_quality not in ("", "ok", *navigation_only):
            result["unavailable_reason"] = doc.error or doc.content_quality or "no_snapshot"
            result["archive_stop"] = "page_unavailable"
            result["unavailable_page"] = url
            if url != home:
                break
            # A refused IR home is not the end: the archive holds the same page,
            # so its links still lead to the issuer's own releases.
            archived = _archived_home_markup(home, start)
            if archived is None:
                return [], {**result, "status":"home_unavailable"}
            markup, doc_sha = archived["html"], archived["sha256"]
            result["archive_stop"] = "home_from_archive"
            result["home_archived"] = True
        else:
            raw, _, _ = inflate(Path(doc.snapshot_path).read_bytes())
            markup = decode_text(raw, "")["text"]
            doc_sha = doc.sha256
        nav = _ArchiveNavigation(url)
        nav.feed(markup)
        feeds = EntryLinks(url)
        feeds.feed(markup)
        alternate_feeds.extend(f for f in feeds.feeds if f not in alternate_feeds)
        if doc.content_quality in navigation_only:
            result.setdefault("navigation_only_pages", []).append({"url":url,"quality":doc.content_quality,"sha256":doc.sha256})
        navigation.update(nav.pages)
        result["archive_pages"].append({"url":url, "sha256":doc_sha})
        for score, href, label in rank_links(url, markup, limit=None, allow_pdf=True):
            href = urldefrag(unescape(_unarchive(href))).url
            ranked_urls.add(href)
            if urlsplit(href).scheme != "https" or urlsplit(href).netloc != urlsplit(home).netloc:
                continue
            if href in visited or href in navigation:
                continue
            if re.fullmatch(r"(?:all |latest |view all )?(?:news|news releases|press releases|financial releases|newsroom)(?: archive)?", label.strip(), re.I):
                hubs.add(href)
                navigation.add(href)
                continue
            same_host.add(href)
            days = nav.link_days.get(href, set())
            hint = next(iter(days)) if len(days) == 1 else link_date(href, label)
            if days:
                listing_dates.setdefault(href,set()).update(days)
            if hint is None or start <= hint <= end:
                rank = (hint is None, -score, -hint.toordinal() if hint else 0, href)
                if href not in links or rank < links[href][0]:
                    links[href] = (rank, label)
        next_url = next((candidate for _, _, candidate in sorted(nav.forward) if candidate not in visited), None)
        if not next_url and nav.page_sizes:
            next_url = next((u for _,u in sorted(nav.page_sizes,reverse=True) if u not in visited),None)
        if not next_url and not alternate_feeds:
            next_url = next(iter(sorted(hubs - visited)), None)
        if not next_url:
            result["archive_stop"] = "no_next_link"
            break
        if len(visited) >= max_pages:
            result.update(archive_stop="page_budget", next_page=next_url)
            break
        url = next_url
    # Spend at most one unused archive-page read on an advertised feed. The feed
    # itself never becomes evidence. Apply the same origin and access controls.
    if alternate_feeds and len(visited)<max_pages:
        feed = alternate_feeds[0]
        fdoc = fetcher.fetch(feed,source_type=SourceType.ISSUER,step="official_ir_feed")
        result["feed"] = {"url":feed,"sha256":fdoc.sha256,"ok":fdoc.ok}
        if fdoc.ok and fdoc.snapshot_path and fdoc.content_quality not in ("access_challenge","error_page","http_error"):
            body,_,_=inflate(Path(fdoc.snapshot_path).read_bytes())
            for href,title,pub in feed_entries(body,feed):
                if pub is not None: feed_dates.setdefault(href,set()).add(pub)
                if pub is None or not start<=pub<=end or not re.search(r"dividend|distribution|quarterly results|financial results|earnings",title,re.I): continue
                score = 22 if re.search(r"dividend|distribution",title,re.I) else 12
                rank=(False,-score,-pub.toordinal(),href)
                if href not in links or rank<links[href][0]:links[href]=(rank,title)
                same_host.add(href);ranked_urls.add(href)
    ranked = sorted((rank, label) for href,(rank,label) in links.items() if href not in navigation | visited | set(alternate_feeds))
    # A release-shaped path (news-details / a dated article URL) is the page that
    # announces a dividend; navigation pages are not. Re-order stably after the
    # normal ranking so the article budget reaches announcements first. This does
    # not touch the rank tuples, which two code paths build independently.
    def _release_shaped(item):
        href = item[0][-1]
        return bool(re.search(r"(?:news-details|/\d{4}[-/]|/articles?/|/press-releases?/\d{4})",
                              urlsplit(href).path, re.I))
    _releases = [item for item in ranked if _release_shaped(item)]
    if _releases:
        ranked = _releases + [item for item in ranked if not _release_shaped(item)]
    # The dividend history is the canonical row source. It often ranks below the
    # news links and would be starved by the article limit, so promote it to the
    # front instead of letting the news ranking decide.
    # A dividend registry/history page carries every period's row and is the
    # canonical source, but it usually has no publication date, so the dated
    # press releases outrank it and the article limit starves it. Promote any
    # undated link whose path mentions a dividend, whatever the site calls the
    # page ("dividend-history", "dividends-and-stock-history", ...).
    # A dividend-named release is the target even when it has a date: promote
    # every dividend-path link (not only undated histories) so the small
    # article budget does not spend itself on other releases.
    _history = [(rank, label) for href, (rank, label) in links.items()
                if href not in navigation | visited | set(alternate_feeds)
                and re.search(r"dividend|distribution", urlsplit(href).path, re.I)]
    if _history:
        _history_set = {rank for rank, _ in _history}
        ranked = _history + [(rank, label) for rank, label in ranked if rank not in _history_set]
    # A newsroom index is usually a JS app, so no article links can be parsed
    # from it (BMY). Ask the archive index for captures on the newsroom hosts
    # we actually reached and keep the ones from the announcement month.
    if announcement:
        from .wayback import cdx as _cdx
        import os as _os3
        _live = _os3.environ.get("CA_EVIDENCE_CDX") == "1"
        _month = str(announcement)[:7]
        _newsroom_hosts = {
            urlsplit(u).netloc for u in list(visited) + list(navigation) + list(same_host)
            if "/news" in urlsplit(u).path.lower() and urlsplit(u).netloc != urlsplit(home).netloc
        }
        for _nh in list(_newsroom_hosts)[:3]:
            try:
                for _u in _cdx_with_retry(f"https://{_nh}/news*", limit=200, live=_live) or []:
                    if _month not in _u or _u in links or _u in visited:
                        continue
                    links[_u] = ((True, -25, 0, _u), "archived newsroom capture")
            except Exception:
                pass

    if not ranked:
        if not ranked_urls:
            result["zero_links_reason"] = "no_ranked_disclosure_links"
        elif ranked_urls <= visited | navigation:
            result["zero_links_reason"] = "only_archive_self_link" if ranked_urls == {home} else "only_archive_navigation"
        elif not same_host:
            result["zero_links_reason"] = "no_eligible_same_host_links"
        else:
            result["zero_links_reason"] = "all_dated_links_outside_window"
    # The configured IR home may be a sub-page whose navigation omits the
    # dividend history (Baker Hughes points at press releases). The site root
    # usually links it, so visit it once when it differs from the home page.
    _home_parts = urlsplit(home)
    _root = f"{_home_parts.scheme}://{_home_parts.netloc}/"
    if _root not in visited:
        _root_doc = fetcher.fetch(_root, source_type=SourceType.ISSUER, step="official_ir_root")
        if _root_doc.ok and _root_doc.snapshot_path:
            _raw, _, _ = inflate(Path(_root_doc.snapshot_path).read_bytes())
            _markup = decode_text(_raw, "")["text"]
            _nav = _ArchiveNavigation(_root)
            _nav.feed(_markup)
            navigation.update(_nav.pages)
            for _score, _href, _label in rank_links(_root, _markup, limit=None, allow_pdf=True):
                _href = urldefrag(unescape(_unarchive(_href))).url
                if urlsplit(_href).scheme != "https" or urlsplit(_href).netloc != urlsplit(home).netloc:
                    continue
                # A dividend history is classified as navigation, but it is the
                # canonical row source here, so keep it instead of skipping it.
                _dividend = bool(re.search(r"dividend", urlsplit(_href).path, re.I))
                if _href in visited or (_href in navigation and not _dividend):
                    continue
                same_host.add(_href)
                _days = _nav.link_days.get(_href, set())
                _hint = next(iter(_days)) if len(_days) == 1 else link_date(_href, _label)
                if _days:
                    listing_dates.setdefault(_href, set()).update(_days)
                if _hint is None or start <= _hint <= end:
                    _rank = (_hint is None, -_score, -_hint.toordinal() if _hint else 0, _href)
                    if _href not in links or _rank < links[_href][0]:
                        links[_href] = (_rank, _label)

    if not ranked and (result.get("navigation_only_pages") or result.get("zero_links_reason") in {
            "no_ranked_disclosure_links","only_archive_self_link","only_archive_navigation","no_eligible_same_host_links"}):
        result["unresolved_navigation"] = True
    docs, dated = [], []
    for (_, _, _, href), label in ranked[:limit]:
        doc = fetcher.fetch(href, source_type=SourceType.ISSUER, step="official_ir_announcement", title=label)
        if not doc.ok or not doc.snapshot_path or doc.content_quality not in ("", "ok"):
            # The issuer's own release may still be readable from the archive.
            archived = _archived_document(href, start, end)
            if archived is None:
                result.setdefault("unresolved_articles",[]).append({"url":href,"sha256":doc.sha256,
                            "reason":doc.error or doc.content_quality or "missing_article_bytes"})
                continue
            doc = archived
            result.setdefault("archived_articles",[]).append({"url":href,"sha256":doc.sha256})
        if doc.snapshot_path:
            day, basis = _issuer_publication(Path(doc.snapshot_path).read_bytes(), href)
        else:
            from datetime import date as _date
            day, basis = (_date.fromisoformat(doc.published_at) if doc.published_at else None), "archived_page_date"
        corroborators = feed_dates.get(href,set()) | listing_dates.get(href,set())
        conflict = basis if not day else None
        if len(corroborators)>1 or (day and corroborators and corroborators!={day}):
            conflict = "publisher_dates_disagree"
        if conflict:
            result.setdefault("unresolved_articles",[]).append({"url":href,"sha256":doc.sha256,"reason":conflict})
            continue
        if not day and len(feed_dates.get(href,set()))==1:
            day = next(iter(feed_dates[href])); basis="publisher RSS/Atom entry"
        if day:
            included = start <= day <= end
            dated.append({"url":href, "sha256":doc.sha256, "published":day.isoformat(),
                          "basis":basis, "in_window":included})
            if not included:
                continue
            doc.published_at = day.isoformat()
        elif re.search(r"(?:historical[^/]*dividend|dividend[-_/]history)",urlsplit(href).path,re.I):
            result.setdefault("background_pages", []).append({"url":href, "sha256":doc.sha256})
            # A dividend-history table/registry is evidence, not just background:
            # promote the window-dated row to a candidate document.
            docs.append(doc)
            continue
        docs.append(doc)
    result.update(status="examined", ranked_links=len(ranked_urls), same_host_links=len(same_host),
                  candidate_links=len(ranked), links_attempted=min(len(ranked),limit), dated_articles=dated,
                  budget_limited=len(ranked)>limit or result["archive_stop"]=="page_budget")
    return docs, result


def _candidate(doc):
    if not doc.ok or doc.content_quality not in ("", "ok") or not has_distribution_content(doc.text or ""):
        return None
    event_type, flags = classify_event(doc.text)
    fields = extract_from_document(doc)
    amounts = competing_dividends(doc.text)
    return {
        "status": "needs_event_review",
        "doc_id": doc.doc_id, "source_type": doc.source_type.value,
        "url": doc.url, "sha256": doc.sha256, "accession": doc.accession or None,
        "publication_date": doc.published_at, "fetched_at": doc.fetched_at,
        "event_type_hint": event_type, "event_flags": flags,
        "competing_components": amounts,
        "field_suggestions": _with_announcement(doc, [
            {"field": item.field_name, "value": str(item.value), "quote": item.quote,
             "span": list(item.span), "extractor": item.extractor}
            for item in fields
        ]),
    }


def _with_announcement(doc, suggestions):
    """The declaration/announcement date is a GT field, not just a search window."""
    if doc.published_at and not any(s["field"] == "announcement_date" for s in suggestions):
        suggestions = suggestions + [{"field": "announcement_date", "value": doc.published_at,
                                      "quote": "", "span": [], "extractor": "publication_date_v1"}]
    return suggestions


def _installment_candidates(doc):
    """A document announcing one dividend paid in several installments -> one candidate.

    The candidate carries the first installment in ``field_suggestions`` and the
    remaining installments in ``competing_components`` so a single document keeps
    a single candidate identity while every installment stays matchable.
    """
    if not doc.ok or doc.content_quality not in ("", "ok"):
        return []
    from .extract import extract_dividend_fields, extract_installments
    installments = extract_installments(doc.text or "")
    if len(installments) < 2:
        # A single-tranche declaration (AAPL, MSFT, …) is the common case; the
        # per-document field extractor already resolves it, so it must still
        # become a candidate. Only genuine multi-installment documents take the
        # branch below.
        fields = extract_dividend_fields(doc.text or "")
        if not any(field.field_name == "distribution_amount" for field in fields):
            return []
        base = {"status": "needs_event_review", "doc_id": doc.doc_id,
                "source_type": doc.source_type.value, "url": doc.url, "sha256": doc.sha256,
                "accession": doc.accession or None, "publication_date": doc.published_at,
                "fetched_at": doc.fetched_at, "event_type_hint": "CASH_DISTRIBUTION",
                "event_flags": []}
        return [{**base, "field_suggestions": _with_announcement(doc, [
            # RawExtraction values may be Decimal; manifests are JSON.
            {"field": field.field_name, "value": str(field.value), "quote": field.quote,
             "span": list(field.span or ()), "extractor": field.extractor}
            for field in fields])}]
    base = {"status": "needs_event_review", "doc_id": doc.doc_id,
            "source_type": doc.source_type.value, "url": doc.url, "sha256": doc.sha256,
            "accession": doc.accession or None, "publication_date": doc.published_at,
            "fetched_at": doc.fetched_at, "event_type_hint": "CASH_DISTRIBUTION",
            "event_flags": ["MULTI_INSTALLMENT"]}
    first = installments[0]
    candidate = {**base, "field_suggestions": _with_announcement(doc, [
        {"field": "distribution_amount", "value": first["amount"], "quote": "", "span": [],
         "extractor": "installment_v1"},
        {"field": "record_date", "value": first["record_date"], "quote": "", "span": [],
         "extractor": "installment_v1"},
        {"field": "pay_date", "value": first["pay_date"], "quote": "", "span": [],
         "extractor": "installment_v1"},
        {"field": "declaration_total", "value": first["declaration_total"], "quote": "", "span": [],
         "extractor": "installment_v1"},
        {"field": "installment_count", "value": first["installment_count"], "quote": "", "span": [],
         "extractor": "installment_v1"},
        {"field": "installment_number", "value": first["installment_number"], "quote": "", "span": [],
         "extractor": "installment_v1"}]),
        "competing_components": [
            {"quote": "", "span": [], "amount": inst["amount"],
             "dates": {"record_date": inst["record_date"], "pay_date": inst["pay_date"]},
             "installment_count": inst["installment_count"],
             "installment_number": inst["installment_number"]}
            for inst in installments[1:]]}
    return [candidate]


def _dates_after(text: str, announcement) -> dict:
    """Record/pay dates that follow the announcement.

    A 10-Q dividend note lists several quarters; the first match is usually the
    PREVIOUS one (JNJ). Pick the earliest record date at/after the announcement
    and the earliest payment date after that record date.
    """
    from .extract import PAY_RX, PAY_RX2, PAY_RX3, RECORD_RX, RECORD_RX2
    from .textutil import parse_date
    if not text or announcement is None:
        return {}
    records, pays = [], []
    for rx in (RECORD_RX, RECORD_RX2):
        for m in rx.finditer(text):
            day = parse_date(m.group("d"))
            if day and day >= announcement:
                records.append(day)
    for rx in (PAY_RX, PAY_RX2, PAY_RX3):
        for m in rx.finditer(text):
            day = parse_date(m.group("d"))
            # Without the announcement floor an unrelated older payment line
            # wins (SCHW picked 2025-06-02).
            if day and day >= announcement and (not records or day > min(records)):
                pays.append(day)
    out = {}
    if records:
        out["record_date"] = min(records).isoformat()
    if pays:
        out["pay_date"] = min(pays).isoformat()
    return out


def _stale_candidate(candidate, start):
    """True when a candidate's extracted event dates predate the window start.

    A press-release listing can carry a recent page date while quoting dividends
    from years earlier; the page-date window check alone admits those as current.
    A record/pay date before the window start is unambiguously stale.
    """
    seen = []
    for suggestion in candidate.get("field_suggestions", []):
        if suggestion.get("field") not in ("record_date", "pay_date"):
            continue
        try:
            seen.append(date.fromisoformat(suggestion["value"]))
        except (TypeError, ValueError):
            continue
    # A 10-Q dividend note also quotes earlier quarters. The candidate is only
    # stale when EVERY event date it carries precedes the window, not when one
    # of several is old (SCHW).
    # A document published inside the window is itself current, even when its
    # dividend note also quotes earlier quarters (a 10-Q names 3-4 of them).
    publication = candidate.get("publication_date")
    if publication:
        try:
            if date.fromisoformat(str(publication)) >= start:
                return False
        except (TypeError, ValueError):
            pass
    if seen and max(seen) < start:
        return True
    return False


def _filing_documents(sec, cik, filing, max_docs, attempts=2):
    """Read a filing's documents, retrying once on an empty result.

    A single SEC timeout used to drop a whole document set, which silently
    changed the evidence a case saw and made pass/fail flip between runs.
    """
    docs = []
    for _ in range(max(1, attempts)):
        try:
            docs = sec.filing_documents(cik, filing, exhibits=True, max_docs=max_docs)
        except Exception:
            docs = []
        if docs:
            return docs
        time.sleep(1.0)
    return docs


def _select_dividend_filings(chosen, limit):
    recent = chosen[:limit]
    if len(chosen) <= limit or limit == 1:
        return recent
    # Keep the latest filing for coverage. The periodic report is the most
    # likely home of the declaration dates, so it outranks the 8-K exhibits;
    # among 8-Ks prefer earnings (2.02) and other-event (8.01) disclosures
    # without excluding untagged filings.
    def _priority(pair):
        form = (pair[1].get("form") or "").upper()
        items = pair[1].get("items") or ""
        if form.startswith(("10-Q", "10-K", "20-F", "40-F")):
            return 0
        if re.search(r'(?<![\d.])(?:2\.02|8\.01)(?![\d.])', items):
            return 1
        return 2
    prioritized = sorted(chosen[1:], key=_priority)
    accessions = {filing['accessionNumber'] for _, filing in [recent[0], *prioritized[:limit-1]]}
    return [pair for pair in chosen if pair[1]['accessionNumber'] in accessions]


def discover(fetcher, tickers, start, end, *, announcement=None, issuer_registry=None,
             max_filings=10, max_docs=3, max_ir_links=5, sec_adapter=None, ir_fetcher=None, registered_ciks=None, max_archive_pages=0,
             max_ir_pages=3, exchange_fetcher=None):
    if start > end:
        raise ValueError("discovery start must be on or before end")
    if min(max_filings, max_docs, max_ir_links, max_ir_pages) < 1:
        raise ValueError("discovery limits must be positive")
    registry = issuer_registry or {}
    sec = sec_adapter or SecAdapter(fetcher)
    reports = []
    for ticker in dict.fromkeys(ticker.upper() for ticker in tickers):
        ticker_attempt_start = len(fetcher.recorder.attempts)
        known = (registered_ciks or {}).get(ticker)
        match = {"cik_str":int(known)} if known else sec.resolve(ticker)[0]
        docs = []
        coverage = {"scope": "EDGAR recent current reports and selected exhibits", "complete": False}
        if not match:
            coverage["status"] = "unresolved_sec_identity"
        else:
            cik = int(match["cik_str"])
            sub, submission = sec.submissions(cik)
            if known:
                coverage.update(identity_source="registered_cohort",cik=str(cik))
            if not sub:
                coverage["status"] = "submissions_unavailable"
            elif known and str(sub.get("cik","")).lstrip("0") != str(cik):
                coverage["status"] = "registered_identity_mismatch"
            elif (known and isinstance(sub.get("tickers"),list) and sub["tickers"] and
                    ticker.replace(".","-") not in {str(t).upper().replace(".","-") for t in sub["tickers"]}):
                coverage["status"] = "registered_ticker_mismatch"
            else:
                if getattr(submission, 'sha256', None):
                    coverage['identity_sha256'] = submission.sha256
                recent = sec._recent(sub)
                if max_archive_pages:
                    segments = [segment for segment in sub["filings"].get("files",[])
                                if segment.get("filingFrom","") <= end.isoformat() and
                                segment.get("filingTo","9999") >= start.isoformat()]
                    gaps = []
                    seen = {f["accessionNumber"] for f in recent}
                    for segment in segments[:max_archive_pages]:
                        name = segment.get("name","")
                        if not re.fullmatch(rf"CIK{cik:010d}-submissions-[0-9]+\.json",name):
                            gaps.append("invalid_archive_name")
                            continue
                        page,_ = fetcher.fetch_json("https://data.sec.gov/submissions/"+name,
                                                    source_type=SourceType.REGULATOR,step="sec_submissions_archive")
                        if not isinstance(page,dict) or not isinstance(page.get("form"),list):
                            gaps.append(name)
                            continue
                        for filing in sec._recent({"filings":{"recent":page}}):
                            if filing["accessionNumber"] not in seen:
                                recent.append(filing)
                                seen.add(filing["accessionNumber"])
                    coverage.update(archive_pages_selected=len(segments),archive_page_gaps=gaps,
                                    archive_page_limit_reached=len(segments)>max_archive_pages)
                dated = [(date.fromisoformat(filing["filingDate"]), filing)
                         for filing in recent if filing.get("filingDate")]
                chosen = sorted(((day, filing) for day, filing in dated
                                 if start <= day <= end and filing.get("form") in _FORMS),
                                key=lambda pair: (pair[0], pair[1]["accessionNumber"]), reverse=True)
                oldest = min((day for day, _ in dated), default=None)
                coverage.update(status="examined", cik=str(cik), matching_filings=len(chosen),
                                filings_attempted=min(max_filings, len(chosen)),
                                recent_list_oldest=oldest.isoformat() if oldest else None,
                                older_index_not_examined=bool(sub.get("filings", {}).get("files")),
                                start_precedes_recent=oldest is None or start < oldest,
                                budget_limited=len(chosen) > max_filings, max_documents_per_filing=max_docs)
                selected = {f['accessionNumber'] for _, f in _select_dividend_filings(chosen, max_filings)}
                # Give the research agent the filing list, not only its size: the
                # item codes are what tell a dividend declaration (8.01) apart
                # from an earnings release (2.02).
                coverage['filings'] = [
                    {'filed': day.isoformat(), 'form': filing.get('form'),
                     'items': (filing.get('items') or '').strip(), 'accession': filing['accessionNumber'],
                     'primary_document': filing.get('primaryDocument') or '',
                     'selected': filing['accessionNumber'] in selected}
                    for day, filing in chosen][:20]
                # The declaration is normally the filing published on (or just
                # before) the announcement date. Ordering by form type alone
                # picked a later 10-Q, whose "dividends declared" figure is the
                # PREVIOUS quarter and whose note carries no record date.
                from datetime import date as _date
                try:
                    _ann = (announcement if isinstance(announcement, _date)
                            else _date.fromisoformat(str(announcement)))
                except (TypeError, ValueError):
                    _ann = None
                if _ann is not None:
                    chosen = sorted(
                        chosen,
                        key=lambda pair: (abs((pair[0] - _ann).days)
                                           if pair[0] else 10**9,
                                           (pair[1].get('accessionNumber') or '')))
                # Read the documents of EVERY filing in the window, not only the
                # ones the dividend heuristic selected: when a declaration sits in
                # an exhibit the heuristic ranked out (MAR/META/SCHW), the field
                # simply never enters the candidate set.
                for _, filing in chosen[:max_filings]:
                    _before = len(docs)
                    docs.extend(_filing_documents(sec, cik, filing, max_docs))
                    # A 10-Q/10-K body carries no publication date, so every
                    # candidate from it was rejected as "publication_date
                    # unresolved". The filing date from the submissions index is
                    # the right anchor for those documents.
                    _filed = filing.get('filingDate') or filing.get('filed')
                    if _filed:
                        for _doc in docs[_before:]:
                            if not getattr(_doc, 'published_at', None):
                                _doc.published_at = _filed
                # XBRL names the exact filing that tagged the dividend. Read
                # that filing so record/payment dates come from the same
                # disclosure as the amount, with no full-text search needed.
                import os as _os
                if _os.environ.get("CA_EVIDENCE_XBRL") == "1":
                    try:
                        from datetime import timedelta as _td
                        from .sources.xbrl import XbrlAdapter
                        _facts, _ = XbrlAdapter(fetcher).facts(int(cik))
                        _as_of = (end + _td(days=45)).isoformat()
                        _pick = None
                        if _facts:
                            # The newest per-payment fact can be the PREVIOUS
                            # quarter; the declaration announced now is the one
                            # whose period ends closest to the announcement.
                            _ann = announcement
                            if not isinstance(_ann, _date):
                                try:
                                    _ann = _date.fromisoformat(str(_ann))
                                except (TypeError, ValueError):
                                    _ann = None
                            if _ann is not None:
                                _dated = []
                                for _fact in _facts:
                                    if (_fact.get("filed") or "9999") > _as_of:
                                        continue
                                    try:
                                        _delta = abs((_date.fromisoformat(_fact.get("end", "")) - _ann).days)
                                    except (TypeError, ValueError):
                                        continue
                                    _dated.append((_delta, _fact.get("filed") or "", _fact))
                                if _dated:
                                    _pick = min(_dated, key=lambda t: (t[0], t[1]))[2]
                            if _pick is None:
                                _pick = XbrlAdapter.rate_only(_facts, _as_of)
                        if _pick and _pick.get("accn"):
                            # Match the XBRL accession to the submissions row so
                            # the adapter receives the full filing record
                            # (primaryDocument and friends), not a stub.
                            _want = str(_pick["accn"]).replace("-", "")
                            _match = next((f for _, f in chosen
                                           if str(f.get("accessionNumber") or "").replace("-", "") == _want),
                                          None)
                            _filing = _match or {"accessionNumber": _pick["accn"],
                                                 "form": _pick.get("form")}
                            _added_before = len(docs)
                            docs.extend(_filing_documents(sec, cik, _filing, max_docs))
                            _filed = _filing.get("filingDate") or _filing.get("filed") or _pick.get("filed")
                            for _d in docs[_added_before:]:
                                if _filed and not getattr(_d, "published_at", None):
                                    _d.published_at = _filed
                    except Exception:
                        pass
                sec_attempts = fetcher.recorder.attempts[ticker_attempt_start:]
                allowed = {'OK', 'CACHED'}
                coverage['retrieval'] = {
                    'filing_indexes_read': sum(a.step=='sec_filing_index' and a.outcome.value in allowed
                                               for a in sec_attempts),
                    'filing_indexes_unavailable': sum(a.step=='sec_filing_index' and a.outcome.value not in allowed
                                                       for a in sec_attempts),
                    'documents_read': sum(doc.ok and bool(doc.sha256) and doc.content_quality in ('', 'ok')
                                          and bool(doc.text.strip()) for doc in docs),
                    'document_access_failures': dict(Counter(
                        a.outcome.value for a in sec_attempts if a.step in ('sec_primary_document', 'sec_exhibit_document')
                        and a.outcome.value not in allowed)),
                    'unselected_filings': max(0, len(chosen)-max_filings),
                }
        ir_docs, ir = _links(ir_fetcher or fetcher, registry.get(ticker, {}), start, end, max_ir_links,
                             announcement=announcement,
                             max_pages=max_ir_pages, approved_live=ir_fetcher is not None)
        unique_docs = {doc.doc_id: doc for doc in docs + ir_docs if doc.doc_id}
        candidates, unresolved, candidate_checks = [], [], []
        for doc in unique_docs.values():
            doc_candidates = _installment_candidates(doc)
            if not doc_candidates:
                candidate = _candidate(doc)
                if not candidate:
                    from .research_tools import _table_candidate
                    candidate = _table_candidate(doc, start, end)
                doc_candidates = [candidate] if candidate else []
            source_ref = {"url": doc.url, "sha256": doc.sha256, "doc_id": doc.doc_id}
            if not doc_candidates:
                if not doc.ok:
                    reason = doc.error or "document_unavailable"
                elif doc.content_quality not in ("", "ok"):
                    reason = doc.content_quality
                else:
                    reason = "no_distribution_candidate"
                candidate_checks.append({**source_ref, "outcome": "rejected", "reason": reason})
            for candidate in doc_candidates:
                reason = ("issuer_identity_conflict" if coverage.get("status") in ("registered_identity_mismatch","registered_ticker_mismatch") else
                          "different_security_class" if preferred_headline(doc) else
                          "publication_date_unresolved" if not doc.published_at else None)
                if not reason and _stale_candidate(candidate, start):
                    reason = "stale_event_dates"
                if reason:
                    unresolved.append({**source_ref, "reason": reason})
                    candidate_checks.append({**source_ref, "outcome": "rejected", "reason": reason})
                else:
                    candidates.append(candidate)
                    candidate_checks.append({**source_ref, "outcome": "candidate_added",
                                             "fields": sorted({field["field"] for field in candidate["field_suggestions"]})})
        # SEC XBRL channel: structured per-payment facts, no HTML to parse and
        # no WAF. Used as amount evidence when the documents did not yield one;
        # the adapter keeps a quarterly band so a cumulative figure is never
        # mistaken for this declaration.
        try:
            from .sources.xbrl import XbrlAdapter
            xbrl_facts, xbrl_docs = XbrlAdapter(sec).facts(int(cik))
        except Exception:
            xbrl_facts, xbrl_docs = [], []
        # Visible in the manifest so a silent empty fetch cannot be mistaken
        # for "no fact exists".
        if isinstance(coverage, dict):
            coverage["xbrl_facts"] = len(xbrl_facts)
        if xbrl_facts:
            as_of = end.isoformat()
            # Attach the structured amount to candidates that lack one: the
            # dates and the amount frequently live in different sources, and a
            # separate amount-only candidate could never satisfy all five
            # fields on its own.
            lacking = [cand for cand in candidates
                       if not any(f.get("field") == "distribution_amount"
                                  for f in cand.get("field_suggestions", []))]
            if lacking and candidates:
                attach_to = lacking
            else:
                attach_to = []
            if not candidates:
                pick = XbrlAdapter.rate_only(xbrl_facts, as_of)
                if pick and pick.get("val") is not None:
                    quote = ("us-gaap:%s %s %s..%s filed:%s" % (
                        pick.get("concept"), pick.get("val"),
                        pick.get("start"), pick.get("end"), pick.get("filed")))
                    suggestion = {"field": "distribution_amount",
                                  "value": str(pick["val"]), "quote": quote,
                                  "span": [], "extractor": "xbrl_companyconcept_v1"}
                    if pick.get("currency"):
                        suggestion_ccy = {"field": "currency",
                                          "value": str(pick["currency"]), "quote": quote,
                                          "span": [], "extractor": "xbrl_companyconcept_v1"}
                    else:
                        suggestion_ccy = None
                    base = {"status": "needs_event_review", "doc_id": "xbrl-%s" % cik,
                            "source_type": "REGULATOR", "url": pick.get("source_url"),
                            "sha256": None, "accession": None,
                            "publication_date": pick.get("filed"),
                            "fetched_at": None, "event_type_hint": "CASH_DISTRIBUTION",
                            "event_flags": ["XBRL_FACT"]}
                    fields = [suggestion] + ([suggestion_ccy] if suggestion_ccy else [])
                    if attach_to:
                        for cand in attach_to:
                            cand.setdefault("field_suggestions", []).extend(fields)
                    else:
                        candidates.append({**base, "field_suggestions": _with_announcement(
                            type("D", (), {"published_at": pick.get("filed"), "url": pick.get("source_url")})(),
                            fields)})
        # A 10-Q note can yield a previous quarter's dates first; replace them
        # with the pair that follows this announcement.
        if announcement is not None:
            try:
                _ann = (announcement if isinstance(announcement, _date)
                        else _date.fromisoformat(str(announcement)))
            except (TypeError, ValueError):
                _ann = None
            if _ann is not None:
                for _cand in candidates:
                    _fields = {x.get("field"): x for x in _cand.get("field_suggestions", [])}
                    _rec = _fields.get("record_date", {}).get("value")
                    _pay = _fields.get("pay_date", {}).get("value")
                    _old = min([d for d in (_rec, _pay) if d], default=None)
                    if _old and str(_old) < _ann.isoformat():
                        _doc = unique_docs.get(_cand.get("doc_id"))
                        _fixed = _dates_after(getattr(_doc, "text", "") or "", _ann)
                        for _name, _value in _fixed.items():
                            _slot = _fields.get(_name)
                            if _slot is not None:
                                _slot["value"] = _value
                                _slot["extractor"] = "announcement_window_v1"

        # T3 issuer IR (Q4 platform): when the filing set plus the exchange
        # still lack the event dates, the issuer's own announcement carries
        # them. Only fills what is missing; never overrides a filing.
        if ir_fetcher is not None and announcement:
            try:
                from .sources.q4 import Q4Adapter
                _need = {"distribution_amount", "record_date", "pay_date"}
                _missing = [c for c in candidates
                            if not (_need <= {x.get("field") for x in (c.get("field_suggestions") or [])})]
                if not candidates or _missing:
                    _home = ((registry.get(ticker) or {}).get("ir_home") or "")
                    if _home:
                        _parts = urlsplit(_home)
                        _base = f"{_parts.scheme}://{_parts.netloc}"
                        _expected = None
                        for _cand in candidates:
                            for _s in (_cand.get("field_suggestions") or []):
                                if _s.get("field") == "distribution_amount":
                                    _expected = str(_s.get("value"))
                                    break
                            if _expected:
                                break
                        _found = Q4Adapter(ir_fetcher).find_dividend(_base, str(announcement),
                                                                    expected_amount=_expected)
                        if _found:
                            _suggestions = _found["suggestions"]
                            if candidates:
                                for _cand in _missing:
                                    _cand.setdefault("field_suggestions", []).extend(_suggestions)
                                    _cand["event_flags"] = list(_cand.get("event_flags") or []) + ["ISSUER_Q4"]
                            else:
                                candidates.append({
                                    "doc_id": "issuer-q4-" + ticker.upper(),
                                    "url": _found["url"], "sha256": "",
                                    "publication_date": str(announcement),
                                    "source_type": "ISSUER", "fetched_at": "",
                                    "status": "ok", "field_suggestions": list(_suggestions),
                                    "event_flags": ["ISSUER_Q4"],
                                })
            except Exception:
                pass

        # Evidence union: one declaration is often split across documents (the
        # 10-Q names record/pay dates, the 8-K or XBRL names the amount). Emit a
        # merged candidate when the pieces agree; refuse on any conflict so two
        # different dividends are never averaged into one.
        if len(candidates) > 1:
            _union, _conflict = {}, False
            for _cand in candidates:
                for _s in _cand.get("field_suggestions", []):
                    _f, _v = _s.get("field"), str(_s.get("value"))
                    if _f in _union and _union[_f].get("value") != _s.get("value"):
                        if _f in ("distribution_amount", "record_date", "pay_date",
                                  "announcement_date"):
                            _conflict = True
                    _union.setdefault(_f, _s)
            _have = {("amount_per_share" if k == "distribution_amount" else
                      "payment_date" if k == "pay_date" else k)
                     for k in _union}
            if not _conflict and {"amount_per_share", "record_date", "payment_date"} <= _have:
                candidates.append({**candidates[0],
                                   "field_suggestions": list(_union.values()),
                                   "event_flags": list(candidates[0].get("event_flags") or []) + ["MERGED_EVIDENCE"]})

        # SEC XBRL: structured per-payment facts, no HTML and no WAF. The
        # adapter's period bands keep a cumulative figure from being read as
        # this declaration. Gated by an env flag so unit tests see the old
        # behaviour unless a caller opts in.
        import os as _os
        if _os.environ.get("CA_EVIDENCE_XBRL") == "1":
            try:
                from .sources.xbrl import XbrlAdapter
                _facts, _ = XbrlAdapter(fetcher).facts(int(cik))
            except Exception:
                _facts = []
            if _facts:
                # The 10-Q that tags the declaration is filed weeks after the
                # release, so the window end would exclude every fact.
                from datetime import timedelta as _td
                _as_of = (end + _td(days=45)).isoformat()
                _pick = XbrlAdapter.rate_only(_facts, _as_of)
                if _pick and _pick.get("val") is not None:
                    _quote = "us-gaap:%s %s %s..%s filed:%s" % (
                        _pick.get("concept"), _pick.get("val"),
                        _pick.get("start"), _pick.get("end"), _pick.get("filed"))
                    _sugg = [{"field": "distribution_amount", "value": str(_pick["val"]),
                              "quote": _quote, "span": [],
                              "extractor": "xbrl_companyconcept_v1"}]
                    if _pick.get("currency"):
                        _sugg.append({"field": "currency", "value": str(_pick["currency"]),
                                      "quote": _quote, "span": [],
                                      "extractor": "xbrl_companyconcept_v1"})
                    # The fact names the filing that tagged the dividend. Carrying
                    # it forward lets a later step read that exact filing for the
                    # record/payment dates without any full-text search.
                    _accn = str(_pick.get("accn") or "").replace("-", "")
                    for _cand in candidates:
                        if not any(f.get("field") == "distribution_amount"
                                   for f in _cand.get("field_suggestions", [])):
                            _cand.setdefault("field_suggestions", []).extend(_sugg)
                            if _accn:
                                _cand["xbrl_filing"] = {
                                    "accn": _accn, "form": _pick.get("form"),
                                    "filed": _pick.get("filed"),
                                    "start": _pick.get("start"), "end": _pick.get("end")}

        rows = fetcher.recorder.attempts[ticker_attempt_start:]
        reports.append({"ticker": ticker, "sec": coverage, "ir": ir, "candidates": candidates,
                        "review_leads":unresolved, "candidate_checks": candidate_checks,
                        "documents_available": sum(doc.ok for doc in unique_docs.values()),
                        "attempt_counts": dict(Counter(attempt.outcome.value for attempt in rows)),
                        "attempts": [asdict(attempt) for attempt in rows]})
    return {"start": start.isoformat(), "end": end.isoformat(), "mode": fetcher.mode,
            "securities": reports, "candidate_count": sum(len(row["candidates"]) for row in reports),
            "note": "Candidate coverage only. Review against source text and normalize stable event identities before official feed import."}
