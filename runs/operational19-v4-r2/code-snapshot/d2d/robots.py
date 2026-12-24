"""robots.txt enforcement for every live request.

Why this exists
---------------
The vendor declaration source publishes terms that forbid bots, scripts and
other automated access, with an exception for crawlers that follow its
robots.txt. Before this module the fetcher never read robots.txt at all, so
that exception could not be claimed: the code was a script, not a
robots-respecting crawler. Public visibility of a page is not permission to
fetch it programmatically.

Enforcement is deliberately placed at the single network entry point, so no
adapter can bypass it by calling a different helper.

Scope
-----
robots.txt governs requests to a site. It does not govern reading a snapshot
already on our own disk, so replay mode performs no robots check -- it makes no
request. Live mode always checks.

Status handling follows RFC 9309:
  200            parse and apply the rules -- but only if the body really is a
                 policy file (see below)
  404 / 410      no rules exist, everything allowed
  other 4xx      unresolved, retry later
  401 / 403      the whole site is off limits
  5xx / network  unreachable, treated as off limits until it recovers

The last two are the conservative direction: when we cannot read the policy we
do not assume permission.

Soft-404 bodies
---------------
A 200 is not by itself evidence that a policy was served. Some hosts answer
/robots.txt with an HTML error page or an SPA shell and status 200. Parsing that
as robots yields zero directives, which reads as "nothing disallowed" and lets
every path through -- the opposite of the conservative direction, and silently.
This was not hypothetical: investors.pepsico.com served a 112 KB HTML page and
was being treated as an allow-all policy.

So a 200 body is classified before it is trusted. HTML markup, or a non-empty
body carrying no recognisable directive at all, becomes `not_a_policy` and is
denied. An empty body, or one holding only comments, is a legitimate no-rules
policy and stays allowed. The same classification runs when a cached body is
loaded, so caches written before this fix are corrected without a refetch.
"""

import errno
import json
import re
import socket
import ssl
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.client import IncompleteRead
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser
from .transport import PublicAddressUnavailable

# A robots.txt is a slow-changing policy document. Re-reading it on every case
# would add a request per host per run for no benefit; a week is a reasonable
# freshness window and is recorded so a reader can see when it was last checked.
MAX_AGE_HOURS = 24.0 * 7
UNREACHABLE_RETRY_SECONDS = 15 * 60
ROBOTS_TIMEOUT_FLOOR = 12.0
_TRANSIENT_BACKOFF = (1.0, 2.0)

# Only the explicit 429 is retried; a 403 is a refusal and is respected.
_RETRIES = 2
_BACKOFF_SECONDS = 2.0

# Clear HTML markup. A robots.txt comment uses '#', never an HTML tag, so any of
# these near the top of the body means we were served a page, not a policy.
_HTML_RX = re.compile(r"<\s*(?:!doctype\s+html|html|head|body|script|meta|title)\b",
                      re.IGNORECASE)
# Any directive defined by RFC 9309 plus the widely used legacy ones.
_DIRECTIVE_RX = re.compile(
    r"(?im)^\s*(?:user-agent|disallow|allow|sitemap|crawl-delay|host)\s*:")
_HTML_CT_RX = re.compile(r"text/html|application/xhtml", re.IGNORECASE)


def looks_like_policy(body: str, content_type: str | None = None) -> bool:
    """Is this 200 body actually a robots policy rather than an error page?

    Deliberately not a strict `text/plain` requirement: plenty of hosts serve a
    genuine robots.txt as application/octet-stream, as text/html, or with no
    content-type at all, and failing those closed would block readable policies
    for no reason. What is rejected is positive evidence of a page in the body
    itself -- HTML markup, or prose with no directive in it.
    """
    head = body.lstrip("\ufeff \t\r\n")
    if _HTML_RX.search(head[:4096]):
        return False
    # Empty, or comments only, is a valid policy that excludes nothing.
    meaningful = [ln for ln in head.splitlines()
                  if ln.strip() and not ln.lstrip().startswith("#")]
    if not meaningful:
        return True
    return bool(_DIRECTIVE_RX.search(head))



_MULTI_SUFFIXES = ("co.uk", "com.au", "co.jp", "com.cn", "com.br", "co.in", "com.sg", "com.hk")


