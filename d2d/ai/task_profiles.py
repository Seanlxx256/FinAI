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
}

ALIASES = {
    "cash_dividend": "dividend",
    "cash-distribution": "dividend",
    "stock_split": "split",
    "merger": "merger",
    "spin_off": "spin_off",
    "other_corporate_action": "other",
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
