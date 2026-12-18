"""Pilot-only canonical helpers for split, buyback/tender and spin-off.

These helpers are additive. Existing event contracts, task profiles and
extractors keep their current behaviour; callers can use these functions when
they need the canonical Type Card field names for the three pilots.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
import re


_MONTHS = ("January|February|March|April|May|June|July|August|September|October|November|December")
_DATE = rf"(?:{_MONTHS})\s+\d{{1,2}},\s+\d{{4}}"
_CURRENCY = {"$": "USD", "US$": "USD", "USD": "USD", "€": "EUR", "£": "GBP"}


def _date(text: str) -> str | None:
    match = re.search(_DATE, text)
    if not match:
        return None
    try:
        return datetime.strptime(match.group(0), "%B %d, %Y").date().isoformat()
    except ValueError:
        return None


def normalize_split_fields(fields: dict) -> dict:
    """Map legacy split output to the Type Card names without overwriting
    values that are already canonical."""
    out = dict(fields or {})
    ratio = out.get("split_ratio") or out.get("new_per_old")
    if isinstance(ratio, dict) and "new" in ratio and "old" in ratio:
        out["split_ratio"] = {"new": int(ratio["new"]), "old": int(ratio["old"])}
        out.setdefault("split_ratio_direction", f'{int(ratio["new"])}-for-{int(ratio["old"])}')
    component = str(out.get("direction") or out.get("component") or "").lower()
    if component:
        out["direction"] = "reverse" if "reverse" in component else "forward"
    if "market_effective_date" not in out and out.get("market_date"):
        out["market_effective_date"] = out["market_date"]
    return out


def normalize_spinoff_fields(fields: dict, *, parent: str | None = None) -> dict:
    """Map legacy spin-off output to the Type Card names.

    Missing identity or ratio fields are never invented; only aliases are
    normalised.
    """
    out = dict(fields or {})
    if parent and not out.get("parent"):
        out["parent"] = parent
    if not out.get("subsidiary") and out.get("child_name"):
        out["subsidiary"] = out["child_name"]
    if not out.get("distribution_ratio") and out.get("child_per_parent"):
        ratio = out["child_per_parent"]
        if isinstance(ratio, dict):
            out["distribution_ratio"] = ratio
            out.setdefault("distribution_ratio_basis", "child_per_parent")
    return out


def _money(number: str, scale: str | None) -> str | None:
    try:
        value = Decimal(number.replace(",", ""))
    except InvalidOperation:
        return None
    factor = {"billion": 1_000_000_000, "million": 1_000_000,
              "thousand": 1_000}.get((scale or "").lower(), 1)
    return str(value * factor)


def _currency_with_basis(text: str) -> tuple[str | None, str | None]:
    """Infer currency code + evidence basis without blind USD defaulting.

    Returns (code, basis) where basis is 'explicit' (ISO code, US$/C$, 'U.S. dollars')
    or 'symbol_derived' (currency symbol directly adjacent to a numeric amount),
    or (None, None) when no currency evidence is present.
    """
    if not text:
        return None, None
    if re.search(r"US\$|\bUSD\b|U\.S\.\s*dollars?|United\s+States\s+dollars?", text, re.I):
        return "USD", "explicit"
    if re.search(r"C\$|CAD\$|\bCAD\b|Canadian\s+dollars?", text, re.I):
        return "CAD", "explicit"
    if re.search(r"\bEUR\b|\beuros?\b", text, re.I):
        return "EUR", "explicit"
    if re.search(r"\bGBP\b|pounds?\s+sterling", text, re.I):
        return "GBP", "explicit"
    if re.search(r"\$\s*\d", text):
        return "USD", "symbol_derived"
    if re.search(r"€\s*\d", text):
        return "EUR", "symbol_derived"
    if re.search(r"£\s*\d", text):
        return "GBP", "symbol_derived"
    return None, None


def _currency(text: str) -> str | None:
    code, _basis = _currency_with_basis(text)
    return code


def _stage(text: str) -> str | None:
    low = text.lower()
    if re.search(r"\b(?:completed|completion of|closed)\b.{0,80}\b(?:repurchase|buyback|tender)",
                 low):
        return "completion"
    if re.search(r"\b(?:repurchased|repurchases of|purchased)\b.{0,80}\b(?:shares|common stock)",
                 low):
        return "execution"
    if "tender offer" in low:
        return "tender"
    if re.search(r"\b(?:authorized|authorised|authorization|authorisation)\b.{0,100}\b(?:repurchase|buyback)",
                 low):
        return "authorization"
    if re.search(r"\b(?:share )?repurchase program\b|\bbuyback program\b", low):
        return "program"
    return None


def _method(text: str) -> str | None:
    low = text.lower()
    if "tender offer" in low:
        return "tender"
    if "accelerated share repurchase" in low or re.search(r"\basr\b", low):
        return "asr"
    if "open market" in low:
        return "open_market"
    return None


def extract_buyback(text: str) -> dict:
    """Extract the canonical buyback/tender core fields from a release text."""
    fields: dict = {}
    if stage := _stage(text):
        fields["event_stage"] = stage
    if method := _method(text):
        fields["buyback_method"] = method

    # Authorization amount: require a repurchase/buyback/authorization context
    # near the dollar amount so ordinary share prices are not picked up.
    amount = re.search(
        r"(?:repurchase|buyback|repurchases?|authorization|authorised|authorized)"
        r".{0,180}?\$\s*([\d,]+(?:\.\d+)?)\s*(billion|million|thousand)?",
        text, re.I | re.S)
    if amount:
        value = _money(amount.group(1), amount.group(2))
        if value:
            fields["authorization_amount"] = value
            ccy, basis = _currency_with_basis(amount.group(0))
            if ccy:
                fields["currency"] = ccy
                fields["currency_basis"] = basis

    price = re.search(
        r"\$\s*(\d+(?:\.\d+)?)\s*(?:to|through|and|-|–)\s*\$\s*(\d+(?:\.\d+)?)"
        r"\s*(?:per share)?", text, re.I)
    if price:
        fields["price_range"] = {"min": price.group(1), "max": price.group(2)}
        ccy, basis = _currency_with_basis(price.group(0))
        if ccy and (not fields.get("currency") or basis == "explicit"):
            fields["currency"] = ccy
            fields["currency_basis"] = basis

    # Single per-share buyback/tender price (average execution price or fixed tender price).
    for bp_rx in (
        r"(?:weighted[- ])?average\s+(?:purchase\s+|repurchase\s+)?price(?:\s+per\s+share)?\s+of\s+\$\s*(\d[\d,]*(?:\.\d+)?)",
        r"(?:repurchased|repurchases?|bought\s+back)[^.]{0,180}?\bat\s+(?:an?\s+(?:weighted[- ])?average\s+(?:purchase\s+)?price(?:\s+per\s+share)?\s+of\s+)?\$\s*(\d[\d,]*(?:\.\d+)?)\s*(?:per\s+share)?",
        r"(?:tender\s+offer|self[- ]tender)[^.]{0,140}?(?:purchase\s+price|price|at)\s+(?:of\s+)?\$\s*(\d[\d,]*(?:\.\d+)?)\s*per\s+share",
    ):
        bp = re.search(bp_rx, text, re.I)
        if bp:
            ctx = text[max(0, bp.start() - 40):min(len(text), bp.end() + 40)]
            if re.search(r"\bpar\s+value\b", ctx, re.I):
                continue
            num = bp.group(1).replace(",", "")
            fields["buyback_price"] = f"${num} per share"
            ccy, basis = _currency_with_basis(bp.group(0))
            if ccy and not fields.get("currency"):
                fields["currency"] = ccy
                fields["currency_basis"] = basis
            break

    # Buyback ratio (% of outstanding shares authorized or repurchased).
    # Require explicit buyback/repurchase/tender context AND outstanding/issued share wording,
    # and reject equity incentive plan / voting-power / beneficial-ownership percentages.
    _NON_BUYBACK_RATIO_CTX = re.compile(
        r"\b(?:reserved\s+for\s+issuance|under\s+the\s+plan|equity\s+(?:incentive\s+)?plan|"
        r"incentive\s+plan|stock\s+option|award|granted|beneficial\s+owner|voting\s+power|"
        r"rights\s+plan|poison\s+pill|aggregate\s+grant|employee\s+stock\s+purchase)\b",
        re.I,
    )
    for br_rx in (
        r"(?:repurchase|buyback|repurchased|buy\s+back|tender\s+offer|retire)(?:(?!\.\s+[A-Z]).){0,180}?"
        r"(\b(?:approximately\s+|about\s+|up\s+to\s+|roughly\s+)?\d+(?:\.\d+)?\s*%)\s+of\s+"
        r"(?:the\s+)?(?:company'?s\s+|its\s+)?(?:then[- ])?(?:outstanding|issued(?:\s+and\s+outstanding)?)\s+"
        r"(?:Class\s+[A-Z]\s+)?(?:common\s+)?(?:shares|stock)",
        r"(?:repurchase|buyback|repurchased|buy\s+back|tender\s+offer|retire)(?:(?!\.\s+[A-Z]).){0,180}?"
        r"(\b(?:approximately\s+|about\s+|up\s+to\s+|roughly\s+)?\d+(?:\.\d+)?\s*%)\s+of\s+"
        r"(?:shares\s+outstanding|(?:the\s+)?(?:company'?s\s+|its\s+)?outstanding\s+(?:common\s+)?(?:shares|stock))",
    ):
        br = re.search(br_rx, text, re.I)
        if br:
            ctx = text[max(0, br.start() - 60):min(len(text), br.end() + 80)]
            if _NON_BUYBACK_RATIO_CTX.search(ctx):
                continue
            fields["buyback_ratio"] = re.sub(r"\s+", " ", br.group(1)).strip()
            break

    expiration = re.search(r"(?:expires?|expiration date|expiring)\s*(?:on\s+)?(" + _DATE + ")",
                           text, re.I)
    if expiration:
        if day := _date(expiration.group(1)):
            fields["expiration_date"] = day

    shares = re.search(
        r"up to\s+([\d,]+(?:\.\d+)?)\s*(million|billion)?\s+shares", text, re.I)
    if shares:
        fields["shares_authorized"] = _money(shares.group(1), shares.group(2))

    if re.search(r"\bno expiration date\b|\bwithout an expiration date\b", text, re.I):
        fields["program_term"] = "no_expiration"
    elif term := re.search(r"(?:over|within|during)\s+(?:the next\s+)?(\d+)\s+years?", text, re.I):
        fields["program_term"] = f"{term.group(1)} years"

    return fields


def normalize_buyback_fields(fields: dict) -> dict:
    """Normalize aliases produced by legacy or model extraction."""
    out = dict(fields or {})
    if not out.get("buyback_method") and out.get("method"):
        out["buyback_method"] = out["method"]
    if out.get("price_range") and isinstance(out["price_range"], str):
        match = re.search(r"\$?\s*(\d+(?:\.\d+)?)\s*(?:to|-)\s*\$?\s*(\d+(?:\.\d+)?)",
                          out["price_range"], re.I)
        if match:
            out["price_range"] = {"min": match.group(1), "max": match.group(2)}
    return out
