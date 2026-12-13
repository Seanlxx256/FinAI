"""Event-sentence extraction for corporate actions other than cash dividends.

The rules are anchored on the event sentence (split/merger/spin-off wording),
then dates and numbers inside that sentence window are assigned roles by the
nearest label. This replaces the old whole-document window search that pulled
dates out of unrelated paragraphs.
"""
from __future__ import annotations

import re

MONTHS = "January February March April May June July August September October November December".split()
MONTH_RX = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?"
            r"|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?")
DATE_RX = re.compile(r"(" + MONTH_RX + r")\s+(\d{1,2}),?\s+(20\d\d)", re.I)
NUMWORD = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
           "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "twenty": 20}

SPLIT_RX = re.compile(r"(?:stock|share)\s+split|split\s+(?:of|its|effected)|"
                      r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty)"
                      r"\s*(?:-|–|:)?\s*(?:for|to)\s*(?:-|–|:)?\s*"
                      r"(\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty)"
                      r"\s*(?:-|–|:)?\s*(?:stock\s+)?split", re.I)

MERGER_RX = re.compile(r"(?:acqui(?:re|red|sition)|merg(?:er|ed|ing)|tender offer)", re.I)
SPIN_RX = re.compile(r"(?:spin[- ]?off|separation|distribution of .{0,40}shares)", re.I)

LABELS = {
    "record_date": re.compile(r"record date|of record|holders? of record", re.I),
    "pay_date": re.compile(r"payable|payment date|to be paid|will pay", re.I),
    "effective_date": re.compile(r"effective|effected|became effective|distributed|distribution date|"
                                  r"after the close of business on|or the close of business on", re.I),
    "market_effective_date": re.compile(r"split-adjusted|begin (?:trading|trading on)|began trading", re.I),
    "announcement_date": re.compile(r"announc|declar|approv|board of directors", re.I),
}


def _month(name):
    key = name.replace(".", "").strip().lower()[:3]
    for idx, month in enumerate(MONTHS, 1):
        if month.lower().startswith(key):
            return idx
    return 0


def dates_in(text: str) -> list[tuple[int, int, str]]:
    out = []
    for m in DATE_RX.finditer(text):
        month = _month(m.group(1))
        if not month:
            continue
        try:
            iso = f"{int(m.group(3)):04d}-{month:02d}-{int(m.group(2)):02d}"
        except ValueError:
            continue
        out.append((m.start(), m.end(), iso))
    return out


def classify_dates(window: str, *, max_distance: int = 140) -> dict:
    """Assign each date to the nearest PRECEDING label.

    A label that follows the date is only accepted when it is immediately after
    ("June 3, 2026, the Company announced"); otherwise a later sentence's label
    would steal an earlier date.
    """
    result: dict[str, str] = {}
    labels = [(m.start(), m.end(), key) for key, rx in LABELS.items() for m in rx.finditer(window)]
    for start, end, iso in dates_in(window):
        best = None
        for lstart, lend, key in labels:
            if lend <= start:
                distance = start - lend
                if distance <= max_distance and (best is None or distance < best[0]):
                    best = (distance, key)
        if best is None:
            for lstart, lend, key in labels:
                if lstart >= end:
                    distance = lstart - end
                    if distance <= 60 and (best is None or distance < best[0]):
                        best = (distance, key)
        if best and best[1] not in result:
            result[best[1]] = iso
    return result


def _date_after(window: str, keyword: re.Pattern, limit: int = 220) -> str:
    match = keyword.search(window)
    if not match:
        return ""
    for start, _end, iso in dates_in(window):
        if start >= match.end() and start - match.end() <= limit:
            return iso
    return ""


def _ratio(text: str) -> str:
    m = SPLIT_RX.search(text)
    if not m:
        return ""
    if m.group(1) and m.group(2):
        a_raw, b_raw = m.group(1).lower(), m.group(2).lower()
        a = int(a_raw) if a_raw.isdigit() else NUMWORD.get(a_raw, 0)
        b = int(b_raw) if b_raw.isdigit() else NUMWORD.get(b_raw, 0)
        if a and b:
            return f"{a}-for-{b}"
    return ""


def split_fields(text: str) -> dict:
    """Ratio plus role-labelled dates from the split sentences."""
    out: dict[str, str] = {}
    windows = []
    for match in SPLIT_RX.finditer(text):
        windows.append(text[max(0, match.start() - 350):match.end() + 500])
    for window in windows:
        ratio = _ratio(window)
        if ratio:
            out.setdefault("new_per_old", ratio)
        for key, value in classify_dates(window).items():
            out.setdefault(key, value)
        if out.get("new_per_old") and out.get("announcement_date") and (
                out.get("effective_date") or out.get("market_effective_date")):
            break
    return out


def merger_fields(text: str) -> dict:
    out: dict[str, str] = {}
    for match in MERGER_RX.finditer(text):
        window = text[max(0, match.start() - 300):match.end() + 600]
        amount = re.search(r"\$([\d,.]+)\s*(million|billion)", window, re.I)
        if amount:
            out.setdefault("cash_consideration", f"${amount.group(1)} {amount.group(2)}")
        target = re.search(r"(?:acquisition of|acquired|merger with|merges? with)\s+"
                           r"([A-Z][\w&.,' -]{2,60}?(?:Inc\.|Corp\.|LLC|Ltd\.|Company|"
                           r"Technologies|Group|Oy|plc|Limited))", window)
        if target:
            out.setdefault("target", target.group(1).strip())
        for key, value in classify_dates(window).items():
            if key in ("completion_date", "announcement_date"):
                out.setdefault(key, value)
            elif "complet" in window.lower() and key == "effective_date":
                out.setdefault("completion_date", value)
        completed = _date_after(window, re.compile(r"complet", re.I))
        if completed:
            out.setdefault("completion_date", completed)
    return out


def spin_fields(text: str) -> dict:
    out: dict[str, str] = {}
    for match in SPIN_RX.finditer(text):
        window = text[max(0, match.start() - 300):match.end() + 600]
        child = re.search(
            r"(?:spin[- ]?off of|separate|distribution of (?:all )?(?:of )?(?:the )?)\s*"
            r"([A-Z][\w&.,' -]{2,60}?(?:Inc\.|Corp\.|Corporation|LLC|Ltd\.|Limited|"
            r"Company|plc|Oy|Group|Technologies))", window)
        if child:
            out.setdefault("child_name", child.group(1).strip())
        for key, value in classify_dates(window).items():
            if key in ("completion_date", "effective_date"):
                out.setdefault("completion_date", value)
            elif key == "record_date":
                out.setdefault("record_date", value)
        completed = _date_after(window, re.compile(r"complet", re.I))
        if completed:
            out.setdefault("completion_date", completed)
    return out
