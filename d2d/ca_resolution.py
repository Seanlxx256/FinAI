"""Generalized CA passage slicing, grounded semantic check, and cross-document resolution.

Replicates d2d/research_resolution.py's exact zero-hallucination design across all
11 corporate-action families:
1. Keyword-scored Top-3 passage slicing ([-450, +480] chars, never raw full docs).
2. Compact LLM semantic check (kind + verbatim quote + per-field phrase).
3. Deterministic grounding veto (exact span check + field-kind parser verification
   + date-ordering check).
4. Cross-document corroboration, conflict detection, and Dividend-compatible
   versioned case states / human-hold queue via research_resolution.publish_research_states.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import json
import re
import time

from .ai.usage import scope
from .batch_audit import digest
from . import ca_pilot
from .ca_engine_spec import ENGINE_REQUIRED_FIELDS
from .ca_profiles import (
    CAProfile,
    applicable_required_fields,
    extract_profile_fields,
    field_aliases_for,
    get_profile,
    missing_required_fields,
    required_fields_complete,
)
from .research_resolution import (
    pinned_text,
    publish_research_states,
    review_work,
    term_equal,
    valid_span,
)
from .sources import ca_extract
from .textutil import date_window, parse_date


def ca_passages(text: str, profile: CAProfile, candidate: dict | None = None) -> list[tuple[int, str]]:
    """Select up to 3 non-overlapping keyword-scored passages (~930 chars each)."""
    if not text or not text.strip():
        return []
    candidate = candidate or {}
    spans = []
    target_fields = set(profile.runtime_required_fields()) | set(profile.core_fields)
    for req in profile.runtime_required_fields():
        target_fields.update(field_aliases_for(profile, req))
    for item in candidate.get("field_suggestions") or []:
        if item.get("field") in target_fields and valid_span(text, item.get("quote"), item.get("span")):
            spans.append(tuple(item["span"]))
    if not spans:
        matches = list(profile.passage_anchor_rx().finditer(text))
        scored = []
        for match in matches:
            window = text[max(0, match.start() - 260):min(len(text), match.end() + 420)]
            score = 1
            for pattern, weight in profile.passage_boosters:
                if re.search(pattern, window, re.I):
                    score += weight
            if date_window(window):
                score += 2
            scored.append((score, match.start(), match.end()))
        chosen = []
        chosen_spans = []
        for _score, start, end in sorted(scored, key=lambda x: (-x[0], x[1])):
            lo, hi = max(0, start - 450), min(len(text), start + 480)
            if any(not (hi <= a or lo >= b) for a, b in chosen):
                continue
            chosen.append((lo, hi))
            chosen_spans.append((start, end))
            if len(chosen) >= 3:
                break
        spans = chosen_spans or [(m.start(), m.end()) for m in matches[:6]]
    if not spans:
        return [(0, text[:1400])]
    blocks = []
    for lo, hi in sorted(spans):
        lo, hi = max(0, lo - 450), min(len(text), hi + 480)
        if blocks and lo < blocks[-1][1]:
            blocks[-1] = (blocks[-1][0], min(max(hi, blocks[-1][1]), blocks[-1][0] + 1400))
        else:
            blocks.append((lo, hi))
    return [(a, text[a:b]) for a, b in blocks[:3]]


def _extract_json_object(text: str) -> dict | None:
    text = (text or "").strip()
    if not text:
        return None
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except ValueError:
        pass
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return None
    try:
        obj = json.loads(match.group(0))
        return obj if isinstance(obj, dict) else None
    except ValueError:
        return None


def _parse_money_or_decimal(val: str) -> Decimal | None:
    cleaned = re.sub(r"^(?:US\$|USD|C\$|CAD|\$)\s*", "", str(val).strip(), flags=re.I)
    cleaned = cleaned.replace(",", "")
    mult = Decimal(1)
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(billion|million|thousand)?", cleaned, re.I)
    if not m:
        return None
    num = Decimal(m.group(1))
    unit = (m.group(2) or "").lower()
    if unit == "billion":
        mult = Decimal("1000000000")
    elif unit == "million":
        mult = Decimal("1000000")
    elif unit == "thousand":
        mult = Decimal("1000")
    return num * mult


def _verify_field_value(kind: str, value: object, phrase: str) -> tuple[bool, object, str]:
    """Deterministic grounding check for one field value against its verbatim phrase."""
    if value is None or str(value).strip() == "":
        return False, None, "empty_value"
    raw_val = str(value).strip()
    if kind == "date":
        dates = [iso for _s, _e, iso in ca_extract.dates_in(phrase)]
        if not dates:
            parsed = parse_date(phrase)
            if parsed:
                dates = [parsed.isoformat()]
        unique_dates = list(dict.fromkeys(dates))
        if len(unique_dates) != 1:
            return False, None, "quote_must_contain_one_date"
        iso = unique_dates[0]
        parsed_val = parse_date(raw_val)
        norm_val = parsed_val.isoformat() if parsed_val else raw_val
        if norm_val != iso:
            return False, None, "date_mismatch_with_phrase"
        return True, iso, ""
    if kind == "decimal":
        target = _parse_money_or_decimal(raw_val)
        if target is None:
            return False, None, "invalid_decimal"
        nums = []
        for m in re.finditer(r"(?:US\$|USD|C\$|CAD|\$)?\s*(\d[\d,]*(?:\.\d+)?)\s*(billion|million|thousand)?", phrase, re.I):
            cand = _parse_money_or_decimal(m.group(0))
            if cand is not None:
                nums.append(cand)
        if not nums:
            return False, None, "no_number_in_phrase"
        if not any(n == target for n in nums):
            return False, None, "decimal_mismatch_with_phrase"
        return True, format(target.normalize(), "f") if target == target.to_integral() else str(target), ""
    if kind == "currency":
        code = raw_val.upper()
        if code == "USD" and (
            re.search(r"\$\s*\d", phrase)
            or re.search(r"\b(?:USD|U\.S\.\s*dollars?|United\s+States\s+dollars?|US\$)\b", phrase, re.I)
        ):
            return True, "USD", ""
        if code == "CAD" and (
            re.search(r"C\$\s*\d", phrase, re.I)
            or re.search(r"\b(?:CAD|C\$|Canadian\s+dollars?)\b", phrase, re.I)
        ):
            return True, "CAD", ""
        if re.search(rf"\b{re.escape(code)}\b", phrase, re.I):
            return True, code, ""
        return False, None, "currency_not_in_phrase"
    if kind == "ratio":
        # Require at least one numeric digit (or explicit 'pro rata' for rights issues)
        # so prose like 'all-stock transaction' or 'common stock' is rejected deterministically.
        digits_val = re.findall(r"\d+(?:\.\d+)?", raw_val)
        if not digits_val and raw_val.lower() != "pro rata":
            return False, None, "ratio_requires_numeric_value"
        digits_phrase = re.findall(r"\d+(?:\.\d+)?", phrase)
        word_map = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
                    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
                    "fifteen": "15", "twenty": "20", "fifty": "50", "hundred": "100"}
        low_phrase = phrase.lower()
        for word, digit in word_map.items():
            if re.search(rf"\b{word}\b", low_phrase):
                digits_phrase.append(digit)
        # Support "N additional share(s) for each/every M share(s)" => (N+M):M
        add_m = re.search(
            r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+additional\s+shares?"
            r".{0,45}?\b(?:for\s+(?:each|every))\s+(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+shares?\b",
            low_phrase,
        )
        if add_m:
            n_add = int(word_map.get(add_m.group(1), add_m.group(1)))
            m_old = int(word_map.get(add_m.group(2), add_m.group(2)))
            digits_phrase.extend([str(n_add + m_old), str(m_old)])
        if digits_val and not all(d in digits_phrase for d in digits_val):
            return False, None, "ratio_digits_not_in_phrase"
        return True, raw_val, ""
    if kind == "ticker":
        sym = raw_val.upper()
        if not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,9}", sym):
            return False, None, "invalid_ticker_format"
        if not re.search(rf"\b{re.escape(sym)}\b", phrase):
            return False, None, "ticker_not_in_phrase"
        return True, sym, ""
    if kind == "bool":
        if isinstance(value, bool):
            bval = value
        elif raw_val.lower() in ("true", "yes", "1"):
            bval = True
        elif raw_val.lower() in ("false", "no", "0"):
            bval = False
        else:
            return False, None, "invalid_boolean"
        return True, bval, ""
    # enum / text / price_range / period: verbatim phrase check already enforces grounding.
    return True, raw_val, ""


def ca_verify_terms(quote: str, lo: int, proposals: dict, profile: CAProfile,
                    *, field_rejections: dict | None = None) -> tuple[dict, list[str]]:
    """Verify every model-proposed term against the verbatim quote with exact spans."""
    reject = field_rejections if field_rejections is not None else {}
    allowed = set(profile.context_term_keys()) | set(profile.field_kinds)
    if not isinstance(proposals, dict):
        return {}, ["invalid_terms_shape"]
    terms: dict[str, dict] = {}
    for name, raw in proposals.items():
        if name not in allowed:
            reject[name] = ["unsupported_field"]
            continue
        if raw in (None, "", []):
            continue
        if isinstance(raw, list) and len(raw) == 2 and isinstance(raw[1], str) and raw[1].strip():
            val, phrase = raw[0], raw[1].strip()
        elif isinstance(raw, (str, int, float, bool)):
            val = raw
            needle = str(raw).strip()
            if needle and quote.count(needle) == 1:
                phrase = needle
            else:
                reject[name] = ["missing_supporting_phrase"]
                continue
        else:
            reject[name] = ["invalid_field_shape"]
            continue
        if quote.count(phrase) != 1:
            reject[name] = ["quote_not_unique_in_passage" if phrase in quote else "quote_missing_from_passage"]
            continue
        kind = profile.field_kinds.get(name, "text")
        if name in ("cash_term", "subscription_price", "buyback_price", "amount_per_share", "distribution_amount") and re.search(r"\bpar\s+value\b", phrase, re.I):
            reject[name] = ["par_value_not_consideration"]
            continue
        if name == "cash_term" and not re.search(r"\bin\s+cash\b|\bcash\s+consideration\b|\ball[- ]cash\b", phrase, re.I):
            if re.search(
                r"\b(?:implied|implies|valued?\s+at|valuing|liquidation\s+preference|closing\s+(?:stock\s+)?price|"
                r"book\s+value|in\s+(?:shares|common\s+stock|stock)|vwap|collar)\b",
                phrase,
                re.I,
            ):
                reject[name] = ["implied_stock_value_not_cash_term"]
                continue
        ok, norm_val, err = _verify_field_value(kind, val, phrase)
        if not ok:
            reject[name] = [err]
            continue
        pos = quote.index(phrase)
        terms[name] = {
            "value": norm_val,
            "quote": phrase,
            "span": [lo + pos, lo + pos + len(phrase)],
            "alignment": "model_field_quote",
        }
    for earlier, later in profile.date_order_pairs:
        if earlier in terms and later in terms:
            if str(terms[later]["value"]) < str(terms[earlier]["value"]):
                reject[earlier] = [f"date_order:{later}_precedes_{earlier}"]
                reject[later] = [f"date_order:{later}_precedes_{earlier}"]
                terms.pop(earlier, None)
                terms.pop(later, None)
    return terms, sorted(f"{k}:{v[0]}" for k, v in reject.items())


def ca_semantic_check(model, ticker: str, case_id: str, candidate: dict,
                      text: str, profile: CAProfile) -> dict:
    """Dividend-style local passage semantic check + deterministic grounding veto."""
    blocks = ca_passages(text, profile, candidate)
    if not blocks or not model:
        return {"status": "unavailable", "reason": "no_context" if not blocks else "no_model"}
    system = profile.context_system()
    user = json.dumps({
        "ticker": ticker,
        "action_type": profile.action_type,
        "publication": candidate.get("publication_date"),
        "passages": [[i, snippet] for i, (_, snippet) in enumerate(blocks, 1)],
    }, ensure_ascii=False)
    with scope(task="ca-context-review", task_id=case_id, tickers=[ticker],
               document_id=candidate.get("sha256") or "", operation=f"inspect_{profile.profile_key}_context"):
        response = model.complete(system=system, user=user, max_output_tokens=400, timeout=45)
    receipt = {
        "usage_event_id": response.usage_event_id,
        "called": not (response.skipped or response.cached),
        "cached": response.cached,
        "model_id": response.model_id,
        "prompt_sha256": digest([system, user]),
        "input_tokens": response.input_tokens if response.usage_known else None,
        "output_tokens": response.output_tokens if response.usage_known else None,
    }
    if not response.ok or response.finish_reason != "stop":
        return {**receipt, "status": "unavailable", "reason": response.error_kind or "incomplete_response"}
    payload = _extract_json_object(response.text)
    if not isinstance(payload, dict):
        return {**receipt, "status": "unusable", "reason": "invalid_json"}
    kind = payload.get("kind")
    passage_idx = payload.get("passage")
    quote = payload.get("quote")
    if (kind not in {"current", "historical", "conditional", "other_security", "unclear"}
            or type(passage_idx) is not int or not 1 <= passage_idx <= len(blocks)
            or not isinstance(quote, str) or not 10 <= len(quote) <= 450):
        return {**receipt, "status": "unusable", "reason": "invalid_or_unanchored_context"}
    offset, snippet = blocks[passage_idx - 1]
    if snippet.count(quote) != 1:
        return {**receipt, "status": "unusable", "reason": "quote_not_unique_in_passage"}
    lo = offset + snippet.index(quote)
    rejected_fields: dict = {}
    terms, errors = (
        ca_verify_terms(quote, lo, payload.get("terms") or {}, profile, field_rejections=rejected_fields)
        if kind == "current" else ({}, [])
    )
    not_disclosed = [
        str(k) for k in (payload.get("not_disclosed") or [])
        if isinstance(k, str) and k in set(profile.context_term_keys())
    ]
    return {
        **receipt,
        "status": "grounded_proposal",
        "action_type": profile.action_type,
        "kind": kind,
        "quote": quote,
        "span": [lo, lo + len(quote)],
        "document_sha256": candidate.get("sha256"),
        "proposed_terms": terms,
        "not_disclosed": sorted(set(not_disclosed)),
        "rejected_terms": errors,
        "field_rejections": rejected_fields,
    }


def _value_equal(profile: CAProfile, field: str, left, right) -> bool:
    if left is None or right is None:
        return left == right
    kind = profile.field_kinds.get(field, "text")
    if kind == "decimal":
        a, b = _parse_money_or_decimal(str(left)), _parse_money_or_decimal(str(right))
        if a is not None and b is not None:
            return a == b
        return term_equal("amount", left, right)
    if kind == "ratio":
        from .ca_benchmark import _norm_ratio
        na, nb = _norm_ratio(left), _norm_ratio(right)
        if na is not None and nb is not None:
            return na == nb
    return str(left).strip().lower() == str(right).strip().lower()


_DATE_ROLE_PATTERNS = {
    "announcement_date": r"announc|declar|approv|board of directors|press release|filed",
    "record_date": r"record\s+date|of\s+record|record\s+holder|holders?\s+of\s+record|close\s+of\s+business",
    "ex_date": r"ex[- ]?div|ex[- ]?dist|ex[- ]?date|trading\s+ex|split[- ]?adjusted",
    "payment_date": r"pay(?:able|ment)?|paid\s+on|distribut",
    "pay_date": r"pay(?:able|ment)?|paid\s+on|distribut",
    "effective_date": r"effective|split[- ]?adjusted|begin\s+trading|commence.{0,20}trading|amendment|consummat|distribut",
    "legal_effective_date": r"filed\s+an\s+amendment|certificate\s+of\s+amendment|effective\s+time|effective",
    "market_effective_date": r"split[- ]?adjusted|begin\s+trading|commence.{0,20}trading|trading.{0,20}commence|market\s+open",
    "completion_date": r"complet|clos(?:ed|ing)|consummat|separat|distribut|spin[- ]?off|exchange\s+offer",
    "distribution_date": r"distribut|payable|paid\s+on|spin[- ]?off|separat",
    "expiration_date": r"expir|deadline|end\s+of|terminat|close\s+of",
    "delisting_date": r"delist|remov|withdraw|cease\s+trading|last\s+day|form\s+25|effective",
    "suspension_start_date": r"suspend|suspension|halt|trading\s+in\s+the\s+securities|commencing",
}


def role_quote_ok(field: str, quote: str, *, passage_quote: str = "") -> bool:
    """Ported from upstream run_ca_agent._role_quote_ok: guard against role-mismatched
    date overrides (e.g. moving effective_date/completion_date/record_date onto announcement_date).
    """
    q = (quote or "").strip()
    if field not in _DATE_ROLE_PATTERNS:
        return bool(q)
    if not q:
        return False
    ctx = passage_quote.strip() if (passage_quote and q in passage_quote) else q
    if field == "completion_date":
        announced_completion = bool(re.search(r"announc", ctx, re.I) and re.search(r"complet", ctx, re.I))
        explicit_role = bool(re.search(
            r"(?:completed|completion|separation|distribution|spin-off)\s+(?:on|as of)\b|"
            r"(?:on|as of)\s+[A-Z][a-z]+\s+\d{1,2},\s*\d{4}(?:(?!announc)[^.]){0,80}(?:complet|distribution date|separation date|spin-off)|"
            r"(?:distribution|separation)\s+date[^.]{0,80}(?:was|is|of)?\s*[A-Z][a-z]+\s+\d{1,2},\s*\d{4}",
            ctx,
            re.I,
        ))
        if announced_completion and not explicit_role:
            return False
    return bool(re.search(_DATE_ROLE_PATTERNS[field], ctx, re.I))


def classify_currency_basis(quote: str | None = None, *, value: object = None,
                            extractor: str | None = None) -> tuple[str | None, str | None]:
    """Classify (currency_code, basis) rigorously without blind USD defaulting.

    Basis hierarchy aligned with upstream commit 65ff01e:
      - 'explicit': explicit ISO code (USD/CAD/EUR/GBP), US$/C$, 'U.S. dollars', or XBRL unit
      - 'symbol_derived': currency symbol directly adjacent to a numeric amount (e.g. '$0.75')
      - None: unsupported -> caller MUST NOT blindly invent 'USD'
    """
    ex = str(extractor or "").lower()
    q = str(quote or "")
    val_str = str(value or "")
    if "explicit" in ex or "xbrl" in ex:
        code, _ = ca_pilot._currency_with_basis(q)
        return (code or (val_str.upper() if len(val_str) == 3 else None), "explicit")
    code, basis = ca_pilot._currency_with_basis(q)
    if code:
        return code, basis
    code, basis = ca_pilot._currency_with_basis(val_str)
    if code:
        return code, basis
    return None, None


def _normalize_engine_prediction(profile: CAProfile, ticker: str, cik: str | None,
                                 company_name: str | None, merged_fields: dict,
                                 merged_quotes: dict, not_disclosed: set[str],
                                 sources: list[dict], origin: str,
                                 case_state: str, issues: list[str],
                                 *, announcement_date: str | None = None,
                                 verdict_log: dict | None = None) -> dict:
    """Emit benchmark/engine-compatible prediction with zero fabricated fields and explicit basis."""
    fields = dict(merged_fields)
    statuses: dict[str, str] = {}
    derived_fields: set[str] = set()
    field_basis: dict[str, str] = {}
    quotes = dict(merged_quotes)

    if profile.action_type in {"DELISTING", "TRADING_SUSPENSION"}:
        from .ca_operational import normalize_operational
        operational = normalize_operational(dict(action_type=profile.action_type, fields=fields, quotes=quotes), not_disclosed)
        fields, quotes = operational['fields'], operational['quotes']
    # Consume any extractor-provided currency_basis before normalizing required fields.
    raw_ccy_basis = fields.pop("currency_basis", None)
    if isinstance(raw_ccy_basis, str) and raw_ccy_basis:
        field_basis["currency"] = raw_ccy_basis

    # Alias normalization between canonical CA fields and US engine-required fields.
    if profile.action_type in ("REGULAR_CASH_DIVIDEND", "SPECIAL_CASH_DIVIDEND", "RETURN_OF_CAPITAL"):
        if "distribution_amount" in fields and "amount_per_share" not in fields:
            fields["amount_per_share"] = fields["distribution_amount"]
            if "distribution_amount" in quotes:
                quotes.setdefault("amount_per_share", quotes["distribution_amount"])
        if "pay_date" in fields and "payment_date" not in fields:
            fields["payment_date"] = fields["pay_date"]
            if "pay_date" in quotes:
                quotes.setdefault("payment_date", quotes["pay_date"])
        # Rigorous currency resolution (no blind USD default — aligned with upstream 65ff01e).
        amt_ctx = " ".join(
            str(x) for x in (
                quotes.get("currency"),
                quotes.get("amount_per_share"),
                quotes.get("distribution_amount"),
                fields.get("amount_per_share"),
                fields.get("distribution_amount"),
            ) if x not in (None, "")
        )
        if fields.get("currency"):
            inferred_ccy, inferred_basis = classify_currency_basis(amt_ctx)
            basis = field_basis.get("currency") or inferred_basis or "context_derived"
            if inferred_basis == "explicit":
                basis = "explicit"
            field_basis["currency"] = basis
            if basis != "explicit":
                derived_fields.add("currency")
        elif "amount_per_share" in fields:
            inferred_ccy, inferred_basis = classify_currency_basis(amt_ctx)
            if inferred_ccy and inferred_basis:
                fields["currency"] = inferred_ccy
                field_basis["currency"] = inferred_basis
                if inferred_basis != "explicit":
                    derived_fields.add("currency")
        if profile.action_type == "REGULAR_CASH_DIVIDEND":
            # US T+1 settlement rule (effective 2024-05-28): regular cash dividend
            # ex-date equals record date when no distinct ex-date is disclosed.
            rec = fields.get("record_date")
            if fields.get("ex_date"):
                field_basis["ex_date"] = "explicit"
            elif isinstance(rec, str) and rec >= "2024-05-28":
                fields["ex_date"] = rec
                derived_fields.add("ex_date")
                field_basis["ex_date"] = "t_plus_1_derived"
        elif fields.get("ex_date"):
            field_basis["ex_date"] = "explicit"
        if profile.action_type == "RETURN_OF_CAPITAL":
            if "distribution_nature" in fields and "official_capital_return_classification" not in fields:
                fields["official_capital_return_classification"] = fields["distribution_nature"]
    elif profile.action_type == "STOCK_SPLIT_REVERSE":
        if "direction" in fields and "split_direction" not in fields:
            fields["split_direction"] = fields["direction"]
        if "effective_date" in fields and "ex_date" not in fields:
            fields["ex_date"] = fields.get("market_effective_date") or fields["effective_date"]
        if fields.get("ex_date"):
            field_basis["ex_date"] = "explicit"
    elif profile.action_type == "STOCK_OR_BONUS_DIVIDEND":
        if "ratio" in fields and "split_ratio" not in fields:
            fields["split_ratio"] = fields["ratio"]
        fields["split_direction"] = "bonus"
        if not fields.get("ex_date") and fields.get("distribution_date"):
            fields["ex_date"] = fields["distribution_date"]
        if fields.get("ex_date"):
            field_basis["ex_date"] = "explicit"
    elif profile.action_type == "DEMERGER_OR_SPIN_OFF":
        if "distribution_ratio" in fields and "stock_rate" not in fields:
            fields["stock_rate"] = fields["distribution_ratio"]
    elif profile.action_type == "BUYBACK_OR_TENDER":
        if fields.get("currency"):
            ccy_ctx = " ".join(
                str(x) for x in (
                    quotes.get("currency"), quotes.get("buyback_price"),
                    quotes.get("authorization_amount"), fields.get("buyback_price"),
                ) if x not in (None, "")
            )
            _c, inferred_basis = classify_currency_basis(ccy_ctx)
            basis = field_basis.get("currency") or inferred_basis or "symbol_derived"
            if inferred_basis == "explicit":
                basis = "explicit"
            field_basis["currency"] = basis
            if basis != "explicit":
                derived_fields.add("currency")
        # Event date for US buyback authorizations/executions defaults to the announcement/disclosure date
        # when not explicitly extracted as a tender expiration/event date.
        if announcement_date:
            cur_ed = fields.get("event_date")
            if not cur_ed:
                fields["event_date"] = str(announcement_date)
            elif (
                isinstance(cur_ed, str)
                and cur_ed < str(announcement_date)
                and fields.get("event_stage") != "tender"
                and not fields.get("expiration_date")
            ):
                fields["event_date"] = str(announcement_date)
    elif profile.action_type == "RIGHTS_ISSUE":
        if fields.get("currency"):
            ccy_ctx = " ".join(
                str(x) for x in (
                    quotes.get("currency"), quotes.get("subscription_price"),
                    fields.get("subscription_price"),
                ) if x not in (None, "")
            )
            _c, inferred_basis = classify_currency_basis(ccy_ctx)
            basis = field_basis.get("currency") or inferred_basis or "symbol_derived"
            if inferred_basis == "explicit":
                basis = "explicit"
            field_basis["currency"] = basis
            if basis != "explicit":
                derived_fields.add("currency")
    elif profile.action_type == "MERGER_AND_ACQUISITION":
        # Strip non-numeric prose from stock_term (e.g. 'all-stock transaction')
        st_val = fields.get("stock_term")
        if st_val is not None and not re.search(r"\d", str(st_val)):
            fields.pop("stock_term", None)

        # Normalize option_election into canonical dict shape expected by engine benchmark
        oe_val = fields.get("option_election")
        if isinstance(oe_val, str):
            low_oe = oe_val.strip().lower()
            if not low_oe or low_oe in ("none", "n/a", "not applicable", "no election", "fixed"):
                fields.pop("option_election", None)
            elif re.search(r"cash|stock|elect|mix", low_oe):
                fields["option_election"] = {"election_type": "stock_or_cash"}

        ctype = str(fields.get("consideration_type") or "").strip().lower()
        has_cash = fields.get("cash_term") not in (None, "")
        has_stock = fields.get("stock_term") not in (None, "")

        # Enforce strict cash-only vs stock-only cleanup so inapplicable fields are NEVER fabricated
        if ctype == "stock" and has_stock and not re.search(r"\bin\s+cash\b", str(quotes.get("cash_term") or ""), re.I):
            fields["cash_term"] = None
            fields["cash_ccy"] = None
            has_cash = False
        if has_cash and not has_stock and ctype != "mixed":
            fields["stock_term"] = None
            fields["receiving_security"] = None
            fields["receiving_currency"] = None

        # Populate cash_ccy only when currency evidence exists (no blind USD default).
        if has_cash:
            cash_ctx = " ".join(
                str(x) for x in (
                    quotes.get("cash_ccy"), quotes.get("cash_term"),
                    fields.get("cash_term"),
                ) if x not in (None, "")
            )
            inferred_ccy, inferred_basis = classify_currency_basis(cash_ctx)
            if fields.get("cash_ccy"):
                basis = inferred_basis or field_basis.get("currency") or "context_derived"
                field_basis["cash_ccy"] = basis
                if basis != "explicit":
                    derived_fields.add("cash_ccy")
            elif inferred_ccy and inferred_basis:
                fields["cash_ccy"] = inferred_ccy
                field_basis["cash_ccy"] = inferred_basis
                if inferred_basis != "explicit":
                    derived_fields.add("cash_ccy")
            elif fields.get("currency") and field_basis.get("currency"):
                fields["cash_ccy"] = fields["currency"]
                field_basis["cash_ccy"] = field_basis["currency"]
                if field_basis["cash_ccy"] != "explicit":
                    derived_fields.add("cash_ccy")

        # Enrich acquirer_identity with SEC submissions company_name when the filing issuer is the acquirer
        tgt_norm = str(fields.get("target_identity") or "").strip().lower()
        acq_raw = str(fields.get("acquirer_identity") or "").strip()
        if company_name:
            comp_norm = company_name.strip().lower()
            issuer_is_target = bool(tgt_norm and (tgt_norm in comp_norm or comp_norm in tgt_norm))
            if not issuer_is_target and (not acq_raw or acq_raw.upper() == ticker.upper()):
                fields["acquirer_identity"] = company_name

        # For stock or mixed deals, resolve generic receiving_security to acquirer entity & evidenced receiving_currency
        if has_stock or ctype in ("stock", "mixed"):
            rec_sec = str(fields.get("receiving_security") or "").strip()
            generic_sec = (
                not rec_sec
                or bool(re.fullmatch(
                    r"(?:parent\s+)?common\s+(?:stock|shares)|shares?|"
                    r"[A-Za-z0-9&.'-]+\s+(?:common\s+stock|common\s+shares|shares)",
                    rec_sec,
                    re.I,
                ))
                or "par value" in rec_sec.lower()
            )
            if generic_sec and fields.get("acquirer_identity"):
                fields["receiving_security"] = str(fields["acquirer_identity"])
            if fields.get("receiving_security"):
                rec_ctx = " ".join(
                    str(x) for x in (
                        quotes.get("receiving_currency"), quotes.get("receiving_security"),
                        quotes.get("stock_term"),
                    ) if x not in (None, "")
                )
                inferred_ccy, inferred_basis = classify_currency_basis(rec_ctx)
                if fields.get("receiving_currency"):
                    basis = inferred_basis or "context_derived"
                    field_basis["receiving_currency"] = basis
                    if basis != "explicit":
                        derived_fields.add("receiving_currency")
                elif inferred_ccy and inferred_basis:
                    fields["receiving_currency"] = inferred_ccy
                    field_basis["receiving_currency"] = inferred_basis
                    if inferred_basis != "explicit":
                        derived_fields.add("receiving_currency")
                elif fields.get("cash_ccy") or fields.get("currency"):
                    # Deal-evidenced currency propagated as context_derived (never marked explicit).
                    fields["receiving_currency"] = fields.get("cash_ccy") or fields.get("currency")
                    field_basis["receiving_currency"] = "context_derived"
                    derived_fields.add("receiving_currency")
                elif re.search(r"\b(?:NYSE|Nasdaq|NYSE\s+American)\b", rec_ctx, re.I):
                    fields["receiving_currency"] = "USD"
                    field_basis["receiving_currency"] = "context_derived"
                    derived_fields.add("receiving_currency")

        existing_ed = fields.get("event_dates")
        ed_dict: dict[str, str] = {}
        if isinstance(existing_ed, dict):
            ed_dict.update({k: v for k, v in existing_ed.items() if v})
        elif isinstance(existing_ed, str) and existing_ed.strip():
            ed_dict["announcement_date"] = existing_ed.strip()
        for dk in ("announcement_date", "completion_date", "effective_date", "record_date"):
            if fields.get(dk) and dk not in ed_dict:
                ed_dict[dk] = str(fields[dk])
        if announcement_date and "announcement_date" not in ed_dict:
            ed_dict["announcement_date"] = str(announcement_date)
        if ed_dict:
            fields["event_dates"] = ed_dict

    identity = {"ticker": ticker}
    if cik:
        identity["cik"] = str(cik).zfill(10)
    if company_name:
        identity["name"] = company_name
    for id_field in ("issuer_identity", "parent_identity"):
        if id_field in ENGINE_REQUIRED_FIELDS.get(profile.action_type, ()):
            fields.setdefault(id_field, identity)

    required = ENGINE_REQUIRED_FIELDS.get(profile.action_type, ())
    for key in required:
        val = fields.get(key)
        if val not in (None, "", [], {}):
            statuses[key] = "DERIVED" if key in derived_fields else "PRESENT"
        elif profile.action_type == "MERGER_AND_ACQUISITION":
            # Cash-only vs stock-only conditional applicability
            has_cash = fields.get("cash_term") not in (None, "")
            has_stock = fields.get("stock_term") not in (None, "")
            if has_cash and not has_stock and key in ("stock_term", "receiving_security", "receiving_currency"):
                statuses[key] = "NOT_APPLICABLE"
                fields[key] = None
            elif has_stock and not has_cash and key in ("cash_term", "cash_ccy"):
                statuses[key] = "NOT_APPLICABLE"
                fields[key] = None
            else:
                statuses[key] = "NOT_DISCLOSED_AT_ANNOUNCEMENT"
                fields[key] = None
        else:
            statuses[key] = "NOT_DISCLOSED_AT_ANNOUNCEMENT"
            fields[key] = None

    if profile.action_type in {"DELISTING", "TRADING_SUSPENSION"}:
        for key in required:
            if fields.get(key) in (None, "", [], {}) and key not in not_disclosed:
                statuses[key] = "UNRESOLVED"
    for key, val in list(fields.items()):
        if key not in statuses and val not in (None, "", [], {}):
            statuses[key] = "DERIVED" if key in derived_fields else "PRESENT"
    for key in not_disclosed:
        if fields.get(key) in (None, "", [], {}):
            statuses.setdefault(key, "NOT_DISCLOSED_AT_ANNOUNCEMENT")

    dedup_sources = []
    seen_urls = set()
    for src in sources:
        url = src.get("url")
        if url and url not in seen_urls:
            seen_urls.add(url)
            dedup_sources.append(src)

    # Confidence preserves HIGH semantics while explicitly surfacing direct_evidence / evidence_authority.
    req_derived = sorted(k for k in required if statuses.get(k) == "DERIVED")
    req_missing = [k for k in required if statuses.get(k) == "NOT_DISCLOSED_AT_ANNOUNCEMENT"]
    req_present = [k for k in required if statuses.get(k) in {"PRESENT", "DERIVED"}]
    direct_evidence = len(req_derived) == 0
    evidence_authority = "direct_only" if direct_evidence else "includes_derived"
    if not req_missing and case_state != "human_review_required":
        conf_level = "HIGH"
    elif req_present:
        conf_level = "MEDIUM"
    else:
        conf_level = "LOW"

    currency_basis = field_basis.get("currency") or field_basis.get("cash_ccy") or field_basis.get("receiving_currency")
    ex_date_basis = field_basis.get("ex_date")

    out = {
        "action_type": profile.action_type,
        "fields": fields,
        "field_status": statuses,
        "field_basis": field_basis,
        "currency_basis": currency_basis,
        "ex_date_basis": ex_date_basis,
        "direct_evidence": direct_evidence,
        "evidence_authority": evidence_authority,
        "confidence": {
            "level": conf_level,
            "direct_evidence": direct_evidence,
            "evidence_authority": evidence_authority,
            "derived_fields": req_derived,
        },
        "quotes": quotes,
        "sources": dedup_sources,
        "origin": origin,
        "case_state": case_state,
        "issues": issues,
    }
    if profile.action_type in {"DELISTING", "TRADING_SUSPENSION"}:
        out['price_adjustment_effect']='TRADING_STATUS_ONLY'
        out['date_precision']={k:'day' if isinstance(v,str) and len(v)==10 else 'timestamp' for k,v in fields.items() if k.endswith('_at') and v}
        if any(statuses.get(k)=='UNRESOLVED' for k in required):
            out['confidence']['level']='MEDIUM' if req_present else 'LOW'
    if verdict_log:
        out["verdict_log"] = dict(verdict_log)
    from .ca_prediction_repair import repair_prediction_evidence
    return repair_prediction_evidence(out)


def build_ca_case(row: dict, profile: CAProfile, cache, window: list[str],
                  *, model=None, company_name: str | None = None,
                  use_semantic_check: bool = True,
                  announcement_date: str | None = None) -> tuple[dict, dict | None]:
    """Resolve all captured Tier-1 documents for one (ticker, CAProfile) into a versioned case + prediction.

    Preserves Dividend's exact multi-document corroboration, conflict detection,
    and human-hold semantics.
    """
    ticker = row["ticker"]
    case_id = digest(["US", profile.action_type, ticker, *window])
    items = []
    pending = []
    merged_fields: dict = {}
    merged_quotes: dict = {}
    verdict_log: dict[str, str] = {}
    not_disclosed: set[str] = set()
    all_sources: list[dict] = []
    used_rule = False
    used_model = False
    field_sources: dict[str, list[tuple[str, object]]] = {}

    semantic_calls = 0
    max_semantic_calls = 4
    for cand in row.get("candidates") or []:
        url, sha = cand.get("url") or "", cand.get("sha256") or ""
        published = cand.get("publication_date") or window[0]
        issues = set()
        text = ""
        if cache is not None and url and sha:
            try:
                text = pinned_text(cache, url, sha)
            except (OSError, ValueError, KeyError, TypeError):
                issues.add("missing_or_changed_evidence")
        elif cand.get("_inline_text"):
            text = cand["_inline_text"]

        rule_fields: dict = {}
        rule_quotes: dict = {}
        for sug in cand.get("field_suggestions") or []:
            k = sug.get("field")
            v = sug.get("value")
            if not k or v in (None, "", [], {}):
                continue
            rule_fields[k] = v
            if sug.get("quote"):
                rule_quotes[k] = sug["quote"]
        if not rule_fields and text:
            rule_fields = extract_profile_fields(profile, text, ticker, published)

        proposal = cand.get("discovery_context")
        if proposal and text:
            if proposal.get("document_sha256") != sha or not valid_span(text, proposal.get("quote"), proposal.get("span")):
                issues.add("unanchored_discovery_proposal")
                proposal = None

        # Trigger semantic_check whenever rules missed any applicable ENGINE_REQUIRED_FIELDS
        # or lacked verbatim grounding quotes for an extracted required field.
        missing_req = missing_required_fields(profile, rule_fields)
        need_review = bool(text and model and use_semantic_check and (missing_req or not rule_fields or not proposal))
        # Skip LLM review ONLY if rules already satisfied all applicable ENGINE_REQUIRED_FIELDS with quotes
        if rule_fields and not missing_req:
            req_quoted = True
            for req in applicable_required_fields(profile, rule_fields):
                aliases = field_aliases_for(profile, req)
                present_aliases = [a for a in aliases if rule_fields.get(a) not in (None, "", [], {})]
                if present_aliases and not any(rule_quotes.get(a) for a in present_aliases):
                    req_quoted = False
                    break
            if req_quoted:
                need_review = False

        risk = proposal
        if risk is None and need_review and semantic_calls < max_semantic_calls:
            risk = ca_semantic_check(model, ticker, case_id, cand, text, profile)
            semantic_calls += 1

        model_fields: dict = {}
        model_quotes: dict = {}
        if risk and risk.get("status") == "grounded_proposal":
            if risk.get("kind") in {"historical", "conditional", "other_security"}:
                if rule_fields:
                    issues.add("rule_model_conflict")
            elif risk.get("kind") == "current":
                for k, detail in (risk.get("proposed_terms") or {}).items():
                    model_fields[k] = detail["value"]
                    model_quotes[k] = detail["quote"]
                not_disclosed.update(risk.get("not_disclosed") or [])
                if not rule_fields and model_fields:
                    issues.add("model_found_event_missing_from_rules")
                for k in set(rule_fields) & set(model_fields):
                    if not _value_equal(profile, k, rule_fields[k], model_fields[k]):
                        issues.add("rule_model_conflict")
            if risk.get("rejected_terms"):
                issues.add("model_grounding_incomplete")
        elif risk and risk.get("called"):
            issues.add("context_review_incomplete")

        # Skip documents that the grounded reviewer confirmed as purely historical/other_security
        is_historical = bool(
            risk and risk.get("status") == "grounded_proposal"
            and risk.get("kind") in {"historical", "other_security"}
            and not rule_fields
        )
        doc_fields = {}
        passage_quote = str((risk or {}).get("quote") or "")
        if not is_historical:
            # Override discipline ported from upstream run_ca_agent.py:
            # Allow grounded LLM values to fill missing fields or confirm rule values,
            # but only override a conflicting rule date value when the supporting quote
            # is role-consistent (role_quote_ok).
            for k, v in model_fields.items():
                m_quote = model_quotes.get(k, "")
                if k in rule_fields and not _value_equal(profile, k, rule_fields[k], v):
                    if k in _DATE_ROLE_PATTERNS and not role_quote_ok(k, m_quote, passage_quote=passage_quote):
                        verdict_log[k] = "override_blocked_role_mismatch"
                        issues.add("override_blocked_role_mismatch")
                        continue
                    verdict_log[k] = "corrected"
                elif k in rule_fields:
                    verdict_log.setdefault(k, "confirmed")
                else:
                    verdict_log.setdefault(k, "added")
                doc_fields[k] = v
                used_model = True
                if m_quote:
                    merged_quotes.setdefault(k, m_quote)
            for k, v in rule_fields.items():
                if k not in doc_fields:
                    doc_fields[k] = v
                    used_rule = True
                if k in rule_quotes and k not in merged_quotes:
                    merged_quotes[k] = rule_quotes[k]
            for k, v in doc_fields.items():
                if k in profile.core_fields or k in profile.engine_fields:
                    field_sources.setdefault(k, []).append((sha or url, v))
                merged_fields.setdefault(k, v)
            if doc_fields:
                all_sources.append({
                    "url": url,
                    "form": cand.get("form") or cand.get("source_type") or "",
                    "filed": published,
                    "sha256": sha,
                })

        doc_missing = missing_required_fields(profile, doc_fields, not_disclosed=not_disclosed)
        if doc_missing and not is_historical:
            issues.add("terms_incomplete")

        items.append({
            "url": url,
            "sha256": sha,
            "publication_date": published,
            "action_type": profile.action_type,
            "rule_events": [{"component": profile.profile_key, "fields": {k: {"value": v} for k, v in rule_fields.items()}, "issues": []}] if rule_fields else [],
            "model_events": [{"component": profile.profile_key, "fields": {k: {"value": v} for k, v in model_fields.items()}, "issues": []}] if model_fields else [],
            "context_assessment": risk,
            "missing_terms": doc_missing,
            "issues": sorted(issues),
            "document_review": {
                "status": "completed_historical" if is_historical else ("completed" if risk and risk.get("status") == "grounded_proposal" else "not_required"),
                "route": profile.action_type,
                "receipt_id": (risk or {}).get("usage_event_id"),
            },
        })

    # Cross-document corroboration & conflict detection (same semantics as research_resolution.py)
    for field, entries in field_sources.items():
        if len(entries) < 2:
            continue
        distinct_docs = {}
        for doc_ref, val in entries:
            distinct_docs.setdefault(doc_ref, val)
        vals = list(distinct_docs.values())
        if len(vals) >= 2 and any(not _value_equal(profile, field, vals[0], other) for other in vals[1:]):
            pending.append({
                "reason": "official_terms_conflict",
                "field": field,
                "documents": sorted(distinct_docs.keys()),
            })

    # Remove per-document terms_incomplete if cross-document corroboration completed all required fields
    all_req_filled = not missing_required_fields(profile, merged_fields, not_disclosed=not_disclosed)
    for item in items:
        if all_req_filled and "terms_incomplete" in item["issues"]:
            item["issues"] = [r for r in item["issues"] if r != "terms_incomplete"]
            item["missing_terms"] = []
        for reason in item["issues"]:
            pending.append({"reason": reason, "sha256": item["sha256"], "url": item["url"]})

    active_items = [d for d in items if d["document_review"]["status"] != "completed_historical"]
    state = "human_review_required" if pending else ("awaiting_event_signoff" if active_items else "needs_evidence")

    case = {
        "ticker": ticker,
        "action_type": profile.action_type,
        "case_id": case_id,
        "window": list(window),
        "state": state,
        "scope_complete": False,
        "latest_known_candidate_publication": max(
            (i["publication_date"] for i in active_items if i.get("publication_date")), default=None
        ),
        "official_verdict": None,
        "documents": items,
        "issues": pending,
        "search_stop": row.get("research_agent", {}).get("stop", "baseline"),
        "search_continuation": row.get("research_agent", {}).get("continuation"),
        "research_followup": row.get("research_agent", {}).get("remaining_evidence_need"),
        "research_audit_head": row.get("research_agent", {}).get("audit_head"),
    }

    if not active_items or not merged_fields:
        return case, None

    origin = "llm+rule" if (used_model and used_rule) else ("llm" if used_model else "rule")
    cik = (row.get("sec") or {}).get("cik")
    prediction = _normalize_engine_prediction(
        profile, ticker, str(cik) if cik else None, company_name,
        merged_fields, merged_quotes, not_disclosed, all_sources,
        origin, state, sorted({p["reason"] for p in pending}),
        announcement_date=announcement_date,
        verdict_log=verdict_log,
    )
    return case, prediction


__all__ = [
    "ca_passages",
    "ca_verify_terms",
    "ca_semantic_check",
    "classify_currency_basis",
    "role_quote_ok",
    "build_ca_case",
    "publish_research_states",
    "review_work",
]
