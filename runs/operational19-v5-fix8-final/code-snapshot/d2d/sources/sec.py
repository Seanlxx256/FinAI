"""SEC EDGAR adapter with two retrieval strategies.

batch  (candidate route)
    ticker -> CIK from the cached mapping, submissions JSON, then filter by
    form type AND a filing-date window around the claimed ex-date, then read the
    filing index and prefer EX-99 exhibits over the primary document.

naive  (baseline route)
    Same entry points but no form filter, no date window, and only the primary
    document is fetched. This reproduces the two failure modes described in the
    project's lessons: repeated broad searching, and missing dividend text that
    lives in an exhibit rather than the 8-K cover page.

Real observation driving this design: Apple's 2026-11-09 8-K is a notes
issuance, while the dividend declaration sits in EX-99.1 of the 2026-11-02
earnings 8-K. A primary-document-only strategy cannot see it.
"""

import re
from datetime import date, timedelta

from ..extract import extract_from_document, RawExtraction
from ..model import SourceDocument, SourceType
from ..net import Fetcher

TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
ARCHIVE = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/"

DEFAULT_FORMS = ("8-K", "8-K/A", "10-Q", "10-Q/A", "10-K", "10-K/A", "6-K", "20-F")

_SKIP_EXT = (".xml", ".xsd", ".jpg", ".png", ".gif", ".css", ".js", ".zip",
             ".txt", ".json", ".pdf")
_EX99_RX = re.compile(r"ex(?:hibit)?[-_. ]?9?9[-_.]?1", re.I)
_EX99_LOOSE_RX = re.compile(r"ex(?:hibit)?[-_. ]?99", re.I)
# SOX s.302/s.906 certifications and auditor consents never carry a distribution
# declaration; spending a fetch on them starves the real press release.
_CERT_RX = re.compile(r"ex(?:hibit)?[-_. ]?3[12]|ex(?:hibit)?[-_. ]?23|certification",
                      re.I)
# Non-99 exhibits (contracts EX-10, indentures EX-4, legal opinions EX-5,
# subsidiaries EX-21, underwriting EX-1, merger agreements EX-2, bylaws EX-3,
# etc.) are never the dividend-declaration carrier and fetching them wastes
# SEC requests on every 8-K/10-K/10-Q. The primary report and EX-99 / press
# release style documents stay eligible.
_NON99_EXHIBIT_RX = re.compile(r"ex(?:hibit)?[-_. ]?(?!99)\d", re.I)
# Some filers drop the "ex" prefix entirely (e.g. XOM "livef8k3q26991.htm");
# a trailing 99.1 token is still the exhibit number.
_TRAIL99_RX = re.compile(r"99[-_.]?[12]\.html?$", re.I)
_PRESS_RX = re.compile(r"press|release|earnings|dividend", re.I)
_VIEWER_RX = re.compile(r"^R\d+\.htm|index-headers|FilingSummary|MetaLinks|Show\.js", re.I)


def score_document(name: str, primary: str | None, *,
                   include_generic_exhibits: bool = False) -> int:
    n = name.lower()
    if any(n.endswith(e) for e in _SKIP_EXT) or _VIEWER_RX.search(name):
        return -100
    if re.fullmatch(r"r\d+\.html?", n):   # XBRL presentation render, not the report
        return -100
    if not n.endswith((".htm", ".html")):
        return -100
    s = 0
    if _EX99_RX.search(n):
        s += 14          # EX-99.1: the canonical declaration carrier
    elif _EX99_LOOSE_RX.search(n):
        s += 10          # EX-99.2 / EX-99 generally
    elif _TRAIL99_RX.search(n):
        s += 8
    if _PRESS_RX.search(n):
        s += 6
    if _CERT_RX.search(n):
        s -= 15
    if primary and name == primary:
        s += 1
    elif _NON99_EXHIBIT_RX.search(n) and not (_EX99_RX.search(n) or _EX99_LOOSE_RX.search(n)
                                             or _TRAIL99_RX.search(n) or _PRESS_RX.search(n)):
        if not include_generic_exhibits:
            return -100  # irrelevant exhibit: do not spend a fetch on it
    if "index" in n:
        s -= 8
    return s


