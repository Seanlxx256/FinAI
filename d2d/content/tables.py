"""Table structure with header / footnote association and spans into the text.

Flattening a dividend-history table to a string loses which column a number
belongs to and which footnote qualifies it. This keeps the grid, and locates every
cell in the SAME normalised text the extractors cite, so a structured reading can
still be checked against the original characters.
"""

from __future__ import annotations

import re

from ..textutil import html_inline_text, html_to_text

_TABLE_OPEN = re.compile(r"<table\b", re.I)
_TABLE_CLOSE = re.compile(r"</table\s*>", re.I)
_ROW_RX = re.compile(r"<tr\b[^>]*>(.*?)</tr\s*>", re.I | re.S)
_CELL_RX = re.compile(r"<(th|td)\b([^>]*)>(.*?)</\1\s*>", re.I | re.S)
_CAPTION_RX = re.compile(r"<caption\b[^>]*>(.*?)</caption\s*>", re.I | re.S)
_TFOOT_RX = re.compile(r"<tfoot\b[^>]*>(.*?)</tfoot\s*>", re.I | re.S)
_FOOTNOTE_HINT = re.compile(r"(?:^|\s)(?:\*|\u2020|\u2021|\(\d\)|\[\d\]|note[s]?\b)", re.I)


def _tables(html: str) -> list[tuple[int, int, str]]:
    """Outermost tables only, with nesting counted so inner grids are not doubled."""
    out = []
    i = 0
    while True:
        m = _TABLE_OPEN.search(html, i)
        if not m:
            break
        depth = 1
        pos = m.end()
        while depth:
            nxt_o = _TABLE_OPEN.search(html, pos)
            nxt_c = _TABLE_CLOSE.search(html, pos)
            if not nxt_c:
                pos = len(html)
                break
            if nxt_o and nxt_o.start() < nxt_c.start():
                depth += 1
                pos = nxt_o.end()
            else:
                depth -= 1
                pos = nxt_c.end()
        out.append((m.start(), pos, html[m.start():pos]))
        i = pos
    return out


def _locate(doc_text: str, needle: str, cursor: int) -> tuple[int, int] | None:
    if not needle:
        return None
    idx = doc_text.find(needle, cursor)
    if idx < 0:
        idx = doc_text.find(needle)
    if idx < 0:
        return None
    return idx, idx + len(needle)


def extract_tables(raw_html: str, doc_text: str | None = None) -> list[dict]:
    text = doc_text if doc_text is not None else html_to_text(raw_html)
    tables: list[dict] = []
    for n, (start, end, block) in enumerate(_tables(raw_html), start=1):
        cap = _CAPTION_RX.search(block)
        caption = html_inline_text(cap.group(1)) if cap else ""
        rows = []
        headers: list[str] = []
        cursor = 0
        for rm in _ROW_RX.finditer(block):
            cells = []
            is_header_row = False
            for cm in _CELL_RX.finditer(rm.group(1)):
                tag, attrs, inner = cm.group(1).lower(), cm.group(2), cm.group(3)
                val = html_inline_text(inner)
                span = _locate(text, val, cursor)
                if span:
                    cursor = span[1]
                if tag == "th":
                    is_header_row = True
                cells.append({"text": val, "span": span, "tag": tag,
                              "colspan": _attr_int(attrs, "colspan"),
                              "rowspan": _attr_int(attrs, "rowspan")})
            if is_header_row and not headers:
                headers = [c["text"] for c in cells]
            rows.append({"cells": cells, "is_header": is_header_row})
        if not headers and rows:
            headers = [c["text"] for c in rows[0]["cells"]]
        for row in rows:
            for i, c in enumerate(row["cells"]):
                c["column_header"] = headers[i] if i < len(headers) else ""

        footnotes = []
        tf = _TFOOT_RX.search(block)
        if tf:
            for cm in _CELL_RX.finditer(tf.group(1)):
                val = html_inline_text(cm.group(3))
                if val:
                    footnotes.append({"text": val, "span": _locate(text, val, 0),
                                      "origin": "tfoot"})
        tail = html_to_text(raw_html[end:end + 1200])
        for sentence in re.split(r"(?<=[.;])\s+", tail)[:4]:
            s = sentence.strip()
            if s and _FOOTNOTE_HINT.search(s[:40]):
                footnotes.append({"text": s[:400], "span": _locate(text, s[:400], 0),
                                  "origin": "following_text"})
        tables.append({
            "index": n, "caption": caption, "headers": headers, "rows": rows,
            "footnotes": footnotes,
            "html_span": [start, end],
            "row_count": len(rows),
            "located_cells": sum(1 for r in rows for c in r["cells"] if c["span"]),
            "total_cells": sum(len(r["cells"]) for r in rows),
        })
    return tables


def _attr_int(attrs: str, name: str) -> int:
    m = re.search(name + r"\s*=\s*[\"']?(\d+)", attrs or "", re.I)
    try:
        return int(m.group(1)) if m else 1
    except ValueError:
        return 1


def rows_as_records(table: dict) -> list[dict]:
    """Header-keyed rows, for a structured channel that still carries spans."""
    out = []
    headers = table.get("headers") or []
    for row in table.get("rows") or []:
        if row.get("is_header"):
            continue
        rec = {}
        for i, c in enumerate(row["cells"]):
            key = headers[i] if i < len(headers) else f"col{i}"
            rec[key] = {"value": c["text"], "span": c["span"]}
        if rec:
            out.append(rec)
    return out