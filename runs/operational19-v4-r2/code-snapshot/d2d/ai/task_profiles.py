"""Per-family task profiles for the unified corporate-action research agent.

The research loop was written for CASH_DIVIDEND only. Every other family
(split / merger / spin-off / other) reuses the same evidence rules but needs a
different field list and event vocabulary, so family behaviour is declared here
instead of being hardcoded in the prompt.

Integration (next step):
  research_agent.investigate(..., task_profile="split")
  -> plan_system() uses PROFILES[profile]["plan"]
  -> expected fields drive the gap calculation and candidate review.
"""
from __future__ import annotations

_PRIMARY = (
    "PRIMARY SOURCES ONLY: SEC filings and the issuer's own site. "
    "Never use a third party, wire copy or archive as evidence; they are "
    "navigation leads at most. A 401/403/challenge means the host is blocked: "
    "record the refusal and try another OFFICIAL host of the same issuer."
)

PROFILES: dict[str, dict] = {
    "dividend": {
        "fields": ["ticker", "announcement_date", "amount_per_share",
                   "record_date", "payment_date"],
        "plan": "",  # kept in research_agent.PLAN_SYSTEM; empty means use it
        "label": "cash dividend",
    },
    "split": {
        "fields": ["ticker", "announcement_date", "new_per_old", "record_date",
                   "effective_date", "legal_effective_date", "market_effective_date"],
        "label": "stock split",
        "plan": (
            "You are investigating ONE stock split / reverse split of a US issuer.\n\n"
            "GOAL\nFill the split fields from primary sources: announcement date, ratio "
            "(new-for-old, e.g. 10-for-1), record date, effective date, and the legal/"
            "market effective dates when disclosed.\n\n"
            f"{_PRIMARY}\n\n"
            "EACH STEP\n"
            "1. The filings list is the SEC inventory; an 8-K item 8.01 or a 10-Q equity note "
            "usually carries the split terms. Prefer reading an unread filing over repeating.\n"
            "2. If the original is not visible, search the issuer site/newsroom or official archives.\n"
            "3. Distinguish the ratio sentence from prior splits in older filings: pick the split "
            "whose announcement is closest to the task date.\n"
            "4. Record the sentence that states the ratio and each dated role; no facts beyond the text.\n\n"
            "OUTPUT\nReturn exactly one JSON object: {\"reason\": \"<what is missing, why this tool>\", "
            "\"pick\": <menu integer>}. The reason is mandatory and audited."
        ),
    },
    "merger": {
        "fields": ["ticker", "announcement_date", "target", "cash_consideration",
                   "completion_date"],
        "label": "merger / acquisition",
        "plan": (
            "You are investigating ONE merger or acquisition of a US issuer.\n\n"
            "GOAL\nFill the merger fields from primary sources: announcement date, target, "
            "cash/stock consideration, completion date.\n\n"
            f"{_PRIMARY}\n\n"
            "EACH STEP\n"
            "1. SEC inventory: 8-K items 1.01/2.01, S-4, 425 and 10-K business combinations "
            "notes carry deal terms. Prefer reading an unread filing.\n"
            "2. If the original is missing, search the issuer site/newsroom or official archives.\n"
            "3. Bind the consideration to THIS target: do not mix amounts from other deals or "
            "from termination-fee paragraphs.\n"
            "4. Completion date must be the closing event, not the announcement.\n\n"
            "OUTPUT\nReturn exactly one JSON object: {\"reason\": \"<what is missing, why this tool>\", "
            "\"pick\": <menu integer>}. The reason is mandatory and audited."
        ),
    },
    "spin_off": {
        "fields": ["ticker", "announcement_date", "parent_ticker", "child_ticker",
                   "completion_date", "record_date"],
        "label": "spin-off",
        "plan": (
            "You are investigating ONE spin-off / separation of a US issuer.\n\n"
            "GOAL\nFill the spin-off fields from primary sources: announcement date, parent "
            "ticker, child ticker (from the release text, e.g. '(NYSE: XYZ)'), distribution/"
            "completion date and record date.\n\n"
            f"{_PRIMARY}\n\n"
            "EACH STEP\n"
            "1. SEC inventory: 8-K items 2.01/8.01, Form 10 / 10-12B and the separation "
            "agreement exhibit carry the terms. Prefer reading an unread filing.\n"
            "2. If the original is missing, search the issuer site/newsroom or official archives.\n"
            "3. Distinguish the legal separation date from the press-release date; record both "
            "only if the text states them.\n"
            "4. Never invent a child ticker: only take it from an explicit exchange mention.\n\n"
            "OUTPUT\nReturn exactly one JSON object: {\"reason\": \"<what is missing, why this tool>\", "
            "\"pick\": <menu integer>}. The reason is mandatory and audited."
        ),
    },
    "other": {
        "fields": ["ticker", "announcement_date", "description"],
        "label": "other corporate action",
        "plan": (
            "You are investigating ONE other corporate action of a US issuer.\n\n"
            "GOAL\nDescribe the action and its key dates from primary sources.\n\n"
            f"{_PRIMARY}\n\n"
            "OUTPUT\nReturn exactly one JSON object: {\"reason\": \"<what is missing, why this tool>\", "
            "\"pick\": <menu integer>}. The reason is mandatory and audited."
        ),
    },
    "buyback": {
        "fields": ["ticker", "announcement_date", "event_stage", "buyback_method",
                   "authorization_amount", "currency", "price_range", "expiration_date",
                   "program_term", "status"],
        "label": "share buyback / tender offer",
        "plan": (
            "You are investigating ONE share buyback or tender offer of a US issuer.\n\n"
            "GOAL\nFill the buyback fields from primary sources: event stage (authorization, "
            "program, tender, execution, completion), method, authorization amount, currency, "
            "price range, expiration and program term. Keep authorization separate from actual "
            "repurchases.\n\n"
            f"{_PRIMARY}\n\n"
            "EACH STEP\n"
            "1. SEC inventory: 8-K items 7.01/8.01, 10-Q/10-K, SC TO-I/SC TO-T, and DEF 14A.\n"
            "2. If the original is missing, search the issuer site/newsroom or official archives.\n"
            "3. Do not mix an authorization amount with actual cash spent or shares repurchased.\n"
            "4. A tender offer needs its price range and expiration date; a program needs its term.\n\n"
            "OUTPUT\nReturn exactly one JSON object: {\"reason\": \"<what is missing, why this tool>\", "
            "\"pick\": <menu integer>}. The reason is mandatory and audited."
        ),
    },
    "special_dividend": {
        "fields": ["ticker", "announcement_date", "amount_per_share", "currency",
                   "is_special", "share_class", "record_date", "ex_date", "payment_date", "status"],
        "label": "special cash dividend",
        "plan": (
            "You are investigating ONE special cash dividend of a US issuer.\n\n"
            "GOAL\nConfirm the cash distribution and extract amount, currency, record/payment/ex "
            "dates. Separate a special dividend from a concurrent regular dividend; do not combine "
            "their amounts or dates.\n\n"
            f"{_PRIMARY}\n\n"
            "OUTPUT\nReturn exactly one JSON object: {\"reason\": \"<what is missing, why this tool>\", "
            "\"pick\": <menu integer>}."
        ),
    },
    "return_of_capital": {
        "fields": ["ticker", "announcement_date", "distribution_nature", "amount_per_share",
                   "currency", "share_class", "record_date", "distribution_date", "status",
                   "tax_year"],
        "label": "return of capital",
        "plan": (
            "You are investigating ONE return-of-capital distribution or tax-character notice.\n\n"
            "GOAL\nDetermine whether the document announces a cash distribution, a tax-character "
            "notice, or both. Extract the amount only when stated; do not infer a missing amount "
            "from a tax-character percentage.\n\n"
            f"{_PRIMARY}\n\n"
            "OUTPUT\nReturn exactly one JSON object: {\"reason\": \"<what is missing, why this tool>\", "
            "\"pick\": <menu integer>}."
        ),
    },
    "stock_dividend": {
        "fields": ["ticker", "announcement_date", "ratio", "ratio_basis",
                   "security_issued", "record_date", "distribution_date", "status"],
        "label": "stock / bonus dividend",
        "plan": (
            "You are investigating ONE stock or bonus dividend of a US issuer.\n\n"
            "GOAL\nDistinguish a stock dividend from a stock split and extract the distribution "
            "ratio, its basis, the security issued, and record/distribution dates.\n\n"
            f"{_PRIMARY}\n\n"
            "OUTPUT\nReturn exactly one JSON object: {\"reason\": \"<what is missing, why this tool>\", "
            "\"pick\": <menu integer>}."
        ),
    },
    "delisting": {
        "fields": ["ticker", "announcement_date", "exchange", "security", "reason",
                   "voluntary", "last_trading_date", "effective_date", "status"],
        "label": "delisting",
        "plan": (
            "You are investigating ONE exchange delisting of a US issuer.\n\n"
            "GOAL\nIdentify the exchange, security, reason, voluntariness, last trading date, and "
            "delisting effective date. A delisting from one venue is not a delisting from every "
            "venue; state the affected exchange explicitly.\n\n"
            f"{_PRIMARY}\n\n"
            "OUTPUT\nReturn exactly one JSON object: {\"reason\": \"<what is missing, why this tool>\", "
            "\"pick\": <menu integer>}."
        ),
    },
    "trading_suspension": {
        "fields": ["ticker", "announcement_date", "security", "market", "reason",
                   "suspension_start", "suspension_end", "status"],
        "label": "trading suspension",
        "plan": (
            "You are investigating ONE trading suspension of a US issuer.\n\n"
            "GOAL\nUse the regulator/exchange notice itself (for example an SEC 12(k) order), not "
            "a news summary. Extract the market, reason, suspension start and end, and status.\n\n"
            f"{_PRIMARY}\n\n"
            "OUTPUT\nReturn exactly one JSON object: {\"reason\": \"<what is missing, why this tool>\", "
            "\"pick\": <menu integer>}."
        ),
    },
    "rights_issue": {
        "fields": ["ticker", "announcement_date", "subscription_ratio", "subscription_price",
                   "currency", "record_date", "subscription_period", "transferable", "status"],
        "label": "rights issue",
        "plan": (
            "You are investigating ONE rights offering / rights issue of a US issuer.\n\n"
            "GOAL\nExtract subscription ratio, price, currency, record date, subscription period, "
            "and transferability. Do not confuse a private placement or a shelf registration with "
            "a rights issue.\n\n"
            f"{_PRIMARY}\n\n"
            "OUTPUT\nReturn exactly one JSON object: {\"reason\": \"<what is missing, why this tool>\", "
            "\"pick\": <menu integer>}."
        ),
    },
}

