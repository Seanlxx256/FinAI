"""Rate-limited HTTP with an on-disk snapshot cache and per-attempt logging.

Two modes matter for the experiment:

* live   - fetch from the network, write a snapshot, reuse it while fresh.
* replay - never touch the network; serve only cached snapshots.

Replay mode is what makes a baseline-vs-candidate comparison meaningful: both
routes then see exactly the same bytes, so differences in elapsed time and
attempt count are attributable to the routing policy rather than to the network.

Access rules are respected: a 403 is recorded as ACCESS_DENIED and the URL is
never retried; 429 backs off; only transient 5xx errors are retried, bounded.
"""

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from urllib.parse import urlsplit
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from collections import OrderedDict

from .model import Outcome, ResearchAttempt, SourceDocument, SourceType
from .robots import RobotsPolicy, UNREACHABLE_RETRY_SECONDS
from .textutil import date_window, html_to_text
from .transport import source_opener
from . import snapshots

# Operators can supply the contact required for live source access. The
# placeholder below satisfies SEC's declared-User-Agent requirement; replace
# with a real contact address before production.
USER_AGENT = os.environ.get("CA_EVIDENCE_HTTP_USER_AGENT", "CA-Evidence-Research/0.1 (research@finai.example)")

# Conservative per-host budgets. SEC publishes a 10 req/s ceiling; we stay well
# below it so concurrent workers cannot collectively exceed the limit.
_HOST_MIN_INTERVAL = {
    "www.sec.gov": 0.55,
    "data.sec.gov": 0.55,
    "stockanalysis.com": 1.0,
    "api.gdeltproject.org": 6.0,
}
_DEFAULT_MIN_INTERVAL = 1.0


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalize_url(url: str) -> str:
    """IRI -> URI. IR pages sometimes emit links containing non-ASCII glyphs,
    which urllib refuses to encode. Percent-encode the path/query instead."""
    try:
        url.encode("ascii")
        # Some issuer archives publish PDF hrefs with literal ASCII spaces.
        return url.replace(" ", "%20")
    except UnicodeEncodeError:
        pass
    parts = urllib.parse.urlsplit(url)
    path = urllib.parse.quote(parts.path, safe="/%:@&=+$,~!*()'")
    query = urllib.parse.quote(parts.query, safe="=&%?/:@+$,~!*()'")
    frag = urllib.parse.quote(parts.fragment, safe="=&%?/:@+$,~!*()'")
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, query, frag))


def public_same_site_location(url, location):
    """Allow an official same-registrable-domain redirect, e.g.
    www.jnj.com -> www.investor.jnj.com. Cross-site targets stay rejected."""
    if not isinstance(location, str) or not location or len(location) > 1800:
        return None
    if re.search(r'[\x00-\x20\\]', location):
        return None
    try:
        target = urllib.parse.urldefrag(urllib.parse.urljoin(url, location)).url
        a, b = urlsplit(url), urlsplit(target)
        if a.scheme != 'https' or b.scheme != 'https' or b.username or b.password:
            return None
        if b.query or target == url:
            return None
        if re.search(r'/(?:login|sign[-_]?in|account|auth|logout|subscribe|checkout)(?:/|$)',
                     b.path, re.I):
            return None
        ah, bh = (a.hostname or '').lower(), (b.hostname or '').lower()
        if not ah or not bh:
            return None
        abase = '.'.join(ah.split('.')[-2:])
        bbase = '.'.join(bh.split('.')[-2:])
        if ah != bh and (abase != bbase or not bh.endswith('.' + abase)):
            return None
        return normalize_url(target)
    except (ValueError, UnicodeError):
        return None


def public_location(url, location):
    """Expose a publisher's same-origin public path as a lead. Never follow a redirect here."""
    if not isinstance(location,str) or not location or len(location)>1800 or re.search(r'[\x00-\x20\\]',location):
        return None
    try:
        target=urllib.parse.urldefrag(urllib.parse.urljoin(url,location)).url
        a,b=urlsplit(url),urlsplit(target)
        if (a.scheme!='https' or b.scheme!='https' or b.netloc!=a.netloc or b.username or b.password or
                b.query or target==url or re.search(r'/(?:login|sign[-_]?in|account|auth|logout|subscribe|checkout)(?:/|$)',b.path,re.I)):
            return None
        return normalize_url(target)
    except (ValueError,UnicodeError):
        return None


