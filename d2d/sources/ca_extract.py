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
                      r"(?:\s+(?:forward|reverse|stock|share)){0,2}\s*(?:stock\s+)?split", re.I)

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


def _date_before(window: str, keyword: re.Pattern, limit: int = 60) -> str:
    """Dates immediately followed by their label: 'Feb 21, 2025 (Separation Date)'."""
    match = keyword.search(window)
    if not match:
        return ""
    best = ""
    for start, end, iso in dates_in(window):
        if end <= match.start() and match.start() - end <= limit:
            best = iso
    return best


def _ratio_from_match(match) -> str:
    """The ratio of THIS split mention (not the first one in the window)."""
    a_raw, b_raw = (match.group(1) or "").lower(), (match.group(2) or "").lower()
    if not a_raw or not b_raw:
        return ""
    a = int(a_raw) if a_raw.isdigit() else NUMWORD.get(a_raw, 0)
    b = int(b_raw) if b_raw.isdigit() else NUMWORD.get(b_raw, 0)
    return f"{a}-for-{b}" if a and b else ""


def _ratio(text: str) -> str:
    match = SPLIT_RX.search(text)
    return _ratio_from_match(match) if match else ""


def _distance_to_anchor(dates: dict, anchor: str) -> int:
    from datetime import date as _date
    try:
        target = _date.fromisoformat(anchor)
    except (TypeError, ValueError):
        return 10 ** 6
    best = 10 ** 6
    for value in dates.values():
        try:
            best = min(best, abs((_date.fromisoformat(value) - target).days))
        except (TypeError, ValueError):
            continue
    return best


def split_fields(text: str, anchor: str | None = None) -> dict:
    """Ratio plus role-labelled dates from the split sentences.

    Issuers mention earlier splits too (a 2021 4-for-1 next to a 2024
    10-for-1), so when an anchor date is known the window whose dates sit
    closest to it wins.
    """
    candidates = []
    matches = list(SPLIT_RX.finditer(text))
    for index, match in enumerate(matches):
        # Bound the window by the neighbouring split mentions so one sentence's
        # dates cannot be attributed to the next split.
        sentence_start = max(text.rfind(". ", 0, match.start()),
                             text.rfind("\n", 0, match.start())) + 1
        left = match.start() - 400 if index == 0 else max(matches[index - 1].end(), sentence_start)
        right = (matches[index + 1].start() if index + 1 < len(matches)
                 else min(len(text), match.end() + 800))
        window = text[max(0, min(left, match.start())):max(right, match.end())]
        fields: dict[str, str] = {}
        ratio = _ratio_from_match(match)
        if ratio:
            fields["new_per_old"] = ratio
        for key, value in classify_dates(window).items():
            fields.setdefault(key, value)
        if not fields:
            continue
        candidates.append(fields)
    if not candidates:
        return {}
    complete = [f for f in candidates
                if f.get("new_per_old") and f.get("announcement_date")
                and (f.get("effective_date") or f.get("market_effective_date"))]
    pool = complete or candidates
    if anchor:
        pool = sorted(pool, key=lambda f: _distance_to_anchor(f, anchor))
    best = dict(pool[0])
    # Fill still-missing fields from the remaining windows of the same event.
    for other in pool[1:]:
        if _distance_to_anchor(other, anchor or "") > 400:
            continue
        for key, value in other.items():
            best.setdefault(key, value)
    # Trading-start / record-holder sentences often sit outside the ratio
    # window (legal boilerplate in between), so scan for them explicitly.
    anchor_day = None
    if anchor:
        try:
            from datetime import date as _date
            anchor_day = _date.fromisoformat(anchor)
        except ValueError:
            anchor_day = None
    for sent in _sentences(text):
        low = sent.lower()
        dates = [iso for _s, _e, iso in dates_in(sent)]
        if not dates:
            continue
        if anchor_day is not None:
            dates = [iso for iso in dates
                     if abs((_date.fromisoformat(iso) - anchor_day).days) <= 45]
            if not dates:
                continue
        if "split-adjusted" in low:
            # the explicit "trading begins on a split-adjusted basis on DATE"
            # sentence is authoritative; pick the date nearest that phrase
            phrase = low.find("split-adjusted")
            raw_dates = dates_in(sent)
            if raw_dates:
                nearest = min(raw_dates, key=lambda item: min(abs(item[0] - phrase), abs(item[1] - phrase)))
                best["market_effective_date"] = nearest[2]
        if ("record holder" in low or "holders of record" in low) and \
                ("close of market" in low or "as of" in low) and not best.get("record_date"):
            best["record_date"] = dates[0]
        if "record holder" in low and "close of market" in low:
            # the record-holder sentence is authoritative over dividend side dates
            best["record_date"] = dates[0]
    return best