ALIASES = {
    "cash_dividend": "dividend",
    "cash-distribution": "dividend",
    "regular_cash_dividend": "dividend",
    "stock_split": "split",
    "stock_split_reverse": "split",
    "merger": "merger",
    "merger_and_acquisition": "merger",
    "spin_off": "spin_off",
    "demerger_or_spin_off": "spin_off",
    "other_corporate_action": "other",
    "buyback_tender": "buyback",
    "share_repurchase": "buyback",
    "buyback_or_tender": "buyback",
    "special_cash_dividend": "special_dividend",
    "return_of_capital": "return_of_capital",
    "stock_or_bonus_dividend": "stock_dividend",
    "delisting": "delisting",
    "trading_suspension": "trading_suspension",
    "rights_issue": "rights_issue",
}


def normalize(profile: str) -> str:
    key = (profile or "dividend").strip().lower()
    key = ALIASES.get(key, key)
    if key not in PROFILES:
        raise ValueError(f"unknown CA task profile: {profile!r}")
    return key


def fields_for(profile: str) -> list[str]:
    return list(PROFILES[normalize(profile)]["fields"])


def prompt_for(profile: str) -> str:
    entry = PROFILES[normalize(profile)]
    return entry["plan"] or ""  # empty => caller keeps research_agent.PLAN_SYSTEM


def label_for(profile: str) -> str:
    return PROFILES[normalize(profile)]["label"]
