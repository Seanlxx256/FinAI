#!/usr/bin/env python3
"""Unified CA task runner.

Runs one event of any CA family through the same first-party document set and,
optionally, one LLM pass driven by d2d/ai/task_profiles.py. Rule extraction from
ca_extract.py is the deterministic baseline; the LLM only runs when the rule pass
has not filled the family's core fields, and every extracted field carries the
source document URL + supporting sentence as evidence.

Usage:
  python3 tools/run_ca_agent.py --llm                    # all non-dividend events
  python3 tools/run_ca_agent.py --only crwd-split-20260701 --llm
  python3 tools/run_ca_agent.py --llm --workers 4
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tools.run_other_ca as base  # noqa: E402
from d2d.ai import task_profiles  # noqa: E402
from d2d import ca_pilot  # noqa: E402
from d2d.sources import ca_extract  # noqa: E402

RULE = {"STOCK_SPLIT": ca_extract.split_fields, "MERGER": ca_extract.merger_fields,
        "SPIN_OFF": ca_extract.spin_fields, "BUYBACK": ca_pilot.extract_buyback}
PROFILE = {"STOCK_SPLIT": "split", "MERGER": "merger", "SPIN_OFF": "spin_off",
           "BUYBACK": "buyback",
           "OTHER_CORPORATE_ACTION": "other", "CASH_DIVIDEND": "dividend"}
FIELD_LABELS = {
    "ticker": "Ticker", "new_per_old": "Split ratio", "announcement_date": "Announcement date",
    "record_date": "Record date", "pay_date": "Pay date", "effective_date": "Effective date",
    "legal_effective_date": "Legal effective date", "market_effective_date": "Market effective date",
    "target": "Target company", "cash_consideration": "Cash consideration",
    "completion_date": "Completion date", "parent_ticker": "Parent ticker",
    "child_ticker": "Child ticker", "description": "Description",
    "event_stage": "Event stage", "buyback_method": "Buyback method",
    "authorization_amount": "Authorization amount", "currency": "Currency",
    "price_range": "Price range", "expiration_date": "Expiration date",
    "program_term": "Program term", "status": "Status",
    "direction": "Split direction", "split_ratio": "Split ratio",
    "split_ratio_direction": "Split ratio direction",
    "parent": "Parent", "subsidiary": "Subsidiary",
    "distribution_ratio": "Distribution ratio",
}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
WORD_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
            "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "twenty": 20}
# Family-level core field schema (derived from the corporate-action taxonomy, not
# from individual benchmark answers). The LLM pass is skipped only when the rule
# pass has filled every role in this schema — the superset of fields a family's
# event can carry — so a missing date role still gets an LLM pass.
CORE_FIELDS = {
    "STOCK_SPLIT": (("new_per_old",), ("announcement_date",),
                    ("effective_date", "legal_effective_date"), ("record_date",),
                    ("market_effective_date",)),
    "MERGER": (("target",), ("cash_consideration",), ("completion_date",)),
    "SPIN_OFF": (("parent_ticker",), ("child_ticker",), ("completion_date",)),
    "BUYBACK": (("event_stage",), ("buyback_method",),
                ("authorization_amount", "price_range"), ("currency",)),
}
FIELD_HINTS = {
    "announcement_date": (r"announc|declar|approv|board of directors", r"will pay|to be paid"),
    "record_date": (r"record date|of record|record holder|holders of record", r"close of business"),
    "pay_date": (r"payable|payment date|paid on", r"to be paid|will pay"),
    "effective_date": (r"effective time|became effective|to effect|distributed|distribution date", r"effect|complet"),
    "legal_effective_date": (r"filed an amendment|certificate of amendment|effective time", r"effect"),
    "market_effective_date": (r"split-adjusted|begin trading|commence.*trading|trading.*commence", r"trading|market open"),
    "completion_date": (r"complet|closed|consummat|acquired|separation|spin-off|exchange offer",
                        r"acquisition|distribution date"),
    "target": (r"acqui(?:re|red|sition)|merger|purchase|buyout", r"agreement|transaction"),
    "cash_consideration": (r"cash consideration|purchase price|for (?:approximately )?\$|aggregate consideration|consideration of",
                           r"consideration|acquired|acquisition"),
    "child_ticker": (r"NYSE|Nasdaq|TSX|symbol", r"shares of"),
    "parent_ticker": (r"NYSE|Nasdaq|TSX|symbol", r"common stock"),
    "event_stage": (r"authoriz|tender offer|repurchase program|complet|repurchased",
                    r"buyback|share repurchase"),
    "buyback_method": (r"tender offer|open market|accelerated share repurchase|\bASR\b",
                       r"repurchase|buyback"),
    "authorization_amount": (r"authoriz|repurchase program|buyback|tender offer",
                             r"repurchase|buyback"),
    "price_range": (r"per share|tender offer|price range", r"offer"),
    "expiration_date": (r"expire|expiration date", r"tender offer|program"),
    "program_term": (r"program|repurchase|buyback", r"expiration|term|years"),
}
_TLS = threading.local()


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


VERIFY_MODEL_DEFAULT = "gpt-4.1-mini"
ESCALATE_MODEL_DEFAULT = "gpt-6.1-sol"


def resolve_verify_model(model_id: str | None = None) -> str:
    """Resolve primary verification model:
    explicit argument > CA_EVIDENCE_VERIFY_MODEL > CA_EVIDENCE_MODEL_ID > VERIFY_MODEL_DEFAULT.
    """
    return (
        (model_id or "").strip()
        or os.environ.get("CA_EVIDENCE_VERIFY_MODEL", "").strip()
        or os.environ.get("CA_EVIDENCE_MODEL_ID", "").strip()
        or VERIFY_MODEL_DEFAULT
    )


def resolve_escalate_model(model_id: str | None = None) -> str | None:
    """Resolve escalation model without forcing gpt-6.1-sol on non-GPT local setups (e.g. DashScope DeepSeek)."""
    explicit = (model_id or "").strip()
    if explicit:
        return explicit
    env_esc = os.environ.get("CA_EVIDENCE_ESCALATE_MODEL", "").strip()
    if env_esc:
        return env_esc
    verify_mid = resolve_verify_model(None)
    if verify_mid.lower().startswith("gpt-") and not os.environ.get("CA_EVIDENCE_MODEL_ID", "").strip():
        return ESCALATE_MODEL_DEFAULT
    return None


def _load_prices() -> dict:
    try:
        return json.loads((ROOT / "data/model-prices.json").read_text())
    except Exception:
        return {}


_PRICES = _load_prices()


def _price_for(model_id: str) -> dict:
    for rate in _PRICES.get("rates", []):
        if rate.get("tier") == "default" and model_id in (rate.get("models") or []):
            return rate.get("usd_per_million") or {}
    return {"input": "2.00", "output": "10.00"}


def _cost_for(model_id: str, tokens_in: int, tokens_out: int) -> float:
    price = _price_for(model_id)
    return round((tokens_in * float(price.get("input", 2.0)) + tokens_out * float(price.get("output", 10.0))) / 1_000_000, 6)


def model_client(model_id: str | None = None):
    load_env(ROOT / ".env.ca-evidence")
    from d2d.ai import client as _client_mod
    mid = resolve_verify_model(model_id)
    endpoint = os.environ.get(_client_mod.ENV_ENDPOINT, "")
    key = os.environ.get(_client_mod.ENV_API_KEY, "")
    if not (endpoint and key):
        return None
    extra = tuple(h.strip() for h in os.environ.get(_client_mod.ENV_ALLOW_HOSTS, "").split(",") if h.strip())
    try:
        client = _client_mod.EnvHttpClient(
            endpoint, key, mid, _client_mod.DEFAULT_ALLOWED_HOSTS + extra,
            profile=os.environ.get(_client_mod.ENV_PROFILE, "chat"),
            transport=os.environ.get(_client_mod.ENV_TRANSPORT, "python"))
    except ValueError:
        return None
    return None if getattr(client, "unavailable", False) else client


def _worker_client(model_id: str | None = None):
    load_env(ROOT / ".env.ca-evidence")
    mid = resolve_verify_model(model_id)
    cache = getattr(_TLS, "clients", None)
    if cache is None:
        cache = _TLS.clients = {}
    if mid not in cache:
        cache[mid] = model_client(mid)
    return cache[mid]


def _sentences(text: str) -> list[str]:
    return ca_extract._sentences(text)


def _date_variants(iso: str) -> list[str]:
    try:
        year, month, day = (int(x) for x in iso.split("-"))
    except (ValueError, AttributeError):
        return [iso]
    name = MONTHS[month - 1]
    abbr = name[:3]
    return [rf"{name}\s+{day},\s*{year}", rf"{abbr}\.?\s+{day},\s*{year}", iso]


def _ratio_variants(value: str) -> list[str]:
    m = re.match(r"(\d+)\s*-?\s*for\s*-?\s*(\d+)", str(value), re.I)
    if not m:
        return [str(value)]
    a, b = m.group(1), m.group(2)
    words = {str(v): k for k, v in WORD_NUM.items()}
    out = {f"{a}-for-{b}", f"{a} for {b}", f"{a}-to-{b}", f"{a}:{b}"}
    if a in words and b in words:
        out |= {f"{words[a]}-for-{words[b]}", f"{words[a]} for {words[b]}",
                f"{words[a]}-for-{b}", f"{a}-for-{words[b]}"}
    return sorted(out, key=len, reverse=True)


def _search_positions(field: str, value, text: str) -> list[int]:
    raw = str(value).strip()
    if not raw:
        return []
    patterns: list[str] = []
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        patterns = _date_variants(raw)
    elif field == "new_per_old":
        patterns = _ratio_variants(raw)
    elif field in ("cash_consideration", "authorization_amount"):
        m = re.search(r"(\d[\d,.]*)\s*(million|billion)?", raw, re.I)
        if m:
            num = re.escape(m.group(1)).replace(r"\.", r"[.,]?").replace(",", r",?")
            patterns = [rf"\$\s*{num}\s*(?:million|billion)", rf"\$\s*{num}"]
        else:
            patterns = [re.escape(raw)]
    else:
        patterns = [re.escape(raw)]
        words = [w for w in re.split(r"\s+", raw) if len(w) > 3]
        if len(words) >= 2:
            patterns.append(re.escape(" ".join(words[:2])))
    positions: set[int] = set()
    for pat in patterns:
        try:
            for m in re.finditer(pat, text, re.I):
                positions.add(m.start())
                if len(positions) > 60:
                    break
        except re.error:
            continue
        if positions:
            break
    return sorted(positions)


def _quote_at(text: str, pos: int, limit: int = 320) -> str:
    start = max(text.rfind(". ", 0, pos), text.rfind("\n", 0, pos), text.rfind("; ", 0, pos)) + 1
    start = max(start, pos - 180)  # ensure the matched value stays inside the quote
    end = text.find(". ", pos)
    if end == -1 or end - start > limit:
        end = min(len(text), pos + 220)
    else:
        end += 1
    return re.sub(r"\s+", " ", text[start:end]).strip()[:limit]


def _value_in_quote(field: str, value, quote: str) -> bool:
    raw = str(value).strip()
    low = quote.lower()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        return any(re.search(v, quote, re.I) for v in _date_variants(raw))
    if field == "new_per_old":
        return any(v.lower() in low for v in _ratio_variants(raw))
    if field in ("cash_consideration", "authorization_amount"):
        m = re.search(r"(\d[\d,.]*)", raw)
        return bool(m and ("$" in low) and m.group(1).replace(",", "") in low.replace(",", ""))
    tokens = [w.lower() for w in raw.split() if len(w) > 3]
    if tokens:
        return any(t in low for t in tokens)
    return raw.lower() in low


def _quote_for(field: str, value, text: str) -> tuple[str, tuple[bool, bool, bool]]:
    """Return (quote, (value_ok, strong_hint_ok, weak_hint_ok)) for the best match."""
    positions = _search_positions(field, value, text)
    if not positions:
        return "", (False, False, False)
    hints = FIELD_HINTS.get(field)
    best = None
    for pos in positions[:20]:
        quote = _quote_at(text, pos)
        value_ok = _value_in_quote(field, value, quote)
        if hints:
            strong_ok = bool(re.search(hints[0], quote, re.I))
            weak_ok = strong_ok or bool(re.search(hints[1], quote, re.I))
        else:
            strong_ok = weak_ok = True
        score = (value_ok, strong_ok, weak_ok)
        if best is None or score > best[0]:
            best = (score, quote)
            if value_ok and strong_ok:
                break
    return (best[1], best[0]) if best else ("", (False, False, False))


def _build_evidence(got: dict, docs: list[dict], llm_quotes: dict, rule_keys: set[str]) -> list[dict]:
    evidence, seen = [], set()
    for field, value in got.items():
        if value in (None, "") or field in ("tickers", "children", "child_name"):
            continue
        best = None  # (score, doc, quote)
        for doc in docs:
            quote, score = _quote_for(field, value, doc["text"])
            if not quote:
                continue
            if best is None or score > best[0]:
                best = (score, doc, quote)
                if score[0] and score[1]:
                    break
        if best is None and field in (llm_quotes or {}):
            quote = str(llm_quotes.get(field) or "").strip()
            if quote:
                doc = next((d for d in docs if quote[:60].lower() in d["text"].lower()), docs[0] if docs else None)
                if doc:
                    best = ((True, False, False), doc, quote[:320])
        if best is None:
            continue
        score, doc, quote = best
        key = (field, doc["url"], str(value))
        if key in seen:
            continue
        seen.add(key)
        host = doc["url"].split("/")[2] if "//" in doc["url"] else ""
        evidence.append({
            "field": field, "field_label": FIELD_LABELS.get(field, field), "value": str(value),
            "quote": quote, "url": doc["url"], "host": host, "form": doc["form"],
            "filed": doc["filed"], "channel": "SEC/T1",
            "extractor": "rule" if field in rule_keys else "llm",
            "match_quality": "strong" if score[0] and score[1] else "weak",
        })
    return evidence


def _rule_complete(family: str, got: dict) -> bool:
    required = CORE_FIELDS.get(family)
    if not required:
        return False
    return all(any(str(got.get(k) or "").strip() for k in group) for group in required)



def _role_quote_ok(field: str, quote: str) -> bool:
    """Guard against role-mismatched date overrides (e.g. moving completion_date
    to the day the completion was *announced*)."""
    q = quote or ""
    if field not in ("announcement_date", "record_date", "effective_date",
                     "legal_effective_date", "market_effective_date", "completion_date"):
        return bool(q.strip())
    if not q.strip():
        return False
    if field == "completion_date":
        announced_completion = bool(re.search(r"announc", q, re.I) and re.search(r"complet", q, re.I))
        explicit_role = bool(re.search(
            r"(?:completed|completion|separation|distribution|spin-off)\s+(?:on|as of)\b|"
            r"(?:on|as of)\s+[A-Z][a-z]+\s+\d{1,2},\s*\d{4}[^.]{0,80}(?:complet|distribution date|separation date|spin-off)|"
            r"(?:distribution|separation)\s+date[^.]{0,80}(?:was|is|of)?\s*[A-Z][a-z]+\s+\d{1,2},\s*\d{4}", q, re.I))
        if announced_completion and not explicit_role:
            return False
        return bool(re.search(r"complet|clos|consummat|separat|distribut|spin|exchange offer", q, re.I))
    hints = FIELD_HINTS.get(field)
    if hints:
        return bool(re.search(hints[0], q, re.I) or re.search(hints[1], q, re.I))
    return True


def _verify_system(profile: str) -> str:
    """System prompt for verification mode.

    The profile prompt's planner/menu section forces `{"reason", "pick"}` JSON,
    which is wrong for verification; keep the goal + primary-source policy and
    replace the output contract with a verification contract.
    """
    prompt = task_profiles.prompt_for(profile) or "Verify corporate-action fields from primary sources."
    for marker in ("\nEACH STEP", "\nOUTPUT", "\nMENU"):
        if marker in prompt:
            prompt = prompt.split(marker)[0]
    return (prompt.rstrip() + "\n\nVERIFICATION TASK\n"
            "A deterministic extractor proposed values; verify every field against the primary documents, "
            "correct wrong values (do not only fill gaps), confirm supported values, add missed fields, "
            "and mark unsupported fields.\n\n"
            "DATE-ROLE DEFINITIONS (apply strictly; the same date can only fill ONE role):\n"
            "- announcement_date: when the action was announced/declared (press release or filing).\n"
            "- record_date: the record date / holders-of-record date.\n"
            "- effective_date / legal_effective_date: when the action legally took effect / distribution date; NOT the announcement date.\n"
            "- market_effective_date: first day trading on a split-adjusted basis.\n"
            "- completion_date: the legal closing / separation / distribution date. If a sentence only says "
            "\"announced today the successful completion of the separation\" on the filing date, that date is the "
            "announcement date; the completion_date is the date the separation/distribution actually occurred "
            "(watch for a separate \"Distribution Date\" / \"Separation Date\" / \"on <date>, ... completed\").\n"
            "- target: counterparty name; cash_consideration: the cash amount per share or total cash "
            "(not enterprise value, not a stock component, not a per-share price combined with a mix of stock).\n\n"
            "OVERRIDE DISCIPLINE: keep the rule value unless the quote proves it wrong FOR THAT ROLE. "
            "Never move effective/completion/record dates to the announcement or filing date. "
            "Prefer leaving a rule value unchanged over replacing it with an unverified alternative.\n"
            "OUTPUT: return exactly one JSON object with keys \"fields\" and \"verdicts\" as instructed.")


def llm_verify(client, profile: str, event: dict, docs: list[dict],
               rule_fields: dict, rule_evidence: list[dict]) -> tuple[dict, dict, dict, dict]:
    """LLM as global verifier: review ALL rule-extracted fields against the
    primary documents, confirm or correct them, fill gaps, and flag unsupported
    values. It returns final field values + verdicts + quotes + usage."""
    schema_fields = task_profiles.fields_for(profile)
    evidence_lines = []
    for e in rule_evidence:
        evidence_lines.append(f"- {e['field']}: {e['value']}  [quote: {(e.get('quote') or '')[:280]!r}  source: {e.get('url','')}]")
    rule_lines = [f"- {k}: {v}" for k, v in rule_fields.items() if v not in (None, "")]
    excerpts = []
    n_docs = 5 if event["family"] == "MERGER" else 4
    n_chars = 9000 if event["family"] == "MERGER" else 8000
    for doc in docs[:n_docs]:
        excerpts.append(f"--- {doc['form']} {doc['filed']} {doc['url']}\n{doc['text'][:n_chars]}")
    # NOTE: never include the event id or any GT-derived date in the prompt.
    user = (f"Task: verify the corporate-action fields for ticker {event['ticker']} "
            f"({event['family'].lower().replace('_', ' ')}). Task date (known before extraction): {event['anchor']}\n\n"
            "A deterministic extractor produced the candidate values below. Verify EVERY field against the "
            "primary documents. You must CORRECT a rule value when the documents show it is wrong "
            "(do not merely fill missing fields), confirm values that are supported, fill fields the rule "
            "pass missed, and mark a field unsupported when no document supports it.\n\n"
            "Rule-extracted candidates:\n" + ("\n".join(rule_lines) or "- (none)") + "\n\n"
            "Rule evidence (quote + source):\n" + ("\n".join(evidence_lines) or "- (none)") + "\n\n"
            f"Target field schema: {', '.join(schema_fields)}\n\n"
            "Primary documents (SEC / issuer):\n" + "\n\n".join(excerpts) + "\n\n"
            "Return JSON only: {\"fields\": {field: verified value}, "
            "\"verdicts\": {field: {\"status\": \"confirmed|corrected|added|unsupported\", "
            "\"quote\": \"exact supporting sentence\", \"source\": \"document URL\"}}}. "
            "Only change a rule value when the documents prove it wrong; every corrected/added value needs a quote and source.")
    started = time.monotonic()
    response = client.complete(system=_verify_system(profile),
                               user=user, max_output_tokens=1200, timeout=150)
    latency = int((time.monotonic() - started) * 1000)
    text = getattr(response, "text", "") or ""
    parsed = {}
    decoder = json.JSONDecoder()
    for pos, char in enumerate(text):
        if char != "{":
            continue
        try:
            obj, _end = decoder.raw_decode(text[pos:])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and ("fields" in obj or "verdicts" in obj):
            parsed = obj
            break
    if not parsed:
        try:
            match = re.search(r"\{.*\}", text, re.S)
            parsed = json.loads(match.group(0)) if match else {}
        except json.JSONDecodeError:
            parsed = {}
    tokens_in = int(getattr(response, "input_tokens", 0) or 0)
    tokens_out = int(getattr(response, "output_tokens", 0) or 0)
    latency = int(getattr(response, "latency_ms", latency) or latency)
    model_id = getattr(client, "model_id", "") or "unknown"
    cost = _cost_for(model_id, tokens_in, tokens_out)
    usage = {"model": model_id, "calls": 1, "input_tokens": tokens_in, "output_tokens": tokens_out,
             "model_latency_ms": latency, "cost_usd": cost,
             "raw_head": text[:900]}
    return (parsed.get("fields", {}) or {}, parsed.get("quotes", {}) or {},
            parsed.get("verdicts", {}) or {}, usage)


def _same_value(field: str, a, b) -> bool:
    ga, gb = str(a).strip(), str(b).strip()
    if field == "new_per_old":
        return base._norm_ratio(ga) == base._norm_ratio(gb)
    if field == "cash_consideration":
        x, y = base._norm_money(ga), base._norm_money(gb)
        return x is not None and y is not None and abs(x - y) <= max(1e5, 0.02 * abs(x))
    if field == "target":
        return base._norm_name(ga) == base._norm_name(gb)
    return ga.lower() == gb.lower()


def process_event(ev: dict, cmap: dict, titles: dict, use_llm: bool, force_llm: bool = False,
                  rules_only: bool = False, verify_model: str | None = None,
                  escalate_model: str | None = None, escalate: bool = True) -> dict | None:
    ticker = ev["security_id"].split(":")[1]
    anchor, anchor_key, anchor_leaked = base.benchmark_anchor(ev)
    if not anchor:
        return {"event": ev["id"], "family": ev["family"], "skipped": "no_anchor_date"}
    started = time.monotonic()
    base.reset_stats()
    day = base.dt.date.fromisoformat(anchor)
    lookback = 365 if ev["family"] in ("MERGER", "SPIN_OFF") else 180
    lookahead = 90 if ev["family"] in ("MERGER", "SPIN_OFF") else 30
    docs = base.documents_for(cmap[ticker], day - base.dt.timedelta(days=lookback),
                              day + base.dt.timedelta(days=lookahead), anchor=day,
                              max_filings=10 if ev["family"] == "MERGER" else 8)
    got: dict = {}
    rule_keys: set[str] = set()

    def _set_rule(fields: dict) -> None:
        for key, value in fields.items():
            if key not in got:
                got[key] = value
                rule_keys.add(key)

    if ev["family"] == "SPIN_OFF":
        spin_completion_candidates = []
        for doc in docs:
            sub = ca_extract.spin_fields(doc["text"])
            if sub.get("completion_date"):
                spin_completion_candidates.append(sub["completion_date"])
            low = doc["text"].lower()
            if re.search(r"complet(?:ed|ion)", low) and re.search(r"separation|spin|exchange offer", low):
                spin_completion_candidates.append(doc["filed"])
            for sent in ca_extract._sentences(doc["text"]):
                if re.search(r"complet", sent, re.I) and re.search(r"separation|spin|exchange offer", sent, re.I):
                    for _s, _e, iso in ca_extract.dates_in(sent):
                        spin_completion_candidates.append(iso)
        chosen_completion = ca_extract.pick_spin_completion(spin_completion_candidates, anchor)
        if chosen_completion:
            _set_rule({"completion_date": chosen_completion})
    if ev["family"] == "MERGER":
        merger_candidates = []
        for doc in docs:
            sub = ca_extract.merger_fields(doc["text"], anchor)
            if sub:
                merger_candidates.append((doc["filed"], sub))
        chosen = ca_extract.pick_merger(merger_candidates, anchor)
        _set_rule({key: value for key, value in chosen.items() if value})
    for doc in docs:
        # splits need the event anchor to ignore earlier splits in old filings
        if ev["family"] == "STOCK_SPLIT":
            sub = ca_pilot.normalize_split_fields(
                ca_extract.split_fields(doc["text"], anchor))
        elif ev["family"] == "MERGER":
            sub = ca_extract.merger_fields(doc["text"], anchor)
        elif ev["family"] == "SPIN_OFF":
            sub = ca_extract.spin_fields(doc["text"])
            sub.setdefault("parent_ticker", ticker.upper())
            for exchange_ticker in sub.get("tickers") or []:
                if exchange_ticker != ticker.upper():
                    sub["child_ticker"] = exchange_ticker
                    break
            for name in sub.get("children") or [sub.get("child_name")]:
                if sub.get("child_ticker"):
                    break
                child = base.ticker_for_name(name, titles)
                if child and child != ticker.upper():
                    sub["child_ticker"] = child
                    break
            sub = ca_pilot.normalize_spinoff_fields(sub, parent=ticker)
        else:
            rule = RULE.get(ev["family"])
            sub = rule(doc["text"]) if rule else {}
        _set_rule(sub)

    metrics = {"duration_s": round(time.monotonic() - started, 2), "documents": len(docs),
               "requests": 0, "bytes": 0, "model_calls": 0, "input_tokens": 0,
               "output_tokens": 0, "cost_usd": 0.0}
    rule_snapshot = dict(got)
    rule_evidence = _build_evidence(got, docs, {}, set(got.keys()))
    llm_quotes: dict = {}
    llm_skipped = True
    confirmed: list[str] = []
    corrections: list[dict] = []
    verdict_log: dict = {}
    models_used: list[str] = []
    models_usage: list[dict] = []
    escalated = False
    escalation_reason: list[str] = []
    key_fields = {"announcement_date", "record_date", "effective_date", "legal_effective_date",
                  "market_effective_date", "completion_date", "cash_consideration", "new_per_old"}
    if use_llm and not rules_only:
        load_env(ROOT / ".env.ca-evidence")
        effective_verify = resolve_verify_model(verify_model)
        effective_escalate = resolve_escalate_model(escalate_model)
        primary = _worker_client(effective_verify)
        if primary:
            profile = PROFILE[ev["family"]]
            if ev["family"] == "MERGER":
                keys = ("acquire", "acquisition", "merger", "consideration", "per share",
                        "tender", "closing", "completed", "purchase price", "transaction")
                docs = sorted(docs, key=lambda d: (abs((base.dt.date.fromisoformat(d["filed"]) - day).days),
                                                   -sum(d["text"].lower().count(k) for k in keys)))
            ctx = {"id": ev["id"], "family": ev["family"], "ticker": ticker, "anchor": anchor}
            schema_fields = set(task_profiles.fields_for(profile))
            fields, llm_quotes, verdicts, usage = llm_verify(primary, profile, ctx, docs, rule_snapshot, rule_evidence)
            models_used.append(usage.get("model") or getattr(primary, "model_id", ""))
            models_usage.append({k: v for k, v in usage.items() if k != "raw_head"})
            llm_skipped = False
            # Escalation trigger: primary wants to override a key date/amount,
            # marks a key field unsupported, or fails to return anything.
            for k, v in (fields or {}).items():
                if k not in key_fields or v in (None, ""):
                    continue
                old = rule_snapshot.get(k)
                status = str(((verdicts or {}).get(k) or {}).get("status") or "").strip().lower()
                if old not in (None, "") and not _same_value(k, old, v):
                    escalation_reason.append(f"{k}: rule {old!r} -> {v!r}")
                elif status == "unsupported":
                    escalation_reason.append(f"{k}: unsupported")
            if not fields and rule_snapshot:
                escalation_reason.append("primary returned no fields")
            if escalate and escalation_reason and effective_escalate and effective_escalate != (getattr(primary, "model_id", "") or ""):
                escalation_client = _worker_client(effective_escalate)
                if escalation_client:
                    f2, q2, v2, u2 = llm_verify(escalation_client, profile, ctx, docs, rule_snapshot, rule_evidence)
                    if f2 or v2:
                        fields, llm_quotes, verdicts = f2, q2, v2
                        models_used.append(u2.get("model") or effective_escalate)
                        models_usage.append({k: v for k, v in u2.items() if k != "raw_head"})
                        escalated = True
            for k, v in (fields or {}).items():
                if k not in schema_fields or k == "ticker" or v in (None, ""):
                    continue
                old = got.get(k)
                verdict = (verdicts or {}).get(k) or {}
                status = str(verdict.get("status") or "").strip().lower()
                quote = verdict.get("quote") or (llm_quotes or {}).get(k) or ""
                if old in (None, ""):
                    got[k] = v
                    rule_keys.discard(k)
                    corrections.append({"field": k, "rule": None, "llm": v, "status": "added",
                                        "quote": str(quote)[:320], "source": verdict.get("source") or ""})
                    continue
                if _same_value(k, old, v):
                    confirmed.append(k)
                    verdict_log[k] = "confirmed"
                    continue
                if status == "unsupported":
                    verdict_log[k] = "unsupported"
                    continue
                # The LLM explicitly verified a different value: override the rule
                # value only when it supplies role-consistent supporting evidence.
                if quote and _role_quote_ok(k, quote):
                    got[k] = v
                    rule_keys.discard(k)
                    corrections.append({"field": k, "rule": old, "llm": v, "status": "corrected",
                                        "quote": str(quote)[:320], "source": verdict.get("source") or ""})
                    verdict_log[k] = "corrected"
                elif quote:
                    verdict_log[k] = "override_blocked_role_mismatch"
                else:
                    verdict_log[k] = "difference_without_quote_kept_rule"
            metrics.update({"model_calls": sum(u["calls"] for u in models_usage),
                            "input_tokens": sum(u["input_tokens"] for u in models_usage),
                            "output_tokens": sum(u["output_tokens"] for u in models_usage),
                            "cost_usd": round(sum(u["cost_usd"] for u in models_usage), 6),
                            "model_latency_ms": sum(u["model_latency_ms"] for u in models_usage),
                            "models": models_usage,
                            "escalated": escalated})
    model_used = "+".join(models_used) if models_used else "rules-only"
    metrics["model_used"] = model_used
    stats = base.get_stats()
    metrics.update({"duration_s": round(time.monotonic() - started, 2),
                    "requests": stats.get("requests", 0), "bytes": stats.get("bytes", 0)})
    evidence = _build_evidence(got, docs, llm_quotes, rule_keys)
    confirmed_set = set(confirmed)
    for e in evidence:
        if e["field"] in confirmed_set and e["field"] in rule_keys:
            e["extractor"] = "rule+llm_confirmed"
        elif e["field"] in {c["field"] for c in corrections}:
            e["extractor"] = "llm_verified"
    sources = [{"url": d["url"], "form": d["form"], "filed": d["filed"]}
               for d in docs[:6] if "index" not in d["url"].lower()]
    verification = {"rule_fields": rule_snapshot, "confirmed": sorted(confirmed),
                    "corrections": corrections, "verdicts": verdict_log,
                    "llm_skipped": llm_skipped, "model_used": model_used,
                    "escalated": escalated, "escalation_reason": escalation_reason,
                    "models": models_usage}
    return {"event": ev["id"], "family": ev["family"], "profile": PROFILE[ev["family"]],
            "fields": got, "evidence": evidence, "sources": sources,
            "verification": verification, "llm_skipped": llm_skipped,
            "model_used": model_used, "escalated": escalated,
            "anchor_key": anchor_key, "anchor_leaked": anchor_leaked,
            "metrics": metrics}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--llm", action="store_true", help="run LLM verification (default when --llm is given)")
    ap.add_argument("--rules-only", action="store_true", help="disable LLM verification for A/B baselines")
    ap.add_argument("--verify-model", default=None,
                    help="primary verifier model (defaults to CA_EVIDENCE_VERIFY_MODEL > CA_EVIDENCE_MODEL_ID > gpt-4.1-mini)")
    ap.add_argument("--escalate-model", default=None,
                    help="escalation verifier for key-field conflicts (defaults to CA_EVIDENCE_ESCALATE_MODEL; disabled on non-GPT local models)")
    ap.add_argument("--no-escalate", action="store_true", help="never escalate conflicting key fields")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--force-llm", action="store_true", help="kept for compatibility; verification always runs")
    args = ap.parse_args()
    events = [e for e in base.load_events(ROOT / "data/ground-truth.sqlite")
              if e["family"] != "CASH_DIVIDEND"]
    if args.only:
        events = [e for e in events if e["id"] == args.only]
    if args.limit:
        events = events[: args.limit]
    cmap = base.cik_map()
    titles = base.title_map() if any(e["family"] == "SPIN_OFF" for e in events) else {}
    if args.llm:
        _worker_client(args.verify_model)  # fail fast if the client is misconfigured
    workers = max(1, args.workers)
    if workers == 1 or len(events) == 1:
        for ev in events:
            result = process_event(ev, cmap, titles, args.llm, args.force_llm, args.rules_only,
                                   args.verify_model, args.escalate_model, not args.no_escalate)
            if result:
                print(json.dumps(result, ensure_ascii=False), flush=True)
        return
    results: list[dict] = [None] * len(events)  # type: ignore[list-item]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        future_map = {pool.submit(process_event, ev, cmap, titles, args.llm, args.force_llm, args.rules_only,
                                  args.verify_model, args.escalate_model, not args.no_escalate): idx
                      for idx, ev in enumerate(events)}
        for future, idx in future_map.items():
            results[idx] = future.result()
    for result in results:
        if result:
            print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
