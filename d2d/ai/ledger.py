"""Cost ledger across model, network, browser, OCR and human effort.

Money is only stated when a price table is configured, and then with its currency,
effective date and version. Without one the ledger reports UNITS and says the
amount is not computable. An estimated usage figure is never written as measured.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict, field

PRICE_TABLE_VERSION = "none"


@dataclass
class PriceTable:
    version: str = PRICE_TABLE_VERSION
    currency: str = ""
    effective_from: str = ""
    # per 1000 tokens
    input_per_1k: float | None = None
    output_per_1k: float | None = None
    per_request: float | None = None
    per_browser_render: float | None = None
    per_ocr_page: float | None = None
    human_per_minute: float | None = None

    @property
    def configured(self) -> bool:
        return self.version != "none" and self.input_per_1k is not None


@dataclass
class Entry:
    kind: str                  # model | network | browser | ocr | human
    units: dict
    estimated: bool
    amount: float | None
    currency: str
    price_table_version: str
    note: str = ""


class Ledger:
    def __init__(self, prices: PriceTable | None = None):
        self.prices = prices or PriceTable()
        self.entries: list[Entry] = []

    def model(self, *, input_tokens: int, output_tokens: int, usage_known: bool,
              model_id: str, simulated: bool, cached: bool = False) -> None:
        amount = 0.0 if cached else None
        if self.prices.configured and not simulated and not cached:
            amount = round(input_tokens / 1000 * self.prices.input_per_1k
                           + output_tokens / 1000 * (self.prices.output_per_1k or 0.0), 6)
        self.entries.append(Entry(
            "model", {"input_tokens": input_tokens, "output_tokens": output_tokens,
                      "model_id": model_id, "calls": 0 if cached else 1},
            estimated=not usage_known, amount=amount, currency=self.prices.currency,
            price_table_version=self.prices.version,
            note=("simulated client; no real spend" if simulated else
                  "cache hit; no call made" if cached else
                  "usage estimated by tokenizer approximation" if not usage_known else "")))

    def network(self, requests: int, cached_requests: int) -> None:
        self.entries.append(Entry("network", {"live_requests": requests,
                                              "cached_requests": cached_requests},
                                  estimated=False, amount=(0.0 if requests == 0 else
                                      requests * self.prices.per_request if self.prices.per_request is not None else None),
                                  currency=self.prices.currency,
                                  price_table_version=self.prices.version,
                                  note="runtime requests only; excludes data licensing and bandwidth"))

    def browser(self, renders: int) -> None:
        self.entries.append(Entry("browser", {"renders": renders}, estimated=False,
                                  amount=(0.0 if renders == 0 else renders * self.prices.per_browser_render
                                          if self.prices.per_browser_render is not None else None), currency=self.prices.currency,
                                  price_table_version=self.prices.version,
                                  note="rendering unavailable in this environment"
                                  if renders == 0 else ""))

    def ocr(self, pages: int) -> None:
        self.entries.append(Entry("ocr", {"pages": pages}, estimated=False,
                                  amount=(0.0 if pages == 0 else pages * self.prices.per_ocr_page
                                          if self.prices.per_ocr_page is not None else None),
                                  currency=self.prices.currency,
                                  price_table_version=self.prices.version,
                                  note="OCR unavailable in this environment" if pages == 0 else ""))

    def human(self, minutes: float) -> None:
        amount = (round(minutes * self.prices.human_per_minute, 6)
                  if self.prices.human_per_minute is not None else None)
        self.entries.append(Entry("human", {"minutes": minutes}, estimated=True,
                                  amount=amount, currency=self.prices.currency,
                                  price_table_version=self.prices.version,
                                  note="human review time is an estimate"))

    def totals(self) -> dict:
        money = [e.amount for e in self.entries if e.amount is not None]
        complete = bool(self.entries) and all(e.amount is not None for e in self.entries)
        return {
            "entries": [asdict(e) for e in self.entries],
            "amount_total": round(sum(money), 6) if complete else None,
            "priced_subtotal": round(sum(money), 6) if money else None,
            "amount_currency": self.prices.currency if money else "",
            "amount_computable": complete,
            "cost_scope": "recorded runtime units only; excludes fixed fees, licenses and unrecorded human work",
            "price_table_version": self.prices.version,
            "not_computable_reason": "" if complete else "no price table configured" if not self.prices.configured else "some runtime units are unpriced",
            "estimated_entries": sum(1 for e in self.entries if e.estimated),
        }


def cost_per_correct_event(total_amount: float | None, correct_events: int) -> dict:
    if total_amount is None:
        return {"computable": False, "reason": "no priced cost"}
    if correct_events <= 0:
        return {"computable": False,
                "reason": "zero human-confirmed correct events; denominator is zero"}
    return {"computable": True, "value": round(total_amount / correct_events, 6)}
