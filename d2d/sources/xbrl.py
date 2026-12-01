"""SEC XBRL company-concept channel: structured facts, no HTML parsing.

Why this exists
---------------
Two problems at once:

1. Retrieval fallback. Several issuer pages are JS-rendered and yield nothing.
   `data.sec.gov/api/xbrl/companyconcept/...` returns JSON facts directly, so
   there is no DOM to parse and no rendering to defeat.
2. Field quality. The unit key is `USD/shares`, which is an EXPLICIT currency
   statement -- not an inference from a bare "$". And every fact carries the
   filing date, giving a real temporal anchor.

What this is NOT
----------------
It is not a third independent origin. The XBRL fact is tagged by the issuer
inside the same 10-Q/10-K we already read. It is a structured VIEW of that
disclosure, so it belongs to the ISSUER_PERIODIC family and echoes the footnote
rather than corroborating it independently. Claiming otherwise would inflate the
corroboration level, which is the exact error this project exists to avoid.

Period discipline
-----------------
The concept holds cumulative figures side by side: Apple reports 0.27 for a
quarter, 0.79 for nine months and 1.06 for the year, all under the same tag.
Taking the newest fact would return the annual total. Facts are therefore
filtered by period LENGTH, and a fact whose period does not contain the event
is marked rate-only rather than treated as confirmation of this declaration.
"""

import json
from datetime import date, timedelta

from ..model import SourceDocument, SourceType
from ..net import Fetcher

CONCEPT_URL = ("https://data.sec.gov/api/xbrl/companyconcept/"
               "CIK{cik:010d}/us-gaap/{concept}.json")

CONCEPTS = ("CommonStockDividendsPerShareDeclared",
            "CommonStockDividendsPerShareCashPaid")

# A per-payment period, not a cumulative one. Quarterly ~91d, monthly ~30d.
_PERIOD_BANDS = ((20, 40, "MONTHLY"), (75, 105, "QUARTERLY"),
                 (160, 200, "SEMI_ANNUAL"))


def _band(start: str, end: str) -> str | None:
    try:
        n = (date.fromisoformat(end) - date.fromisoformat(start)).days
    except (ValueError, TypeError):
        return None
    for lo, hi, name in _PERIOD_BANDS:
        if lo <= n <= hi:
            return name
    return None


class XbrlAdapter:
    def __init__(self, fetcher: Fetcher):
        self.f = fetcher

    def facts(self, cik: int) -> tuple[list[dict], list[SourceDocument]]:
        """Per-payment dividend facts, newest filing first. Documents kept for
        the evidence chain even though the payload is JSON, not a page."""
        out: list[dict] = []
        docs: list[SourceDocument] = []
        for concept in CONCEPTS:
            url = CONCEPT_URL.format(cik=int(cik), concept=concept)
            data, doc = self.f.fetch_json(url, source_type=SourceType.REGULATOR,
                                          step="sec_xbrl_concept")
            docs.append(doc)
            if not data:
                continue
            for unit, rows in (data.get("units") or {}).items():
                if not unit.endswith("/shares"):
                    continue
                ccy = unit.split("/")[0]
                for r in rows:
                    band = _band(r.get("start", ""), r.get("end", ""))
                    if not band:
                        continue          # cumulative figure, not a payment
                    out.append({**r, "currency": ccy, "concept": concept,
                                "period_band": band, "unit": unit,
                                "source_url": url})
            if out:
                break
        out.sort(key=lambda r: (r.get("filed", ""), r.get("end", "")), reverse=True)
        return out, docs

    @staticmethod
    def select(facts: list[dict], claim_fields: dict, as_of: str) -> dict | None:
        """Pick the fact whose PERIOD contains this event, filed by as-of.

        Never matches on the claimed amount -- that is the value under test.
        A fact that only establishes the standing rate is returned separately by
        `rate_only`, and must not be counted as confirming this declaration.
        """
        anchor = claim_fields.get("record_date") or claim_fields.get("pay_date")
        anchor = str(anchor) if anchor else ""
        for r in facts:
            if (r.get("filed") or "9999") > as_of:
                continue
            # Re-check the band here rather than trusting the caller to have
            # filtered. An annual period also CONTAINS the event date, so
            # without this a cumulative total would be selected as the payment.
            if not _band(r.get("start", ""), r.get("end", "")):
                continue
            if anchor and r.get("start", "") <= anchor <= r.get("end", ""):
                return r
        return None

    @staticmethod
    def rate_only(facts: list[dict], as_of: str) -> dict | None:
        """Newest per-payment fact filed by as-of, regardless of period."""
        for r in facts:
            if (r.get("filed") or "9999") <= as_of and _band(
                    r.get("start", ""), r.get("end", "")):
                return r
        return None