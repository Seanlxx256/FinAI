"""Shared, fail-closed official-source and as-of policy for CA workflow v3."""
from __future__ import annotations
import hashlib
import re
from decimal import Decimal, InvalidOperation
from datetime import date, datetime
from urllib.parse import urlsplit

POLICY_VERSION = "official-asof-v1"
SEC_HOSTS = {"www.sec.gov", "sec.gov", "data.sec.gov", "www.nea.sec.gov"}


def day(value: str) -> str:
    date.fromisoformat(str(value)[:10])
    return str(value)[:10]


def available_as_of(document: dict, cutoff: str) -> bool:
    if document.get('content_available_at'):
        observed=dict(document);observed['published_at']=observed.pop('content_available_at')
        if not available_as_of(observed,cutoff):return False
    published = document.get("published_at")
    if not published:
        return False
    if len(str(cutoff)) == 10:
        return day(published) <= day(cutoff)
    # A date alone cannot prove intraday availability.
    if len(str(published)) == 10:
        return False
    try:
        p = datetime.fromisoformat(str(published).replace("Z", "+00:00"))
        c = datetime.fromisoformat(str(cutoff).replace("Z", "+00:00"))
        return bool(p.tzinfo and c.tzinfo and p <= c)
    except ValueError:
        return False


def approved_url(url: str, ticker: str, policy: dict) -> bool:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port not in (None, 443):
        return False
    host = (parsed.hostname or "").lower()
    allowed = set(policy.get("sec_hosts", SEC_HOSTS)) & SEC_HOSTS
    allowed.update(policy.get("exchange_hosts", []))
    allowed.update((policy.get("issuers", {}).get(ticker.upper()) or {}).get("approved_hosts", []))
    # Exact hosts, never suffix matching (sec.gov.evil.example is not SEC).
    return host in allowed


def document_issues(document: dict, ticker: str, cutoff: str, policy: dict) -> list[str]:
    issues = []
    if document.get("ticker", ticker).upper() != ticker.upper():
        issues.append("security_mismatch")
    allowed_sources = set(policy.get("required_sources", [])) | set(policy.get("allowed_sources", []))
    if document.get("source_id") not in allowed_sources:
        issues.append("source_outside_configured_scope")
    urls = [document.get("url", ""), document.get("actual_url", document.get("url", ""))]
    urls += document.get("redirect_chain", [])
    if any(not approved_url(u, ticker, policy) for u in urls):
        issues.append("non_official_or_unapproved_redirect")
    if not available_as_of(document, cutoff):
        issues.append("after_cutoff_or_unknown_publication_time")
    text = document.get("text", "")
    if not text.strip() or not document.get("parse_complete", False):
        issues.append("incomplete_body")
    expected = document.get("text_sha256")
    if not expected or expected != hashlib.sha256(text.encode("utf-8")).hexdigest():
        issues.append("text_snapshot_hash_mismatch")
    return issues


ROLE_PATTERNS = {
    "ex_date": r"ex[-\s]*(?:dividend|distribution|rights|date)|split[-\s]adjusted|trading\s+(?:on|will|is)|begin\s+trad",
    "halt_start_at": r"suspend|suspension|halt|commenc|from",
    "trading_resumption_at": r"resum(?:e|es|ed|ption|ing)|reopen",
    "regulatory_suspension_end_at": r"through|until|expir|end",
    "delisting_effective_date": r"delist|remov|cancel|effective",
    "last_trading_date": r"last.*trad|final.*trad|ceas.*trad",
    "record_date": r"record|stockholders?\s+of\s+record",
    "payment_date": r"payable|paid|payment|distributed|issued",
    "buyback_price": r"(?:tender|repurchas|buyback|purchase)\w*.*(?:price|per\s+share)|(?:price|per\s+share).*(?:tender|repurchas|buyback)",
    "subscription_price": r"subscription|subscribe|exercise\s+price|purchase\s+price",
    "option_election": r"elect|election|at\s+the\s+option\s+of|choice",
}