def _expand_acronym(target: str, text: str) -> str:
    """Resolve a short acronym target ("ACME") to its defined full name
    ("Acme Widgets Corporation") when the document defines it."""
    if not target or len(target) > 6 or not target.isupper():
        return target
    definition = re.search(
        r"([A-Z][A-Za-z0-9&.,'\- ]{3,60}?)\s*(?:\(|,?\s*(?:or|d/b/a)\s+)[\"\u201c']?"
        + re.escape(target) + r"[\"\u201d']?\s*[),]", text)
    if definition:
        return definition.group(1).strip(" ,.")
    return target


def _sentence_target(sentence: str) -> str:
    intro = re.search(r"(?:acquisition of|acquired|merger with|merges? with|acquire|purchase of|buyout of)\s+",
                      sentence, re.I)
    if not intro:
        return ""
    rest = sentence[intro.end():].strip()
    m = re.match(r"([A-Z0-9][\w&.,'()\-]*(?:\s+[A-Z][\w&.,'()\-]*){0,7})", rest)
    if not m:
        return ""
    words = m.group(1).strip(" ,.").split()
    while words and words[-1].lower() in ("for", "on", "in", "at", "from", "by", "to", "of", "and", "the", "a", "an"):
        words.pop()
    return " ".join(words)


def _sentence_cash(sentence: str) -> str:
    if re.search(r"termination fee|break fee|reverse termination", sentence, re.I):
        return ""
    # Prefer the cash portion when a sentence separates total vs cash consideration
    m = re.search(r"cash consideration(?:\s+of|\s+totaling|\s+was)?(?:\s+approximately)?\s*\$?\s*"
                  r"([\d,.]+)\s*(million|billion)", sentence, re.I)
    if not m:
        m = re.search(r"\$\s*([\d,.]+)\s*(million|billion)", sentence, re.I)
    if not m:
        return ""
    amount = m.group(1).replace(",", "")
    return f"${amount} {m.group(2).lower()}"


_TARGET_NOISE = ("asset", "liability", "goodwill", "intangible", "business combination", "company's")


def _valid_target(name: str) -> bool:
    if not name or len(name) < 2:
        return False
    # Reject pure numbers / percentages like "100" from "acquire 100% of ..."
    if not re.search(r"[A-Za-z]{2,}", name):
        return False
    low = name.lower()
    if any(word in low for word in _TARGET_NOISE):
        return False
    if name.upper() == name and len(name) > 3:  # ALL CAPS headings like "INTANGIBLE ASSETS"
        return False
    return True


_ABBREV_RX = re.compile(r"\b(Inc|Corp|Co|Ltd|LLC|U\.S|No|Bros)\.", re.I)


def _sentences(text: str) -> list[str]:
    """Split sentences without breaking on legal-name abbreviations (Inc./Corp.)."""
    protected = _ABBREV_RX.sub(lambda m: m.group(0)[:-1] + "\u0001", text)
    parts = re.split(r"(?<=[.;])\s+|\n+", protected)
    return [part.replace("\u0001", ".") for part in parts]


def _merger_scope(text: str) -> str:
    """Narrow an 8-K to its Item 2.01 section (completion of acquisition)."""
    m = re.search(r"Item\s*2\.01\b", text, re.I)
    if not m:
        return text
    section = text[m.start():m.start() + 7000]
    nxt = re.search(r"\n\s*Item\s*\d\.\d\d\b", section[20:], re.I)
    if nxt:
        section = section[:20 + nxt.start()]
    return section


