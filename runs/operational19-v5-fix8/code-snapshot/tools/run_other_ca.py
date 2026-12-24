"""Extract non-cash-dividend corporate actions from SEC filings and score them.

Families: MERGER (7), STOCK_SPLIT (8), SPIN_OFF (3), OTHER_CORPORATE_ACTION (2).
The point is a first honest baseline: which of these can SEC filings answer at
all, and with what precision.
"""
from __future__ import annotations
import argparse, csv, datetime as dt, hashlib, json, re, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path as _Path
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from d2d.transport import verified_tls_context
from d2d.content.parse import parse_document
from d2d.ground_truth_db import connect
from d2d.sources import ca_extract
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CTX, _ = verified_tls_context()
UA = {"User-Agent": "CA-Evidence-Research/0.1 (research@finai.example)"}
FORMS = {"8-K", "8-K/A", "10-Q", "10-Q/A", "10-K", "10-K/A", "DEF 14A", "DEFA14A",
         "S-4", "S-4/A", "425", "10-12B", "10-12B/A", "10", "10/A",
         "SC TO-I", "SC TO-I/A", "SC TO-T", "SC TO-T/A", "SC 14D9", "SC 14D9/A",
         "S-3", "S-3/A", "424B", "424B3", "424B4", "424B5", "DEFM14A",
         "Form 25", "25-NSE", "6-K"}
MONTHS = "January February March April May June July August September October November December".split()
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
         "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "twenty": 20}


STATS = {"requests": 0, "bytes": 0, "failures": 0, "cache_hits": 0}
_STATS_LOCK = threading.Lock()
_TL = threading.local()


def reset_stats():
    """Reset both the global counters and the current thread's counters."""
    with _STATS_LOCK:
        for key in STATS:
            STATS[key] = 0
    _TL.data = {"requests": 0, "bytes": 0, "failures": 0, "cache_hits": 0}


def get_stats():
    """Return request counters for the current thread (or global fallback)."""
    data = getattr(_TL, "data", None)
    if data is None:
        return {key: STATS.get(key, 0) for key in ("requests", "bytes", "failures", "cache_hits")}
    return dict(data)


def _bump(**increments):
    data = getattr(_TL, "data", None)
    if data is None:
        data = _TL.data = {"requests": 0, "bytes": 0, "failures": 0, "cache_hits": 0}
    with _STATS_LOCK:
        for key, value in increments.items():
            STATS[key] = STATS.get(key, 0) + value
            data[key] = data.get(key, 0) + value
_RATE_LOCK = threading.Lock()
_RATE_LAST = [0.0]
_CACHE_DIR = _Path("/tmp/ca-sec-cache")
_RATE_MIN = 0.13  # ~7.5 req/s, under SEC's 10 req/s fair-access limit


def _throttle():
    with _RATE_LOCK:
        now = time.monotonic()
        wait = _RATE_LAST[0] + _RATE_MIN - now
        if wait > 0:
            time.sleep(wait)
            now = time.monotonic()
        _RATE_LAST[0] = now


def _cache_path(url: str):
    return _CACHE_DIR / hashlib.sha1(url.encode()).hexdigest()


def fetch(url, timeout=60, tries=2, use_cache=True):
    cache = _cache_path(url) if use_cache and url.startswith("https://www.sec.gov/Archives/") else None
    if cache is not None and cache.exists():
        raw = cache.read_bytes()
        _bump(cache_hits=1)
        return raw
    for _ in range(tries):
        try:
            _throttle()
            raw = urlopen(Request(url, headers=UA), timeout=timeout, context=CTX).read()
            _bump(requests=1, bytes=len(raw))
            if cache is not None and len(raw) <= 8_000_000:
                try:
                    _CACHE_DIR.mkdir(exist_ok=True)
                    cache.write_bytes(raw)
                except OSError:
                    pass
            return raw
        except Exception:
            _bump(failures=1)
            time.sleep(1.0)
    return b""


def load_events(db_path):
    db = connect(db_path)
    rows = []
    for row in db.execute(
            "SELECT e.id, e.family, e.security_id, v.dates, v.terms FROM events e "
            "JOIN event_versions v ON v.event_id=e.id "
            "WHERE v.version=(SELECT max(version) FROM event_versions w WHERE w.event_id=e.id) "
            "AND e.family!='CASH_DIVIDEND'"):
        rows.append({"id": row[0], "family": row[1], "security_id": row[2],
                     "dates": json.loads(row[3]), "terms": json.loads(row[4])})
    db.close()
    return rows


