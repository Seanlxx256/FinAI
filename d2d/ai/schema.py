"""Strict output schema plus the grounding gate that makes a quote mean something.

A verbatim quote proves the characters exist. It does not prove the field is
right. So every field is checked three ways:

1. shape   - known keys only, enums closed, absent evidence is null;
2. location- chunk_id must be one we actually sent. The quote must match exactly
             once if no span was supplied, or match at the supplied span;
3. support - the value must be derivable from its own quote: an amount's digits
             must appear in it, a date must parse out of it.

Anything else is rejected with a named reason. Values and quotes are never
repaired or coerced.
"""

from __future__ import annotations

import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from ..textutil import parse_date, date_window
from ..extract import PAY_RX, PAY_RX2, RECORD_RX, RECORD_RX2, EX_RX, PREPOSED_DIVIDEND_AMOUNT_RX
from . import SCHEMA_VERSION

TOP_KEYS = {"schema_version", "events"}
EVENT_KEYS = {"security_reference", "event_component", "declaration_status",
              "amount_raw", "currency_raw", "per_share_unit", "gross_or_net",
              "date_roles", "ambiguities", "doc_id"}
REQUIRED_EVENT_KEYS = EVENT_KEYS - {"currency_raw"}
DATE_ROLES = {"ex_date", "record_date", "pay_date", "declaration_date"}
COMPONENTS = {"regular", "special", "supplemental", "unknown"}
DECL_STATUS = {"declared", "proposed", "approved", "announced", "unknown"}
GROSS_NET = {"gross", "net", "unknown"}
FIELD_KEYS = {"value", "quote", "chunk_id", "span"}

_NUM_RX = re.compile(r"\d[\d,]*(?:\.\d+)?")


class SchemaError(Exception):
    pass


