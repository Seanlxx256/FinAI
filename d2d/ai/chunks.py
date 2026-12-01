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


def select_chunks(text: str, doc_id: str, *, max_chunks: int = 3,
                  max_chars: int = 4000) -> list[dict]:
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