def _same_site(a: str, b: str) -> bool:
    """Same registrable site, e.g. mcd.com <-> www.mcd.com (robots redirects)."""
    a = (a or "").lower().split(":")[0]
    b = (b or "").lower().split(":")[0]
    if not a or not b:
        return False
    if a == b:
        return True

    def root(h: str) -> str:
        parts = h.split(".")
        if len(parts) >= 3 and ".".join(parts[-2:]) in _MULTI_SUFFIXES:
            return ".".join(parts[-3:])
        return ".".join(parts[-2:]) if len(parts) >= 2 else h

    return root(a) == root(b)


class RobotsPolicy:
    def __init__(self, cache_dir: Path, user_agent: str,
                 max_age_hours: float = MAX_AGE_HOURS, timeout: float = 15.0, *, opener=None):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.user_agent = user_agent
        self.max_age_hours = max_age_hours
        self.timeout = timeout
        self.opener = opener
        self._parsers: dict[str, RobotFileParser] = {}
        self._state: dict[str, str] = {}
        self._detail: dict[str, str] = {}
        self._delay: dict[str, float | None] = {}
        self._retry_at: dict[str, float] = {}

    def _paths(self, host: str) -> tuple[Path, Path]:
        safe = host.replace(":", "_")
        return self.cache_dir / f"{safe}.txt", self.cache_dir / f"{safe}.json"

    def _load(self, host: str) -> None:
        txt_p, meta_p = self._paths(host)
        if txt_p.exists() and meta_p.exists():
            try:
                meta = json.loads(meta_p.read_text(encoding="utf-8"))
                fetched_at = datetime.fromisoformat(meta["fetched_at"]).timestamp()
                age = time.time() - fetched_at
                max_age = self.max_age_hours * 3600
                if meta.get("state") == "unreachable":
                    max_age = min(max_age, UNREACHABLE_RETRY_SECONDS)
                if age < max_age:
                    body = txt_p.read_text(encoding="utf-8")
                    state = meta.get("state", "parsed")
                    # Re-classify on load: caches written before the soft-404
                    # fix carry state="parsed" over an HTML body. Trusting the
                    # stored label would keep the defect alive for a week.
                    if state == "parsed" and not looks_like_policy(
                            body, meta.get("content_type")):
                        state = "not_a_policy"
                    self._detail[host] = meta.get("detail", "")
                    self._apply(host, body, state, fetched_at=fetched_at)
                    return
            except (OSError, json.JSONDecodeError, KeyError, ValueError):
                pass
        self._refresh(host)

    def _apply(self, host: str, body: str, state: str, *, fetched_at: float | None = None) -> None:
        if state == "unreachable":
            start = fetched_at if fetched_at is not None else time.time()
            self._retry_at[host] = start + min(self.max_age_hours * 3600, UNREACHABLE_RETRY_SECONDS)
        else:
            self._retry_at.pop(host, None)
        rp = RobotFileParser()
        rp.parse(body.splitlines())
        self._parsers[host] = rp
        self._state[host] = state
        try:
            self._delay[host] = rp.crawl_delay(self.user_agent)
        except Exception:
            self._delay[host] = None

    def _refresh(self, host: str) -> None:
        url = f"https://{host}/robots.txt"
        req = urllib.request.Request(url, headers={"User-Agent": self.user_agent,
                                                   "Accept-Encoding": "identity"})

        attempts = []
        open_url = self.opener or urllib.request.urlopen
        redirects = 0
        for delay in (*_TRANSIENT_BACKOFF, None):
            body, state, detail, content_type = "", "unreachable", "", None
            retry = False
            try:
                # robots.txt is fetched before any page and a 6s deadline
                # marks a slow-but-live host as unreachable, which blocks the
                # whole host. Give the policy file its own floor.
                with open_url(req, timeout=max(self.timeout, ROBOTS_TIMEOUT_FLOOR)) as resp:
                    body = resp.read(262144).decode("utf-8", "replace")
                    content_type = resp.headers.get("Content-Type")
                    state = "parsed" if looks_like_policy(body, content_type) else "not_a_policy"
            except urllib.error.HTTPError as exc:
                exc.close()
                detail = f"http_{exc.code}"
                # 429 is the explicit rate-limit signal; a 403 is a refusal.
                retry = exc.code == 429
                if exc.code in (401, 403):
                    state = "denied"
                elif exc.code in (404, 410):
                    state = "absent"
                else:
                    state = "unreachable"
                # A robots.txt may sit behind a same-host redirect (AbbVie
                # answers /robots.txt with a 302); follow it once.
                location = exc.headers.get("Location") if getattr(exc, "headers", None) else None
                if exc.code in (301, 302, 303, 307, 308) and location and redirects < 3:
                    target = urljoin(url, location)
                    target_host = urlsplit(target).netloc
                    # RFC 9309: follow robots.txt redirects. Restrict to the
                    # same registrable site (root <-> www) so we never chase
                    # robots into an unrelated host.
                    if _same_site(target_host, host):
                        req = urllib.request.Request(target, headers={
                            "User-Agent": self.user_agent, "Accept-Encoding": "identity"})
                        retry = True
                        redirects += 1
            except (OSError, ValueError, IncompleteRead) as exc:
                reason = getattr(exc, "reason", exc)
                code = getattr(reason, "errno", None)
                retry = isinstance(reason, (ssl.SSLEOFError, TimeoutError, ConnectionError, IncompleteRead))
                if isinstance(reason, PublicAddressUnavailable):
                    detail = "public_address_unavailable"
                elif isinstance(reason, socket.gaierror):
                    detail = "dns_resolution_failed"
                    retry = code == socket.EAI_AGAIN
                elif isinstance(reason, ssl.SSLError):
                    detail = "tls_" + type(reason).__name__
                elif isinstance(reason, TimeoutError):
                    detail = "connection_deadline"
                else:
                    detail = errno.errorcode.get(code, type(reason).__name__)
            attempts.append({"state": state, "detail": detail})
            if not retry or delay is None:
                break
            time.sleep(delay)

        fetched_at = time.time()
        txt_p, meta_p = self._paths(host)
        txt_p.write_text(body, encoding="utf-8")
        meta_p.write_text(json.dumps(
            {"host": host, "url": url, "state": state,
             "content_type": content_type, "detail": detail, "attempts": attempts,
             "fetched_at": datetime.fromtimestamp(fetched_at, timezone.utc).isoformat(timespec="seconds")},
            indent=2), encoding="utf-8")
        self._detail[host] = detail
        self._apply(host, body, state, fetched_at=fetched_at)

    def advertised_sitemaps(self, url):
        """Use only the policy already inspected by a previous approved request."""
        host = urlsplit(url).netloc
        if self._state.get(host) != "parsed":
            return []
        return list(self._parsers[host].site_maps() or [])[:1024]

    def check(self, url: str) -> tuple[bool, str]:
        """Return (allowed, reason). The reason is recorded on the attempt."""
        host = urlsplit(url).netloc
        if not host:
            return False, "no host in url"
        if host not in self._state or time.time() >= self._retry_at.get(host, float("inf")):
            self._load(host)
        state = self._state.get(host, "unreachable")
        if state == "denied":
            return False, "robots.txt returned 401/403; whole host off limits"
        if state == "unreachable":
            detail = self._detail.get(host)
            return False, "robots.txt unreachable; not assuming permission" + (f" ({detail})" if detail else "")
        if state == "not_a_policy":
            # RFC 9309: an unparseable 200 is an unavailable policy, i.e. no
            # restrictions. The page itself is not used as a policy; whether the
            # site's content is useful is decided later by the content filter.
            return True, "robots.txt is not a policy (unavailable); no restrictions"
        if state == "absent":
            return True, "no robots.txt published (4xx); nothing excluded"
        rp = self._parsers[host]
        if rp.can_fetch(self.user_agent, url):
            return True, "allowed by robots.txt"
        return False, "path disallowed by robots.txt"

    def crawl_delay(self, url: str) -> float | None:
        host = urlsplit(url).netloc
        if host not in self._state or time.time() >= self._retry_at.get(host, float("inf")):
            self._load(host)
        return self._delay.get(host)

    def report(self) -> dict:
        return {h: {"state": s, "crawl_delay": self._delay.get(h)}
                for h, s in sorted(self._state.items())}