def _merger_candidates(text: str, target_anchor):
    from datetime import date as _date
    sentences = _sentences(text)
    candidates = []
    for idx, sent in enumerate(sentences):
        if not MERGER_RX.search(sent):
            continue
        target = _sentence_target(sent)
        if target:
            target = _expand_acronym(target, text)
        if not _valid_target(target):
            target = ""
        cash = _sentence_cash(sent)
        completion = ""
        # "completed/closed/consummated" or simply "acquired X on <date>"
        if re.search(r"complet|closed|consummat|\bacquired\b", sent, re.I):
            dates = [iso for _s, _e, iso in dates_in(sent)]
            if dates:
                completion = dates[0]
        following = " ".join(sentences[idx:idx + 2])
        if not cash:
            cash = _sentence_cash(following)
        if target or cash or completion:
            candidates.append({"target": target, "cash_consideration": cash,
                               "completion_date": completion})
    return candidates, sentences


def merger_fields(text: str, anchor: str | None = None) -> dict:
    """Bind target, cash consideration and completion date inside the same
    sentence. When an anchor date is known, candidates whose completion date is
    closest to it win, so older deals (same document, prior years) are ignored.
    If the document is an 8-K with an Item 2.01 section, that section is scanned
    first and preferred."""
    from datetime import date as _date
    target_anchor = None
    if anchor:
        try:
            target_anchor = _date.fromisoformat(anchor)
        except ValueError:
            target_anchor = None
    scope = _merger_scope(text)
    candidates, sentences = _merger_candidates(scope, target_anchor)
    if not candidates and scope != text:
        candidates, sentences = _merger_candidates(text, target_anchor)
    out: dict[str, str] = {}
    if not candidates:
        return out

    def score(c):
        distance = 1000
        if target_anchor and c["completion_date"]:
            try:
                distance = abs((_date.fromisoformat(c["completion_date"]) - target_anchor).days)
            except ValueError:
                distance = 1000
        elif target_anchor:
            distance = 999  # no completion evidence: mildly penalised
        return (-distance,
                bool(c["completion_date"]) * 2 + bool(c["target"]) + bool(c["cash_consideration"]))

    for cand in sorted(candidates, key=score, reverse=True):
        for key in ("target", "cash_consideration", "completion_date"):
            if cand[key] and key not in out:
                out[key] = cand[key]
    if "completion_date" not in out:
        for sent in sentences:
            if re.search(r"complet", sent, re.I):
                for _s, _e, iso in dates_in(sent):
                    out["completion_date"] = iso
                    break
            if "completion_date" in out:
                break
    if "completion_date" not in out:
        # Deal sentences often state "On February 6, 2026 (the "acquisition date"), ... acquired ..."
        for sent in sentences:
            if re.search(r"acquisition date|acquired .{0,80} on |completed .{0,80} on ", sent, re.I):
                for _s, _e, iso in dates_in(sent):
                    out["completion_date"] = iso
                    break
            if "completion_date" in out:
                break
    if "completion_date" not in out:
        # "completed ... on <date>" may span a line break; bounded forward lookup
        fallback = _date_after(scope, re.compile(r"complet(?:ed|ion)", re.I), limit=240)
        if fallback:
            out["completion_date"] = fallback
    # If the sentence naming the target also states the "acquisition date"/"acquired ... on",
    # prefer that date over a later litigation/court date elsewhere in the same note.
    if out.get("target"):
        _tok = out["target"].split()[0].lower()
        for sent in sentences:
            if _tok and _tok in sent.lower() and re.search(r"acquisition date|acquired .{0,80} on ", sent, re.I):
                _ds = [iso for _s, _e, iso in dates_in(sent)]
                if _ds:
                    out["completion_date"] = _ds[0]
                    break
    explicit_cash = re.search(
        r"cash consideration(?:\s+of|\s+totaling|\s+was)?(?:\s+approximately)?\s*\$\s*"
        r"([\d,.]+)\s*(million|billion)", text, re.I)
    if explicit_cash and out.get("target"):
        # explicit "cash consideration" wins over a "total consideration" figure
        out["cash_consideration"] = (f"${explicit_cash.group(1).replace(',', '')} "
                                     f"{explicit_cash.group(2).lower()}")
    if "cash_consideration" not in out and out.get("target"):
        # cash may sit in the same paragraph as the target, not the same sentence
        idx = scope.find(out["target"])
        if idx >= 0:
            window = scope[max(0, idx - 200): idx + 500]
            if not re.search(r"termination fee|break fee", window, re.I):
                m = re.search(r"\$\s*([\d,.]+)\s*(million|billion)", window, re.I)
                if m:
                    out["cash_consideration"] = f"${m.group(1).replace(',', '')} {m.group(2).lower()}"
    return out


