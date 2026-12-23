"""Deterministic Rights Issue extraction from first-party offering documents.

Many Rights Issue announcements state the subscription price / ratio in prose
that the LLM pass compressed to "pro rata" or copied from the wrong context
(e.g. a preferred-stock preference price or a listing-compliance price).  This
module re-reads the already-captured first-party source text and extracts only
subscription_price / subscription_ratio / currency, with the exact quote used.
It never uses GT and never invents a value: a field is returned only when a
recognised disclosure phrase is present.

Canonical output shapes are designed to normalise against engine scoring:
- price: numeric string, or a canonical formula phrase
  ("20% discount to 30-day or 10-day VWAP", "lesser of $10.00/unit or 10-day VWAP")
- ratio: "1 right per 1 common share", "N rights per 1 common share",
  "0.25 right per 1 share; 1 whole right = 1 share",
  "1 right per 1 share; 0.063 shares per right",
  "1 right per 1 share or participating warrant; 1 right = 0.071193 unit",
  "one basic right plus over-subscription", "pro rata",
  "up to $60 million of units"
- currency: USD with basis explicit / symbol_derived; only used when the field is
  currently empty.
"""
from __future__ import annotations

import html
import re

NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
             "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}


def clean_text(text: str) -> str:
    text = html.unescape(text or "")
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text)


def _quote(text: str, match, pad: int = 80) -> str:
    return text[max(0, match.start() - pad):match.end() + pad][:260]


def _num(raw: str):
    raw = raw.strip().lower()
    if raw.isdigit():
        return int(raw)
    return NUM_WORDS.get(raw)