def field_issues(field: str, value, evidence: dict, documents: dict, ticker: str,
                 cutoff: str, policy: dict) -> list[str]:
    doc = documents.get(evidence.get("document_id"))
    if doc is None:
        return ["unbound_field_source"]
    issues = document_issues(doc, ticker, cutoff, policy)
    quote = evidence.get("quote", "")
    if not quote or quote not in doc.get("text", ""):
        issues.append("quote_not_in_document")
    span = evidence.get("span")
    if (not isinstance(span,list) or len(span)!=2 or not all(isinstance(x,int) for x in span)
            or not (0<=span[0]<=span[1]<=len(doc.get("text",""))) or doc.get("text", "")[span[0]:span[1]] != quote):
        issues.append("invalid_quote_span")
    if field in ROLE_PATTERNS and not re.search(ROLE_PATTERNS[field], quote, re.I | re.S):
        issues.append("unsupported_field_role")
    if field == "buyback_price" and re.search(r"closing\s+price|reference\s+price|historical|average.*(?:prior|previous)|par\s+value", quote, re.I):
        issues.append("non_transaction_price")
    if field == "subscription_price" and re.search(r"par\s+value|liquidation\s+preference", quote, re.I):
        issues.append("non_subscription_price")
    if evidence.get("status", "PRESENT") == "DERIVED":
        derivation = evidence.get("derivation") or {}
        issuer = policy.get("issuers", {}).get(ticker, {})
        currency_ok = (field == "currency" and value == "USD"
                       and derivation.get("rule_id") == "us_symbol_currency_v1"
                       and issuer.get("market") == "US" and issuer.get("currency") == "USD"
                       and "$" in quote and not re.search(r"(?:C|A|HK|NZ|S)\$", quote))
        regular_date_ok = False
        if (policy.get('workflow_mode') == 'daily' and field == 'ex_date'
                and derivation.get('rule_id') == 'us_regular_cash_t_plus_1_v1'
                and issuer.get('market') == 'US' and str(value) >= '2024-05-28'
                and derivation.get('record_date') == value):
            from .sources.ca_extract import dates_in
            regular_date_ok = bool(value in [d for _a, _b, d in dates_in(quote)] and re.search(r'record', quote, re.I))
        if not (currency_ok or regular_date_ok):
            issues.append("unverified_derivation")
    elif field.endswith("_date") or field in ("suspension_start", "suspension_end", "halt_start_at", "trading_resumption_at", "regulatory_suspension_end_at"):
        from .sources.ca_extract import dates_in
        if value not in [d for _a, _b, d in dates_in(quote)]:
            issues.append("date_value_not_supported")
    elif field in ("issuer_identity", "parent_identity"):
        identity = value if isinstance(value, dict) else {"ticker": value}
        if not any(str(v).lower() in quote.lower() for v in identity.values() if v):
            issues.append("identity_not_supported")
    elif field == "currency":
        if not re.search(r"\b" + re.escape(str(value)) + r"\b", quote):
            issues.append("currency_not_explicit")
    elif field in ("amount_per_share", "buyback_price", "subscription_price"):
        def numbers(s):
            return [Decimal(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", str(s))]
        proposed = numbers(value)
        if not proposed or proposed[0] not in numbers(quote):
            issues.append("amount_value_not_supported")
    if field == 'record_date' and policy.get('workflow_mode') == 'daily':
        # A due-bill period can begin one business day BEFORE record date.
        # The date immediately qualified as "before record date" is not the
        # record date, even if both words occur in the same model quote.
        from .sources.ca_extract import dates_in
        relative = re.search(r"\(\s*(?:the\s+)?(?:business|trading)\s+day\s+before\s+(?:the\s+)?record\s+date", quote, re.I)
        if relative:
            prefix_dates = dates_in(quote[:relative.start()])
            if prefix_dates and prefix_dates[-1][2] == value:
                issues.append('pre_record_trading_date_not_record_date')
    return issues
