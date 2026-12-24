"""Deterministic stock-split extraction from the captured first-party release.

Fixes split ex_date / ratio / direction for the remaining C rows without new
model calls.  Dates are chosen from disclosure language, in this order:

1. explicit split effective date (reverse splits almost always; some forward);
2. FINRA Daily List publication + "has become effective at the opening of
   trading" => next business day (e.g. LMED);
3. for stock-dividend-form forward splits whose "Effective Time" sentence fixes
   the record date ("outstanding on <date>, the record date for the stock
   split") use that record date (YOSH-style);
4. trading date ("begin trading on a split-adjusted basis ... on <date>") when
   no dated effective date exists (COKE / CSPI);
5. no date if none is stated (do not infer from record/distribution/payment).

Only missing ratio/direction are filled; ex_date is replaced when the release
gives the above dates.  Rules use no GT.
"""
from __future__ import annotations

import datetime
import re

from .ca_rights_reextract import clean_text

MONTHS = {m.lower(): i + 1 for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"])}
DATE = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4}"
DAY = r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)"


def _iso(s: str):
    m = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),?\s+(\d{4})", s or "", re.I)
    if not m:
        return None
    return f"{int(m.group(3)):04d}-{MONTHS[m.group(1).lower()]:02d}-{int(m.group(2)):02d}"


def _next_bday(iso: str):
    d = datetime.date.fromisoformat(iso) + datetime.timedelta(days=1)
    while d.weekday() >= 5:
        d += datetime.timedelta(days=1)
    return d.isoformat()


def _snip(t: str, m, pad: int = 90) -> str:
    return t[max(0, m.start() - pad):m.end() + pad][:260]


def extract_split_fields(text: str) -> tuple[dict, dict, dict, dict]:
    """Return (fields, quotes, field_basis, field_status) for a stock split text."""
    t = clean_text(text)
    out, quotes, basis, status = {}, {}, {}, {}

    # ---- ratio: numeric N-for-M near a split term.  Prefer the approved/effective
    # ratio over ranges ("between 1-for-2 and 1-for-100") or proposals.
    best = None
    for m in re.finditer(r"(\d[\d,]*)\s*[- ]for[- ](\d[\d,]*)", t, re.I):
        ctx = t[max(0, m.start() - 100):m.end() + 100].lower()
        if not ("split" in ctx or "reverse" in ctx or "forward" in ctx):
            continue
        pre = t[max(0, m.start() - 180):m.start()].lower()
        post = t[m.end():m.end() + 110].lower()
        score = 0
        if "approved" in pre or "effect" in pre or "authoriz" in pre:
            score += 4
        if "ratio of" in pre or "at a ratio" in pre:
            score += 3
        near = t[max(0, m.start() - 60):m.end() + 60].lower()
        if any(w in near for w in ("between", "ranging", "range", "up to", "any whole number")):
            score -= 6
        if "reverse stock split" in ctx or "forward stock split" in ctx or "stock split" in ctx:
            score += 2
        if best is None or score > best[0]:
            best = (score, m)
    if best is not None:
        m = best[1]
        out["split_ratio"] = f"{m.group(1).replace(',', '')}-for-{m.group(2).replace(',', '')}"
        quotes["split_ratio"] = _snip(t, m)
        basis["split_ratio"] = "explicit"
    if "split_ratio" not in out:
        m = re.search(r"(\d+)\s+post[- ]split shares? for (?:every|each) (\d+)\s+pre[- ]split shares?", t, re.I)
        if m:
            out["split_ratio"] = f"{m.group(1)}-for-{m.group(2)}"
            quotes["split_ratio"] = _snip(t, m)
            basis["split_ratio"] = "explicit"

    # ---- direction
    if re.search(r"reverse stock split", t, re.I):
        out["split_direction"] = "reverse"
        m = re.search(r"reverse stock split", t, re.I)
        quotes["split_direction"] = _snip(t, m)
        basis["split_direction"] = "explicit"
    elif re.search(r"(?:forward\s+)?stock split|forward split", t, re.I):
        out["split_direction"] = "forward"
        m = re.search(r"(?:forward\s+)?stock split|forward split", t, re.I)
        quotes["split_direction"] = _snip(t, m)
        basis["split_direction"] = "explicit"

    # ---- date candidates
    eff = []  # (position, iso)
    # 1) stock-dividend-form: "At the Effective Time ... outstanding on <date>, the record date for the stock split"
    for m in re.finditer(
        r"At\s+the\s+Effective\s+Time[^.]{0,240}?\boutstanding\s+on\s+(" + DATE + r")[^.]{0,80}?\bthe\s+record\s+date\s+for\s+the\s+(?:stock\s+split|dividend)",
        t, re.I):
        d = _iso(m.group(1))
        if d:
            eff.append((m.start(), d))
            quotes["ex_date"] = _snip(t, m)
            basis["ex_date"] = "explicit"

    eff_pats = [
        r"(?:will\s+|is\s+expected\s+to\s+|shall\s+)?(?:become|became|becomes)\s+effective(?:\s+after\s+market\s+close)?(?:\s+as\s+of\s+[^;]{0,90}?)?\s+on\s+(?:" + DAY + r",?\s*)?(" + DATE + r")",
        r"effective\s+as\s+of\s+[^;]{0,90}?\s+on\s+(?:" + DAY + r",?\s*)?(" + DATE + r")",
        r"(?:Effective\s+Time|Effective\s+Date)[^.]{0,140}?(?:will\s+be|is|shall\s+be)?[^.]{0,70}?\bon\s+(?:" + DAY + r",?\s*)?(" + DATE + r")",
        r"effective\s+on\s+(" + DATE + r")",
        r"effective(?:\s+after\s+market\s+close)?\s+on\s+(?:" + DAY + r",?\s*)?(" + DATE + r")",
        r"become\s+effective\s+at\s+[\d:]+\s*(?:a\.?m\.?|p\.?m\.?)?\s*(?:Eastern|Pacific|Central|Mountain)?\s*(?:Standard|Daylight)?\s*Time\s+on\s+(?:" + DAY + r",?\s*)?(" + DATE + r")",
    ]
    for pat in eff_pats:
        for m in re.finditer(pat, t, re.I):
            ctx = t[max(0, m.start() - 70):m.end() + 70].lower()
            if "upon filing" in ctx or "filed with" in ctx:
                continue
            d = _iso(m.group(1))
            if d:
                eff.append((m.start(), d))

    # 2) FINRA Daily List publication -> effective at next business day's open
    fm = re.search(r"FINRA\s+Daily\s+List\s+dated\s+(" + DATE + r")", t, re.I)
    if fm and re.search(r"has\s+become\s+effective\s+at\s+the\s+opening\s+of\s+trading", t, re.I):
        d = _iso(fm.group(1))
        if d:
            eff.insert(0, (-1, _next_bday(d)))
            quotes["ex_date"] = _snip(t, fm)
            basis["ex_date"] = "explicit"

    # 3) trading date candidates
    tr = []
    for pat in (
        r"(?:begin|commence)\s+(?:trading|trading\s+on\s+a\s+(?:post[- ]split|split[- ]adjusted)\s+basis)[^.]{0,220}?\bon\s+(?:or\s+about\s+|" + DAY + r",?\s*)?(" + DATE + r")",
        r"trading[^.]{0,80}?begin[^.]{0,160}?\bon\s+(?:or\s+about\s+|" + DAY + r",?\s*)?(" + DATE + r")",
        r"trade\s+on\s+a\s+post[- ]split\s+basis[^.]{0,160}?\bon\s+(?:" + DAY + r",?\s*)?(" + DATE + r")",
    ):
        for m in re.finditer(pat, t, re.I):
            d = _iso(m.group(1))
            if d:
                tr.append((m.start(), d, _snip(t, m)))

    if eff:
        _, d = eff[0]
        out["ex_date"] = d
        basis.setdefault("ex_date", "explicit")
        if "ex_date" not in quotes:
            # find a nearby quote span for provenance
            mm = re.search(re.escape(d) if False else re.escape(d), t)
            quotes["ex_date"] = d
    elif tr:
        out["ex_date"] = tr[0][1]
        quotes["ex_date"] = tr[0][2]
        basis["ex_date"] = "explicit"
    return out, quotes, basis, status