def extract_rights_fields(text: str) -> tuple[dict, dict, dict, dict]:
    """Return (fields, quotes, field_basis, field_status) for a Rights offering text.

    Only extracted fields are returned.  ``field_status`` may mark
    ``subscription_price`` as NOT_DISCLOSED_AT_ANNOUNCEMENT when the document
    explicitly says the price is to be determined.
    """
    t = clean_text(text)
    out: dict = {}
    quotes: dict = {}
    basis: dict = {}
    status: dict = {}

    # ---- subscription price: formula forms first -------------------------
    m = re.search(
        r"lesser of\s*\(i\)\s*(?:US\$|USD\s?|\$)\s*([\d,.]+)\s*per\s*Unit"
        r".*?\(ii\)\s*(?:the\s+)?volume\s+weighted\s+average\s+price.*?over\s+the\s+(\d+)\s+trading\s+days",
        t, re.I | re.S)
    if m:
        out["subscription_price"] = f"lesser of ${m.group(1)}/unit or {m.group(2)}-day VWAP"
        quotes["subscription_price"] = _quote(t, m)
        basis["subscription_price"] = "explicit"
    if "subscription_price" not in out:
        m = re.search(
            r"lower of\s*\(i\)\s*(\d+)%\s*discount\s+to\s+the\s+(\d+)-day.{0,320}?"
            r"\(ii\)\s*(\d+)%\s*discount\s+to\s+the\s+(\d+)-day",
            t, re.I | re.S)
        if m:
            out["subscription_price"] = f"{m.group(1)}% discount to {m.group(2)}-day or {m.group(4)}-day VWAP"
            quotes["subscription_price"] = _quote(t, m)
            basis["subscription_price"] = "explicit"
    # ---- explicit price phrases ------------------------------------------
    if "subscription_price" not in out:
        patterns = (
            r"(?<!issue\s)(?<!redemption\s)(?<!closing\s)(?:at\s+an?\s+)?(?:subscription\s+)?price\s+of\s+"
            r"(?:US\$|USD\s?|\$)\s*([\d,]+(?:\.\d+)?)\s+per\s+(?:whole\s+)?(?:share|unit)",
            r"subscription\s+price(?:\s+per\s+(?:whole\s+)?(?:share|unit))?\s*(?:is|of|:|=)?\s*"
            r"(?:US\$|USD\s?|\$)\s*([\d,]+(?:\.\d+)?)",
            r"(?:payment|pay)\s+of\s+(?:US\$|USD\s?|\$)\s*([\d,]+(?:\.\d+)?)",
        )
        for pat in patterns:
            for match in re.finditer(pat, t, re.I):
                ctx = t[max(0, match.start() - 45):match.end() + 45].lower()
                if re.search(r"preferred stock|par value|redemption price|preference of|closing price|dividend|franking", ctx):
                    continue
                out["subscription_price"] = match.group(1).replace(",", "")
                quotes["subscription_price"] = _quote(t, match)
                basis["subscription_price"] = "explicit"
                break
            if "subscription_price" in out:
                break
    # ---- price explicitly not yet determined -----------------------------
    if "subscription_price" not in out:
        match = re.search(
            r"(?:to be determined|yet to be determined)\s+(?:subscription\s+)?price"
            r"|price\s+(?:is\s+|has\s+)?(?:yet\s+)?to be determined"
            r"|at a to be determined subscription price", t, re.I)
        if match:
            status["subscription_price"] = "NOT_DISCLOSED_AT_ANNOUNCEMENT"
            quotes["subscription_price"] = _quote(t, match)

    # ---- subscription ratio ---------------------------------------------
    ratio = None
    quote = ""
    if re.search(r"one basic subscription right (?:and|plus) an? over-subscription", t, re.I):
        match = re.search(r"one basic subscription right (?:and|plus) an? over-subscription[^.]{0,50}", t, re.I)
        ratio = "one basic right plus over-subscription"
        quote = _quote(t, match)
    if ratio is None:
        match = re.search(
            r"\b(one|two|three|four|five|six|seven|eight|nine|ten|\d+)\s*\(?(\d*)\)?\s*"
            r"(?:subscription\s+)?rights?\s+(?:can be exercised|are required|are needed)\s+to purchase\s+"
            r"(?:one|1)\s*\(?\d*\)?\s*share", t, re.I)
        if match:
            n = _num(match.group(1))
            if n:
                ratio = f"{n} rights per 1 common share"
                quote = _quote(t, match)
    if ratio is None:
        match = re.search(
            r"(?:\(or\s*([\d.]+)\)|([\d.]+))\s*of\s+an?\s+(?:non-transferable\s+)?(?:subscription\s+)?right\s+for each\s+(?:common\s+)?share",
            t, re.I)
        if match:
            frac = match.group(1) or match.group(2)
            ratio = f"{frac} right per 1 share"
            whole = re.search(r"each whole(?:\s+subscription)?\s+right[^.]{0,140}?purchase\s+(?:one|1)\s+(?:common\s+)?share",
                              t, re.I)
            if whole:
                ratio += "; 1 whole right = 1 share"
            quote = _quote(t, match)
    if ratio is None:
        if re.search(r"one Right for each share of Common Stock and each Participating Warrant", t, re.I):
            match = re.search(r"one Right for each share of Common Stock and each Participating Warrant", t, re.I)
            per_unit = re.search(r"entitles[^.]{0,100}?purchase\s+([\d.]+)\s+of a Unit", t, re.I)
            ratio = "1 right per 1 share or participating warrant"
            if per_unit:
                ratio += f"; 1 right = {per_unit.group(1)} unit"
            quote = _quote(t, match)
        else:
            match = re.search(
                r"one\s+(?:transferable\s+)?(?:subscription\s+)?right\s+(?:for|per)\s+each\s+(?:outstanding\s+)?(?:share|common share)",
                t, re.I)
            if match:
                ratio = "1 right per 1 common share"
                per_right = re.search(
                    r"each\s+(?:whole\s+)?(?:subscription\s+)?right\s+(?:will\s+)?entitl[^.]{0,140}?purchase\s+([\d.]+)\s+shares?",
                    t, re.I)
                if per_right and per_right.group(1) not in ("1", "1.0"):
                    ratio = f"1 right per 1 share; {per_right.group(1)} shares per right"
                quote = _quote(t, match)
    if ratio is None:
        match = re.search(
            r"rights offering of up to\s*(?:US\$|USD\s?|\$)\s*([\d.]+)\s*(million|billion)\s+worth of units",
            t, re.I)
        if match:
            ratio = f"up to ${match.group(1)} {match.group(2)} of units"
            quote = _quote(t, match)
    if ratio is None:
        match = re.search(r"one\s+(?:transferable\s+)?(?:subscription\s+)?right\s+to purchase\s+(?:[\d.]+\s+)?shares", t, re.I)
        if match:
            ratio = "1 right per 1 common share"
            quote = _quote(t, match)
    if ratio is None:
        match = re.search(r"pro\s+rata\s+subscription\s+rights?", t, re.I)
        if match:
            ratio = "pro rata"
            quote = _quote(t, match)
    if (ratio and ratio != "pro rata" and "shares per right" in ratio
            and re.search(
                r"on\s+a\s+pro\s+rata\s+basis[^.;]{0,80}?(?:transferable\s+)?subscription\s+rights?"
                r"|pro\s+rata\s+subscription\s+rights?", t, re.I)):
        # A concrete entitlement ratio (for example "3.885 shares per right")
        # can coexist with a pro-rata distribution.  Preserve both facts so a
        # detailed ratio is not recorded as if the grant were not pro rata.
        # Only detailed ratios are combined; simple ratios keep their canonical
        # form used by the rest of the rights cohort.
        ratio = "pro rata; " + ratio
    if ratio:
        out["subscription_ratio"] = ratio
        quotes["subscription_ratio"] = quote
        basis["subscription_ratio"] = "explicit"

    # ---- currency (only filled when the prediction has none) -------------
    match = re.search(r"\bUS\$|\bUSD\b|U\.S\.\s+dollars?", t, re.I)
    if match:
        out["currency"] = "USD"
        quotes["currency"] = _quote(t, match)
        basis["currency"] = "explicit"
    elif re.search(r"\$\s?\d", t):
        match = re.search(r"\$\s?\d[\d,.]*\s*(?:million|billion)?", t, re.I)
        out["currency"] = "USD"
        quotes["currency"] = _quote(t, match) if match else ""
        basis["currency"] = "symbol_derived"

    return out, quotes, basis, status


