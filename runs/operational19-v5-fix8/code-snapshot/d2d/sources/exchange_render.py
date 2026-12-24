"""T2 exchange pages behind JavaScript: render, then read the dividend table.

NYSE and TMX publish dividend history only after client-side rendering, so the
adapter renders with Playwright and parses the resulting table. The parser is
kept separate from the browser so it can be unit-tested on static HTML.
"""
from __future__ import annotations

import os
import re
from html.parser import HTMLParser
from dataclasses import dataclass
from datetime import date
from pathlib import Path

DATE_RE = re.compile(r"(\d{1,2})/(\d{1,2})/(20\d{2})|(20\d{2})-(\d{2})-(\d{2})")
AMOUNT_RE = re.compile(r"[-+]?\$?\s?\d+\.\d{1,4}")


@dataclass(frozen=True)
class ExchangeRow:
    amount: str
    declaration_date: str = ""
    ex_date: str = ""
    record_date: str = ""
    payment_date: str = ""


def _dates(text: str) -> list[str]:
    out = []
    for m in DATE_RE.finditer(text):
        if m.group(1):
            month, day, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        else:
            year, month, day = int(m.group(4)), int(m.group(5)), int(m.group(6))
        try:
            out.append(date(year, month, day).isoformat())
        except ValueError:
            continue
    return out


def _classify(header: str) -> str:
    h = header.lower()
    if "record" in h:
        return "record_date"
    if "pay" in h and "date" in h:
        return "payment_date"
    if "declaration" in h or "declared" in h:
        return "declaration_date"
    if "ex" in h and "date" in h:
        return "ex_date"
    if "amount" in h or "dividend" in h or "rate" in h:
        return "amount"
    return ""


class _TableCollector(HTMLParser):
    """Minimal table extractor: no third-party HTML parser is required."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[str]]] = []
        self._table = None
        self._row = None
        self._cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._table = []
        elif tag == "tr" and self._table is not None:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None and self._table is not None:
            if self._row:
                self._table.append(self._row)
            self._row = None
        elif tag == "table" and self._table is not None:
            self.tables.append(self._table)
            self._table = None


def parse_dividend_table(html: str) -> list[ExchangeRow]:
    """Rows from an exchange dividend table, whatever the column order.

    Column roles come from the header cells; each body row is mapped by index.
    """
    collector = _TableCollector()
    try:
        collector.feed(html or "")
    except Exception:
        return []
    rows: list[ExchangeRow] = []
    for table in collector.tables:
        mapping = None
        for cells in table:
            roles = {idx: _classify(cell) for idx, cell in enumerate(cells)}
            roles = {idx: role for idx, role in roles.items() if role}
            if mapping is None:
                if "record_date" in roles.values() and (
                        "payment_date" in roles.values() or "amount" in roles.values()):
                    mapping = roles
                continue
            values = {}
            for idx, role in mapping.items():
                if idx >= len(cells):
                    continue
                cell = cells[idx]
                if role == "amount":
                    m = AMOUNT_RE.search(cell)
                    if m:
                        values[role] = m.group(0).replace("$", "").replace(" ", "")
                else:
                    found = _dates(cell)
                    if found:
                        values[role] = found[0]
            if values.get("record_date") and values.get("payment_date"):
                rows.append(ExchangeRow(
                    amount=values.get("amount", ""),
                    declaration_date=values.get("declaration_date", ""),
                    ex_date=values.get("ex_date", ""),
                    record_date=values["record_date"],
                    payment_date=values["payment_date"],
                ))
    return rows


def nearest(rows: list[ExchangeRow], announcement: str, window_days: int = 45) -> ExchangeRow | None:
    try:
        announced = date.fromisoformat(announcement)
    except (TypeError, ValueError):
        return None
    best = None
    for row in rows:
        anchors = [d for d in (row.declaration_date, row.ex_date, row.record_date) if d]
        if not anchors:
            continue
        delta = min(abs((date.fromisoformat(a) - announced).days) for a in anchors)
        if delta <= window_days and (best is None or delta < best[0]):
            best = (delta, row)
    return best[1] if best else None


def render(url: str, *, wait_ms: int = 8000, timeout_ms: int = 45000) -> str:
    """Render a JS exchange page with Playwright and return the DOM."""
    browsers = os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/tmp/pw-browsers")
    del browsers
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return ""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(
                viewport={"width": 1400, "height": 1000},
                user_agent=("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"))
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            try:
                page.wait_for_load_state("networkidle", timeout=wait_ms)
            except Exception:
                pass
            html = page.content()
            browser.close()
            return html
    except Exception:
        return ""


NYSE_DIVIDENDS = "https://www.nyse.com/quote/XNYS:{ticker}/dividends"
TMX_DIVIDENDS = "https://money.tmx.com/en/quote/{ticker}/dividends"