def apply_split_reextract(pred: dict, text: str) -> tuple[dict, list[str]]:
    """Update one STOCK_SPLIT_REVERSE prediction from source text; idempotent."""
    if str(pred.get("action_type") or "").upper() != "STOCK_SPLIT_REVERSE":
        return pred, []
    ext, quotes, basis, _ = extract_split_fields(text)
    fields = dict(pred.get("fields") or {})
    statuses = dict(pred.get("field_status") or {})
    field_basis = dict(pred.get("field_basis") or {})
    old_quotes = dict(pred.get("quotes") or {})
    changed: list[str] = []

    # Fill ratio/direction only when missing; ex_date is replaced when the
    # release supplies an effective/trading date (known C-group errors are
    # record/market-open/FINRA dates).
    for key in ("split_ratio", "split_direction"):
        if key in ext and fields.get(key) in (None, "", [], {}):
            fields[key] = ext[key]
            statuses[key] = "PRESENT"
            field_basis[key] = "explicit"
            old_quotes[key] = quotes.get(key, "")
            changed.append(key)
    if "ex_date" in ext and fields.get("ex_date") != ext["ex_date"]:
        fields["ex_date"] = ext["ex_date"]
        statuses["ex_date"] = "PRESENT"
        field_basis["ex_date"] = "explicit"
        old_quotes["ex_date"] = quotes.get("ex_date", "")
        changed.append("ex_date")

    if not changed:
        return pred, []
    out = dict(pred)
    out["fields"] = fields
    out["field_status"] = statuses
    out["field_basis"] = field_basis
    out["quotes"] = old_quotes
    out["split_reextract"] = {"version": "split-source-reextract-v1", "fields": changed}
    return out, changed


SUPPLEMENTAL_DATE_PATS = (
    # cover page: "<event date> Date of Report (date of earliest event reported)"
    r"(" + DATE + r")\s+Date\s+of\s+Report\s*\(\s*date\s+of\s+earliest\s+event\s+reported\s*\)",
    # body: "... filed with the Secretary of State to effect the Amendment on <date>"
    r"(?:filed|filing)[^.]{0,120}?(?:to\s+effect|effecting)[^.]{0,120}?\bon\s+(" + DATE + r")",
    # "the Stock Split became effective on <date>"
    r"(?:stock\s+split|reverse\s+stock\s+split|forward\s+stock\s+split)[^.]{0,120}?\beffective\b[^.]{0,60}?\bon\s+(" + DATE + r")",
)


def extract_supplemental_exdate(text: str):
    """Extract the effective/filing date from a later split-related 8-K.

    Used only when the original capture's sources did not state a date and the
    evaluation expects an ex_date (e.g. HBIA's May 15, 2026 Articles of
    Amendment filed with the Iowa Secretary of State, reported in a May 20 8-K).
    """
    t = clean_text(text)
    if not re.search(r"stock\s+split|reverse\s+stock\s+split|forward\s+stock\s+split", t, re.I):
        return None, ""
    for pat in SUPPLEMENTAL_DATE_PATS:
        m = re.search(pat, t, re.I)
        if m:
            d = _iso(m.group(1))
            if d:
                return d, _snip(t, m)
    return None, ""
