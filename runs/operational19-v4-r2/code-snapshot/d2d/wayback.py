"""Read the archived copy of a primary source when the live one refuses us.

The archive returns the ISSUER'S OWN page as it was published, so the evidence
tier does not change: this is still the primary document, only served from a
different host. It is a fallback, never the first choice.

    archived = wayback.lookup(url, timestamp)
    if archived: text = wayback.text(archived.url)
"""

from __future__ import annotations

import json
import ssl
import urllib.error
import urllib.parse
import time
import urllib.request
from pathlib import Path

USER_AGENT = "FinAI corporate-action research (research@finai.example)"
CA_BUNDLE = "/etc/ssl/cert.pem"


def _context():
    context = ssl.create_default_context()
    try:
        context.load_verify_locations(cafile=CA_BUNDLE)
    except (OSError, ssl.SSLError):
        pass
    return context


def _get(url: str, timeout: float = 25.0) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout, context=_context()) as response:
        return response.read(4_000_000)


def lookup(url: str, timestamp: str = "", timeout: float = 20.0):
    """Return {url, timestamp} for the closest archived copy, or None."""
    # The availability API wants a compact YYYYMMDD timestamp; accept ISO too.
    stamp = (timestamp or "").replace("-", "")
    api = ("https://archive.org/wayback/available?url=" + urllib.parse.quote(url, safe="")
           + (f"&timestamp={urllib.parse.quote(stamp)}" if stamp else ""))
    try:
        payload = json.loads(_get(api, timeout=timeout))
    except (OSError, ValueError, urllib.error.HTTPError):
        return None
    closest = (payload.get("archived_snapshots") or {}).get("closest") or {}
    if not closest.get("available") or not closest.get("url"):
        return None
    return {"url": closest["url"], "timestamp": closest.get("timestamp")}


_CDX_CACHE: dict = {}
_CDX_PATH = Path(__file__).resolve().parents[1] / "data" / "wayback-cdx.json"
_CDX_LOADED = False


def _load_cdx_cache():
    """A pre-warmed on-disk cache: the live API is rate-limited per IP, so the
    index is queried offline and re-used at run time."""
    global _CDX_LOADED
    if _CDX_LOADED:
        return
    _CDX_LOADED = True
    try:
        for key, value in json.loads(_CDX_PATH.read_text()).items():
            _prefix, _, _limit = key.rpartition("|")
            try:
                _CDX_CACHE[(_prefix, int(_limit))] = list(value)
            except (TypeError, ValueError):
                continue
    except (OSError, ValueError):
        pass


def save_cdx_cache():
    _CDX_PATH.parent.mkdir(parents=True, exist_ok=True)
    _CDX_PATH.write_text(json.dumps({f"{prefix}|{limit}": urls
                                     for (prefix, limit), urls in _CDX_CACHE.items()},
                                    indent=1, sort_keys=True))


def cdx(prefix: str, limit: int = 40, timeout: float = 25.0, url_filter: str = "", cache_only: bool = False):
    """URLs archived under a prefix (e.g. https://host/2026-09-10*).

    The run knows the task's announcement date, so the issuer's dated article
    URLs for that day can be looked up directly instead of guessing the slug.
    """
    _load_cdx_cache()
    cache_key = (prefix, limit)
    if cache_key in _CDX_CACHE:
        return _CDX_CACHE[cache_key]
    # Inside a run the live API is rate-limited and takes minutes; only the
    # pre-warmed cache is consulted there.
    if cache_only:
        return []
    api = ("http://web.archive.org/cdx/search/cdx?url="
           + urllib.parse.quote(prefix, safe="*/:?=&")
           + f"&output=json&limit={limit}&collapse=urlkey&filter=statuscode:200"
           + (f"&filter=original:{urllib.parse.quote(url_filter, safe='.*?^$()[]{}|\\+')}" if url_filter else ""))
    rows = None
    for attempt in range(4):
        try:
            rows = json.loads(_get(api, timeout=timeout))
            break
        except (OSError, ValueError, urllib.error.HTTPError):
            rows = None
            time.sleep(8.0 * (attempt + 1))
    if rows is None or not isinstance(rows, list) or len(rows) < 2:
        # Do not cache a throttled empty answer; a later query may succeed.
        return []
    found = [row[2] for row in rows[1:] if isinstance(row, list) and len(row) > 2]
    _CDX_CACHE[cache_key] = found
    return found


def html(url: str, timeout: float = 30.0):
    """Return the archived page's raw HTML, for navigation link extraction."""
    try:
        raw = _get(url, timeout=timeout)
    except (OSError, urllib.error.HTTPError, ValueError):
        return None
    from .content.decode import decode_text
    import hashlib
    return {"html": decode_text(raw, "")["text"], "sha256": hashlib.sha256(raw).hexdigest(), "url": url}


def text(url: str, timeout: float = 30.0):
    """Fetch an archived page and return its readable text."""
    try:
        raw = _get(url, timeout=timeout)
    except (OSError, urllib.error.HTTPError, ValueError):
        return None
    from .content.decode import decode_text
    from .content.parse import parse_document
    body = decode_text(raw, "")["text"]
    parsed = parse_document(body.encode("utf-8"), url=url)
    return {"text": parsed["text"], "url": url, "sha256": __import__("hashlib").sha256(raw).hexdigest(),
            "quality": parsed["quality_status"]}
