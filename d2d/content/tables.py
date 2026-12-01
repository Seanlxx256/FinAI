"""HTML table geometry and evidence offsets in the canonical document text."""

from __future__ import annotations

import re
from html.parser import HTMLParser

from ..textutil import html_inline_text, html_to_text

_FOOTNOTE_HINT = re.compile(r"(?:^|\s)(?:\*|\u2020|\u2021|\(\d\)|\[\d\]|note[s]?\b)", re.I)
_MARKER = "\ue000QIS\ue001"


class _TableParser(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=False)
        self.html = html
        self.lines = [0, *(m.end() for m in re.finditer("\n", html))]
        self.stack = []
        self.tables = []
        self.feed(html)
        self.close()
        while self.stack:
            self._finish_table(len(html))

    def _offset(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def _finish_capture(self, table, name, end):
        item = table.pop(name, None)
        if item is not None:
            item["inner_span"].append(end)

    def _finish_row(self, table, end):
        self._finish_capture(table, "cell", end)
        table.pop("row", None)

    def _finish_table(self, end, outer_end=None):
        table = self.stack.pop()
        self._finish_row(table, end)
        self._finish_capture(table, "open_caption", end)
        table["html_span"].append(end if outer_end is None else outer_end)
        table["closed"] = outer_end is not None

    def handle_starttag(self, tag, attrs):
        if tag not in {"table", "thead", "tbody", "tfoot", "tr", "th", "td", "caption", "sup"}:
            return
        start = self._offset()
        inner = start + len(self.get_starttag_text())
        if tag == "table":
            if self.stack:
                parent = self.stack[-1]
                parent["nested"] = True
                if "cell" in parent:
                    parent["cell"]["nested"] = True
            table = {"rows": [], "html_span": [start], "section": "", "group": 0, "nested": False}
            self.stack.append(table)
            self.tables.append(table)
            return
        if not self.stack:
            return
        table = self.stack[-1]
        if tag in {"thead", "tbody", "tfoot"}:
            self._finish_row(table, start)
            table["section"] = tag
            table["group"] += 1
        elif tag == "caption":
            item = {"inner_span": [inner]}
            table["caption"] = table["open_caption"] = item
        elif tag == "tr":
            self._finish_row(table, start)
            self._start_row(table)
        elif tag in {"th", "td"}:
            if "row" not in table:
                self._start_row(table)
            self._finish_capture(table, "cell", start)
            attrs = dict(attrs)
            item = {"tag": tag, "inner_span": [inner], "scope": (attrs.get("scope") or "").lower(),
                    "colspan": _extent(attrs.get("colspan"), 1000), "rowspan": _extent(attrs.get("rowspan"), 65534, zero=True),
                    "has_footnote": False, "nested": False}
            table["cell"] = item
            table["row"]["cells"].append(item)
        elif "cell" in table:
            table["cell"]["has_footnote"] = True

    @staticmethod
    def _start_row(table):
        row = {"cells": [], "section": table["section"], "group": table["group"]}
        table["rows"].append(row)
        table["row"] = row

    def handle_endtag(self, tag):
        if not self.stack or tag not in {"table", "thead", "tbody", "tfoot", "tr", "th", "td", "caption"}:
            return
        end = self._offset()
        table = self.stack[-1]
        if tag == "table":
            close = self.html.find(">", end)
            self._finish_table(end, close + 1 if close >= 0 else end)
        elif tag in {"th", "td"}:
            if table.get("cell", {}).get("tag") == tag:
                self._finish_capture(table, "cell", end)
        elif tag == "caption":
            self._finish_capture(table, "open_caption", end)
        else:
            self._finish_row(table, end)
            if tag == table["section"]:
                table["section"] = ""
                table["group"] += 1


def _extent(value, limit, *, zero=False):
    value = (value or "").strip()
    if not value or not value.isdecimal() or len(value) > 6:
        return 1
    number = int(value)
    return min(limit, number) if number or zero else 1


def _offset_projection(html, offsets, text):
    """Normalize with boundary markers, then verify the unmarked text is identical."""
    if _MARKER in text or _MARKER in html:
        return {}
    positions = sorted(set(offsets))
    edges = [0, *positions, len(html)]
    marked = _MARKER.join(html[a:b] for a, b in zip(edges, edges[1:]))
    segments = html_to_text(marked).split(_MARKER)
    if len(segments) != len(edges) - 1:
        return {}
    result, parts, length, pending_space = {}, [], 0, False
    for i, segment in enumerate(segments):
        if segment.strip():
            if length and (pending_space or segment.startswith(" ")):
                parts.append(" ")
                length += 1
            part = segment.strip()
            parts.append(part)
            length += len(part)
            pending_space = segment.endswith(" ")
        elif segment:
            pending_space = True
        if i < len(positions):
            result[positions[i]] = length
    return result if "".join(parts) == text else {}


def _attach_text(item, html, text, projection):
    a, b = item["inner_span"]
    item["text"] = html_inline_text(html[a:b])
    start, end = projection.get(a), projection.get(b)
    if start is None or end is None:
        item.update(quote="", span=None)
        return
    quote = text[start:end]
    left = len(quote) - len(quote.lstrip())
    quote = quote.strip()
    item.update(quote=quote, span=[start + left, start + left + len(quote)] if quote else None)


def _grid(rows):
    active = {}
    group_ends = {row["group"]: i + 1 for i, row in enumerate(rows)}
    for i, row in enumerate(rows):
        active = {col: cell for col, cell in active.items() if cell["row_end"] > i}
        cursor = 0
        row["index"] = i
        row["is_header"] = row["section"] == "thead" or any(
            cell["tag"] == "th" and cell["scope"] not in {"row", "rowgroup"} for cell in row["cells"]
        )
        row["grid_errors"] = []
        for cell in row["cells"]:
            while cursor in active:
                cursor += 1
            end = cursor + cell["colspan"]
            limit = group_ends[row["group"]]
            row_end = min(limit, i + cell["rowspan"]) if cell["rowspan"] else limit
            cell.update(row_start=i, row_end=row_end, column_start=cursor, column_end=end)
            if end > 1000 or any(col in active for col in range(cursor, end)):
                row["grid_errors"].append("overlapping_or_oversize_cells")
                cell["grid_invalid"] = True
            else:
                active.update((col, cell) for col in range(cursor, end))
            cursor = end
        row["carried_cells"] = list({id(cell): cell for cell in active.values() if cell["row_start"] < i}.values())


def extract_tables(raw_html: str, doc_text: str | None = None) -> list[dict]:
    if not re.search(r"<table\b", raw_html, re.I):
        return []
    text = doc_text if doc_text is not None else html_to_text(raw_html)
    raw_tables = _TableParser(raw_html).tables
    items = [cell for table in raw_tables for row in table["rows"] for cell in row["cells"]]
    items.extend(table["caption"] for table in raw_tables if "caption" in table)
    offsets = {n for item in items for n in item["inner_span"]}
    offsets.update(table["html_span"][1] for table in raw_tables if table["closed"])
    projection = _offset_projection(raw_html, offsets, text)
    for item in items:
        _attach_text(item, raw_html, text, projection)

    tables = []
    for table in raw_tables:
        rows = table["rows"]
        # Retain nested data tables and omit a wrapper used only to lay them out.
        if table["nested"] and not any(sum(bool(c["text"]) and not c["nested"] for c in row["cells"]) > 1
                                       for row in rows):
            continue
        _grid(rows)
        header = next((row for row in rows if row["is_header"]), next(iter(rows), {"cells": []}))
        headers = [c["text"] for c in header["cells"]]
        for row in rows:
            for cell in row["cells"]:
                origin = next((h for h in header["cells"] if h["column_start"] <= cell["column_start"] < h["column_end"]), None)
                cell["column_header"] = origin["text"] if origin else ""
        footnotes = [{"text": c["quote"] or c["text"], "span": c["span"], "origin": "tfoot"} for r in rows
                     if r["section"] == "tfoot" for c in r["cells"] if c["text"]]
        _, end = table["html_span"]
        tail = html_to_text(raw_html[end:end + 1200])
        anchor = projection.get(end)
        if anchor is not None and text[anchor:anchor + 1] == " ":
            anchor += 1
        ends = [0, *(m.end() for m in re.finditer(r"(?<=[.;])\s+", tail)), len(tail)]
        for a, b in list(zip(ends, ends[1:]))[:4]:
            sentence = tail[a:b].rstrip()[:400]
            if sentence and _FOOTNOTE_HINT.search(sentence[:40]):
                span = None
                if anchor is not None and text.startswith(sentence, anchor + a):
                    span = [anchor + a, anchor + a + len(sentence)]
                footnotes.append({"text": sentence, "span": span, "origin": "following_text"})
        tables.append({"index": len(tables) + 1, "caption": table.get("caption", {}).get("text", ""),
                       "headers": headers, "rows": rows, "footnotes": footnotes, "html_span": table["html_span"],
                       "closed": table["closed"],
                       "row_count": len(rows), "located_cells": sum(c["span"] is not None for r in rows for c in r["cells"]),
                       "total_cells": sum(len(r["cells"]) for r in rows)})
    return tables


def rows_as_records(table: dict) -> list[dict]:
    """Header-keyed rows, keeping each source cell's own span."""
    out = []
    for row in table["rows"]:
        if row["is_header"]:
            continue
        rec = {}
        for i, cell in enumerate(row["cells"]):
            label = cell["column_header"] or f"col{i}"
            rec[label if label not in rec else f"col{i}"] = {"value": cell["text"], "span": cell["span"]}
        if rec:
            out.append(rec)
    return out