class Recorder:
    """Collects every research attempt made during one case run."""

    def __init__(self, route_version: str):
        self.route_version = route_version
        self.attempts: list[ResearchAttempt] = []

    def add(self, step: str, source_type: str, url: str, outcome: Outcome,
            elapsed_ms: int, http_status: int | None = None, detail: str = "",
            from_cache: bool = False) -> ResearchAttempt:
        a = ResearchAttempt(
            seq=len(self.attempts) + 1, route_version=self.route_version,
            step=step, source_type=source_type, url=url, outcome=outcome,
            elapsed_ms=elapsed_ms, http_status=http_status, detail=detail,
            from_cache=from_cache)
        self.attempts.append(a)
        return a


class SourceAccessBatch:
    """Share live access failures across serial fetchers in one collection batch."""

    def __init__(self):
        self.host_failures = {}
        self.denied_urls = {}
        self.last_hit = {}
        self.skipped = 0
        self.failures = []

    def hold(self, route, url, outcome, status, reason, *, seconds=None, whole_host=False):
        host = urlsplit(url).netloc
        key = (route, host) if whole_host else (route, url)
        until = time.monotonic() + seconds if seconds is not None else None
        record = dict(route=route, host=host, initiating_url=url, outcome=outcome.value,
                      http_status=status, reason=reason, scope="host" if whole_host else "url",
                      retry_after_seconds=seconds, observed_at=now_iso())
        (self.host_failures if whole_host else self.denied_urls)[key] = (until, record)
        self.failures.append(record)

    def blocked(self, route, url):
        for table, key in ((self.host_failures, (route, urlsplit(url).netloc)),
                           (self.denied_urls, (route, url))):
            if saved := table.get(key):
                until, record = saved
                if until is None or time.monotonic() < until:
                    return record
                del table[key]
        return None

    def report(self):
        return {"failures": self.failures, "shared_skips": self.skipped}


def _retry_delay(value):
    if value:
        try:
            if value.isascii() and value.isdigit():
                delay = int(value)
                return max(1, delay) if delay <= 365 * 86400 else None
            when = parsedate_to_datetime(value)
            if when.tzinfo is not None:
                return max(1, int((when - datetime.now(timezone.utc)).total_seconds()) + 1)
        except (ValueError, OverflowError, TypeError, IndexError):
            pass
    return 60


_PER_SHARE_RX = re.compile(r"(?:\$|USD\s?)\s*\d+(?:\.\d+)?\s*(?:USD|per\s+share)?|\b\d+\.\d{2,4}\s*USD\b", re.I)


def _has_dividend_data(text: str) -> bool:
    return bool(_PER_SHARE_RX.search(text) and date_window(text))


def _dividend_page_without_data(doc) -> bool:
    """A dividend page whose rows arrive from an API: wording present, data absent."""
    text = doc.text or ""
    if "dividend" not in doc.url.lower() and "dividend" not in text[:4000].lower():
        return False
    if not re.search(r"\bdividends?\b", text, re.I):
        return False
    return not _has_dividend_data(text)


