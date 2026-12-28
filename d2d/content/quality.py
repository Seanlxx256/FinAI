"""Content quality: name the failure instead of reporting "no evidence".

HTTP 200 is not content. Six outcomes are separated here, because they call for
different next actions and only one of them means the page really has nothing:

    ok                real text, worth extracting
    js_shell          alive, values arrive client-side  -> try embedded data / API
    template_shell    structure present, values absent  -> same
    access_challenge  anti-bot interstitial             -> stop, do not hammer
    error_page        soft 404 / 5xx served as 200      -> the URL is wrong
    parse_failed      bytes exist, our parser lost them -> fix the parser
    binary_unhandled  a format we cannot read yet       -> capability gap
    no_bytes          nothing arrived                   -> access/network

A budget exhaustion or an access challenge is a RUN diagnostic. It is never
evidence that a distribution does not exist.
"""

from __future__ import annotations

import re

from ..embedded import is_template_shell, looks_js_rendered

_TITLE_RX = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
QUALITY_VERSION = "content-quality-2"
# The policy may list a widget host on every page from an issuer. That
# declaration alone says nothing about whether the current response is a challenge.
_CSP_META_RX = re.compile(
    r"""<meta\b(?=[^<>]*\bhttp-equiv\s*=\s*["']Content-Security-Policy["'])[^<>]*>""", re.I)
_SOFT_ERROR_RX = re.compile(
    r"\b(?:404|403|401|500|502|503)\b[^<]{0,40}\b(?:error|not found|forbidden|denied|"
    r"unavailable|bad gateway)\b"
    r"|\b(?:page|file|document)\s+(?:not found|does not exist|is unavailable)\b"
    r"|\baccess denied\b|\brequest blocked\b", re.I)
_CHALLENGE_RX = re.compile(
    r"just a moment|attention required|checking your browser|cf-browser-verification|"
    r"cf-chl-|incident id|captcha|are you a robot|unusual traffic|"
    r"making sure you're not a robot|anubis|proof[- ]of[- ]work challenge|"
    r"enable javascript and cookies to continue", re.I)
_ERROR_BODY_RX = re.compile(r"^\s*\{?\s*\"?(?:error|message|code)\"?\s*[:=]", re.I)

_MIN_TEXT_CHARS = 200

USABLE = "ok"
DEGRADED = {"js_shell", "template_shell"}
UNUSABLE = {"access_challenge", "error_page", "parse_failed", "binary_unhandled",
            "no_bytes", "http_error"}


def classify(*, raw: bytes, text: str, content_type: str = "",
             http_status: int | None = None, decoded: dict | None = None,
             format_hint: str = "") -> dict:
    """Return a quality record. ``raw`` is the ORIGINAL fetched bytes."""
    ctype = (content_type or "").lower()
    reasons: list[str] = []
    body = (decoded or {}).get("text")
    if body is None:
        body = raw.decode("utf-8", "replace")
    title_m = _TITLE_RX.search(body[:20000])
    title = re.sub(r"\s+", " ", title_m.group(1)).strip()[:160] if title_m else ""

    if http_status is not None and http_status >= 400:
        return _rec("http_error", [f"HTTP {http_status}"], title, raw, text, decoded)
    if not raw:
        return _rec("no_bytes", ["empty response body"], title, raw, text, decoded)

    head = _CSP_META_RX.sub("", body[:20000])
    if (_CHALLENGE_RX.search(head) or _CHALLENGE_RX.search(title)
            or (len(text.strip()) < 600 and _CHALLENGE_RX.search(text))):
        return _rec("access_challenge", ["anti-bot interstitial served instead of content"],
                    title, raw, text, decoded)

    is_html = ("html" in ctype or "xhtml" in ctype
               or body.lstrip()[:15].lower().startswith(("<!doctype html", "<html")))
    if is_html:
        if _SOFT_ERROR_RX.search(title) or (len(text.strip()) < 600 and _SOFT_ERROR_RX.search(body[:20000])):
            return _rec("error_page", ["error page served with a success status"],
                        title, raw, text, decoded)
        if is_template_shell(body):
            return _rec("template_shell", ["client-side placeholders in place of values"],
                        title, raw, text, decoded)
        if looks_js_rendered(body) and len(text.strip()) < _MIN_TEXT_CHARS:
            return _rec("js_shell", ["content is rendered client-side"], title, raw, text, decoded)

    fmt = format_hint or sniff_format(raw, ctype)
    if fmt in ("pdf", "image", "zip", "octet-stream") and not text.strip():
        return _rec("binary_unhandled", [f"{fmt} body with no text extraction"],
                    title, raw, text, decoded)

    if not text.strip():
        if _ERROR_BODY_RX.match(text or body[:200]):
            reasons.append("structured error payload")
        reasons.append("bytes present but no usable text after parsing")
        return _rec("parse_failed", reasons, title, raw, text, decoded)

    if decoded and decoded.get("replacement_ratio", 0) > 0.02:
        reasons.append(f"decode replacement ratio {decoded['replacement_ratio']}")
    if looks_js_rendered(body) and is_html:
        reasons.append("page also carries client-side markers")
    if len(text.strip()) < _MIN_TEXT_CHARS:
        reasons.append("very short text")
    return _rec("ok", reasons, title, raw, text, decoded)


def sniff_format(raw: bytes, content_type: str = "") -> str:
    """Magic bytes win over the declared Content-Type."""
    if raw[:5] == b"%PDF-":
        return "pdf"
    if raw[:8].startswith(b"\x89PNG") or raw[:3] == b"\xff\xd8\xff":
        return "image"
    if raw[:2] == b"PK":
        return "zip"
    ctype = (content_type or "").lower()
    if "pdf" in ctype:
        return "pdf"
    if "json" in ctype:
        return "json"
    if "html" in ctype or "xhtml" in ctype:
        return "html"
    head = raw[:512].lstrip()
    if head[:1] in (b"{", b"["):
        return "json"
    if head[:1] == b"<":
        return "html"
    if "text/plain" in ctype:
        return "text"
    return "octet-stream"


def _rec(status: str, reasons: list[str], title: str, raw: bytes,
         text: str, decoded: dict | None) -> dict:
    return {
        "quality_status": status,
        "usable": status == USABLE,
        "degraded": status in DEGRADED,
        "reasons": reasons,
        "title": title,
        "text_chars": len(text.strip()),
        "raw_bytes": len(raw),
        "decode": {k: v for k, v in (decoded or {}).items() if k != "text"},
    }


def next_action(status: str) -> str:
    """What a bounded retry policy is allowed to do about each outcome."""
    return {
        "ok": "extract",
        "js_shell": "try embedded data or a permitted API; rendering only if allowed",
        "template_shell": "try embedded data or a permitted API; rendering only if allowed",
        "access_challenge": "stop; do not retry or attempt to defeat the challenge",
        "error_page": "the URL is wrong; re-discover rather than retry",
        "parse_failed": "parser gap; retry with a different parser, not a new request",
        "binary_unhandled": "capability gap; record unavailable and move on",
        "no_bytes": "network or access problem; bounded retry at most",
        "http_error": "bounded retry only for transient 5xx",
    }.get(status, "record and move on")