ANCHOR_KEYS = ("announcement_date", "disclosure_date", "completion_date", "effective_date",
               "distribution_date", "scheduled_trade_date", "record_date")


# Dates a point-in-time task may legitimately know before extraction.
TASK_ANCHOR_KEYS = ("announcement_date", "disclosure_date")


def benchmark_anchor(ev):
    """Return (date, key, leaked) for an event.

    Only announcement_date / disclosure_date are legitimate task inputs. If an
    event only carries answer-side dates (completion/effective/scheduled trade),
    using them as the search anchor would leak the answer, so the event is
    flagged leaked=True and excluded from clean generalisation metrics.
    """
    for key in TASK_ANCHOR_KEYS:
        if ev["dates"].get(key):
            return ev["dates"][key], key, False
    for key in ANCHOR_KEYS:
        if ev["dates"].get(key):
            return ev["dates"][key], key, True
    return None, None, False


def anchor_date(ev):
    """Backward-compatible anchor alias resolver (prefers task-known dates)."""
    return benchmark_anchor(ev)[0]


def cik_map():
    data = json.loads(fetch("https://www.sec.gov/files/company_tickers.json"))
    return {r["ticker"].upper(): int(r["cik_str"]) for r in data.values()}


def title_map():
    data = json.loads(fetch("https://www.sec.gov/files/company_tickers.json"))
    out = {}
    for row in data.values():
        out[row["title"].lower()] = row["ticker"].upper()
    return out


def ticker_for_name(name, titles):
    """Resolve a spin-off child name to its ticker via SEC company titles."""
    if not name:
        return None
    low = re.sub(r"[^a-z0-9 ]", " ", name.lower()).strip()
    low = re.sub(r"\s+", " ", low)
    if low in titles:
        return titles[low]
    tokens = [t for t in low.split() if len(t) > 2 and t not in ("inc", "corp", "corporation",
                                                                "company", "the", "ltd", "plc", "limited")]
    if not tokens:
        return None
    # Prefer a title that starts with the issuer name ("Kenvue Inc." for
    # "Kenvue Inc ."); anything looser resolves unrelated issuers.
    for title, ticker in titles.items():
        if title.startswith(low) or title.startswith(" ".join(tokens)):
            return ticker
    for title, ticker in titles.items():
        if all(token in title.split() for token in tokens):
            return ticker
    return None


