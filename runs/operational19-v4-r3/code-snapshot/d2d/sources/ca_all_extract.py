"""Unified rule extractors and action detection for the eleven CA types.

The unified runner receives only a ticker and an announcement date.  This module
therefore never imports the benchmark reference and never looks at a reference's
action type.  It detects candidate actions from the official document text, then
normalises each candidate through a canonical field schema.
"""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from . import ca_extract
from .. import ca_pilot
from ..extract import RawExtraction, classify_event, extract_dividend_fields, has_stock_distribution_phrase

_DATE_RX = ca_extract.DATE_RX


def _iso(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def _number(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return format(value, "f")
    try:
        return str(Decimal(str(value)))
    except InvalidOperation:
        return str(value)


def _common_share_class(text: str) -> str:
    low = (text or "").lower()
    if "common stock" in low or "common shares" in low or "ordinary shares" in low:
        return "COMMON"
    if "preferred stock" in low or "preferred shares" in low:
        return "PREFERRED"
    return "COMMON"


def _date_after(text: str, pattern: str, limit: int = 240) -> str | None:
    match = re.search(pattern, text, re.I)
    if not match:
        return None
    for start, _end, iso in ca_extract.dates_in(text[match.start():match.start() + limit]):
        return iso
    return None


def _date_before(text: str, pattern: str, limit: int = 120) -> str | None:
    match = re.search(pattern, text, re.I)
    if not match:
        return None
    window = text[max(0, match.start() - limit):match.start()]
    dates = ca_extract.dates_in(window)
    return dates[-1][2] if dates else None


def _ratio_dict(value) -> dict | None:
    if isinstance(value, dict) and value.get("new") and value.get("old"):
        return {"new": int(value["new"]), "old": int(value["old"])}
    text = str(value or "")
    match = re.search(r"(\d+)\s*(?:-\s*)?(?:for|to)\s*(?:-\s*)?(\d+)", text, re.I)
    if not match:
        match = re.search(r"(\d+)\s*:\s*(\d+)", text)
    if match:
        return {"new": int(match.group(1)), "old": int(match.group(2))}
    return None


# ---------------------------------------------------------------------------
# Dividends / distributions

def _is_par_value_match(text: str, start: int, end: int) -> bool:
    ctx = text[max(0, start - 55):min(len(text), end + 55)]
    return bool(re.search(r"\bpar\s+value\b", ctx, re.I))


def _has_stock_dividend_phrase(text: str) -> bool:
    """Match genuine stock/bonus/scrip dividends, never 'common/preferred stock dividend'."""
    if not text:
        return False
    if re.search(r"\b(?:bonus\s+issue|scrip\s+dividend)\b", text, re.I):
        return True
    return has_stock_distribution_phrase(text, include_splits=False)


def _distribution_fields(text: str) -> tuple[str, dict]:
    """Return (canonical action type, fields) from the dividend extractor."""
    raw = extract_dividend_fields(text)
    by_name: dict[str, RawExtraction] = {}
    for item in raw:
        by_name.setdefault(item.field_name, item)

    fields: dict = {}
    amount = by_name.get("distribution_amount")
    if amount:
        fields["amount_per_share"] = _number(amount.value)
    if by_name.get("currency"):
        ccy_item = by_name["currency"]
        fields["currency"] = str(ccy_item.value)
        ccy_ex = str(getattr(ccy_item, "extractor", "") or "")
        ccy_q = str(getattr(ccy_item, "quote", "") or "")
        if "explicit" in ccy_ex or "xbrl" in ccy_ex or re.search(r"US\$|\bUSD\b|U\.S\.\s*dollars?|United\s+States\s+dollars?", ccy_q, re.I):
            fields["currency_basis"] = "explicit"
        else:
            fields["currency_basis"] = "symbol_derived"
    for raw_name, field_name in (("record_date", "record_date"),
                                 ("ex_date", "ex_date"),
                                 ("pay_date", "payment_date")):
        if by_name.get(raw_name):
            fields[field_name] = _iso(str(by_name[raw_name].value))
    if not fields.get("ex_date"):
        ex_before = _date_before(text, r"ex[- ]?dividend\s+date|ex[- ]?distribution\s+date", limit=45)
        ex_after = _date_after(text, r"ex[- ]?dividend\s+date|ex[- ]?distribution\s+date", limit=85)
        if ex_before or ex_after:
            fields["ex_date"] = ex_before or ex_after

    event_type, flags = classify_event(text)
    low = text.lower()
    is_tax_notice = bool(
        re.search(
            r"\b(?:tax\s+(?:reporting|treatment|character)\s+(?:information|of)|"
            r"dividend\s+(?:distribution\s+)?tax\s+(?:information|reporting|treatment)|"
            r"form\s+1099-div|nondividend\s+distributions?|return\s+of\s+capital)\b",
            low,
        )
    )
    has_new_cash_declaration = bool(
        re.search(
            r"\b(?:board\s+of\s+directors\s+(?:has\s+)?declared|today\s+declared|declared\s+a\s+"
            r"(?:regular|quarterly|monthly|special)\s+(?:cash\s+)?dividend)\b",
            low,
        )
    )
    if (
        "RETURN_OF_CAPITAL" in flags
        or re.search(r"return\s+of\s+capital", low)
        or (is_tax_notice and not has_new_cash_declaration)
    ):
        action = "RETURN_OF_CAPITAL"
        is_tax_char = bool(
            re.search(
                r"tax\s+(?:character|treatment|reporting|information|year|purposes?)|1099-div|nondividend|reported",
                low,
            )
        )
        fields["distribution_nature"] = (
            "return_of_capital_tax_character" if is_tax_char else "return_of_capital"
        )
        year = re.search(r"(?:tax year|calendar year|for the year)\s+(20\d\d)", text, re.I)
        if not year:
            year = re.search(r"\b(20\d\d)\s+(?:tax\s+year|distribution|common\s+and\s+preferred)\b", text, re.I)
        if year:
            fields["tax_year"] = int(year.group(1))
        fields["status"] = "reported" if is_tax_char else "announced"
        if "currency" not in fields:
            ccy, basis = ca_pilot._currency_with_basis(text)
            if ccy:
                fields["currency"] = ccy
                fields["currency_basis"] = basis
        if is_tax_char:
            # Retrospective annual 1099-DIV / tax-character notices summarize historical
            # prior-year distributions (and often preferred share series). Do NOT pull
            # historical quarterly or preferred dividend amounts/dates as a new distribution.
            for stale_k in ("amount_per_share", "ex_date", "record_date", "payment_date"):
                fields.pop(stale_k, None)
            # Only populate amount_per_share when a Common Stock 1099-DIV summary row
            # explicitly reports a single 100% Return of Capital per-share amount
            # (total == ROC > 0 and ordinary/199A/capital-gain columns are all zero).
            roc_row = re.search(
                r"Common\s+Stock\s+[A-Z0-9]{6,12}\s+[A-Z]{1,6}\s+"
                r"\$\s*(\d+\.\d+)\s+\$\s*(0+(?:\.0+)?)\s+\$\s*(0+(?:\.0+)?)\s+\$\s*(0+(?:\.0+)?)\s+\$\s*(\d+\.\d+)",
                text,
                re.I,
            )
            if roc_row:
                tot_s, roc_s = roc_row.group(1), roc_row.group(5)
                try:
                    if Decimal(tot_s) > 0 and Decimal(tot_s) == Decimal(roc_s):
                        fields["amount_per_share"] = f"${roc_s}"
                except InvalidOperation:
                    pass
    elif "SPECIAL_DIVIDEND" in flags or re.search(r"special\s+(?:cash\s+)?dividend", low):
        action = "SPECIAL_CASH_DIVIDEND"
        fields["is_special"] = True
        fields["status"] = "announced"
    elif "STOCK_DISTRIBUTION" in flags or _has_stock_dividend_phrase(text):
        action = "STOCK_OR_BONUS_DIVIDEND"
    else:
        action = "REGULAR_CASH_DIVIDEND"
        fields["frequency"] = "regular"
        fields["status"] = "announced"

    if action != "STOCK_OR_BONUS_DIVIDEND":
        fields.setdefault("share_class", _common_share_class(text))
    return action, fields


def extract_stock_dividend(text: str) -> dict:
    fields: dict = {"status": "announced"}
    pct = re.search(
        r"(?:stock|share)\s+dividend[^.]{0,120}?(\d+(?:\.\d+)?)\s*%",
        text, re.I)
    if not pct:
        pct = re.search(
            r"(\d+(?:\.\d+)?)\s*%\s+(?:stock|share)\s+dividend", text, re.I)
    if pct:
        fields["ratio"] = f"{pct.group(1)}%"
        fields["ratio_basis"] = "percent_of_existing_shares"
    else:
        ratio = re.search(
            r"(\d+|one|two|three|four|five|ten|twenty)\s*(?:-|for|to)\s*"
            r"(\d+|one|two|three|four|five|ten|twenty)\s+(?:stock|share)\s+dividend",
            text, re.I)
        if ratio:
            words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                     "ten": 10, "twenty": 20}
            a, b = ratio.group(1).lower(), ratio.group(2).lower()
            a_n = int(a) if a.isdigit() else words.get(a, 0)
            b_n = int(b) if b.isdigit() else words.get(b, 0)
            if a_n and b_n:
                fields["ratio"] = f"{a_n}-for-{b_n}"
                fields["ratio_basis"] = "shares_per_existing_share"
    fields["security_issued"] = "common stock" if "common stock" in text.lower() else "common stock"
    record = _date_after(text, r"record\s+date|holders?\s+of\s+record")
    if record:
        fields["record_date"] = record
    dist = _date_after(text, r"distribution\s+date|distributed\s+on|payable\s+on")
    if dist:
        fields["distribution_date"] = dist
    return fields


# ---------------------------------------------------------------------------
# Split / merger / spin-off / buyback

def extract_split(text: str, anchor: str | None = None) -> dict:
    raw = ca_extract.split_fields(text, anchor)
    ratio = _ratio_dict(raw.get("new_per_old"))
    if ratio:
        raw["split_ratio"] = ratio
    fields = ca_pilot.normalize_split_fields(raw)
    if not fields.get("direction"):
        # Legacy extractors set component; derive from ratio when it is absent.
        if ratio:
            fields["direction"] = "forward" if ratio["new"] > ratio["old"] else "reverse"
    if fields.get("direction") and ratio:
        fields.setdefault("split_ratio_direction",
                          f'{ratio["new"]}-for-{ratio["old"]}')
    fields.setdefault("share_class", _common_share_class(text))
    fields.setdefault("status", "announced")
    if fields.get("market_effective_date") and not fields.get("effective_date"):
        fields["effective_date"] = fields["market_effective_date"]
    return fields


_MERGER_NON_CASH_CTX_RX = re.compile(
    r"\b(?:par\s+value|liquidation\s+preference|implied|implies|valued?\s+at|valuing|"
    r"equivalent\s+to|representing|closing\s+(?:stock\s+)?price|based\s+on|book\s+value|"
    r"tangible|dividend|earnings\s+per\s+share|\beps\b|diluted|vwap|collar|"
    r"termination\s+fee|break\s+fee|in\s+(?:shares|common\s+stock|stock))\b",
    re.I,
)


def _is_non_cash_per_share_ctx(text: str, start: int, end: int) -> bool:
    ctx = text[max(0, start - 75):min(len(text), end + 75)]
    if re.search(r"\bpar\s+value\b|\bliquidation\s+preference\b|\btermination\s+fee\b|\bbreak\s+fee\b", ctx, re.I):
        return True
    # Explicit "in cash" or "cash consideration" directly attached wins unless it's valuation prose.
    local_after = text[end:min(len(text), end + 30)]
    if re.search(r"^\s*(?:in\s+cash\b|cash\b)", local_after, re.I):
        return False
    return bool(_MERGER_NON_CASH_CTX_RX.search(ctx))


def extract_merger(text: str, anchor: str | None = None) -> dict:
    raw = ca_extract.merger_fields(text, anchor)
    fields: dict = {}
    if raw.get("target"):
        fields["target"] = raw["target"]
    completion = raw.get("completion_date")
    if completion:
        fields["completion_date"] = completion

    low = text.lower()

    # 1. Extract numeric stock exchange ratio (stock_term) strictly from share-conversion phrasing.
    exchange_ratio = None
    for er_rx in (
        r"\bexchange\s+ratio\s+(?:of|equal\s+to|is)\s+(\d+(?:\.\d+)?)\b",
        r"(?:converted\s+into\s+(?:the\s+right\s+to\s+receive\s+)?|right\s+to\s+receive\s+|will\s+receive\s+)"
        r"(\d+(?:\.\d+)?)\s+(?:shares?\s+of\s+.{0,70}?(?:common\s+stock|common\s+shares|ordinary\s+shares))",
        r"\b(\d+\.\d{2,5})\s+shares?\s+of\s+.{0,70}?(?:common\s+stock|common\s+shares|ordinary\s+shares)",
        r"\b(\d+(?:\.\d+)?)\s+shares?\s+of\s+[A-Z][\w&.,'\- ]{1,55}?\s+(?:common\s+stock|common\s+shares)\s+(?:and|plus)\s+\$",
    ):
        er = re.search(er_rx, text, re.I)
        if er:
            val = er.group(1).strip()
            # Reject absurd ratios like share counts (e.g., 1000000 shares) or years (2025)
            try:
                num = float(val)
                if 0.0001 <= num <= 100.0:
                    exchange_ratio = val
                    break
            except ValueError:
                pass
    if exchange_ratio:
        fields["exchange_ratio"] = exchange_ratio

    # 2. Extract cash_per_share ONLY from explicit cash consideration (never implied stock value).
    cash_val = None
    for cp_rx in (
        r"\$\s*(\d[\d,]*(?:\.\d+)?)\s*(?:per\s+share\s+)?in\s+cash\b",
        r"(?:cash\s+consideration|cash\s+merger\s+consideration|cash\s+purchase\s+price)\s+(?:of\s+|equal\s+to\s+)?\$\s*(\d[\d,]*(?:\.\d+)?)\s*(?:per\s+share)?",
        r"(?:all[- ]cash\s+(?:transaction|merger|deal|acquisition|offer)|in\s+cash\s+for\s+each\s+share)[^.]{0,160}?\$\s*(\d[\d,]*(?:\.\d+)?)\s*per\s+share",
        r"(?:for|at)\s+\$\s*(\d[\d,]*(?:\.\d+)?)\s*per\s+share\s+(?:in\s+)?cash\b",
    ):
        for m in re.finditer(cp_rx, text, re.I):
            if _is_non_cash_per_share_ctx(text, m.start(), m.end()):
                continue
            cash_val = m.group(1).replace(",", "")
            break
        if cash_val:
            break
    if cash_val:
        fields["cash_per_share"] = "$" + cash_val

    # 3. Extract holder option_election when cash-or-stock election is explicitly offered.
    if re.search(
        r"\b(?:elect\s+to\s+receive\s+(?:either\s+)?(?:cash|shares|stock)[^.]{0,60}?\bor\b|"
        r"(?:cash|stock)[- ]or[- ](?:cash|stock)\s+election|"
        r"election\s+to\s+receive\s+(?:either\s+)?(?:cash|shares|stock)|"
        r"may\s+elect\s+(?:to\s+receive\s+)?(?:either\s+)?(?:\$|cash|shares))\b",
        text,
        re.I,
    ):
        fields["option_election"] = {"election_type": "stock_or_cash"}

    # 4. Consideration type derived from explicit deal signals (not loose mentions of "stock"/"cash").
    is_all_stock = bool(re.search(r"\ball[- ]stock\s+(?:transaction|merger|deal|acquisition|combination)\b", low))
    is_all_cash = bool(re.search(r"\ball[- ]cash\s+(?:transaction|merger|deal|acquisition|offer)\b", low))
    is_mixed_phrase = bool(re.search(r"\b(?:cash\s+and\s+stock|stock\s+and\s+cash|cash\s+or\s+stock|stock\s+or\s+cash)\b", low))
    if (cash_val and (exchange_ratio or is_mixed_phrase)) or (is_mixed_phrase and not is_all_stock and not is_all_cash):
        fields["consideration_type"] = "mixed"
    elif is_all_stock or (exchange_ratio and not cash_val):
        fields["consideration_type"] = "stock"
    elif is_all_cash or (cash_val and not exchange_ratio):
        fields["consideration_type"] = "cash"

    if re.search(r"tender\s+offer", low):
        fields["transaction_structure"] = "tender_offer"
    elif re.search(r"merger|acquisition|acquire", low):
        fields["transaction_structure"] = "merger"
    if cash_val:
        ccy, basis = ca_pilot._currency_with_basis(str(cash_val))
        if not ccy:
            ccy, basis = ca_pilot._currency_with_basis(text)
        if ccy:
            fields["currency"] = ccy
            fields["currency_basis"] = basis
    elif re.search(r"US\$|\bUSD\b|U\.S\.\s*dollars?|United\s+States\s+dollars?", text, re.I):
        fields["currency"] = "USD"
        fields["currency_basis"] = "explicit"
    fields.setdefault("status", "announced")
    return fields


def extract_spinoff(text: str, parent: str | None = None) -> dict:
    raw = ca_extract.spin_fields(text)
    fields = ca_pilot.normalize_spinoff_fields(raw, parent=parent)
    fields.setdefault("status", "announced")
    if fields.get("completion_date") and not fields.get("distribution_date"):
        fields["distribution_date"] = fields["completion_date"]
    if fields.get("parent") and not fields.get("subsidiary") and fields.get("child_name"):
        fields["subsidiary"] = fields["child_name"]
    return fields


def extract_buyback(text: str) -> dict:
    fields = ca_pilot.normalize_buyback_fields(ca_pilot.extract_buyback(text))
    fields.setdefault("status", "announced")
    return fields


# ---------------------------------------------------------------------------
# Rights / delisting / suspension

def extract_rights(text: str) -> dict:
    fields: dict = {"status": "announced"}
    low = text.lower()
    ratio = re.search(
        r"(one|1)\s+(?:(?:non[- ])?transferable\s+)?(?:subscription\s+)?right\s+(?:for|per)\s+(?:each\s+)?(?:one\s+|1\s+)?(?:common\s+)?share",
        text, re.I)
    if not ratio:
        ratio = re.search(
            r"for\s+each\s+(?:outstanding\s+)?share\s+of\s+(?:the\s+company'?s\s+)?common\s+stock[^.]{0,160}?(one|1)\s+(?:(?:non[- ])?transferable\s+)?(?:subscription\s+)?right",
            text, re.I)
    if ratio:
        fields["subscription_ratio"] = "1 right per 1 common share"
    elif re.search(r"\bpro\s+rata\b", low) and re.search(r"subscription\s+right|rights\s+offering", low):
        fields["subscription_ratio"] = "pro rata"
    for price in re.finditer(r"\$\s*(\d+(?:\.\d+)?)\s*(?:per\s+share|per\s+right)", text, re.I):
        if _is_par_value_match(text, price.start(), price.end()):
            continue
        fields["subscription_price"] = "$" + price.group(1)
        ctx = text[max(0, price.start() - 25):min(len(text), price.end() + 25)]
        ccy, basis = ca_pilot._currency_with_basis(ctx)
        if ccy:
            fields["currency"] = ccy
            fields["currency_basis"] = basis
        break
    record = _date_after(text, r"record\s+date|holders?\s+of\s+record")
    if record:
        fields["record_date"] = record
    start = _date_after(text, r"subscription\s+period\s+(?:will\s+)?(?:begin|commence)|commenc\w*")
    end = _date_after(text, r"subscription\s+period\s+(?:will\s+)?end|expires?")
    if start and end:
        fields["subscription_period"] = f"{start} to {end}"
    fields["transferable"] = not bool(re.search(r"non[- ]transferable", low))
    if not fields["transferable"]:
        fields["transferable"] = False
    return fields


def extract_delisting(text: str) -> dict:
    fields: dict = {"status": "announced"}
    low = text.lower()
    if "common stock" in low:
        fields["security"] = "common stock"
    for exchange in ("NYSE American", "NYSE", "Nasdaq", "ASX", "LSE", "Cboe", "TSX"):
        if exchange.lower() in low:
            fields["exchange"] = exchange
            break
    fields["voluntary"] = "voluntary" in low
    reason = re.search(
        r"(?:because|due to|as a result of|following)\s+([^.]{10,240})", text, re.I)
    if reason:
        fields["reason"] = reason.group(1).strip(" ,.;")
    last = _date_after(text, r"last\s+(?:day\s+of\s+)?trading|last\s+trading\s+date")
    if last:
        fields["last_trading_date"] = last
    eff = _date_after(text, r"delisting\s+(?:will\s+)?(?:become\s+)?effective|effective\s+date")
    if eff:
        fields["effective_date"] = eff
    return fields


def extract_suspension(text: str) -> dict:
    fields: dict = {"status": "suspended"}
    low = text.lower()
    if re.search(r"trading in the securities", low):
        fields["market"] = "US securities markets"
    # SEC orders state a time range, usually "from ... on DATE ... through ... DATE".
    dates = [iso for _s, _e, iso in ca_extract.dates_in(text)]
    period = re.search(r"for the period.{0,180}?from.{0,80}?through", text, re.I)
    if period:
        window = text[period.start():period.start() + 500]
        dates = [iso for _s, _e, iso in ca_extract.dates_in(window)]
    if len(dates) >= 2:
        fields["suspension_start"] = dates[0]
        fields["suspension_end"] = dates[1]
    reason = re.search(r"because\s+of\s+([^.]{10,300})", text, re.I)
    if reason:
        fields["reason"] = reason.group(1).strip(" ,.;")
    fields["security"] = "the issuer's securities"
    return fields


# ---------------------------------------------------------------------------
# Detection

_STRONG_KEYWORDS = {
    "TRADING_SUSPENSION": (r"trading\s+suspension|section\s+12\(k\)|order\s+of\s+suspension",),
    "BUYBACK_OR_TENDER": (r"repurchase|buyback|tender\s+offer",),
    "STOCK_SPLIT_REVERSE": (r"stock\s+split|share\s+split|reverse\s+split",),
    "DEMERGER_OR_SPIN_OFF": (r"spin[- ]?off|demerger|separation|split[- ]off",),
    "RIGHTS_ISSUE": (r"rights\s+(?:offering|issue)|subscription\s+rights",),
    "DELISTING": (r"delist|delisting|Form\s+25",),
    "STOCK_OR_BONUS_DIVIDEND": (r"stock\s+dividend|share\s+dividend|bonus\s+issue|scrip\s+dividend",),
    "RETURN_OF_CAPITAL": (
        r"return\s+of\s+capital|nondividend\s+distributions?|form\s+1099-div|"
        r"tax\s+(?:reporting|treatment|character)\s+(?:information|of)|"
        r"dividend\s+(?:distribution\s+)?tax\s+(?:information|reporting|treatment)",
    ),
    "SPECIAL_CASH_DIVIDEND": (r"special\s+(?:cash\s+)?dividend",),
    "MERGER_AND_ACQUISITION": (r"merger|acquisition|acquire|tender\s+offer",),
    "REGULAR_CASH_DIVIDEND": (r"dividend|distribution",),
}


def extract_for(action_type: str, text: str, ticker: str, anchor: str | None = None) -> dict:
    if action_type in ("REGULAR_CASH_DIVIDEND", "SPECIAL_CASH_DIVIDEND", "RETURN_OF_CAPITAL"):
        detected, fields = _distribution_fields(text)
        # A document can contain several distributions; the caller only takes
        # this extractor's output when the type agrees with the detector.
        if detected != action_type:
            return {}
        return fields
    if action_type == "STOCK_OR_BONUS_DIVIDEND":
        return extract_stock_dividend(text)
    if action_type == "STOCK_SPLIT_REVERSE":
        return extract_split(text, anchor)
    if action_type == "MERGER_AND_ACQUISITION":
        return extract_merger(text, anchor)
    if action_type == "DEMERGER_OR_SPIN_OFF":
        return extract_spinoff(text, parent=ticker)
    if action_type == "BUYBACK_OR_TENDER":
        return extract_buyback(text)
    if action_type == "RIGHTS_ISSUE":
        return extract_rights(text)
    if action_type == "DELISTING":
        return extract_delisting(text)
    if action_type == "TRADING_SUSPENSION":
        return extract_suspension(text)
    return {}


def detect_actions(text: str, ticker: str, anchor: str | None = None) -> list[dict]:
    """Detect candidate actions without a ground-truth action type."""
    low = text.lower()
    out: list[dict] = []
    for action_type, patterns in _STRONG_KEYWORDS.items():
        if action_type == "STOCK_OR_BONUS_DIVIDEND":
            if not _has_stock_dividend_phrase(text):
                continue
        elif not any(re.search(pattern, text, re.I) for pattern in patterns):
            continue
        fields = extract_for(action_type, text, ticker, anchor)
        if fields:
            out.append({"action_type": action_type, "fields": fields})
    # A plain dividend document matches the generic "dividend" keyword, but if
    # a more specific distribution type was detected, avoid duplicating it as
    # REGULAR_CASH_DIVIDEND.  Non-distribution actions (e.g. BUYBACK_OR_TENDER,
    # MERGER_AND_ACQUISITION, STOCK_SPLIT_REVERSE) often co-occur with a regular
    # quarterly cash dividend in the same earnings release or press release and
    # must NEVER suppress REGULAR_CASH_DIVIDEND.
    specific_dist = {item["action_type"] for item in out} & {
        "SPECIAL_CASH_DIVIDEND",
        "RETURN_OF_CAPITAL",
        "STOCK_OR_BONUS_DIVIDEND",
    }
    if "REGULAR_CASH_DIVIDEND" in {item["action_type"] for item in out} and specific_dist:
        # Keep the regular event only when its extractor found an explicit
        # regular/quarterly dividend sentence.
        if not re.search(r"(?:regular\s+)?quarterly\s+(?:cash\s+)?dividend|regular\s+(?:cash\s+)?dividend", low):
            out = [item for item in out if item["action_type"] != "REGULAR_CASH_DIVIDEND"]
    return out