def pick_spin_completion(candidates, anchor: str | None) -> str:
    """Pick the spin-off completion date closest to the task anchor from dates
    found in completion announcements and completion sentences."""
    from datetime import date as _date
    if not anchor:
        return ""
    try:
        target = _date.fromisoformat(anchor)
    except ValueError:
        return ""
    best = None
    for value in candidates:
        try:
            day = _date.fromisoformat(value)
        except (TypeError, ValueError):
            continue
        key = (abs((day - target).days), value)
        if best is None or key < best:
            best = key
    return best[1] if best else ""


def pick_merger(candidates, anchor: str | None) -> dict:
    """Choose the cross-document merger candidate.

    candidates: list of (filed_iso, merger_fields_dict). A candidate whose
    completion date sits within [-7, +45] days of the task anchor wins; among
    those, confirmation filings (filed on/after the anchor) beat earlier ones.
    Older deals elsewhere in the document set are ignored.
    """
    from datetime import date as _date
    if not anchor:
        return {}
    try:
        target = _date.fromisoformat(anchor)
    except ValueError:
        return {}
    valid = []
    for filed, fields in candidates:
        cd = fields.get("completion_date")
        if not cd:
            continue
        try:
            done = _date.fromisoformat(cd)
        except ValueError:
            continue
        delta = abs((done - target).days)
        if delta <= 45 and target - __import__("datetime").timedelta(days=7) <= done <= target + __import__("datetime").timedelta(days=45):
            valid.append((0 if filed >= anchor else 1, delta, fields))
    if not valid:
        return {}
    valid.sort(key=lambda item: (item[0], item[1]))
    return dict(valid[0][2])


def spin_fields(text: str) -> dict:
    out: dict[str, str] = {}
    for match in SPIN_RX.finditer(text):
        window = text[max(0, match.start() - 300):match.end() + 600]
        entity = (r"([A-Z][\w&.,'() -]{2,60}?(?:Inc\s*\.?|Corp\s*\.?|Corporation|LLC|"
                  r"Ltd\s*\.?|Limited|Company|plc|Oy|Group|Technologies)\b)")
        # The child is introduced in several ways: "spin-off of X", "known as
        # X", or "separation of X". Collect every candidate; the caller resolves
        # the one that maps to a real ticker different from the parent.
        names = []
        for pattern in (r"(?:spin[- ]?off of|separation of|distribution of)\s+" + entity,
                        r"(?:known as|will be named|to be named|named)\s+" + entity,
                        entity):
            for match in re.finditer(pattern, window):
                name = match.group(1).strip(" ,.")
                if name and name.lower() not in {n.lower() for n in names}:
                    names.append(name)
        if names:
            out.setdefault("child_name", names[0])
            out["children"] = names[:6]
        # Press releases often carry the child's ticker inline: "Acme Inc. (NYSE: ACME)".
        tickers = re.findall(r"\((?:NYSE|Nasdaq|TSX|TSXV)\s*:\s*([A-Z]{1,5})\)", window)
        if tickers:
            out["tickers"] = list(dict.fromkeys(tickers))[:4]
        for key, value in classify_dates(window).items():
            if key in ("completion_date", "effective_date"):
                out.setdefault("completion_date", value)
            elif key == "record_date":
                out.setdefault("record_date", value)
        completed = _date_after(window, re.compile(r"complet", re.I))
        if completed:
            out.setdefault("completion_date", completed)
    return out