def _norm_number(s: str) -> Decimal | None:
    try:
        return Decimal(str(s).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None


def _normalized_span(text: str, quote: str):
    """Locate a quote despite formatting, never despite meaning.

    Whitespace runs, HTML entities and unicode compatibility forms are normalised
    on BOTH sides before comparing. A reworded or fabricated quote still fails,
    so this tolerance cannot wash a hallucination through the gate.
    """
    import html as _html
    import unicodedata

    chars, index, prev_space = [], [], True
    for position, ch in enumerate(text):
        normalised = unicodedata.normalize("NFKC", ch)
        if normalised.isspace():
            if prev_space:
                continue
            chars.append(" ")
            index.append(position)
            prev_space = True
        else:
            chars.append(normalised)
            index.append(position)
            prev_space = False
    normalised_text = "".join(chars)

    qchars, qprev_space = [], True
    for ch in _html.unescape(quote):
        normalised = unicodedata.normalize("NFKC", ch)
        if normalised.isspace():
            if qprev_space:
                continue
            qchars.append(" ")
            qprev_space = True
        else:
            qchars.append(normalised)
            qprev_space = False
    normalised_quote = "".join(qchars).strip()
    if not normalised_quote:
        return None
    position = normalised_text.find(normalised_quote)
    if position < 0 or normalised_text.find(normalised_quote, position + 1) >= 0:
        return None
    return (index[position], index[position + len(normalised_quote) - 1] + 1)


def _check_field(name: str, obj, chunks: dict[str, dict], errors: list[str]) -> dict | None:
    if obj is None:
        return None
    if not isinstance(obj, dict):
        errors.append(f"{name}: not an object")
        return None
    extra = set(obj) - FIELD_KEYS
    if extra:
        errors.append(f"{name}: unknown keys {sorted(extra)}")
    missing = (FIELD_KEYS - {"span"}) - set(obj)
    if missing:
        errors.append(f"{name}: missing keys {sorted(missing)}")
        return None
    cid = obj["chunk_id"]
    if not isinstance(cid, str) or cid not in chunks:
        errors.append(f"{name}: chunk_id {cid!r} was never sent to the model")
        return None
    ch = chunks[cid]
    quote = obj["quote"]
    if not isinstance(obj["value"], str) or not isinstance(quote, str):
        errors.append(f"{name}: value and quote must be strings")
        return None
    if not quote.strip():
        errors.append(f"{name}: empty quote")
        return None
    if "span" in obj:
        span = obj["span"]
    else:
        start = ch["text"].find(quote)
        if start >= 0 and ch["text"].find(quote, start + 1) >= 0:
            errors.append(f"{name}: quote occurs more than once in the named chunk")
            return None
        if start < 0:
            fixed = _normalized_span(ch["text"], quote)
            if fixed is None:
                errors.append(f"{name}: quote does not appear in the named chunk")
                return None
            span = [fixed[0], fixed[1]]
        else:
            span = [start, start + len(quote)]
    if (not isinstance(span, (list, tuple)) or len(span) != 2
            or not all(type(x) is int for x in span)):
        errors.append(f"{name}: span must be two integers")
        return None
    a, b = span
    if not (0 <= a < b <= len(ch["text"])):
        errors.append(f"{name}: span {span} outside chunk of length {len(ch['text'])}")
        return None
    if quote != ch["text"][a:b]:
        fixed = _normalized_span(ch["text"], quote)
        if fixed is None:
            errors.append(f"{name}: quote does not match the document characters at {span}")
            return None
        a, b = fixed
    return {"value": obj["value"], "quote": quote, "chunk_id": cid,
            "span": [ch["start"] + a, ch["start"] + b]}


def _check_amount(obj, chunks, errors) -> dict | None:
    f = _check_field("amount_raw", obj, chunks, errors)
    if f is None:
        return None
    dec = _norm_number(f["value"])
    if dec is None or not dec.is_finite() or dec <= 0:
        errors.append("amount_raw: value is not a positive decimal")
        return None
    quoted = {_norm_number(m.group(0)) for m in _NUM_RX.finditer(f["quote"])}
    if dec not in quoted:
        errors.append("amount_raw: value does not appear in its own quote (rewritten number)")
        return None
    per_share = re.finditer(r"(?<![\d.,])(\d[\d,]*(?:\.\d+)?)\s*per\s+(?:(?:common|ordinary)\s+)?share\b", f["quote"], re.I)
    rates = {_norm_number(m.group(1)) for m in per_share}
    rates.update(_norm_number(m["amt"]) for m in PREPOSED_DIVIDEND_AMOUNT_RX.finditer(f["quote"]))
    if dec not in rates:
        errors.append("amount_raw: amount is not explicitly per share in its own quote")
        return None
    f["decimal"] = dec
    return f


def _check_date(role: str, obj, chunks, errors) -> dict | None:
    f = _check_field(f"date_roles.{role}", obj, chunks, errors)
    if f is None:
        return None
    try:
        d = date.fromisoformat(str(f["value"]))
    except ValueError:
        errors.append(f"date_roles.{role}: value is not an ISO date")
        return None
    found = {x[0] for x in date_window(f["quote"])}
    if d not in found:
        errors.append(f"date_roles.{role}: date does not parse out of its own quote")
        return None
    patterns = {"pay_date": (PAY_RX, PAY_RX2), "record_date": (RECORD_RX, RECORD_RX2),
                "ex_date": (EX_RX,)}
    if role in patterns and not any(parse_date(m.group("d")) == d
                                   for rx in patterns[role] for m in rx.finditer(f["quote"])):
        errors.append(f"date_roles.{role}: quote does not support this date role")
        return None
    if role == "declaration_date" and not re.search(r"\b(?:declared|declaration|announced)\b", f["quote"], re.I):
        errors.append("declaration_date: missing declaration context")
        return None
    f["date"] = d
    return f


def _validate(payload, chunks: dict[str, dict], *, expected_doc_id: str = "") -> dict:
    """Returns {ok, errors, events}. Never raises on model output."""
    errors: list[str] = []
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError as exc:
            return {"ok": False, "errors": [f"invalid_json: {exc.msg}"], "events": []}
    if not isinstance(payload, dict):
        return {"ok": False, "errors": ["output is not a JSON object"], "events": []}
    extra = set(payload) - TOP_KEYS
    if extra:
        errors.append(f"unknown top-level keys {sorted(extra)}")
    if payload.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version must be {SCHEMA_VERSION!r}")
    raw_events = payload.get("events")
    if not isinstance(raw_events, list):
        errors.append("events must be a list")
        return {"ok": False, "errors": errors, "events": []}

    events = []
    for i, ev in enumerate(raw_events):
        pre = len(errors)
        if not isinstance(ev, dict):
            errors.append(f"events[{i}]: not an object")
            continue
        unknown = set(ev) - EVENT_KEYS
        if unknown:
            errors.append(f"events[{i}]: unknown keys {sorted(unknown)}")
        absent = REQUIRED_EVENT_KEYS - set(ev)
        if absent:
            errors.append(f"events[{i}]: missing keys {sorted(absent)}")
            continue
        if expected_doc_id and ev["doc_id"] != expected_doc_id:
            errors.append(f"events[{i}]: doc_id does not match the document sent")
        if not isinstance(ev["doc_id"], str):
            errors.append(f"events[{i}]: doc_id must be a string")
        if not isinstance(ev["event_component"], str) or ev["event_component"] not in COMPONENTS:
            errors.append(f"events[{i}]: event_component not in {sorted(COMPONENTS)}")
        if not isinstance(ev["declaration_status"], str) or ev["declaration_status"] not in DECL_STATUS:
            errors.append(f"events[{i}]: declaration_status not in {sorted(DECL_STATUS)}")
        if not isinstance(ev["gross_or_net"], str) or ev["gross_or_net"] not in GROSS_NET:
            errors.append(f"events[{i}]: gross_or_net not in {sorted(GROSS_NET)}")
        if not isinstance(ev["ambiguities"], list) or not all(isinstance(a, str) for a in ev["ambiguities"]):
            errors.append(f"events[{i}]: ambiguities must be a list of strings")
        roles = ev["date_roles"]
        if not isinstance(roles, dict) or set(roles) - DATE_ROLES:
            errors.append(f"events[{i}]: date_roles keys must be a subset of {sorted(DATE_ROLES)}")
            roles = {}
        amount = _check_amount(ev["amount_raw"], chunks, errors)
        currency = _check_field("currency_raw", ev.get("currency_raw"), chunks, errors)
        unit = _check_field("per_share_unit", ev["per_share_unit"], chunks, errors)
        sec = _check_field("security_reference", ev["security_reference"], chunks, errors)
        if currency:
            tokens = {"USD": r"\bUSD\b|\bUS\$|\bU\.S\.\s*dollars?\b",
                      "CAD": r"\bCAD\b|\bC(?:A)?\$|\bCanadian dollars?\b",
                      "EUR": r"\bEUR\b|€|\beuros?\b",
                      "GBP": r"\bGBP\b|£|\bpounds? sterling\b"}
            code = currency["value"].upper()
            if code not in tokens or not re.search(tokens[code], currency["quote"], re.I):
                errors.append("currency_raw: quote does not explicitly support this currency")
        if unit and (not re.fullmatch(r"per\s+(?:(?:common|ordinary)\s+)?share", unit["value"], re.I)
                     or not re.search(r"\bper\s+(?:(?:common|ordinary)\s+)?share\b", unit["quote"], re.I)):
            errors.append("per_share_unit: unsupported unit")
        if sec and (not sec["value"].strip() or sec["value"].casefold() not in sec["quote"].casefold()):
            errors.append("security_reference: value does not appear in quote")
        dates = {}
        for role in DATE_ROLES:
            if role in roles:
                d = _check_date(role, roles[role], chunks, errors)
                if d:
                    dates[role] = d
        if len(errors) > pre:
            continue
        events.append({"doc_id": ev["doc_id"], "event_component": ev["event_component"],
                       "declaration_status": ev["declaration_status"],
                       "gross_or_net": ev["gross_or_net"],
                       "ambiguities": list(ev["ambiguities"]),
                       "amount_raw": amount, "currency_raw": currency,
                       "per_share_unit": unit, "security_reference": sec,
                       "date_roles": dates})
    return {"ok": not errors, "errors": errors, "events": events}


def validate(payload, chunks: dict[str, dict], *, expected_doc_id: str = "") -> dict:
    """Untrusted model output never escapes as a parsing exception."""
    try:
        return _validate(payload, chunks, expected_doc_id=expected_doc_id)
    except (TypeError, ValueError, KeyError, ArithmeticError, RecursionError):
        return {"ok": False, "errors": ["invalid_output: unsupported nested value or structure"], "events": []}
