"""Issuer IR adapter.

The IR homepage is reference data (in the real system it comes from the Security
Master). What the adapter learns is the *navigation recipe* inside that site:
which paths carry dividend press releases and which are dead ends.

Two strategies:
  explore  - fetch the IR homepage, rank outbound links by keyword, fetch top K.
             This is what a system does the first time it meets an issuer.
  replay   - follow the paths a previous successful run recorded in the playbook.
"""

import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from ..extract import (extract_from_document, has_distribution_content,
                       mentions_security, RawExtraction)
from ..model import SourceDocument, SourceType
from ..net import Fetcher
from ..textutil import parse_date
from ..playbook import Playbook

_LINK_RX = re.compile(r"""<a\b[^>]*href\s*=\s*["']([^"']+)["'][^>]*>(.*?)</a>""",
                      re.I | re.S)

_GOOD = ("dividend", "press-release", "pressrelease", "press_release", "news-release",
         "newsroom", "news-events", "press", "release", "distribution")
_BAD = ("javascript:", "mailto:", "#", ".pdf", ".zip", "twitter", "linkedin",
        "facebook", "youtube", "instagram", "privacy", "cookie", "terms",
        "careers", "contact-us", "sitemap", "login", "subscribe",
        "{{", "}}", "%7b%7b")
# P1: a PDF is a document, not a dead end. Excluding it by extension threw away
# entire issuer archives. The exclusion stays in the default profile so the frozen
# route is unchanged; the parse-enabled route drops only this one entry.
_PDF_EXCLUSION = ".pdf"


