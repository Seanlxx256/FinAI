"""Deterministic source-document re-extraction for non-Rights CA C-cases.

Complements ca_rights_reextract: re-reads the capture's first-party documents and
fills/repairs a small set of fields using explicit disclosure phrases only:

- SPECIAL_CASH_DIVIDEND: explicit special-dividend amount; currency only if
  missing; reject par-value amounts; no ex-date invention when not stated.
- BUYBACK_OR_TENDER: buyback_ratio from "approximately N% of ..." only when the
  field is empty.
- STOCK_OR_BONUS_DIVIDEND: explicit share ratio ("one preferred share for each
  common share", "one share for every 100 shares") when the field is empty or
  currently a percentage from a different context.
- DEMERGER_OR_SPIN_OFF: stock_rate (child/parent), child_ticker when stated,
  ex_date from trading/completion disclosure; clears a percentage-of-shares
  phrase wrongly stored as child_issuance.
- REGULAR_CASH_DIVIDEND: post-split amount when the release gives both
  "$A per share (or $B per share post-split)".

Rules never use GT; they are conservative and only act on explicit phrases.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from .ca_rights_reextract import NUM_WORDS, clean_text

MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"])}


def _num(raw: str):
    raw = str(raw).strip().lower()
    if raw.isdigit():
        return int(raw)
    return NUM_WORDS.get(raw)


def _iso_date(text: str):
    m = re.search(r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),?\s+(\d{4})", text, re.I)
    if not m:
        return None
    return f"{int(m.group(3)):04d}-{MONTHS[m.group(1).lower()]:02d}-{int(m.group(2)):02d}"


def _snip(t: str, m, pad: int = 90) -> str:
    return t[max(0, m.start() - pad):m.end() + pad][:260]


_MARKET_DATE_RX = re.compile(
    r"\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|"
    r"Dec(?:ember)?)\.?\s+(\d{1,2}),?\s+(\d{4})", re.I,
)


def _iso_market_date(text: str):
    """Parse a month-name date, including abbreviated months used in alerts."""
    m = _MARKET_DATE_RX.search(str(text or ""))
    if not m:
        return None
    token = m.group(1).rstrip(".").lower()
    month = next((name for name in MONTHS if name.startswith(token[:3])), None)
    if not month:
        return None
    return f"{int(m.group(3)):04d}-{MONTHS[month]:02d}-{int(m.group(2)):02d}"


def _ex_distribution_market_start(t: str):
    """Return the explicit start of a two-market/ex-distribution trading period.

    The spin-off contract uses the beginning of the ex-distribution market as
    the stock ex-date.  Distribution dates, record dates and the child's
    regular-way start are deliberately not interchangeable.  Only use this when
    the document actually describes the ex-distribution market/two markets.
    """
    for marker in re.finditer(r"ex[-\s]*distribution\s+market|two\s+markets", t, re.I):
        context = t[max(0, marker.start() - 520):min(len(t), marker.start() + 80)]
        starts = list(re.finditer(
            r"(?:beginning|starting|commencing)\s+(?:on\s+)?(?:or\s+about\s+)?("
            r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
            r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|"
            r"Dec(?:ember)?)\.?\s+\d{1,2},\s+\d{4})"
            r"|\bfrom\s+(?:on\s+)?(?:or\s+about\s+)?("
            r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
            r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|"
            r"Dec(?:ember)?)\.?\s+\d{1,2},\s+\d{4})",
            context, re.I,
        ))
        if not starts:
            continue
        match = starts[-1]
        iso = _iso_market_date(match.group(1) or match.group(2))
        if iso:
            return iso, _snip(t, marker)
    return None, ""


def _explicit_child_issuance(t: str):
    """Extract an explicit share count of the distributed child common stock."""
    patterns = (
        r"(?:will\s+distribute|expects\s+to\s+distribute|distribution\s+of|"
        r"distributing)\s+(?:approximately\s+|about\s+|up\s+to\s+)?"
        r"(\d{1,3}(?:,\d{3})+|\d+)\s+shares?\s+of\s+(?:its|our|the\s+company[’']s)?\s*"
        r"common\s+(?:stock|shares?)",
        r"(\d{1,3}(?:,\d{3})+|\d+)\s+shares?\s+of\s+(?:its|our|the\s+company[’']s)?\s*"
        r"common\s+(?:stock|shares?)\s+(?:will\s+be\s+)?distributed",
    )
    for pattern in patterns:
        m = re.search(pattern, t, re.I | re.S)
        if not m:
            continue
        # A percentage of outstanding shares is an ownership ratio, never a
        # share-count issuance.
        tail = t[m.start():m.start() + 220]
        if "%" in tail and not re.search(r"\bshares?\b", m.group(0), re.I):
            continue
        return m.group(1), _snip(t, m)
    return None, ""


def _number(value):
    if value in (None, ""):
        return None
    raw = str(value).strip().replace("$", "").replace(",", "")
    if not re.fullmatch(r"-?\d+(?:\.\d+)?", raw):
        return None
    try:
        return Decimal(raw)
    except InvalidOperation:
        return None


def _regular_dividend_amount(quote: str, text: str):
    for source in (quote, text):
        m = re.search(
            r"(?:regular|quarterly)\s+(?:cash\s+)?dividend\s+of\s+"
            r"(?:US\$|USD\s?|\$)?\s*([\d,]+(?:\.\d+)?)\s+per\s+share",
            source or "", re.I)
        if m:
            return _number(m.group(1))
    return None


def _set(fields, statuses, basis, quotes, key, value, st="PRESENT", bs="explicit", quote=""):
    fields[key] = value
    statuses[key] = st
    if bs:
        basis[key] = bs
    else:
        basis.pop(key, None)
    if quote:
        quotes[key] = quote


def extract_special_cash(t: str):
    fields, statuses, basis, quotes = {}, {}, {}, {}
    m = re.search(
        r"(?:one[- ]time\s+)?special\s+(?:cash\s+)?dividend\s+of\s+(?:US\$|USD\s?|\$)\s*([\d,]+(?:\.\d+)?)\s+per\s+share",
        t, re.I)
    if not m:
        m = re.search(r"special\s+cash\s+dividend\s+of\s+(?:US\$|USD\s?|\$)\s*([\d,]+(?:\.\d+)?)\s+per\s+share", t, re.I)
    if not m:
        m = re.search(r"declared\s+.*?special\s+(?:cash\s+)?dividend[^.]{0,120}?(?:US\$|USD\s?|\$)\s*([\d,]+(?:\.\d+)?)\s+per\s+share", t, re.I)
    if not m:
        m = re.search(r"(?:US\$|USD\s?|\$)\s*([\d,]+(?:\.\d+)?)\s+per\s+share\s+special\s+(?:cash\s+)?dividend", t, re.I)
    if m:
        fields["amount_per_share"] = m.group(1).replace(",", "")
        basis["amount_per_share"] = "explicit"
        quotes["amount_per_share"] = _snip(t, m)
    ccy = re.search(r"\bUS\$|\bUSD\b|U\.S\.\s+dollars?", t, re.I)
    if ccy:
        fields["currency"] = "USD"
        basis["currency"] = "explicit"
        quotes["currency"] = _snip(t, ccy)
    elif m and re.search(r"\$\s?\d", t):
        fields["currency"] = "USD"
        basis["currency"] = "symbol_derived"
        quotes["currency"] = _snip(t, m)
    m = re.search(r"ex[- ]dividend\s+date[^.]{0,80}?((?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4})", t, re.I)
    if m:
        iso = _iso_date(m.group(1))
        if iso:
            fields["ex_date"] = iso
            basis["ex_date"] = "explicit"
            quotes["ex_date"] = _snip(t, m)
    return fields, quotes, basis, statuses


def extract_buyback(t: str):
    fields, statuses, basis, quotes = {}, {}, {}, {}
    m = re.search(r"approximately\s+(\d+(?:\.\d+)?)\s*%\s+of", t, re.I)
    if m:
        fields["buyback_ratio"] = f"approximately {m.group(1)}%"
        basis["buyback_ratio"] = "explicit"
        quotes["buyback_ratio"] = _snip(t, m)
    return fields, quotes, basis, statuses


def extract_stock_dividend(t: str):
    fields, statuses, basis, quotes = {}, {}, {}, {}
    # one preferred share for each common share (e.g. CLRO)
    m = re.search(
        r"one\s+share\s+of\s+(?:the\s+Company[\u2019']s\s+)?(?:Class\s+[A-Z]\s+)?(?:Redeemable\s+)?Preferred\s+Stock.{0,200}?"
        r"for\s+(?:every|each)\s+(?:issued\s+and\s+outstanding\s+)?(?:share|common\s+share)\s+of\s+Common\s+Stock",
        t, re.I | re.S)
    if m:
        fields["split_ratio"] = "1 preferred share per 1 common share"
        basis["split_ratio"] = "explicit"
        quotes["split_ratio"] = _snip(t, m)
    if "split_ratio" not in fields:
        m = re.search(r"one\s+share\s+of\s+[^.]{0,80}?\s+for\s+(?:every|each)\s+(one\s+hundred|100)\s+shares?", t, re.I)
        if m:
            fields["split_ratio"] = "1 share per 100 shares"
            basis["split_ratio"] = "explicit"
            quotes["split_ratio"] = _snip(t, m)
    return fields, quotes, basis, statuses


def extract_spinoff(t: str):
    fields, statuses, basis, quotes = {}, {}, {}, {}
    # The exchange-set ex-distribution market is the stock ex-date.  This must
    # precede the child's regular-way trading date; the two dates differ in
    # FLEX/FDX/HON/GEV-style spin-offs.
    ex_dist, ex_dist_quote = _ex_distribution_market_start(t)
    if ex_dist:
        fields["ex_date"] = ex_dist
        basis["ex_date"] = "ex_distribution_market_start"
        quotes["ex_date"] = ex_dist_quote
    # two shares of Child for every one share of Parent / one share of Child for every six Parent shares
    m = re.search(
        r"\b(one|two|three|four|five|six|seven|eight|nine|ten|\d+)\s+shares?\s+of\s+"
        r"([A-Z][A-Za-z0-9.&'-]*(?:\s+[A-Z][A-Za-z0-9.&'-]*){0,3}?)\s+common\s+(?:stock|shares?)\s+"
        r"for\s+(?:every|each)\s+(one|two|three|four|five|six|seven|eight|nine|ten|\d+)\s+(?:common\s+)?shares?\s+of\s+"
        r"([A-Z][A-Za-z0-9.&'-]*(?:\s+[A-Z][A-Za-z0-9.&'-]*){0,3}?)"
        r"(?=\s+(?:common\s+(?:stock|shares?)|held\b|at\b|as\b|for\b|,|\.|$))",
        t, re.I)
    if m:
        child, parent = _num(m.group(1)), _num(m.group(3))
        if child and parent:
            fields["stock_rate"] = {"child": child, "parent": parent}
            basis["stock_rate"] = "explicit"
            quotes["stock_rate"] = _snip(t, m)
    # Legal disclosures commonly spell numbers twice ("one (1)") or refer
    # to the parent as "the Company's" instead of repeating its name.
    if "stock_rate" not in fields:
        m = re.search(
            r"\b(one|two|three|four|five|six|seven|eight|nine|ten|\d+)"
            r"(?:\s*\(\d+\))?\s+shares?\s+of\s+"
            r"[A-Z][A-Za-z0-9.&'’-]*(?:\s+[A-Z][A-Za-z0-9.&'’-]*){0,3}?"
            r"\s+common\s+(?:stock|shares?)\s+for\s+(?:every|each)\s+"
            r"(one|two|three|four|five|six|seven|eight|nine|ten|\d+)"
            r"(?:\s*\(\d+\))?\s+shares?\s+of\s+"
            r"(?:the\s+Company[’']s|[A-Z][A-Za-z0-9.&'’-]*(?:\s+[A-Z][A-Za-z0-9.&'’-]*){0,3}?)"
            r"\s+common\s+(?:stock|shares?)", t, re.I)
        if m:
            child, parent = _num(m.group(1)), _num(m.group(2))
            if child and parent:
                fields["stock_rate"] = {"child": child, "parent": parent}
                basis["stock_rate"] = "explicit"
                quotes["stock_rate"] = _snip(t, m)
    # A child may have a regular-way symbol and a separate when-issued symbol.
    # Match the regular-way child trading sentence, not the parent's symbol.
    m = re.search(
        r"common\s+stock\s+is\s+expected\s+to\s+begin\s+"
        r"[\"“”' ]*regular[- ]way[\"“”' ]*\s+trading"
        r"[^.;]{0,180}?under\s+the\s+symbol\s*[\"“”' ]+([A-Z]{1,5})[\"“”' ]*(?=[.;,]|$)", t)
    if m:
        fields["child_ticker"] = m.group(1)
        basis["child_ticker"] = "explicit"
        quotes["child_ticker"] = _snip(t, m)
    # trading date: "begin trading ... on <date>" (ILMN)
    if "ex_date" not in fields:
        m = re.search(r"begin\s+(?:regular[- ]way\s+)?trading[^.]{0,160}?\bon\s+([A-Z][a-z]+\s+\d{1,2},?\s+\d{4})", t, re.I)
        if m:
            iso = _iso_date(m.group(1))
            if iso:
                fields["ex_date"] = iso
                basis["ex_date"] = "explicit"
                quotes["ex_date"] = _snip(t, m)
    # completion/press date: "Completion of Spin-Off ... October 1, 2024" (SITC-u1)
    if "ex_date" not in fields:
        m = re.search(r"Completion\s+of\s+Spin-Off[^.]{0,140}?([A-Z][a-z]+\s+\d{1,2},?\s+\d{4})", t, re.I)
        if not m:
            m = re.search(r"completed\s+(?:the\s+)?(?:previously\s+announced\s+)?spin-off[^.]{0,220}?([A-Z][a-z]+\s+\d{1,2},?\s+\d{4})", t, re.I)
        if m:
            iso = _iso_date(m.group(1))
            if iso:
                fields["ex_date"] = iso
                basis["ex_date"] = "explicit"
                quotes["ex_date"] = _snip(t, m)
    # child ticker when stated explicitly
    m = re.search(r"ticker\s+symbol\s*[\u201c\u201d\"']?\s*([A-Z]{1,5})\b", t)
    if "child_ticker" not in fields and m and m.group(1) not in ("THE", "AND", "NYSE", "NASDAQ"):
        fields["child_ticker"] = m.group(1)
        basis["child_ticker"] = "explicit"
        quotes["child_ticker"] = _snip(t, m)
    issuance, issuance_quote = _explicit_child_issuance(t)
    if issuance:
        # Share counts, not percentages, are child issuance.  Keep the printed
        # comma grouping so the value remains a verbatim source quote.
        fields["child_issuance"] = issuance
        basis["child_issuance"] = "explicit"
        quotes["child_issuance"] = issuance_quote
    return fields, quotes, basis, statuses


def extract_regular_cash(t: str):
    fields, statuses, basis, quotes = {}, {}, {}, {}
    m = re.search(
        r"\$?\s*([\d,]+(?:\.\d+)?)\s+per\s+share\s*\(\s*or\s+\$?\s*([\d,]+(?:\.\d+)?)\s+per\s+share\s+post[- ]split\s*\)",
        t, re.I)
    if m:
        fields["amount_per_share"] = m.group(2).replace(",", "")
        basis["amount_per_share"] = "explicit"
        quotes["amount_per_share"] = _snip(t, m)
    return fields, quotes, basis, statuses


EXTRACTORS = {
    "SPECIAL_CASH_DIVIDEND": extract_special_cash,
    "BUYBACK_OR_TENDER": extract_buyback,
    "STOCK_OR_BONUS_DIVIDEND": extract_stock_dividend,
    "DEMERGER_OR_SPIN_OFF": extract_spinoff,
    "REGULAR_CASH_DIVIDEND": extract_regular_cash,
}


def apply_source_reextract(pred: dict, text: str) -> tuple[dict, list[str]]:
    """Apply the appropriate conservative extractor to one prediction (idempotent)."""
    action = str(pred.get("action_type") or "").upper()
    extractor = EXTRACTORS.get(action)
    if not extractor:
        return pred, []
    ext, quotes, basis, status = extractor(clean_text(text))
    fields = dict(pred.get("fields") or {})
    statuses = dict(pred.get("field_status") or {})
    field_basis = dict(pred.get("field_basis") or {})
    old_quotes = dict(pred.get("quotes") or {})
    changed: list[str] = []

    if action == "DEMERGER_OR_SPIN_OFF":
        # A percentage of shares is an ownership ratio, not child issuance.
        ci = fields.get("child_issuance")
        if isinstance(ci, str) and "%" in ci and re.search(r"shares?|common\s+stock", ci, re.I):
            fields["child_issuance"] = None
            statuses["child_issuance"] = "NOT_DISCLOSED_AT_ANNOUNCEMENT"
            field_basis.pop("child_issuance", None)
            old_quotes.pop("child_issuance", None)
            changed.append("child_issuance->NOT_DISCLOSED")

    for key, value in ext.items():
        if key not in fields or fields.get(key) in (None, "", [], {}):
            _set(fields, statuses, field_basis, old_quotes, key, value,
                 bs=basis.get(key, "explicit"), quote=quotes.get(key, ""))
            changed.append(key)
        elif key in ("amount_per_share", "split_ratio", "stock_rate", "ex_date") and value != fields.get(key):
            # Override only for known mis-contexts:
            # - special cash: current amount came from a par-value quote
            # - stock dividend: current ratio is a percentage from a different context
            cur_quote = str(old_quotes.get(key) or "").lower()
            override = False
            if action == "SPECIAL_CASH_DIVIDEND" and "par value" in cur_quote:
                override = True
            if action == "SPECIAL_CASH_DIVIDEND" and key == "amount_per_share":
                # A release often declares a regular and a special dividend in
                # one sentence.  If the current value is the regular amount,
                # the explicit special amount is the correct special event.
                regular = _regular_dividend_amount(cur_quote, text)
                if regular is not None and _number(fields.get(key)) == regular:
                    override = True
            if action == "STOCK_OR_BONUS_DIVIDEND" and re.fullmatch(r"\d+(?:\.\d+)?%", str(fields.get(key)).strip()):
                override = True
            if action == "DEMERGER_OR_SPIN_OFF" and key == "stock_rate" and "%" in str(fields.get(key) or ""):
                # "80.1% of the outstanding child shares" is an ownership
                # percentage, not the 1-for-2 distribution ratio.
                override = True
            if action == "DEMERGER_OR_SPIN_OFF" and key == "ex_date" and basis.get(key) == "ex_distribution_market_start":
                # The child's regular-way trading date is not the stock
                # ex-date.  An explicit ex-distribution market start wins.
                override = True
            if action == "REGULAR_CASH_DIVIDEND" and key == "amount_per_share":
                override = True
            if override:
                _set(fields, statuses, field_basis, old_quotes, key, value,
                     bs=basis.get(key, "explicit"), quote=quotes.get(key, ""))
                changed.append(key)

    if not changed:
        return pred, []
    out = dict(pred)
    out["fields"] = fields
    out["field_status"] = statuses
    out["field_basis"] = field_basis
    out["quotes"] = old_quotes
    out["source_reextract"] = {"version": "source-reextract-v1", "fields": changed}
    return out, changed
