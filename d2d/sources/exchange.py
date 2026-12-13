"""T2 exchange adapters: structured dividend records from the listing venue.

Only the exchange's own data is used here (Nasdaq's public quote endpoint for
Nasdaq-listed names). The exchange states declaration/ex/record/payment dates,
which is exactly the field set SEC filings usually omit.
"""
from __future__ import annotations

import json
import urllib.parse
from dataclasses import dataclass
from datetime import date

from ..model import SourceDocument, SourceType


NASDAQ_DIVIDENDS = ("https://api.nasdaq.com/api/quote/{ticker}/dividends?assetclass=stocks")


@dataclass(frozen=True)
class ExchangeDividend:
    ticker: str
    amount: str
    declaration_date: str
    record_date: str
    payment_date: str
    ex_date: str

    def as_suggestions(self, url: str) -> list[dict]:
        quote = f"{self.ticker} exchange dividend record (declared {self.declaration_date})"
        span = [0, len(quote)]
        out = [
            {"field": "distribution_amount", "value": self.amount, "quote": quote, "span": span,
             "extractor": "exchange_t2_v1", "source_url": url},
            {"field": "record_date", "value": self.record_date, "quote": quote, "span": span,
             "extractor": "exchange_t2_v1", "source_url": url},
            {"field": "pay_date", "value": self.payment_date, "quote": quote, "span": span,
             "extractor": "exchange_t2_v1", "source_url": url},
        ]
        if self.ex_date:
            out.append({"field": "ex_date", "value": self.ex_date, "quote": quote, "span": span,
                        "extractor": "exchange_t2_v1", "source_url": url})
        return out


def _iso(value: str) -> str:
    """Nasdaq returns MM/DD/YYYY (sometimes MM/DD/YYYY with padding)."""
    value = (value or "").strip()
    if not value or "/" not in value:
        return ""
    month, day, year = value.split("/")
    try:
        return date(int(year), int(month), int(day)).isoformat()
    except ValueError:
        return ""


class NasdaqAdapter:
    """The exchange's own dividend history for a Nasdaq-listed ticker."""

    def __init__(self, fetcher):
        self.f = fetcher

    def dividends(self, ticker: str) -> list[ExchangeDividend]:
        url = NASDAQ_DIVIDENDS.format(ticker=urllib.parse.quote(ticker.upper()))
        doc = self.f.fetch(url, source_type=SourceType.REGULATOR, step="exchange_dividends")
        if not doc.ok or not doc.text:
            return []
        try:
            payload = json.loads(doc.text)
        except ValueError:
            return []
        rows = ((payload.get("data") or {}).get("dividends") or {}).get("rows") or []
        out = []
        for row in rows:
            record = _iso(row.get("recordDate", ""))
            payment = _iso(row.get("paymentDate", ""))
            if not record or not payment:
                continue
            out.append(ExchangeDividend(
                ticker=ticker.upper(),
                amount=str(row.get("amount", "")).replace("$", "").strip(),
                declaration_date=_iso(row.get("declarationDate", "")),
                record_date=record,
                payment_date=payment,
                ex_date=_iso(row.get("exOrEffDate", "")),
            ))
        return out

    def nearest(self, ticker: str, announcement: str, window_days: int = 45) -> ExchangeDividend | None:
        """The record declared around this event: closest declaration on/after the
        announcement, else closest by ex-date, within the window."""
        try:
            announced = date.fromisoformat(announcement)
        except (TypeError, ValueError):
            return None
        best = None
        for dividend in self.dividends(ticker):
            anchors = [d for d in (dividend.declaration_date, dividend.ex_date,
                                   dividend.record_date) if d]
            if not anchors:
                continue
            delta = min(abs((date.fromisoformat(a) - announced).days) for a in anchors)
            if delta > window_days:
                continue
            key = (delta, 0 if dividend.declaration_date >= announcement else 1)
            if best is None or key < best[0]:
                best = (key, dividend)
        return best[1] if best else None
