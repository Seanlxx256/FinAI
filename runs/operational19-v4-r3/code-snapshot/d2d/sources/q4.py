"""T3 issuer IR on the Q4 Inc. platform.

Many US/Canadian issuers publish announcements through Q4's press-release
service. The service returns the release body verbatim, so record/payment dates
that never reach a SEC filing are still first-party evidence here.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlsplit

from .. import ca_extract, ca_pilot

LIST_URL = ("{base}/feed/PressRelease.svc/GetPressReleaseList?LanguageId=1&bodyType=1"
            "&pressReleaseDateFilter=3&categoryId=00000000-0000-0000-0000-000000000000"
            "&pageSize=-1&pageNumber=0&tagList=&includeTags=true&excludeTags=false&year={year}")

MONTHS = "January February March April May June July August September October November December".split()
# Abbreviations are common in releases ("Dec. 1, 2026"), so accept both forms.
MONTH_RX = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?"
            r"|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?")
# Releases often omit the year on the record/payable dates ("payable Nov. 19 to
# shareholders of record ... Oct. 26"); the announcement date supplies it.
DATE_RX = re.compile(r"(" + MONTH_RX + r")\s+(\d{1,2}),?\s+(20\d\d)", re.I)
DATE_MD_RX = re.compile(r"(" + MONTH_RX + r")\s+(\d{1,2})(?:,?\s+(20\d\d))?", re.I)
AMOUNT_RX = re.compile(
    r"\$\s?(\d+\.\d{2,4})\s*\)?\s+(?:per\s+(?:common\s+|ordinary\s+|class\s+[a-z]\s+)?share|a\s+share)",
    re.I)


def strip_html(html: str) -> str:
    text = re.sub(r"<[^>]+>", " ", html or "")
    text = text.replace("&nbsp;", " ").replace("&amp;", "&")
    return re.sub(r"\s+", " ", text)


def _month_number(name: str) -> int:
    key = name.replace(".", "").strip().lower()[:3]
    for index, month in enumerate(MONTHS, 1):
        if month.lower().startswith(key):
            return index
    return 0


def _date(text: str, default_year: int | None = None) -> str:
    m = DATE_MD_RX.search(text or "")
    if not m:
        return ""
    month = _month_number(m.group(1))
    year = int(m.group(3)) if m.group(3) else default_year
    if not month or not year:
        return ""
    try:
        return date(year, month, int(m.group(2))).isoformat()
    except ValueError:
        return ""


def _yearless(text: str) -> bool:
    m = DATE_MD_RX.search(text or "")
    return bool(m and not m.group(3))


def _date_for(text: str, announced: date | None, kind: str, record: date | None = None) -> str:
    """Resolve a date, inferring a missing year from the announcement date.

    record: must fall on/after the announcement. payment: must fall after the
    record date. If the month/day already passed, the next year is intended.
    """
    m = DATE_MD_RX.search(text or "")
    if not m:
        return ""
    month = _month_number(m.group(1))
    if not month:
        return ""
    explicit = m.group(3)
    if explicit:
        try:
            return date(int(explicit), month, int(m.group(2))).isoformat()
        except ValueError:
            return ""
    if announced is None:
        return ""
    year = announced.year
    try:
        value = date(year, month, int(m.group(2)))
    except ValueError:
        return ""
    if kind == "record":
        if value < announced:
            try:
                value = date(year + 1, month, int(m.group(2)))
            except ValueError:
                return ""
    else:
        floor = record or announced
        if value <= floor:
            try:
                value = date(year + 1, month, int(m.group(2)))
            except ValueError:
                return ""
    return value.isoformat()


def dividend_fields(html_body: str, announced: date | None = None) -> dict:
    """Amount and the record/payable dates stated in one release body.

    Dates are read forwards from the keyword rather than by sentence splitting:
    "Dec. 1" contains a period, so splitting on dots would cut the date off.
    When ``announced`` is given, yearless record/payment dates are resolved
    against it (common on Q4 releases: "payable Nov. 19 ... record Oct. 26").
    """
    text = strip_html(html_body)
    out = {}
    amount = AMOUNT_RX.search(text)
    if amount:
        out["distribution_amount"] = amount.group(1)
    # Issuers phrase the payment date in several ways: "payable", "to be paid",
    # "will be distributed", "payment date".
    record_value = None
    for key, words in (("record_date", ("record",)),
                       ("pay_date", ("payable", "pay date", "payment date",
                                     "to be paid", "will be paid", "be paid",
                                     "will be distributed", "distributed"))):
        for word in words:
            index = text.lower().find(word)
            if index < 0:
                continue
            match = DATE_MD_RX.search(text, index)
            if match:
                resolved = _date_for(match.group(0), announced, "record" if key == "record_date" else "pay",
                                     record=record_value)
                if resolved:
                    out[key] = resolved
                    if key == "record_date":
                        try:
                            record_value = date.fromisoformat(resolved)
                        except ValueError:
                            record_value = None
                break
    return {k: v for k, v in out.items() if v}


@dataclass(frozen=True)
class Release:
    headline: str
    published: str
    body: str
    url: str


class Q4Adapter:
    def __init__(self, fetcher):
        self.f = fetcher

    def releases(self, base: str, year: int) -> list[Release]:
        raw = self.f.fetch(LIST_URL.format(base=base.rstrip("/"), year=year),
                           source_type=_source_type(), step="issuer_q4_releases")
        if not raw.ok or not raw.text:
            return []
        try:
            payload = json.loads(raw.text)
        except ValueError:
            return []
        out = []
        for row in payload.get("GetPressReleaseListResult") or []:
            body = row.get("Body") or row.get("ShortBody") or ""
            link = row.get("LinkToDetailPage") or ""
            url = base.rstrip("/") + link if link.startswith("/") else link
            published = ""
            stamp = row.get("PressReleaseDate") or ""
            m = re.match(r"(\d{1,2})/(\d{1,2})/(20\d\d)", stamp)
            if m:
                published = f"{int(m.group(3)):04d}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
            out.append(Release(headline=row.get("Headline") or "", published=published,
                               body=body, url=url))
        return out

    def find_dividend(self, base: str, announcement: str, window_days: int = 60,
                      expected_amount: str | None = None) -> dict | None:
        try:
            announced = date.fromisoformat(announcement)
        except (TypeError, ValueError):
            return None
        best = None
        for year in {announced.year, announced.year - 1}:
            for release in self.releases(base, year):
                if not release.published:
                    continue
                try:
                    gap = abs((date.fromisoformat(release.published) - announced).days)
                except ValueError:
                    continue
                if gap > window_days:
                    continue
                fields = dividend_fields(release.body, announced=announced)
                if not (fields.get("record_date") and fields.get("pay_date")):
                    continue
                try:
                    record = date.fromisoformat(fields["record_date"])
                    payment = date.fromisoformat(fields["pay_date"])
                except ValueError:
                    continue
                # A declaration cannot have a record date before it was made, and
                # the payment must follow the record date; anything else is an
                # unrelated date pair picked up from another paragraph.
                if record < announced or payment <= record:
                    continue
                amount_match = None
                if expected_amount:
                    try:
                        amount_match = abs(float(fields.get("distribution_amount", 0)) -
                                           float(expected_amount)) < 1e-6
                    except (TypeError, ValueError):
                        amount_match = False
                headline_dividend = "dividend" in release.headline.lower()
                score = (0 if amount_match else (1 if amount_match is False else 2),
                         0 if headline_dividend else 1, gap)
                if best is None or score < best[0]:
                    best = (score, fields, release)
        if not best:
            return None
        fields, release = best[1], best[2]
        suggestions = []
        quote = f"{release.headline} ({release.published})"
        for name, value in fields.items():
            suggestions.append({"field": name, "value": value, "quote": quote[:240],
                                "span": [0, min(len(quote), 240)],
                                "extractor": "issuer_q4_v1", "source_url": release.url})
        return {"fields": fields, "suggestions": suggestions, "url": release.url}


_ACTION_KEYWORDS = {
    "BUYBACK": ("repurchase", "buyback", "tender offer"),
    "STOCK_SPLIT": ("stock split", "share split", "reverse stock split"),
    "SPIN_OFF": ("spin-off", "spin off", "demerger", "separation"),
    "MERGER": ("merger", "acquisition", "acquire", "tender offer"),
}


def action_fields(text: str) -> tuple[str | None, dict]:
    """Classify a first-party release and extract the pilot family fields."""
    low = (text or "").lower()
    if any(word in low for word in _ACTION_KEYWORDS["BUYBACK"]):
        fields = ca_pilot.extract_buyback(text)
        if fields:
            return "BUYBACK", fields
    if any(word in low for word in _ACTION_KEYWORDS["STOCK_SPLIT"]):
        fields = ca_pilot.normalize_split_fields(ca_extract.extract_split(text))
        if fields.get("split_ratio"):
            return "STOCK_SPLIT", fields
    if any(word in low for word in _ACTION_KEYWORDS["SPIN_OFF"]):
        fields = ca_pilot.normalize_spinoff_fields(ca_extract.extract_spinoff(text))
        if fields.get("distribution_ratio") or fields.get("child_name"):
            return "SPIN_OFF", fields
    if any(word in low for word in _ACTION_KEYWORDS["MERGER"]):
        fields = ca_extract.extract_merger(text)
        if fields.get("cash_per_share") or fields.get("completion_date"):
            return "MERGER", fields
    return None, {}


def _source_type():
    from ..model import SourceType
    return SourceType.ISSUER