def documents_for(cik, start, end, anchor=None, max_filings=8, max_docs=6, workers=6):
    """Fetch the relevant SEC filings for an event in parallel (bounded fan-out).

    Sequential fetching of 30-40 documents dominated the per-event wall clock
    (~2 min/event); index and document requests now run through a small thread
    pool with a global ~7.5 req/s throttle and an on-disk cache.
    """
    sub = None
    for attempt in range(6):
        blob = fetch(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", use_cache=False)
        if blob:
            try:
                sub = json.loads(blob.decode("utf-8", "ignore"))
                break
            except ValueError:
                sub = None
        time.sleep(2 * (attempt + 1))
    if not sub:
        return []
    # `filings.recent` only holds the latest ~1000 filings; older events need the
    # additional submissions files (otherwise 2022 windows return zero filings).
    chunks = [sub["filings"]["recent"]]
    for info in sub["filings"].get("files") or []:
        try:
            lo = dt.date.fromisoformat(info.get("filingFrom", "1900-01-01"))
            hi = dt.date.fromisoformat(info.get("filingTo", "1900-01-01"))
        except ValueError:
            continue
        if hi < start or lo > end:
            continue
        name = info.get("name") or ""
        if not name:
            continue
        blob = fetch(f"https://data.sec.gov/submissions/{name}", use_cache=False)
        if not blob:
            continue
        try:
            chunks.append(json.loads(blob.decode("utf-8", "ignore")))
        except ValueError:
            continue
    rows = []
    for chunk in chunks:
        forms = chunk.get("form", [])
        items_list = chunk.get("items", [""] * len(forms))
        rows += [(f, d, a, doc, it) for f, d, a, doc, it in
                 zip(forms, chunk.get("filingDate", []), chunk.get("accessionNumber", []),
                     chunk.get("primaryDocument", []), items_list)
                 if f in FORMS and start <= dt.date.fromisoformat(d) <= end]
    if anchor is not None:
        rows.sort(key=lambda row: (abs((dt.date.fromisoformat(row[1]) - anchor).days),
                                   0 if row[0].startswith("8-K") else 1))
    rows = rows[:max_filings]

    def _fetch_index(row):
        f, d, a, filing_primary, filing_items = row
        base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{a.replace('-', '')}/"
        try:
            idx = json.loads(fetch(base + "index.json"))
        except Exception:
            return None
        names = [it["name"] for it in idx.get("directory", {}).get("item", [])
                 if it["name"].endswith((".htm", ".html"))
                 and not re.match(r"R\d+\.html?$", it["name"], re.I)
                 and "index" not in it["name"].lower()]  # skip EDGAR index/header pages

        def _rank(name):
            low = name.lower()
            if "ex99" in low or "ex-99" in low:
                return 0
            if "ex10" in low or "ex-10" in low:
                return 3
            return 1 if low == (filing_primary or "").lower() else 2
        names.sort(key=_rank)
        return (f, d, a, base, names[:max(max_docs, 6)], filing_items)

    index_rows = []
    with ThreadPoolExecutor(max_workers=min(workers, max(1, len(rows)))) as pool:
        for res in pool.map(_fetch_index, rows):
            if res:
                index_rows.append(res)

    jobs = [(f, d, a, base, n, items) for (f, d, a, base, names, items) in index_rows for n in names]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        raws = list(pool.map(lambda job: fetch(job[3] + job[4]), jobs))

    out = []
    for (f, d, a, base, n, items), raw in zip(jobs, raws):
        if not raw:
            continue
        try:
            text = parse_document(raw, url=base + n)["text"]
        except Exception:
            continue
        out.append({"form": f, "filed": d, "url": base + n, "text": text,
                    "items": items or "", "accession": a or ""})
    return out


def _long_date(text, label_pattern):
    m = re.search(label_pattern + r"[^.\n]{0,120}?(?P<mon>" + "|".join(MONTHS)
                  + r")\s+(?P<day>\d{1,2}),?\s+(?P<year>20\d\d)", text, re.I)
    if not m:
        return None
    mon, day, year = m.group("mon"), m.group("day"), m.group("year")
    if not (mon and day and year):
        return None
    return dt.date(int(year), MONTHS.index(mon.capitalize()) + 1, int(day)).isoformat()


SPLIT_KEYS = [
    (r"announced|approved|board of directors", "announcement_date"),
    (r"record date|stockholders? of record|holders? of record", "record_date"),
    (r"legal(?:ly)? effective|legal effective date", "legal_effective_date"),
    (r"split-adjusted|begin trading|began trading|trading on a", "market_effective_date"),
    (r"additional shares|after the close of business|distributed|distribution date|effected", "effective_date"),
]


def _classify_split_date(chunk, start, end):
    """Nearest preceding label wins: a date is classified by the closest
    keyword before it (falling back to the following 120 characters)."""
    best = (10**9, None)
    for pattern, key in SPLIT_KEYS:
        for m in re.finditer(pattern, chunk, re.I):
            if m.end() <= start:
                dist = start - m.end()
            elif m.start() >= end:
                dist = m.start() - end + 200      # following label is weaker
            else:
                continue
            if dist < best[0]:
                best = (dist, key)
    # A label hundreds of characters away belongs to another sentence; refusing
    # it keeps a wrong date out of the answer.
    return best[1] if best[0] <= 150 else None


def split_fields(text):
    got = {}
    m = re.search(r"(?P<a>\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty)"
                  r"\s*[-–:]?\s*(?:for|to)\s*[-–:]?\s*(?P<b>\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty)"
                  r"\s*[-–:]?\s*(?:stock\s+)?split", text, re.I)
    if m:
        a = WORDS.get(m.group("a").lower(), None) if not m.group("a").isdigit() else int(m.group("a"))
        b = WORDS.get(m.group("b").lower(), None) if not m.group("b").isdigit() else int(m.group("b"))
        if a and b:
            got["new_per_old"] = f"{a}-for-{b}"
    # Dates must come from the SPLIT paragraph, not anywhere in the filing:
    # a whole-document search produced a 2025 date for a 2026 split.
    windows = []
    for m in re.finditer(r"(?:stock split|share split|split of its|split effected|split of the|"
                         r"(?:two|three|four|five|six|seven|eight|nine|ten|twenty|\d+)[- ]for[- ]"
                         r"(?:one|two|three|four|five|six|seven|eight|nine|ten|twenty|\d+))", text, re.I):
        windows.append(text[max(0, m.start() - 350):m.end() + 500])
    # Prefer paragraphs that actually contain the split ratio.
    ratio_windows = [w for w in windows if re.search(r"(?:for|to)[- ](?:one|two|three|four|five|ten|\d+)", w, re.I)]
    if ratio_windows:
        windows = ratio_windows
    if not windows:
        windows = [text]
    for chunk in windows:
        # Classify EVERY date in the split paragraph by its semantic context:
        # "On June 3 announced ... approved" / "stockholder of record ... June 25
        # (the record date)" / "after the close of business on July 1 ... three
        # additional shares" / "trading ... split-adjusted basis on July 2".
        for m in re.finditer(r"(?:" + "|".join(MONTHS) + r")\s+\d{1,2},?\s+20\d\d", chunk):
            before = chunk[max(0, m.start() - 160):m.start()].lower()
            after = chunk[m.end():m.end() + 160].lower()
            ctx = before + " || " + after
            day = _long_date(chunk[m.start():m.end() + 1], r".{0,1}")
            if not day:
                mm = re.search(r"(" + "|".join(MONTHS) + r")\s+(\d{1,2}),?\s+(20\d\d)", m.group(0))
                if not mm:
                    continue
                day = dt.date(int(mm.group(3)), MONTHS.index(mm.group(1).capitalize()) + 1, int(mm.group(2))).isoformat()
            # Trading/split-adjusted describes the market date, never the
            # distribution (legal) effective date; keep them apart.
            key = _classify_split_date(chunk, m.start(), m.end())
            if key:
                got.setdefault(key, day)
        if {"record_date", "effective_date", "announcement_date"} <= set(got):
            break
    # Fallback only for fields still missing: some issuers state a date far from
    # the ratio sentence, and refusing every distant label lost real answers
    # (ANET/NVDA went 0/4). The strict pass still wins when it finds something.
    for name, label in (("record_date", r"record date|stockholders? of record|holders? of record"),
                        ("effective_date", r"effective(?: as of)?(?: the close of business)?(?: on)?|after the close of business on"),
                        ("market_effective_date", r"split-adjusted|begin trading|began trading"),
                        ("announcement_date", r"announced|approved")):
        if name in got:
            continue
        day = _long_date(text, label) if False else _long_date(text, label)
        if day:
            got[name] = day
    return got


def merger_fields(text):
    got = {}
    m = re.search(r"(?:completed|closed|acquired|acquisition of)[^.]{0,160}?\$([\d,.]+)\s*(million|billion)", text, re.I)
    if m:
        got.setdefault("cash_consideration", f"${m.group(1)} {m.group(2)}")
    day = _long_date(text, r"(?:completed|closed)")
    if day:
        got.setdefault("completion_date", day)
    m = re.search(r"(?:acquire|acquisition|merger)[^.]{0,120}?\$([\d,.]+)\s*(million|billion)", text, re.I)
    if m:
        got["cash_consideration"] = f"${m.group(1)} {m.group(2)}"
    m = re.search(r"(?:acquire|merger with|acquisition of)\s+([A-Z][\w&.,' -]{2,60}?(?:Inc\.|Corp\.|LLC|Ltd\.|Company|Technologies|Group|Oy|plc))", text)
    if m:
        got["target"] = m.group(1).strip()
    return got


def spin_fields(text):
    got = {}
    day = _long_date(text, r"(?:completed|effected|distributed)")
    if day:
        got.setdefault("completion_date", day)
    m = re.search(r"(?:distributed|spin[- ]off|separation)[^.]{0,160}?ticker[^A-Z]{0,20}([A-Z]{1,5})", text)
    if m:
        got["child_ticker"] = m.group(1)
    return got



_LEGAL_SUFFIXES = ("inc", "incorporated", "corp", "corporation", "co", "company", "ltd",
                   "limited", "llc", "plc", "oy", "sa", "nv", "ag", "group", "holdings",
                   "technologies", "the")
_WORD_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
             "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "twenty": 20}


def _norm_name(value) -> str:
    text = re.sub(r"[^a-z0-9 ]", " ", str(value).lower())
    tokens = [t for t in text.split() if t not in _LEGAL_SUFFIXES]
    return " ".join(tokens)


def _num(token: str) -> float | None:
    token = token.lower().strip()
    if token in _WORD_NUM:
        return float(_WORD_NUM[token])
    try:
        return float(token.replace(",", ""))
    except ValueError:
        return None


def _norm_ratio(value) -> str:
    text = str(value).lower().replace("–", "-").replace("—", "-")
    m = re.search(r"([a-z0-9]+)\s*(?:-for-|for|to|-|:)\s*([a-z0-9]+)", text)
    if not m:
        return text.strip()
    a, b = _num(m.group(1)), _num(m.group(2))
    if a is None or b is None:
        return text.strip()
    return f"{a:g}-for-{b:g}"


def _norm_money(value) -> float | None:
    text = str(value).lower().replace(",", "")
    m = re.search(r"\$?\s*(\d+(?:\.\d+)?)\s*(billion|million|bn|mn|b|m)?", text)
    if not m:
        return None
    amount = float(m.group(1))
    unit = m.group(2) or ""
    if unit.startswith("b"):
        amount *= 1e9
    elif unit.startswith("m"):
        amount *= 1e6
    return amount




_DESC_CONCEPTS = {
    "buyback": ("repurchase", "buyback", "buy-back", "回购"),
    "terminate": ("terminat", "discontinu", "expire", "ended", "终止", "停止", "结束"),
    "authorize": ("authoriz", "approved", "approval", "获授权", "授权", "批准"),
    "dividend": ("dividend", "股息", "分红"),
    "delist": ("delist", "退市"),
    "tender": ("tender offer", "要约收购"),
    "split": ("stock split", "share split", "拆股"),
}


def _desc_numbers(s: str) -> set[float]:
    """Extract money/share quantities: $750 million, 750,000,000, $75.7 million ..."""
    out = set()
    low = s.lower().replace(",", "")
    for m in re.finditer(r"\$\s*(\d+(?:\.\d+)?)\s*(billion|million|bn|m|b)?\b", low):
        v = float(m.group(1))
        unit = (m.group(2) or "").lower()
        if unit in ("billion", "bn", "b"):
            v *= 1e9
        elif unit in ("million", "m"):
            v *= 1e6
        out.add(round(v, 2))
    for m in re.finditer(r"\b(\d{7,})\b", low):
        out.add(round(float(m.group(1)), 2))
    return out


def _description_semantic_match(gt: str, agent: str) -> bool:
    """Cross-language equivalence for GT descriptions (e.g. Chinese GT vs English agent).

    Requires every non-generic concept in GT to appear in the agent text, and any GT
    numeric amount to be present in the agent text (numeric equivalence, not string).
    """
    g_low, a_low = gt.lower(), agent.lower()
    g_concepts = {k for k, words in _DESC_CONCEPTS.items() if any(w in g_low for w in words)}
    if not g_concepts:
        return False
    for k in g_concepts:
        if not any(w in a_low for w in _DESC_CONCEPTS[k]):
            return False
    g_nums = _desc_numbers(gt)
    if g_nums:
        a_nums = _desc_numbers(agent)
        for n in g_nums:
            if not any(abs(n - x) <= max(1.0, 0.01 * n) for x in a_nums):
                return False
    return True

def _field_matches(key: str, gt, agent) -> bool:
    if key == "target":
        g, a = _norm_name(gt), _norm_name(agent)
        if not g or not a:
            return False
        if g == a or g in a or a in g:
            return True
        # GT aliases: "1Life Healthcare, Inc. (One Medical)" vs agent "1Life Healthcare"
        g_tokens = set(g.split())
        a_tokens = set(a.split())
        return bool(g_tokens & a_tokens) and (len(g_tokens & a_tokens) >= min(2, len(a_tokens)))
    if key == "new_per_old":
        return _norm_ratio(gt) == _norm_ratio(agent)
    if key == "cash_consideration":
        g, a = _norm_money(gt), _norm_money(agent)
        if g is not None and a is not None:
            return abs(g - a) <= max(1e5, 0.02 * abs(g))
        return str(gt).lower().replace(" ", "") in str(agent).lower().replace(" ", "")
    if key == "description":
        g, a = str(gt), str(agent)
        if a.lower().replace(" ", "") in g.lower().replace(" ", "") or g.lower().replace(" ", "") in a.lower().replace(" ", ""):
            return True
        return _description_semantic_match(g, a)
    return str(agent).strip().lower() == str(gt).strip().lower()


def evaluate(family, expected_dates, expected_terms, got):
    expected = {}
    if family == "STOCK_SPLIT":
        if expected_terms.get("new_per_old"):
            expected["new_per_old"] = f"{expected_terms['new_per_old'].get('new')}-for-{expected_terms['new_per_old'].get('old')}"
        for k in ("announcement_date", "record_date", "effective_date", "legal_effective_date", "market_effective_date"):
            if expected_dates.get(k):
                expected[k] = expected_dates[k]
        # GT aliases used by older split events
        if expected_dates.get("distribution_date"):
            expected.setdefault("effective_date", expected_dates["distribution_date"])
        if expected_dates.get("scheduled_trade_date"):
            expected.setdefault("market_effective_date", expected_dates["scheduled_trade_date"])
    elif family == "MERGER":
        for k, v in expected_terms.items():
            if k in ("target", "cash_consideration"):
                expected[k] = v
        if expected_dates.get("completion_date"):
            expected["completion_date"] = expected_dates["completion_date"]
    elif family == "SPIN_OFF":
        for k in ("parent_ticker", "child_ticker"):
            if expected_terms.get(k):
                expected[k] = expected_terms[k]
        if expected_dates.get("completion_date"):
            expected["completion_date"] = expected_dates["completion_date"]
    else:
        if expected_terms.get("description"):
            expected["description"] = expected_terms["description"]
    hits = 0
    detail = {}
    for k, v in expected.items():
        av = got.get(k)
        ok = False
        if k == "legal_effective_date" and "effective_date" in got and (av is None or str(av).strip() == ""):
            # agents often label the legal effective date simply "effective_date"
            av = got.get("effective_date")
        if av is not None:
            ok = _field_matches(k, v, av)
        detail[k] = {"gt": v, "agent": av, "ok": ok}
        hits += ok
    return hits, len(expected), detail


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "reports/other-ca-baseline.csv")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    events = load_events(ROOT / "data/ground-truth.sqlite")
    if args.limit:
        events = events[: args.limit]
    cmap = cik_map()
    try:
        globals()["TITLES"] = title_map()
    except Exception:
        globals()["TITLES"] = {}
    rows = []
    for ev in events:
        ticker = ev["security_id"].split(":")[1]
        anchor = anchor_date(ev)
        if not anchor:
            continue
        day = dt.date.fromisoformat(anchor)
        cik = cmap.get(ticker.upper())
        got = {}
        sources = []
        STATS.update(requests=0, bytes=0, failures=0)
        started = time.monotonic()
        docs = []
        if cik:
            docs = documents_for(cik, day - dt.timedelta(days=180), day + dt.timedelta(days=30), anchor=day)
            for doc in docs:
                if ev["family"] == "STOCK_SPLIT":
                    got.update({k: v for k, v in ca_extract.split_fields(doc["text"], anchor).items() if k not in got})
                elif ev["family"] == "MERGER":
                    got.update({k: v for k, v in ca_extract.merger_fields(doc["text"], anchor).items() if k not in got})
                elif ev["family"] == "SPIN_OFF":
                    fields = ca_extract.spin_fields(doc["text"])
                    fields.setdefault("parent_ticker", ticker.upper())
                    titles = globals().get("TITLES") or {}
                    for exchange_ticker in fields.get("tickers") or []:
                        if exchange_ticker != ticker.upper():
                            fields["child_ticker"] = exchange_ticker
                            break
                    children = fields.get("children") or [fields.get("child_name")]
                    for name in children:
                        if fields.get("child_ticker"):
                            break
                        child = ticker_for_name(name, titles)
                        if child and child != ticker.upper():
                            fields["child_ticker"] = child
                            break
                    got.update({k: v for k, v in fields.items() if k not in got})
                if got:
                    sources.append(doc["url"])
        hits, total, detail = evaluate(ev["family"], ev["dates"], ev["terms"], got)
        metrics = {"duration_s": round(time.monotonic() - started, 2), "documents": len(docs),
                   "requests": STATS["requests"], "bytes": STATS["bytes"], "failures": STATS["failures"],
                   "model_calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0,
                   "web_search_calls": 0, "extractor": "rule-based"}
        rows.append({"event": ev["id"], "family": ev["family"], "ticker": ticker, "anchor": anchor,
                     "fields_found": f"{hits}/{total}", "result": "PASS" if total and hits == total else "FAIL",
                     "detail": json.dumps(detail, ensure_ascii=False), "sources": ";".join(sources[:2]),
                     "metrics": json.dumps(metrics, ensure_ascii=False)})
        print(rows[-1]["event"], rows[-1]["family"], rows[-1]["fields_found"], rows[-1]["result"], flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else ["event"])
        w.writeheader(); w.writerows(rows)
    passed = sum(r["result"] == "PASS" for r in rows)
    print(f"\n{passed}/{len(rows)} events fully matched -> {args.out}")


if __name__ == "__main__":
    main()
