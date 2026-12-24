"""Deterministic chunk selection with context, before any model call.

Selection is by keywords and structure only. It never sees the claim's amount or
dates, so the model cannot be steered towards the answer it is meant to find
independently. Windows keep surrounding context and are capped, and the selection
version is part of the cache key.
"""

from __future__ import annotations

import re

from . import CHUNK_SELECTION_VERSION

_KEYWORDS = ("dividend", "distribution", "declared", "declares", "per share",
             "payable", "record date", "shareholders of record", "ex-dividend",
             "quarterly", "cash")

_WINDOW = 1200
_STRIDE = 900
_DECLARATION = re.compile(r"\b(?:declared|declares|approved)\b[^.;]{0,120}\b(?:dividends?|distributions?)\b", re.I)
_PAYMENT_TERMS = re.compile(r"\b(?:payable|paid|distributed|holders of record|stockholders of record|shareholders of record)\b", re.I)


def select_chunks(text: str, doc_id: str, *, max_chunks: int = 3,
                  max_chars: int = 4000, identity_terms=()) -> list[dict]:
    if not text.strip():
        return []
    scored: list[tuple[int, int, int]] = []
    pos = 0
    while pos < len(text):
        end = min(len(text), pos + _WINDOW)
        window = text[pos:end]
        low = window.lower()
        score = sum(low.count(k) for k in _KEYWORDS)
        if re.search(r"\d\.\d{2,4}\s*per\s+share", low):
            score += 6
        if score > 0:
            scored.append((score, pos, end))
        if end >= len(text):
            break
        pos += _STRIDE
    if not scored:
        return []
    scored.sort(key=lambda t: (-t[0], t[1]))
    declarations = list(_DECLARATION.finditer(text))
    declaration = max(declarations, key=lambda match: (
        bool(_PAYMENT_TERMS.search(text[match.end():match.end() + 420])),
        match[0].split()[0].lower() in ("declared", "approved"),
        -match.start(),
    ), default=None)
    if declaration:
        # Keep the following payment terms or schedule in the same excerpt.
        width = min(2600, max_chars)
        start = max(0, min(declaration.start() - width // 3, len(text) - width))
        end = min(len(text), start + width)
        priority = [(0, start, end)]
        if not any(term and term.casefold() in text[start:end].casefold() for term in identity_terms):
            for term in identity_terms:
                match = re.search(r"\b" + re.escape(term), text, re.I) if term else None
                if match:
                    priority.append((0, max(0, match.start() - 40), min(len(text), match.end() + 40)))
                    break
        scored = priority + scored
    chosen: list[tuple[int, int]] = []
    used = 0
    for _s, a, b in scored:
        if len(chosen) >= max_chunks or used + (b - a) > max_chars:
            continue
        if any(not (b <= x or a >= y) for x, y in chosen):
            continue
        chosen.append((a, b))
        used += b - a
    chosen.sort()
    return [{"chunk_id": f"{doc_id[:8]}-c{i}", "start": a, "end": b, "text": text[a:b]}
            for i, (a, b) in enumerate(chosen, start=1)]


def selection_version() -> str:
    return CHUNK_SELECTION_VERSION