def apply_rights_reextract(pred: dict, text: str) -> tuple[dict, list[str]]:
    """Update one RIGHTS_ISSUE prediction from source text; return (pred, changed_fields).

    - Replaces subscription_price / subscription_ratio when the document gives a
      recognised value (the archived LLM values are often wrong or missing).
    - Clears a wrong subscription_price when the document explicitly says TBD.
    - Fills currency only when empty (never overrides an existing currency).
    - Leaves ex_date / issuer_identity and all other fields untouched.
    - Idempotent; records the quote and basis for every changed field.
    """
    if str(pred.get("action_type") or "").upper() != "RIGHTS_ISSUE":
        return pred, []
    ext, quotes, basis, status = extract_rights_fields(text)
    fields = dict(pred.get("fields") or {})
    statuses = dict(pred.get("field_status") or {})
    field_basis = dict(pred.get("field_basis") or {})
    old_quotes = dict(pred.get("quotes") or {})
    changed: list[str] = []

    if "subscription_price" in ext:
        if fields.get("subscription_price") != ext["subscription_price"]:
            fields["subscription_price"] = ext["subscription_price"]
            statuses["subscription_price"] = "PRESENT"
            field_basis["subscription_price"] = basis.get("subscription_price", "explicit")
            old_quotes["subscription_price"] = quotes.get("subscription_price", old_quotes.get("subscription_price", ""))
            changed.append("subscription_price")
    elif status.get("subscription_price") == "NOT_DISCLOSED_AT_ANNOUNCEMENT":
        if fields.get("subscription_price") not in (None, ""):
            fields["subscription_price"] = None
            statuses["subscription_price"] = "NOT_DISCLOSED_AT_ANNOUNCEMENT"
            field_basis.pop("subscription_price", None)
            old_quotes["subscription_price"] = quotes.get("subscription_price", "")
            changed.append("subscription_price->NOT_DISCLOSED")

    if "subscription_ratio" in ext and fields.get("subscription_ratio") != ext["subscription_ratio"]:
        fields["subscription_ratio"] = ext["subscription_ratio"]
        statuses["subscription_ratio"] = "PRESENT"
        field_basis["subscription_ratio"] = basis.get("subscription_ratio", "explicit")
        old_quotes["subscription_ratio"] = quotes.get("subscription_ratio", old_quotes.get("subscription_ratio", ""))
        changed.append("subscription_ratio")

    if not fields.get("currency") and "currency" in ext:
        fields["currency"] = ext["currency"]
        field_basis["currency"] = basis.get("currency", "symbol_derived")
        statuses["currency"] = "DERIVED" if field_basis["currency"] != "explicit" else "PRESENT"
        old_quotes["currency"] = quotes.get("currency", "")
        changed.append("currency")

    if not changed:
        return pred, []
    out = dict(pred)
    out["fields"] = fields
    out["field_status"] = statuses
    out["field_basis"] = field_basis
    out["quotes"] = old_quotes
    out["rights_reextract"] = {
        "version": "rights-source-reextract-v1",
        "fields": changed,
    }
    return out, changed