def load_registry(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    return json.loads(path.read_text())


_URL_ISO_RX = re.compile(r"(20\d{2})-(\d{2})-(\d{2})")
_URL_PATH_DATE_RX = re.compile(r"/(20\d{2})/(\d{2})/(\d{2})(?:/|$)")
_URL_MDY_RX = re.compile(r"(?<!\d)(\d{1,2})-(\d{1,2})-(20\d{2})(?!\d)")
_URL_COMPACT_RX = re.compile(r"(?<!\d)(20\d{2})(\d{2})(\d{2})(?!\d)")


def link_date(url: str, label: str = "") -> date | None:
    """The publication date a link advertises, if any.

    Home Depot encodes it in the path (`/news-releases/2026/11-19-2026-...`),
    SEC documents use `hd-20260802.htm`, and many sites print it in the anchor
    text. Reading it costs nothing and tells us which PERIOD a link is about.
    """
    path = urlsplit(url).path
    for rx, order in ((_URL_PATH_DATE_RX, "ymd"), (_URL_ISO_RX, "ymd"),
                      (_URL_COMPACT_RX, "ymd"), (_URL_MDY_RX, "mdy")):
        m = rx.search(path if rx is _URL_PATH_DATE_RX else url)
        if not m:
            continue
        a, b, c = (int(x) for x in m.groups())
        y, mo, d = (a, b, c) if order == "ymd" else (c, a, b)
        try:
            return date(y, mo, d)
        except ValueError:
            continue
    return parse_date(label) if label else None


def rank_links(home_url: str, raw_html: str, limit: int = 3,
               anchor: dict | None = None,
               allow_pdf: bool = False) -> list[tuple[int, str, str]]:
    """Score candidate IR links deterministically. Returns (score, url, label).

    With `anchor`, links are also scored on DATE PROXIMITY to the event. Without
    it the newest release always wins, which is how Home Depot's September
    declaration was missed: the homepage's top link was the November release,
    describing a different quarter entirely. Keyword relevance cannot tell two
    dividend releases apart; their dates can.

    `allow_pdf` keeps PDF candidates in the ranking. It changes discovery only;
    scoring is untouched, so a PDF competes on the same terms as an HTML page.
    """
    bad = tuple(b for b in _BAD if not (allow_pdf and b == _PDF_EXCLUSION))
    seen: dict[str, tuple[int, str]] = {}
    for href, label in _LINK_RX.findall(raw_html):
        h = href.strip()
        low = h.lower()
        if any(b in low for b in bad):
            continue
        try:
            url = urljoin(home_url, h)
            parts = urlsplit(url)
        except ValueError:
            continue
        if parts.scheme not in ("http", "https"):
            continue
        text = re.sub(r"<[^>]+>", " ", label).lower()
        score = 0
        for kw in _GOOD:
            if kw in low:
                score += 3
            if kw in text:
                score += 2
        if "dividend" in low or "dividend" in text:
            score += 6
        if re.search(r"20\d{2}", low):
            score += 2
        if anchor:
            ev = anchor.get("ex_date") or anchor.get("record_date")
            ld = link_date(url, text)
            if ev and ld:
                # A declaration precedes its ex-date, typically by 2-8 weeks.
                lead = (ev - ld).days
                if -5 <= lead <= 75:
                    score += 8
                elif lead < -5:
                    score -= 10      # describes a LATER event
                else:
                    score -= 4       # too old to be this declaration
        if score <= 0:
            continue
        prev = seen.get(url)
        if prev is None or score > prev[0]:
            seen[url] = (score, text.strip()[:80])
    ranked = sorted(((s, u, t) for u, (s, t) in seen.items()),
                    key=lambda x: (-x[0], x[1]))
    return ranked[:limit]


class IssuerAdapter:
    def __init__(self, fetcher: Fetcher, registry: dict[str, dict]):
        self.f = fetcher
        self.registry = registry

    def home(self, ticker: str) -> str:
        return self.registry.get(ticker.upper(), {}).get("ir_home", "")

    def _raw(self, doc: SourceDocument) -> str:
        from ..content.decode import snapshot_markup
        return snapshot_markup(doc)

    def explore(self, ticker: str, name: str | None, *, top_k: int = 3,
                known_dead: set[str] | None = None, anchor: dict | None = None,
                productive: list[str] | None = None,
                date_aware: bool = False,
                allow_pdf: bool = False,
                memory_aware: bool = False) -> tuple[list[SourceDocument], list[RawExtraction], dict]:
        """Homepage crawl. Records dead paths so later runs can skip them.

        A page that carries distribution content but defeats our extractor is
        recorded as an extraction gap, NOT as a dead path -- it stays revisitable.
        """
        info = {"strategy": "explore", "home": "", "candidates": 0,
                "dead_paths": [], "extraction_gaps": [], "productive_url": "",
                "observations": []}
        home = self.home(ticker)
        info["home"] = home
        if not home:
            info["error"] = "no IR homepage in registry"
            return [], [], info

        doc = self.f.fetch(home, source_type=SourceType.ISSUER, step="issuer_home")
        docs = [doc]
        if not doc.ok:
            info["dead_paths"].append(home)
            if memory_aware:
                info["observations"].append(self._observe(home, doc, has_content=False,
                                                          extracted=False))
            return docs, [], info

        links = rank_links(home, self._raw(doc), limit=top_k * 3,
                           anchor=anchor if date_aware else None,
                           allow_pdf=allow_pdf)
        info["candidates"] = len(links)
        info["pdf_candidates"] = sum(1 for _s, u, _t in links if u.lower().endswith(".pdf"))
        dead = set(known_dead or ())
        # Paths that produced evidence before go first: that is the reusable
        # recipe the playbook is supposed to distil.
        remembered = [(100, u, "playbook productive path")
                      for u in (productive or []) if u not in dead]
        links = remembered + [l for l in links if l[1] not in {u for _, u, _ in remembered}]
        found: list[RawExtraction] = []
        tried = 0
        for score, url, label in links:
            if url in dead or tried >= top_k:
                continue
            tried += 1
            d = self.f.fetch(url, source_type=SourceType.ISSUER, step="issuer_link")
            docs.append(d)
            if not d.ok:
                info["dead_paths"].append(url)
                if memory_aware:
                    info["observations"].append(self._observe(url, d, False, False))
                continue
            if not mentions_security(d.text, name, ticker):
                if memory_aware:
                    info["observations"].append(self._observe(url, d, False, False))
                continue
            ex = extract_from_document(d, anchor)
            if ex:
                found = ex
                info["productive_url"] = url
                break
            if has_distribution_content(d.text):
                info["extraction_gaps"].append(url)
                if memory_aware:
                    info["observations"].append(self._observe(url, d, True, False))
            else:
                # Distinguish "site is dead" from "site renders client-side".
                # Recording a JS shell as a dead path teaches the playbook to
                # avoid a live site permanently -- learning the wrong lesson.
                raw = ""
                if getattr(d, "snapshot_path", ""):
                    pp = Path(d.snapshot_path)
                    if pp.exists():
                        raw = pp.read_bytes().decode("utf-8", "replace")
                from ..embedded import looks_js_rendered, is_template_shell
                if is_template_shell(raw):
                    info.setdefault("template_shell_paths", []).append(url)
                elif looks_js_rendered(raw):
                    info.setdefault("js_shell_paths", []).append(url)
                else:
                    info["dead_paths"].append(url)
                if memory_aware:
                    info["observations"].append(self._observe(url, d, False, False))
        return docs, found, info

    @staticmethod
    def _observe(url: str, doc: SourceDocument, has_content: bool, extracted: bool) -> dict:
        from ..memory import classify_failure, observe
        ftype = classify_failure(
            ok=doc.ok, http_status=doc.http_status, error=doc.error or "",
            quality_status=doc.content_quality or "", has_content=has_content,
            extracted=extracted)
        reason = (doc.error or "; ".join(doc.quality_reasons)
                  or f"quality={doc.content_quality or 'unassessed'}")
        return observe(url, ftype, reason).to_dict()

    def replay(self, ticker: str, name: str | None, pb: Playbook, anchor: dict | None = None) -> tuple[list[SourceDocument], list[RawExtraction], dict]:
        """Follow the recorded productive path directly."""
        info = {"strategy": "replay", "productive_url": "", "dead_paths": []}
        url = pb.last_successful_url
        if pb.preferred_source != SourceType.ISSUER.value or not url:
            info["error"] = "playbook has no productive issuer path"
            return [], [], info
        d = self.f.fetch(url, source_type=SourceType.ISSUER, step="issuer_playbook")
        if not d.ok:
            info["dead_paths"].append(url)
            return [d], [], info
        ex = extract_from_document(d, anchor)
        if ex:
            info["productive_url"] = url
        elif has_distribution_content(d.text):
            info.setdefault("extraction_gaps", []).append(url)
        return [d], ex, info