class SecAdapter:
    def __init__(self, fetcher: Fetcher):
        self.f = fetcher
        self._map: dict[str, dict] | None = None

    # ---------------- identity ----------------
    def resolve(self, ticker: str) -> tuple[dict | None, SourceDocument | None]:
        if self._map is None:
            data, doc = self.f.fetch_json(TICKER_MAP_URL, source_type=SourceType.REGULATOR,
                                          step="sec_ticker_mapping")
            if data is None:
                return None, doc
            self._map = {}
            for row in data.values():
                t = str(row.get("ticker", "")).upper()
                self._map.setdefault(t, row)
            return self._map.get(ticker.upper()), doc
        return self._map.get(ticker.upper()), None

    def submissions(self, cik: int) -> tuple[dict | None, SourceDocument]:
        return self.f.fetch_json(SUBMISSIONS_URL.format(cik=cik),
                                 source_type=SourceType.REGULATOR, step="sec_submissions")

    # ---------------- candidate selection ----------------
    @staticmethod
    def _recent(sub: dict) -> list[dict]:
        r = sub.get("filings", {}).get("recent", {})
        keys = ("form", "filingDate", "accessionNumber", "primaryDocument", "items")
        n = len(r.get("form", []))
        out = []
        for i in range(n):
            out.append({k: (r.get(k, [""] * n)[i] if k in r else "") for k in keys})
        return out

    def candidates_batch(self, filings: list[dict], ex_date: date | None,
                         forms=DEFAULT_FORMS, before: int = 75, after: int = 10,
                         limit: int = 6) -> list[dict]:
        """Form-filtered, date-windowed, newest-first within the window."""
        picked = []
        for f in filings:
            if f["form"] not in forms:
                continue
            try:
                fd = date.fromisoformat(f["filingDate"])
            except (ValueError, TypeError):
                continue
            if ex_date is not None:
                if not (ex_date - timedelta(days=before) <= fd <= ex_date + timedelta(days=after)):
                    continue
            picked.append((fd, f))
        picked.sort(key=lambda t: t[0], reverse=True)
        return [f for _, f in picked[:limit]]

    @staticmethod
    def candidates_naive(filings: list[dict], limit: int = 10) -> list[dict]:
        """No form filter, no date window: the broad scan the lessons warn about."""
        return filings[:limit]

    # ---------------- document retrieval ----------------
    def filing_documents(self, cik: int, filing: dict, *, exhibits: bool,
                         max_docs: int = 2,
                         include_generic_exhibits: bool = False) -> list[SourceDocument]:
        acc = filing["accessionNumber"].replace("-", "")
        base = ARCHIVE.format(cik=cik, acc=acc)
        fd = filing.get("filingDate")

        if not exhibits:
            primary = filing.get("primaryDocument")
            if not primary:
                return []
            return [self.f.fetch(base + primary, source_type=SourceType.REGULATOR,
                                 step="sec_primary_document", published_at=fd,
                                 title=f"{filing['form']} {fd} primary",
                                 form=filing.get("form", ""),
                                 items=filing.get("items", "") or "",
                                 accession=filing.get("accessionNumber", ""))]

        idx, _ = self.f.fetch_json(base + "index.json", source_type=SourceType.REGULATOR,
                                   step="sec_filing_index")
        names: list[str] = []
        if idx:
            names = [i["name"] for i in idx.get("directory", {}).get("item", [])]
        if not names and filing.get("primaryDocument"):
            names = [filing["primaryDocument"]]
        ranked = sorted(((score_document(n, filing.get("primaryDocument"),
                                         include_generic_exhibits=include_generic_exhibits), n)
                         for n in names),
                        key=lambda t: t[0], reverse=True)
        primary = filing.get("primaryDocument")
        if primary:
            # The report itself must never be crowded out by an exhibit or an
            # XBRL viewer page that happens to score higher (AXP: a 27 KB cover
            # was read while the 3.2 MB 10-Q was never fetched).
            ranked = ([p for p in ranked if p[1] == primary and p[0] >= 0][:1]
                      + [p for p in ranked if p[1] != primary])
        docs = []
        for score, name in ranked[:max_docs]:
            if score < 0:
                continue
            docs.append(self.f.fetch(base + name, source_type=SourceType.REGULATOR,
                                     step="sec_exhibit_document", published_at=fd,
                                     title=f"{filing['form']} {fd} {name}",
                                     form=filing.get("form", ""),
                                     items=filing.get("items", "") or "",
                                     accession=filing.get("accessionNumber", "")))
        return docs

    # ---------------- convenience ----------------
    @staticmethod
    def extract(doc: SourceDocument) -> list[RawExtraction]:
        return extract_from_document(doc)