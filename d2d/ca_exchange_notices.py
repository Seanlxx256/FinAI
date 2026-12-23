"""Official exchange notice discovery for special-cash corporate actions.

MIAX publishes OCC information memos for option-adjusted corporate actions.  The
memo itself is the official record: it carries the OCC memo number, memo date,
special-cash amount, record/payment dates and the ex-distribution date.  MIAX's
alert-list page is only the discovery surface; the notice date that controls
the blind cutoff is the date printed on the memo, not the later alert-posting
date.

This module is intentionally deterministic.  It is used by the blind runner as
a recovery path when the primary filing/IR capture did not contain a usable
special-cash notice.  It never guesses a value that is not in the memo.
"""

from __future__ import annotations

import html
import re
import urllib.parse
from datetime import date, datetime, timedelta
from pathlib import Path

from .model import SourceType
from .net import normalize_url

ALERTS_URL = "https://www.miaxglobal.com/markets/us-options/all-options-exchange/alerts"
MAX_SEARCH_PAGES = 4
MAX_MEMO_FETCHES = 8
_SEARCH_WINDOW_BEFORE_DAYS = 10
_SEARCH_WINDOW_AFTER_DAYS = 90

_DATE_RX = re.compile(
    r"(?P<text>(?:January|February|March|April|May|June|July|August|September|"
    r"October|November|December|Jan\.?|Feb\.?|Mar\.?|Apr\.?|May|Jun\.?|Jul\.?|"
    r"Aug\.?|Sep\.?|Sept\.?|Oct\.?|Nov\.?|Dec\.?)\s+\d{1,2},\s+\d{4})"
)


def _iso_date(value: str) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip().replace(".", "")
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return ""