class Fetcher:
    def __init__(self, cache_dir: Path, recorder: Recorder, mode: str = "live",
                 max_age_hours: float = 24.0, timeout: float = 25.0,
                 content_parse: bool = False, *, opener=None, allowed_hosts=None,
                 access_batch=None, access_route="default", network_retries=2,user_agent=None):
        self.user_agent=user_agent or USER_AGENT
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.recorder = recorder
        self.mode = mode
        self.max_age_hours = max_age_hours
        self.timeout = timeout
        self.network_retries = network_retries
        self.opener = opener
        self.allowed_hosts = allowed_hosts
        self.hosts_by_source = None
        self.read_only_fallbacks = ()
        # P1 opt-in. Off by default: the frozen route keeps the single-step
        # UTF-8 decode it was measured with, so R0 stays byte-identical.
        self.content_parse = content_parse
        self.parse_records: list[dict] = []
        self.parsed_cache_dir: Path | None = None
        self._parsed_cache = OrderedDict()
        self.parse_cache_hits = 0
        self.parse_cache_misses = 0
        self.parse_elapsed_ms = 0.0
        self.access_batch = access_batch or SourceAccessBatch()
        self.access_route = access_route
        self._last_hit = self.access_batch.last_hit
        # robots.txt is enforced here, at the single network entry point, so no
        # adapter can route around it. The policy cache sits beside the snapshots.
        self.render_js_shells = os.environ.get("CA_EVIDENCE_RENDER_JS", "1") == "1"
        self.robots = RobotsPolicy(self.cache_dir.parent / "robots", self.user_agent, opener=opener)

    # ---------------- P1 parse layer ----------------
    def parse_snapshot(self, raw: bytes, meta: dict) -> tuple[dict, str, Path | None]:
        """Reuse the versioned parse of the same bytes and transport metadata."""
        from .content.parse import parse_document, parse_cache_key, write_parse_cache
        key = parse_cache_key(raw, meta)
        artifact = (self.parsed_cache_dir / key[:2] / f"{key}.json") if self.parsed_cache_dir else None
        parsed = self._parsed_cache.pop(key, None)
        if parsed is None and artifact and artifact.exists():
            try:
                row = json.loads(artifact.read_text())
                if row.get("cache_key") == key and isinstance(row.get("text"), str):
                    parsed = row
            except (OSError, ValueError, AttributeError):
                pass
        if parsed is None:
            self.parse_cache_misses += 1
            parsed = parse_document(
                raw, content_type=meta.get("content_type", ""),
                content_encoding=meta.get("content_encoding", ""),
                http_status=meta.get("http_status"),
                legacy_sidecar="content_encoding" not in meta)
            if artifact:
                write_parse_cache(artifact, {**parsed, "cache_key": key})
        else:
            self.parse_cache_hits += 1
        self._parsed_cache[key] = parsed
        while len(self._parsed_cache) > 16:
            self._parsed_cache.popitem(last=False)
        return parsed, key, artifact

    def _apply_parse(self, doc: SourceDocument, raw: bytes | None, meta: dict) -> None:
        """Derive text and quality from the immutable bytes, without touching them."""
        if raw is None:
            return
        started = time.monotonic()
        parsed, key, artifact = self.parse_snapshot(raw, meta)
        self.parse_records.append({k: parsed[k] for k in (
            "content_hash", "parser_version", "quality_status", "format", "text_chars")})
        self.parse_records[-1].update(cache_key=key, artifact_path=str(artifact) if artifact else None,
                                      url=doc.url)
        doc.content_quality = parsed["quality_status"]
        doc.quality_reasons = list(parsed["quality"]["reasons"])
        doc.parser_version = parsed["parser_version"]
        doc.encoding = parsed["encoding"] or ""
        doc.encoding_basis = parsed["encoding_basis"] or ""
        doc.content_encoding_applied = parsed["content_encoding_applied"] or ""
        doc.page_spans = parsed["pages"]
        doc.table_count = len(parsed["tables"])
        # Only replace the text when the parse layer actually produced something.
        # A PDF with no text layer must not silently erase the old behaviour.
        if parsed["text"].strip():
            doc.text = parsed["text"]
        elif parsed["quality_status"] in ("parse_failed", "binary_unhandled"):
            doc.text = ""
        if (self.mode != "replay" and self.render_js_shells and doc.ok
                and doc.content_quality in ("ok", "js_shell", "template_shell")):
            missing_data = _dividend_page_without_data(doc)
            if missing_data or (parsed["quality_status"] == "js_shell" and not parsed["text"].strip()):
                self._render_js_shell(doc, require_dividend_data=missing_data)
        self.parse_elapsed_ms += (time.monotonic() - started) * 1000

    def _render_js_shell(self, doc, *, require_dividend_data=False) -> bool:
        from .content.render import render_html
        dom, note = render_html(doc.url, timeout=30, virtual_time_ms=8000)
        trace = self.parse_records[-1] if self.parse_records else {}
        trace["render"] = note
        if not dom:
            trace["render_decision"] = "no_rendered_document"
            return False
        rendered_raw = dom.encode("utf-8")
        parsed, _, _ = self.parse_snapshot(rendered_raw, {
            "content_type": "text/html; charset=utf-8", "http_status": 200, "content_encoding": ""})
        trace.update(rendered_sha256=parsed["content_hash"], rendered_text_chars=len(parsed["text"]),
                     rendered_quality=parsed["quality_status"])
        if parsed["quality_status"] != "ok" or not parsed["text"].strip():
            trace["render_decision"] = "rendered_document_unusable"
            return False
        if require_dividend_data and not _has_dividend_data(parsed["text"]):
            trace["render_decision"] = "rendered_document_missing_dividend_data"
            return False
        meta = self._write_cache(doc.url, rendered_raw, 200,
                                 "text/html; charset=utf-8", official=True, content_encoding="")
        trace["render_decision"] = "rendered_document_selected"
        doc.sha256 = meta["sha256"]
        doc.doc_id = SourceDocument.make_id(doc.url, rendered_raw)
        doc.fetched_at = meta["fetched_at"]
        doc.snapshot_path = str(self.snapshot_body(doc.url, meta))
        doc.text = parsed["text"]
        doc.content_quality = parsed["quality_status"]
        doc.quality_reasons = list(parsed["quality"]["reasons"]) + ["rendered client-side"]
        doc.parser_version = parsed["parser_version"]
        doc.page_spans = parsed["pages"]
        doc.table_count = len(parsed["tables"])
        return True

    def _record_document(self, attempt, doc, raw, meta):
        if self.content_parse:
            self._apply_parse(doc, raw, meta)
        if doc.sha256:
            attempt.document = {
                "doc_id": doc.doc_id, "sha256": doc.sha256, "published": doc.published_at,
                "fetched_at": doc.fetched_at, "accession": doc.accession,
                "content_quality": doc.content_quality,
            }
            if self.content_parse:
                trace = self.parse_records[-1]
                attempt.document.update({k: trace[k] for k in (
                    "render", "render_decision", "rendered_sha256",
                    "rendered_text_chars", "rendered_quality") if k in trace})

    # ---------------- cache helpers ----------------
    def _key(self, url: str) -> str:
        return hashlib.sha256(url.encode()).hexdigest()

    def _paths(self, url: str) -> tuple[Path, Path]:
        k = self._key(url)
        sub = self.cache_dir / k[:2]
        sub.mkdir(parents=True, exist_ok=True)
        return sub / f"{k}.body", sub / f"{k}.json"

    def _read_cache(self, url: str) -> tuple[bytes, dict] | None:
        body_p, meta_p = self._paths(url)
        with snapshots.read_lock(body_p):
            return self._read_pair(url,body_p,meta_p)

    def _read_pair(self,url,body_p,meta_p):
        self.cache_pin_invalid = False
        if not body_p.exists() or not meta_p.exists():
            return None
        try:
            meta = json.loads(meta_p.read_text())
            raw = body_p.read_bytes()
            if (not isinstance(meta, dict) or meta.get("url") != url
                    or meta.get("sha256") != hashlib.sha256(raw).hexdigest()
                    or not isinstance(meta.get("content_type",""),str)
                    or not isinstance(meta.get("content_encoding",""),str)
                    or type(meta.get("http_status")) is not int
                    or not datetime.fromisoformat(meta["fetched_at"]).tzinfo):
                raise ValueError("inconsistent snapshot metadata")
            return raw, meta
        except (OSError, ValueError, KeyError, TypeError):
            self.cache_pin_invalid = True
            return None

    def _write_cache(self, url: str, raw: bytes, status: int, ctype: str, *,
                     official=False, content_encoding=None) -> dict:
        body_p, meta_p = self._paths(url)
        meta = {
            "url": url, "fetched_at": now_iso(), "http_status": status,
            "content_type": ctype, "sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw),
            # Recorded from P1 onward. Older sidecars lack it and the parse layer
            # reports that as a limitation instead of assuming identity.
            "content_encoding": (getattr(self, "_last_content_encoding", "") or ""
                                 if content_encoding is None else content_encoding),
        }
        with snapshots.write_lock(body_p):
            if official:
                previous = self._read_pair(url,body_p,meta_p)
                if previous and previous[1]["sha256"] != meta["sha256"]:
                    snapshots.preserve(body_p, *previous)
                snapshots.preserve(body_p, raw, meta)
            snapshots.atomic_write(body_p, raw)
            snapshots.atomic_write(meta_p, json.dumps(meta, indent=2).encode())
        return meta

    def snapshot_body(self, url, meta):
        current = self._paths(url)[0]
        archived = snapshots.version_base(current.with_suffix(""), meta["sha256"]).with_suffix(".body")
        if archived.is_file() and hashlib.sha256(archived.read_bytes()).hexdigest()==meta["sha256"]:
            return archived
        return current

    def has_snapshot(self, url: str) -> bool:
        return self._read_cache(url) is not None

    # ---------------- rate limiting ----------------
    def _throttle(self, url: str) -> None:
        host = urllib.parse.urlsplit(url).netloc
        interval = _HOST_MIN_INTERVAL.get(host, _DEFAULT_MIN_INTERVAL)
        # A published Crawl-delay is a floor we must not go below, even if our
        # own budget is more permissive.
        try:
            published = self.robots.crawl_delay(url)
        except Exception:
            published = None
        if published:
            interval = max(interval, float(published))
        last = self._last_hit.get(host, 0.0)
        wait = interval - (time.monotonic() - last)
        if wait > 0:
            time.sleep(wait)
        self._last_hit[host] = time.monotonic()

    # ---------------- main entry ----------------
    def fetch(self, url: str, *, source_type: SourceType, step: str,
              published_at: str | None = None, title: str = "",
              timeout: float | None = None, form: str = "", items: str = "",
              accession: str = "") -> SourceDocument:
        t0 = time.monotonic()
        self._timeout_override = timeout
        url = normalize_url(url)
        if self.allowed_hosts is not None:
            parts = urlsplit(url)
            role_hosts = self.hosts_by_source.get(source_type,set()) if self.hosts_by_source is not None else self.allowed_hosts
            if parts.scheme != "https" or parts.netloc not in self.allowed_hosts or parts.netloc not in role_hosts:
                self.recorder.add(step, source_type.value, url, Outcome.ACCESS_DENIED,
                                  0, detail="source not allowed for this fetcher")
                return SourceDocument("", url, source_type, now_iso(), None, False,
                                      error="source not allowed for this fetcher")

        cached = self._read_cache(url)
        cached_path = None
        if cached is None:
            for directory in self.read_only_fallbacks:
                base = snapshots.url_base(directory,url)
                try:
                    meta = json.loads(base.with_suffix(".json").read_bytes())
                    raw,meta,cached_path = snapshots.pinned_pair(directory,url,meta["sha256"])
                    if type(meta["http_status"]) is not int or datetime.fromisoformat(meta["fetched_at"]).tzinfo is None:
                        continue
                except (OSError,ValueError,TypeError,KeyError):
                    continue
                cached = raw,meta
                break
        if cached is not None:
            raw, meta = cached
            age_h = (time.time() - datetime.fromisoformat(meta["fetched_at"]).timestamp()) / 3600
            if self.mode == "replay" or age_h <= self.max_age_hours:
                text = self._decode(raw, meta.get("content_type", ""))
                doc = SourceDocument(
                    doc_id=SourceDocument.make_id(url, raw), url=url,
                    source_type=source_type, fetched_at=meta["fetched_at"],
                    http_status=meta["http_status"], ok=200 <= meta["http_status"] < 300,
                    sha256=meta["sha256"], snapshot_path=str(cached_path or self.snapshot_body(url,meta)),
                    published_at=published_at, title=title, text=text,
                    form=form, items=items, accession=accession)
                attempt = self.recorder.add(step, source_type.value, url, Outcome.CACHED,
                                  int((time.monotonic() - t0) * 1000),
                                  meta["http_status"], f"snapshot age {age_h:.1f}h",
                                  from_cache=True)
                self._record_document(attempt, doc, raw, meta)
                return doc

        if self.mode == "replay":
            self.recorder.add(step, source_type.value, url, Outcome.NO_SNAPSHOT,
                              int((time.monotonic() - t0) * 1000),
                              detail="replay mode and no cached snapshot")
            return SourceDocument("", url, source_type, now_iso(), None, False,
                                  error="no snapshot available in replay mode")

        # Only live requests are gated. Reading our own snapshot is not a
        # request to the site, so the cache branch above is deliberately exempt.
        if hold := self.access_batch.blocked(self.access_route, url):
            self.access_batch.skipped += 1
            why = f"shared {hold['scope']} failure: {hold['reason']}"
            outcome = Outcome(hold["outcome"])
            if outcome in {Outcome.TIMEOUT, Outcome.HTTP_ERROR} and hold["retry_after_seconds"] is not None:
                outcome = Outcome.SKIPPED_COOLDOWN
                why = f"cooldown: {why}"
            self.recorder.add(step, source_type.value, url, outcome,
                              int((time.monotonic() - t0) * 1000), hold["http_status"], why)
            return SourceDocument("", url, source_type, now_iso(), hold["http_status"], False, error=why)
        if self.opener is None:
            self.opener = source_opener(restrict_redirects=self.allowed_hosts is not None)
            self.robots.opener = self.opener
        allowed, why = self.robots.check(url)
        if not allowed:
            policy = self.robots.report().get(urlsplit(url).netloc, {})
            state = policy.get("state")
            if state in ("denied", "unreachable", "not_a_policy"):
                delay = UNREACHABLE_RETRY_SECONDS if state == "unreachable" else None
                self.access_batch.hold(self.access_route, url, Outcome.ROBOTS_DISALLOWED, None,
                                       why, seconds=delay, whole_host=True)
            self.recorder.add(step, source_type.value, url, Outcome.ROBOTS_DISALLOWED,
                              int((time.monotonic() - t0) * 1000), detail=why)
            return SourceDocument("", url, source_type, now_iso(), None, False,
                                  error=f"robots: {why}")

        raw, status, ctype, err = self._network(url)
        elapsed = int((time.monotonic() - t0) * 1000)

        if err == "denied":
            outcome = Outcome.ACCESS_DENIED
            self.access_batch.hold(self.access_route, url, outcome, status, err)
        elif status == 404:
            outcome = Outcome.NOT_FOUND
        elif err.startswith("timeout:"):
            outcome = Outcome.TIMEOUT
        elif status is None or not 200 <= status < 300:
            outcome = Outcome.HTTP_ERROR
        else:
            outcome = Outcome.OK

        if outcome == Outcome.TIMEOUT or (status and 500 <= status < 600) or err.startswith("network:"):
            self.access_batch.hold(self.access_route, url, outcome, status, err, seconds=45, whole_host=True)

        meta = {}
        if raw is not None and status and 200 <= status < 300:
            official = source_type in (SourceType.ISSUER,SourceType.REGULATOR,SourceType.EXCHANGE)
            meta = self._write_cache(url, raw, status, ctype, official=official)

        attempt = self.recorder.add(step, source_type.value, url, outcome, elapsed, status, err)

        text = self._decode(raw, ctype) if raw is not None else ""
        doc = SourceDocument(
            doc_id=SourceDocument.make_id(url, raw or b""), url=url,
            source_type=source_type, fetched_at=now_iso(), http_status=status,
            ok=bool(status and 200 <= status < 300),
            sha256=meta.get("sha256", ""), snapshot_path=str(self.snapshot_body(url,meta)) if meta else "",
            published_at=published_at, title=title, error=err, text=text,
            form=form, items=items, accession=accession)
        self._record_document(attempt, doc, raw, meta or {"content_type": ctype, "http_status": status})
        return doc

    # ---------------- network ----------------
    def _network(self, url: str) -> tuple[bytes | None, int | None, str, str]:
        host = urlsplit(url).netloc
        if (hold := self.access_batch.blocked(self.access_route, url)) and hold["http_status"] == 429:
            return None, 429, "", "rate limit still active for this collection"
        trips = getattr(self, "_host_timeouts", None)
        if trips is None:
            trips = self._host_timeouts = {}
        reopen_at = getattr(self, "_host_probe_after", None)
        if reopen_at is None:
            reopen_at = self._host_probe_after = {}
        if trips.get(host, 0) >= 2:
            if time.monotonic() < reopen_at.get(host, float("inf")):
                return None, None, "", "host circuit open"
            trips[host] = 1
        retries = self.network_retries
        budget = getattr(self, "_timeout_override", None) or self.timeout
        redirects = 0
        for attempt in range(retries + 1):
            self._throttle(url)
            req = urllib.request.Request(url, headers={
                "User-Agent": self.user_agent,
                "Accept": "text/html,application/json,application/xhtml+xml,*/*",
                "Accept-Encoding": "identity",
            })
            stage = "waiting for headers"
            try:
                open_url = self.opener or urllib.request.urlopen
                with open_url(req, timeout=budget) as resp:
                    stage = "reading response body"
                    self._last_content_encoding = resp.headers.get("Content-Encoding", "")
                    raw = self._read_bounded(resp, budget)
                    trips.pop(host, None)
                    reopen_at.pop(host, None)
                    return raw, resp.status, resp.headers.get("Content-Type", ""), ""
            except urllib.error.HTTPError as e:
                if e.code in (301,302,303,307,308):
                    location=public_same_site_location(url,e.headers.get('Location') if e.headers else None)
                    e.close()
                    # Follow a public same-site redirect in-place. A subdomain
                    # target must pass its own robots check; this is what lets
                    # www.jnj.com reach www.investor.jnj.com without weakening
                    # policy for unrelated hosts.
                    if location and redirects < 2:
                        if urlsplit(location).netloc.lower() != urlsplit(url).netloc.lower():
                            allowed, why = self.robots.check(location)
                            if not allowed:
                                return None, e.code, "", f"http {e.code}; redirect blocked by robots: {why}"
                        url = location
                        redirects += 1
                        continue
                    return None,e.code,"",f"http {e.code}"+(f" same-origin location {location}" if location else "")
                e.close()
                if e.code in (401, 403):
                    return None, e.code, "", "denied"
                if e.code == 404:
                    return None, 404, "", "not found"
                if e.code == 429:
                    retry_after = e.headers.get("Retry-After") if e.headers else None
                    reason = "rate limited" + (f"; retry-after {retry_after}" if retry_after else "")
                    self.access_batch.hold(self.access_route, url, Outcome.HTTP_ERROR, 429, reason,
                                           seconds=_retry_delay(retry_after), whole_host=True)
                    return None, 429, "", reason
                if 500 <= e.code < 600 and attempt < retries:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                return None, e.code, "", f"http {e.code}"
            except OSError as e:
                if isinstance(e, TimeoutError) or isinstance(getattr(e,"reason",None), TimeoutError):
                    trips[host] = trips.get(host, 0) + 1
                    if trips[host] >= 2:
                        reopen_at[host] = time.monotonic() + 45
                    if attempt < min(1, retries) and trips[host] < 2:
                        continue
                    return None, None, "", f"timeout: {stage}"
                if attempt < retries:
                    time.sleep(1.0)
                    continue
                return None, None, "", f"network: {e}"
        return None, None, "", "exhausted retries"

    @staticmethod
    def _read_bounded(resp, budget: float, hard_cap: float = 45.0) -> bytes:
        """Read the body under a TOTAL wall-clock deadline.

        `urlopen(timeout=...)` bounds a single socket operation, not the whole
        response. A server that dribbles bytes resets that timer on every read
        and can hold the connection open indefinitely -- observed here as a
        14-minute stall with an ESTABLISHED socket and no new snapshot. Chunked
        reading with a total deadline turns that into a normal timeout.
        """
        deadline = time.monotonic() + min(max(budget * 2, budget), hard_cap)
        chunks: list[bytes] = []
        while True:
            if time.monotonic() > deadline:
                raise TimeoutError("total response deadline exceeded")
            block = resp.read(65536)
            if not block:
                break
            chunks.append(block)
        return b"".join(chunks)

    @staticmethod
    def _decode(raw: bytes | None, ctype: str) -> str:
        if raw is None:
            return ""
        text = raw.decode("utf-8", "replace")
        if "json" in ctype or text.lstrip()[:1] in ("{", "["):
            return text
        return html_to_text(text)

    def fetch_json(self, url: str, *, source_type: SourceType, step: str):
        doc = self.fetch(url, source_type=source_type, step=step)
        if not doc.ok:
            return None, doc
        try:
            return json.loads(doc.text), doc
        except json.JSONDecodeError:
            return None, doc
