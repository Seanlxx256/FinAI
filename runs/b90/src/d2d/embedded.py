"""Recover content from pages whose visible DOM is empty because JS renders it.

The problem, measured
---------------------
Several issuer pages return HTTP 200 with 100-200 KB of markup and yield no
dividend text at all: the table is built client-side. Treating that as "no
evidence" is wrong -- the evidence was delivered, we just did not read it.

PepsiCo's dividend-information page is the proof. Its `__NEXT_DATA__` blob holds
an HTML table as a JSON string, with headers `Declared / Amount / Record /
Payable / Type` and 103 rows. Nothing about it needs a browser: the bytes are
already in the snapshot.

Scope discipline
----------------
This recovers TEXT, then hands it to the same extractors and the same rules.
It does not create a privileged path: recovered rows still have to pass date
anchoring, as-of exclusion and conflict adjudication like anything else.

It also does not pretend a recovered page is a second independent source. A
dividend-history page on the issuer's own site is the issuer speaking, same
authoring family as its press release.
"""

import html as _html
import json
import re

_SCRIPT_JSON_RX = re.compile(
    r"<script[^>]*type=[\"']application/(?:ld\+)?json[\"'][^>]*>(.*?)</script>",
    re.S | re.I)
_NEXT_DATA_RX = re.compile(
    r"<script[^>]*id=[\"']__NEXT_DATA__[\"'][^>]*>(.*?)</script>", re.S | re.I)
_STATE_RX = re.compile(
    r"window\.__(?:INITIAL|PRELOADED|NUXT)__\s*=\s*(\{.*?\})\s*[;<]", re.S)

# A fragment is worth decoding only if it carries markup we can read as content.
_LOOKS_LIKE_CONTENT = re.compile(r"<t[rdh]\b|<table\b|<p\b", re.I)


def _walk_strings(obj, out: list[str], depth: int = 0) -> None:
    if depth > 12:
        return
    if isinstance(obj, str):
        if _LOOKS_LIKE_CONTENT.search(obj):
            out.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            _walk_strings(v, out, depth + 1)
    elif isinstance(obj, list):
        for v in obj:
            _walk_strings(v, out, depth + 1)


def embedded_fragments(raw_html: str) -> list[str]:
    """HTML fragments hidden inside JSON payloads, in document order."""
    if not raw_html:
        return []
    frags: list[str] = []
    blobs = _NEXT_DATA_RX.findall(raw_html) + _SCRIPT_JSON_RX.findall(raw_html)
    blobs += _STATE_RX.findall(raw_html)
    for blob in blobs:
        try:
            data = json.loads(_html.unescape(blob) if blob.lstrip().startswith("&")
                              else blob)
        except (json.JSONDecodeError, ValueError):
            continue
        _walk_strings(data, frags)
    # Deduplicate while preserving order; the same table often appears twice.
    seen: set[str] = set()
    uniq = []
    for f in frags:
        k = f[:200]
        if k not in seen:
            seen.add(k)
            uniq.append(f)
    return uniq


def recover_html(raw_html: str) -> str:
    """Markup recovered from embedded payloads, or empty string."""
    return "\n".join(embedded_fragments(raw_html))

_JS_MARKERS = ("__NEXT_DATA__", "__NUXT__", "__INITIAL_STATE__",
               "window.__PRELOADED", "data-reactroot", "ng-version",
               "id=\"root\"", "id=\"app\"")


def looks_js_rendered(raw_html: str) -> bool:
    """A live page whose content is built client-side.

    This matters for LEARNING, not just for parsing. A JS shell has no dividend
    wording in its served text, so the naive rule filed it under `dead_paths`
    and the playbook stopped visiting the site for good -- permanently avoiding
    a site that was alive all along. Rendering strategy is not site death.
    """
    if not raw_html or len(raw_html) < 2000:
        return False
    return any(m in raw_html for m in _JS_MARKERS)


_TEMPLATE_RX = re.compile(r"\{\{[#/^]?\s*\w+\s*\}\}")
_SCRIPT_STYLE_RX = re.compile(r"<(?:script|style)\b[^>]*>.*?</(?:script|style)>", re.I | re.S)


def is_template_shell(raw_html: str) -> bool:
    """A table whose cells are client-side placeholders, not values.

    Johnson & Johnson's dividend-history page serves correct headers --
    Ex-Dividend date / Record date / Payable date / Amount per share -- and a
    single row of `{{ExDate}}`, `{{RecordDate}}`, `${{DividendAmount}}`. The
    current quarter arrives later from an authenticated Q4 widget API.

    This is a third failure mode, distinct from both a parser gap and a dead
    site: the structure is readable, the values simply are not in the bytes.
    It must not be recorded as a dead path (the site is alive) nor as an
    extractor defect (nothing we could parse was missed).
    """
    if not raw_html:
        return False
    # `{{...}}` inside <script>/<style> are client template strings (form errors,
    # UI copy), not dividend cells with missing values. Only visible markup counts.
    stripped = _SCRIPT_STYLE_RX.sub("", raw_html)
    return len(_TEMPLATE_RX.findall(stripped)) >= 3