def _clean_html(value: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", value or "")).strip()


def _raw_html(doc) -> str:
    """The fetcher stores the immutable body; use it for link discovery.

    ``SourceDocument.text`` is normalized text and intentionally drops anchor
    targets.  Reading the body snapshot keeps the search deterministic and does
    not make another network request.
    """
    path = str(getattr(doc, "snapshot_path", "") or "")
    if path:
        try:
            return Path(path).read_bytes().decode("utf-8", "replace")
        except OSError:
            pass
    return str(getattr(doc, "text", "") or "")


def _article_links(block: str) -> list[dict]:
    links: list[dict] = []
    seen: set[str] = set()
    for anchor in re.finditer(r"<a\b([^>]*)>(.*?)</a>", block, re.I | re.S):
        attrs, inner = anchor.group(1), anchor.group(2)
        href = re.search(r'href\s*=\s*(["\'])(.*?)\1', attrs, re.I | re.S)
        if not href:
            continue
        target = normalize_url(urllib.parse.urljoin(ALERTS_URL, html.unescape(href.group(2).strip())))
        if ".pdf" not in target.lower() or "/alert-files/" not in target.lower():
            continue
        if target in seen:
            continue
        seen.add(target)
        label = ""
        for attr in ("data-text", "aria-label", "title"):
            m = re.search(rf"\b{attr}\s*=\s*([\"'])(.*?)\1", attrs, re.I | re.S)
            if m:
                label = _clean_html(m.group(2))
                break
        if not label:
            label = _clean_html(inner)
        links.append({"url": target, "label": label})
    return links


def parse_alert_results(markup: str) -> list[dict]:
    """Parse search-result cards from MIAX's alert-list page."""
    results: list[dict] = []
    for article in re.finditer(
        r"<article\b[^>]*\babout\s*=\s*([\"'])(.*?)\1[^>]*>(.*?)</article>",
        markup or "", re.I | re.S,
    ):
        block = article.group(3)
        date_match = _DATE_RX.search(block)
        date_text = date_match.group("text") if date_match else ""
        title = ""
        heading = re.search(
            r"<h6\b[^>]*class\s*=\s*([\"'])[^\"']*heading-text[^\"']*\1[^>]*>(.*?)</h6>",
            block, re.I | re.S,
        )
        if heading:
            title = _clean_html(heading.group(2))
        if not title:
            aria = re.search(r'aria-label\s*=\s*(["\'])Link for (.*?)\1', block, re.I | re.S)
            if aria:
                title = _clean_html(aria.group(2))
        detail = re.search(r'<a\b[^>]*href\s*=\s*(["\'])(/alert/[^"\']+)\1', block, re.I | re.S)
        alert_href = detail.group(2) if detail else article.group(2)
        results.append({
            "alert_url": normalize_url(urllib.parse.urljoin(ALERTS_URL, html.unescape(alert_href))),
            "alert_date": _iso_date(date_text),
            "title": title,
            "pdfs": _article_links(block),
        })
    return results


def parse_occ_memo(text: str, ticker: str, cutoff: str) -> dict | None:
    """Return fields from an OCC information memo if it is the same-day event.

    The memo number/date line is the publication proof.  A later MIAX alert-page
    date is not used as the notice date.  Return ``None`` for a different day,
    a memo for another option symbol, or a non-special distribution.
    """
    if not text or not cutoff:
        return None
    flat = re.sub(r"\s+", " ", text)
    head = re.search(
        r"#\s*(\d+)\s+Date:\s*"
        r"((?:January|February|March|April|May|June|July|August|September|"
        r"October|November|December)\s+\d{1,2},\s+\d{4})",
        flat, re.I,
    )
    if not head:
        return None
    memo_date = _iso_date(head.group(2))
    if memo_date != str(cutoff)[:10]:
        return None
    option = re.search(r"Option Symbol:\s*([A-Za-z0-9./]+)", flat)
    if option and ticker and ticker.upper() not in option.group(1).upper():
        return None
    amount = re.search(
        r"Special\s+Cash\s+Dividend\s+of\s+\$\s*([\d,]+(?:\.\d+)?)\s+per\b",
        flat, re.I,
    )
    if not amount:
        return None
    ex = re.search(
        r"ex[-\s]*(?:distribution|dividend)\s+date[^.]{0,120}?"
        r"will\s+be\s+((?:January|February|March|April|May|June|July|August|"
        r"September|October|November|December)\s+\d{1,2},\s+\d{4})",
        flat, re.I,
    )
    if not ex:
        return None
    ex_date = _iso_date(ex.group(1))
    if not ex_date:
        return None
    record = re.search(
        r"record\s+date\s+is\s+((?:January|February|March|April|May|June|July|"
        r"August|September|October|November|December)\s+\d{1,2},\s+\d{4})",
        flat, re.I,
    )
    payable = re.search(
        r"(?:payable|payment)\s+date\s+is\s+((?:January|February|March|April|May|"
        r"June|July|August|September|October|November|December)\s+\d{1,2},\s+\d{4})",
        flat, re.I,
    )
    subject = re.search(r"Subject:\s*(.*?)\s+Option Symbol:", flat, re.I)
    return {
        "memo_number": head.group(1),
        "memo_date": memo_date,
        "amount_per_share": amount.group(1).replace(",", ""),
        "currency": "USD",
        "ex_date": ex_date,
        "record_date": _iso_date(record.group(1)) if record else None,
        "payment_date": _iso_date(payable.group(1)) if payable else None,
        "memo_company": subject.group(1).strip() if subject else "",
        "option_symbol": option.group(1) if option else "",
        # Keep the verbatim date/rate sentences for audit and review.
        "quotes": {
            "amount_per_share": amount.group(0),
            "ex_date": ex.group(0),
            "record_date": record.group(0) if record else "",
            "payment_date": payable.group(0) if payable else "",
        },
    }


def _search_terms(ticker: str, company_name: str) -> list[str]:
    ticker = str(ticker or "").strip()
    company = str(company_name or "").strip()
    terms: list[str] = []
    # A plain ticker search often surfaces the newest alert for TDG/ORI, while
    # the phrase search is the reliable path for names such as SWI whose ticker
    # also matches unrelated delisting pages.  Try both, cheapest first.
    if ticker:
        terms.append(ticker)
        terms.append(f"{ticker} special cash dividend")
    if company:
        terms.append(f"{company} special cash dividend")
    if ticker and not terms:
        terms.append(f"{ticker} special dividend")
    # Keep a compact fallback for issuers whose SEC name carries a legal-form
    # suffix that MIAX does not print.
    if company:
        compact = re.sub(
            r"\b(?:inc|incorporated|corp|corporation|co|company|ltd|limited|"
            r"plc|holdings|the)\b\.?", " ", company, flags=re.I,
        )
        compact = re.sub(r"\s+", " ", compact).strip()
        if compact and compact.lower() != company.lower():
            terms.append(f"{compact} special cash dividend")
    seen: set[str] = set()
    return [t for t in terms if not (t.lower() in seen or seen.add(t.lower()))]


def _window_contains(value: str, cutoff: str) -> bool:
    if not value:
        return False
    d = date.fromisoformat(value)
    c = date.fromisoformat(str(cutoff)[:10])
    return c - timedelta(days=_SEARCH_WINDOW_BEFORE_DAYS) <= d <= c + timedelta(days=_SEARCH_WINDOW_AFTER_DAYS)


def _ticker_pdf(result: dict, ticker: str) -> list[str]:
    if not ticker:
        return []
    token = re.compile(rf"(?<![A-Za-z0-9]){re.escape(ticker)}(?![A-Za-z0-9])", re.I)
    selected = []
    for pdf in result.get("pdfs") or []:
        if token.search(pdf.get("label") or "") or token.search(pdf.get("url") or ""):
            selected.append(pdf["url"])
    # A combined alert can omit the ticker from the label; trying all PDFs is
    # bounded by MAX_MEMO_FETCHES and still checked against the memo itself.
    if not selected:
        selected = [p["url"] for p in (result.get("pdfs") or [])]
    return selected


def _candidate_results(fetcher, term: str, cutoff: str, max_pages: int) -> list[dict]:
    out: list[dict] = []
    seen_pdf: set[str] = set()
    for page in range(max_pages):
        query = urllib.parse.urlencode({
            "keys": term,
            "field_alert_type_tax_ref_target_id": "All",
            "page": page,
        })
        url = f"{ALERTS_URL}?{query}"
        doc = fetcher.fetch(
            url,
            source_type=SourceType.EXCHANGE,
            step="miax_alert_search",
        )
        if not doc.ok:
            break
        results = parse_alert_results(_raw_html(doc))
        if not results:
            break
        for result in results:
            if not _window_contains(result.get("alert_date") or "", cutoff):
                continue
            # De-duplicate the same OCC memo across MIAX exchange listings.
            effective = []
            for pdf in result.get("pdfs") or []:
                if pdf["url"] in seen_pdf:
                    continue
                seen_pdf.add(pdf["url"])
                effective.append(pdf)
            if effective:
                result = {**result, "pdfs": effective}
                out.append(result)
    return out


def discover_special_cash_notice(
    ticker: str,
    company_name: str,
    cutoff: str,
    fetcher,
    *,
    max_pages: int = MAX_SEARCH_PAGES,
) -> tuple[dict | None, list[dict]]:
    """Find and verify a same-day OCC special-cash memo.

    Returns ``(notice, attempts)``.  The notice contains the deterministic
    fields plus the fetched memo bytes' identity; attempts is a JSON-serializable
    audit list for diagnostics.
    """
    attempts: list[dict] = []
    if fetcher is None or not ticker or not cutoff:
        return None, attempts
    memo_fetches = 0
    for term in _search_terms(ticker, company_name):
        if memo_fetches >= MAX_MEMO_FETCHES:
            break
        candidates = _candidate_results(fetcher, term, cutoff, max_pages)
        attempts.append({
            "query": term,
            "candidates": len(candidates),
            "alert_dates": sorted({c.get("alert_date") for c in candidates if c.get("alert_date")}),
        })
        for candidate in candidates:
            for pdf_url in _ticker_pdf(candidate, ticker):
                if memo_fetches >= MAX_MEMO_FETCHES:
                    break
                memo_fetches += 1
                doc = fetcher.fetch(
                    pdf_url,
                    source_type=SourceType.EXCHANGE,
                    step="miax_occ_memo",
                    published_at=str(cutoff)[:10],
                )
                if not doc.ok:
                    attempts.append({"pdf": pdf_url, "ok": False, "error": doc.error})
                    continue
                parsed = parse_occ_memo(doc.text, ticker, cutoff)
                if not parsed:
                    attempts.append({"pdf": pdf_url, "ok": True, "memo_date_not_cutoff": True})
                    continue
                notice = {
                    **parsed,
                    "ticker": ticker,
                    "company_name": company_name,
                    "url": doc.url,
                    "sha256": doc.sha256,
                    "doc_id": getattr(doc, "doc_id", ""),
                    "fetched_at": doc.fetched_at,
                    "text": getattr(doc, "text", ""),
                    "title": (
                        f"OCC Information Memo #{parsed['memo_number']}: "
                        f"{company_name or parsed.get('memo_company') or ticker} "
                        f"special cash dividend"
                    ),
                    "alert_url": candidate.get("alert_url") or "",
                    "alert_date": candidate.get("alert_date") or "",
                    "search_term": term,
                }
                return notice, attempts
    return None, attempts


def notice_source(notice: dict) -> dict:
    return {
        "url": notice.get("url", ""),
        "sha256": notice.get("sha256", ""),
        "form": "EXCHANGE_NOTICE",
        "filed": notice.get("memo_date", ""),
        "title": notice.get("title", ""),
        "source_type": SourceType.EXCHANGE.value,
    }


def _number(value) -> str:
    text = str(value or "").strip().lstrip("$").replace(",", "")
    try:
        from decimal import Decimal, InvalidOperation
        return format(Decimal(text).normalize(), "f")
    except (InvalidOperation, ValueError):
        return text


def _special_prediction_for(notice: dict, ticker: str, company_name: str, cik: str | None) -> dict:
    name = company_name or notice.get("memo_company") or ticker
    fields = {
        "amount_per_share": notice.get("amount_per_share"),
        "currency": notice.get("currency") or "USD",
        "ex_date": notice.get("ex_date"),
        "issuer_identity": {
            "ticker": ticker,
            "name": name,
            **({"cik": str(cik)} if cik else {}),
        },
        "is_special": True,
        "status": "announced",
    }
    if notice.get("record_date"):
        fields["record_date"] = notice["record_date"]
    if notice.get("payment_date"):
        fields["payment_date"] = notice["payment_date"]
    return {
        "action_type": "SPECIAL_CASH_DIVIDEND",
        "fields": fields,
        "field_status": {
            "amount_per_share": "PRESENT",
            "currency": "DERIVED",
            "ex_date": "PRESENT",
            "issuer_identity": "PRESENT",
            "is_special": "PRESENT",
            "status": "PRESENT",
            **({"record_date": "PRESENT"} if notice.get("record_date") else {}),
            **({"payment_date": "PRESENT"} if notice.get("payment_date") else {}),
        },
        "field_basis": {
            "amount_per_share": "explicit",
            "currency": "symbol_derived",
            "ex_date": "explicit",
            "issuer_identity": "issuer_identity",
        },
        "quotes": {
            "amount_per_share": (notice.get("quotes") or {}).get("amount_per_share", ""),
            "ex_date": (notice.get("quotes") or {}).get("ex_date", ""),
            **({
                "record_date": (notice.get("quotes") or {}).get("record_date", "")
            } if notice.get("record_date") else {}),
            **({
                "payment_date": (notice.get("quotes") or {}).get("payment_date", "")
            } if notice.get("payment_date") else {}),
        },
        "sources": [notice_source(notice)],
        "origin": "exchange_notice_recovery",
        "case_state": "human_review_required",
        "exchange_notice": {
            "memo_number": notice.get("memo_number"),
            "memo_date": notice.get("memo_date"),
            "alert_url": notice.get("alert_url"),
            "alert_date": notice.get("alert_date"),
            "option_symbol": notice.get("option_symbol"),
        },
    }


def _fill_missing(target: dict, source: dict) -> list[str]:
    changed: list[str] = []
    fields = target.setdefault("fields", {})
    statuses = target.setdefault("field_status", {})
    basis = target.setdefault("field_basis", {})
    quotes = target.setdefault("quotes", {})
    source_fields = source.get("fields") or {}
    for key, value in source_fields.items():
        if value in (None, "", [], {}):
            continue
        if fields.get(key) in (None, "", [], {}):
            fields[key] = value
            statuses[key] = (source.get("field_status") or {}).get(key, "PRESENT")
            if (source.get("field_basis") or {}).get(key):
                basis[key] = source["field_basis"][key]
            if (source.get("quotes") or {}).get(key):
                quotes[key] = source["quotes"][key]
            changed.append(key)
    if source.get("sources"):
        existing = target.setdefault("sources", [])
        seen = {(s.get("url"), s.get("sha256")) for s in existing if isinstance(s, dict)}
        for item in source["sources"]:
            key = (item.get("url"), item.get("sha256"))
            if key not in seen:
                existing.append(item)
                seen.add(key)
    if source.get("exchange_notice") and not target.get("exchange_notice"):
        target["exchange_notice"] = source["exchange_notice"]
    if changed:
        target.setdefault("field_status", {})
    return changed


def recover_special_cash_prediction(
    predictions: list[dict],
    notice: dict | None,
    *,
    ticker: str,
    company_name: str,
    cik: str | None,
) -> tuple[list[dict], dict | None]:
    """Merge a verified notice into the task's special-cash prediction set.

    Existing announcements keep their provenance; only missing fields are
    filled.  A completely new event is added when the capture produced no
    matching special-cash prediction.  The returned audit describes the change.
    """
    if not notice:
        return predictions, None
    memo_amount = _number(notice.get("amount_per_share"))
    specials = [
        p for p in predictions
        if str(p.get("action_type") or "").upper() == "SPECIAL_CASH_DIVIDEND"
    ]
    target = None
    for p in specials:
        current = _number((p.get("fields") or {}).get("amount_per_share"))
        if current and memo_amount and current == memo_amount:
            target = p
            break
    if target is None and specials:
        # When the existing prediction has no amount, the memo is a safe
        # completion.  A different non-empty amount is treated as a distinct
        # event rather than silently overwritten.
        for p in specials:
            if not _number((p.get("fields") or {}).get("amount_per_share")):
                target = p
                break
    created = False
    if target is None:
        target = _special_prediction_for(notice, ticker, company_name, cik)
        predictions.append(target)
        created = True
        changed = sorted((target.get("fields") or {}).keys())
    else:
        source = _special_prediction_for(notice, ticker, company_name, cik)
        changed = _fill_missing(target, source)
    audit = {
        "memo_number": notice.get("memo_number"),
        "memo_date": notice.get("memo_date"),
        "url": notice.get("url"),
        "created_prediction": created,
        "changed_fields": changed,
        "alert_url": notice.get("alert_url"),
        "alert_date": notice.get("alert_date"),
    }
    return predictions, audit


def should_check_exchange_notice(capture: dict, predictions: list[dict]) -> bool:
    """Gate the extra official-source lookup to incomplete special-cash captures.

    Avoids turning the normal successful filing path into an exchange sweep.
    The predicate covers (a) an empty capture such as SIGA/ORI/COST/ETD,
    (b) a document that names a special dividend but omitted the ex-date such
    as TDG/SWI, and (c) a nav-only/undated capture such as ETD.
    """
    docs = capture.get("docs") or []
    if not docs:
        return True
    texts = [str(d.get("text") or "") for d in docs]
    combined = " ".join(texts)
    if re.search(r"\bspecial\s+(?:cash\s+)?dividend\b", combined, re.I):
        return True
    if not any(re.search(
        r"(?:January|February|March|April|May|June|July|August|September|"
        r"October|November|December)\s+\d{1,2},?\s+\d{4}|\b20\d{2}-\d{2}-\d{2}\b|"
        r"\b\d{1,2}/\d{1,2}/\d{2,4}\b",
        text, re.I,
    ) for text in texts):
        return True
    # A routed special-cash prediction with no ex-date is precisely the
    # TDG/SWI failure shape even when some other filing supplied a date.
    for p in predictions or []:
        if str(p.get("action_type") or "").upper() != "SPECIAL_CASH_DIVIDEND":
            continue
        fields = p.get("fields") or {}
        if not fields.get("ex_date"):
            return True
    return False
