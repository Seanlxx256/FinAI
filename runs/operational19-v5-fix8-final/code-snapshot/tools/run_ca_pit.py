#!/usr/bin/env python3
"""Point-in-time unified CA runner.

Task input is ONLY ticker + announcement date (same contract as the dividend
benchmark). The event family is inferred from the point-in-time window using:

  1. 8-K item-code priority (2.01 completion, 1.01 material agreement,
     2.02 earnings, 8.01 other events) and event-form filtering;
  2. rule-extraction signatures (split ratio / merger target+cash / spin parent+child);
  3. LLM family classification (gpt-4.1-mini primary, gpt-6.1-sol arbitration
     when it disagrees with the rule prior).

Extraction then runs for the selected family and the LLM verifies globally
(mini default + sol escalation on key date/amount conflicts). No GT family or
answer-side anchor is passed to extraction.

PIT GT contract: only fields knowable at announcement are scored in `pit_pass`;
completion dates / later child tickers are reported separately as confirmation
fields. See docs/ca-pit-gt-contract.md.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tools.run_other_ca as base  # noqa: E402
import tools.run_ca_agent as R  # noqa: E402
from d2d.sources import ca_extract  # noqa: E402
from d2d.ai import task_profiles  # noqa: E402
from d2d import pit_contract as pc  # noqa: E402
from d2d import ledger as L  # noqa: E402

OVERLAY_PATH = ROOT / "data/gt-announcement-overlay.json"
FAMILIES = ("STOCK_SPLIT", "MERGER", "SPIN_OFF", "OTHER_CORPORATE_ACTION")
EVENT_FORMS = {"8-K", "8-K/A", "425", "425/A", "S-4", "S-4/A", "10-12B", "10-12B/A", "DEFA14A", "IR-PR"}
MERGER_KW = re.compile(r"merger agreement|acquisition of|to acquire|acquire .{0,60} for|tender offer|definitive agreement", re.I)

# Item-code priority hints (8-K items).
ITEM_HINTS = {
    "2.01": {"MERGER": 2, "SPIN_OFF": 2},   # completion of acquisition or disposition
    "1.01": {"MERGER": 2, "SPIN_OFF": 1},   # entry into material definitive agreement
    "2.02": {"STOCK_SPLIT": 1, "MERGER": 0, "SPIN_OFF": 0},  # earnings (split/dividend announcements)
    "8.01": {"STOCK_SPLIT": 1, "MERGER": 0, "SPIN_OFF": 0},  # other events
}

# PIT GT contract: GT fields NOT knowable at announcement (see d2d/pit_contract.py).
PIT_FUTURE_FIELDS = pc.PIT_FUTURE_FIELDS


def task_anchor(ev: dict, overlay: dict):
    return pc.task_anchor(ev, overlay)


def _item_hints(docs: list[dict]) -> dict:
    hints = {"STOCK_SPLIT": 0, "MERGER": 0, "SPIN_OFF": 0}
    for doc in docs:
        if doc.get("form") not in EVENT_FORMS:
            continue
        items = doc.get("items") or ""
        codes = {c.strip() for c in re.split(r"[,;\s]+", items) if c.strip()}
        for code in codes:
            for fam, weight in ITEM_HINTS.get(code, {}).items():
                hints[fam] += weight
    return hints


def _signals(docs: list[dict], anchor: str, ticker: str, titles: dict):
    split, merger, spin = {}, {}, {}
    lead_merger = {}
    split_kw = merger_kw = spin_kw = 0
    for doc in docs:
        text = doc["text"]
        _split_fields = ca_extract.split_fields(text, anchor)
        # A split whose stated dates are all BEFORE the announcement anchor is a
        # past/retroactively-adjusted split (e.g. AMZN 20-for-1 effected 2022-05-27
        # mentioned in the 2022-07-28 earnings release) — not the action announced now.
        _split_dates = [v for v in _split_fields.values() if isinstance(v, str) and re.fullmatch(r"20\d\d-\d\d-\d\d", v)]
        _stale_split = bool(_split_fields.get("new_per_old") and _split_dates and max(_split_dates) < anchor)
        if ca_extract.SPLIT_RX.search(text) and not _stale_split:
            split_kw += 1
        if MERGER_KW.search(text):
            merger_kw += 1
        if ca_extract.SPIN_RX.search(text):
            spin_kw += 1
        if _split_fields and not _stale_split:
            for k, v in _split_fields.items():
                split.setdefault(k, v)
        _mf = ca_extract.merger_fields(text, anchor)
        if doc.get("form") == "IR-PR":
            # Official issuer release leads: the deal is announced in the lead release,
            # so scan the opening block and let it override incidental older-deal mentions.
            _lf = ca_extract.merger_fields(text[:6000], anchor)
            if _lf.get("target") or _lf.get("cash_consideration"):
                lead_merger.update({k: v for k, v in _lf.items() if v})
        for k, v in _mf.items():
            merger.setdefault(k, v)
        sub = ca_extract.spin_fields(text)
        sub.setdefault("parent_ticker", ticker.upper())
        for ex in sub.get("tickers") or []:
            if ex != ticker.upper():
                sub["child_ticker"] = ex
                break
        if not sub.get("child_ticker"):
            for name in sub.get("children") or [sub.get("child_name")]:
                child = base.ticker_for_name(name, titles)
                if child and child != ticker.upper():
                    sub["child_ticker"] = child
                    break
        for k, v in sub.items():
            if k in ("child_name", "children", "tickers"):
                continue
            spin.setdefault(k, v)
    if lead_merger:
        merger.update(lead_merger)
    return split, merger, spin, {"split_kw": split_kw, "merger_kw": merger_kw, "spin_kw": spin_kw}


def rule_family_scores(split, merger, spin, kw, item_hints):
    scores = {
        "STOCK_SPLIT": (5 if split.get("new_per_old") else 0)
        + (2 if split.get("effective_date") or split.get("legal_effective_date") or split.get("market_effective_date") else 0)
        + (1 if split.get("record_date") else 0) + min(kw["split_kw"], 2) + item_hints.get("STOCK_SPLIT", 0),
        "MERGER": (4 if merger.get("target") and merger.get("cash_consideration")
                   else (2 if merger.get("target") or merger.get("cash_consideration") else 0))
        + (1 if merger.get("completion_date") else 0) + min(kw["merger_kw"], 2) + item_hints.get("MERGER", 0),
        "SPIN_OFF": (4 if spin.get("parent_ticker") and (spin.get("child_ticker") or spin.get("child_name"))
                     else (2 if spin.get("child_ticker") or spin.get("child_name") else 0))
        + (1 if spin.get("completion_date") else 0) + min(kw["spin_kw"], 2) + item_hints.get("SPIN_OFF", 0),
    }
    return scores


def detect_rule_family(docs: list[dict], anchor: str, ticker: str, titles: dict):
    """8-K-item-prioritised rule detection: event-form docs first, periodic reports only as fallback."""
    event_docs = [d for d in docs if d.get("form") in EVENT_FORMS]
    event_docs = event_docs or docs
    item_hints = _item_hints(event_docs)
    split, merger, spin, kw = _signals(event_docs, anchor, ticker, titles)
    scores = rule_family_scores(split, merger, spin, kw, item_hints)
    if max(scores.values()) < 3:
        item_hints_all = _item_hints(docs)
        split2, merger2, spin2, kw2 = _signals(docs, anchor, ticker, titles)
        scores2 = rule_family_scores(split2, merger2, spin2, kw2, item_hints_all)
        if max(scores2.values()) > max(scores.values()):
            split, merger, spin, kw, item_hints, scores = split2, merger2, spin2, kw2, item_hints_all, scores2
    best = max(scores, key=scores.get)
    family = best if scores[best] >= 3 else "OTHER_CORPORATE_ACTION"
    all_fields = {"STOCK_SPLIT": split, "MERGER": merger, "SPIN_OFF": spin}
    return family, all_fields, scores, item_hints, kw


SNIP_RX = re.compile(
    r"stock split|share split|forward split|reverse split|\b\d+-for-\d+\b|\b\d+\s*:\s*\d+\b|"
    r"merger agreement|agreement to acquire|definitive agreement|entered into .{0,40}merger|to acquire|"
    r"acquisition of|acquire[sd]? .{0,40}|tender offer|business combination|"
    r"spin-?off|spin-?out|separation|distribution of .{0,40}shares|exchange offer|"
    r"repurchase|buy-?back|delist|going private|rights plan", re.I)


SNIP_CATEGORIES = [
    re.compile(r"(?:merger agreement|agreement and plan of merger|definitive agreement|entered into .{0,50}(?:merger|agreement)|to acquire|acquisition of|acquire[sd]? .{0,50}for|tender offer|business combination)", re.I),
    re.compile(r"(?:stock split|share split|forward split|reverse split|\b\d+-for-\d+\b|\b\d+\s*:\s*\d+\b|retroactively adjusted)", re.I),
    re.compile(r"(?:spin-?off|spin-?out|separation|distribution of .{0,50}shares|exchange offer)", re.I),
    re.compile(r"(?:repurchase|buy-?back|delist|going private|rights plan)", re.I),
]


def _clean_head(text: str) -> str:
    """First prose-like 420 chars (skip XBRL fact/tag soup at the top of 10-Qs)."""
    best = ""
    for pos in range(0, min(len(text), 9000), 400):
        chunk = re.sub(r"\s+", " ", text[pos:pos + 420]).strip()
        if not chunk:
            continue
        bad = sum(chunk.count(x) for x in (":", "http", "us-gaap", "xmlns", "Member"))
        alpha = sum(c.isalpha() or c == " " for c in chunk) / max(1, len(chunk))
        if bad <= 4 and alpha >= 0.72:
            return chunk
        if not best and alpha >= 0.55:
            best = chunk
    return best or re.sub(r"\s+", " ", text[:420]).strip()


def _snippet(text: str, form: str = "", max_per_cat: int = 2) -> str:
    """Headline + category-balanced, signal-ranked keyword windows."""
    text = text or ""
    parts = [_clean_head(text)]
    for cat_idx, cat in enumerate(SNIP_CATEGORIES):
        scored = []
        for m in cat.finditer(text):
            lo, hi = max(0, m.start() - 200), min(len(text), m.end() + 300)
            chunk = re.sub(r"\s+", " ", text[lo:hi]).strip()
            if not chunk or len(chunk) < 40:
                continue
            low = chunk.lower()
            if sum(low.count(x) for x in ("us-gaap", "http", "member", "xmlns")) > 2:
                continue
            score = 0
            if cat_idx == 0:
                for kw, pts in (("to acquire", 4), ("entered into an agreement", 4), ("merger agreement", 5),
                                ("definitive agreement", 4), ("acquisition of", 2), ("tender offer", 4),
                                ("business combination", 3), ("$", 1)):
                    if kw in low:
                        score += pts
            elif cat_idx == 1:
                for kw, pts in (("stock split", 5), ("forward split", 5), ("reverse split", 5),
                                ("retroactively adjusted", 2), ("effected", 1)):
                    if kw in low:
                        score += pts
            elif cat_idx == 2:
                for kw, pts in (("spin-off", 5), ("spinoff", 5), ("separation", 3), ("distribution of", 2)):
                    if kw in low:
                        score += pts
            if any(chunk[:70] in p or p[:70] in chunk for p in parts):
                continue
            scored.append((score, -m.start(), chunk))
        scored.sort(reverse=True)
        for _score, _neg, chunk in scored[:max_per_cat]:
            if any(chunk[:70] in p or p[:70] in chunk for p in parts):
                continue
            parts.append("…" + chunk)
    return " ".join(parts)[:2400]


def classify_family_llm(client, ticker: str, anchor: str, docs: list[dict],
                        rule_family: str, rule_scores: dict, item_hints: dict) -> dict:
    """LLM family classifier with keyword-hit snippets and periodic-report support."""
    ev_forms = ("8-K", "8-K/A", "425", "425/A", "S-4", "S-4/A", "10-12B", "10-12B/A", "IR-PR")
    event_docs = [d for d in docs if d.get("form") in ev_forms]
    periodic_docs = [d for d in docs if d.get("form") not in ev_forms and d.get("form") != "DEFA14A"]
    chosen = sorted(event_docs, key=lambda d: (
        0 if d.get("form") in ev_forms else 1,
        0 if any(c in (d.get("items") or "") for c in ("1.01", "2.01", "8.01", "2.02")) else 1,
        abs((base.dt.date.fromisoformat(d["filed"]) - base.dt.date.fromisoformat(anchor)).days)))[:4]
    # Periodic reports (10-Q/10-K) are supporting evidence: they often describe a deal
    # signed days before the anchor even when the issuer files no 8-K that day (e.g. AMZN–One Medical).
    chosen += sorted(periodic_docs, key=lambda d: abs((base.dt.date.fromisoformat(d["filed"]) - base.dt.date.fromisoformat(anchor)).days))[:2]
    excerpts = "\n\n".join(
        f"--- {d['form']} filed={d['filed']} items={d.get('items', '')} {d['url']}\n{_snippet(d['text'])}"
        for d in chosen)
    user = (
        f"Ticker {ticker}. Point-in-time task date (announcement date): {anchor}.\n"
        "Identify which CORPORATE ACTION was announced around this date from the primary filings.\n"
        "Choices: STOCK_SPLIT (forward/reverse stock split), MERGER (acquisition/merger/tender offer), "
        "SPIN_OFF (spin-off/separation/exchange offer), OTHER_CORPORATE_ACTION (buyback, own-share tender, delisting, etc.).\n"
        f"Rule-based prior: {rule_family} (scores={json.dumps(rule_scores)}, item_hints={json.dumps(item_hints)}). "
        "The prior can be wrong.\n"
        "IMPORTANT: choose the action NEWLY ANNOUNCED around the task date. Ignore actions that were already "
        "effective/completed before the task date or are mentioned only as retroactive adjustments — e.g. "
        "'20-for-1 stock split effected on May 27, 2022' in a July 2022 earnings release is NOT a new split; "
        "but 'On July 21, 2022, we entered into a merger agreement to acquire ...' in the Q2 10-Q IS the new deal. "
        "Periodic reports can disclose an agreement signed shortly before the task date (e.g. the Q2 10-Q says "
        "'On July 21, 2022, we entered into a merger agreement to acquire 1Life Healthcare ... for approximately $3.5 billion'). "
        "If such a newly signed merger/acquisition is present, choose MERGER even if the same filing also mentions an old split.\n"
        "8-K item meanings: 2.01=completion of acquisition/disposition; 1.01=material definitive agreement; "
        "2.02=earnings (may announce a split); 8.01=other events (split, buyback, etc.).\n\n"
        "Documents (keyword-hit snippets):\n" + excerpts + "\n\n"
        'Return JSON only: {"family": "<one of STOCK_SPLIT|MERGER|SPIN_OFF|OTHER_CORPORATE_ACTION>", '
        '"confidence": 0.0-1.0, "reason": "short reason", "quote": "exact sentence", "source": "document URL"}.')
    try:
        response = client.complete(system="You classify corporate-action announcements for a US issuer.",
                                   user=user, max_output_tokens=500, timeout=120)
        # One retry on transient provider errors; do not hammer on HTTP 429/rate-limit.
        if getattr(response, "error", None) and "429" not in str(getattr(response, "error", "")):
            time.sleep(2)
            response = client.complete(system="You classify corporate-action announcements for a US issuer.",
                                       user=user, max_output_tokens=500, timeout=120)
    except Exception as exc:
        return {"family": "", "confidence": 0.0, "reason": f"classifier call failed: {type(exc).__name__}: {exc}"[:240]}
    provider_error = getattr(response, "error", None)
    if provider_error:
        return {"family": "", "confidence": 0.0, "reason": f"classifier call failed: {provider_error}"[:240]}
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
        if isinstance(obj, dict) and str(obj.get("family", "")).upper() in FAMILIES:
            parsed = obj
            break
    if not parsed:
        return {"family": "", "confidence": 0.0, "reason": "unparseable classifier output"}
    fam = str(parsed.get("family", "")).upper()
    try:
        conf = float(parsed.get("confidence", 0.0) or 0.0)
    except (TypeError, ValueError):
        conf = 0.0
    return {"family": fam, "confidence": max(0.0, min(1.0, conf)),
            "reason": str(parsed.get("reason", ""))[:240],
            "quote": str(parsed.get("quote", ""))[:280],
            "source": str(parsed.get("source", ""))[:200]}


def decide_family(rule_family: str, rule_scores: dict, docs: list[dict], ticker: str, anchor: str,
                  item_hints: dict, args) -> tuple[str, dict]:
    """Run LLM classifier; arbitrate with sol when it disagrees with the rule prior."""
    meta = {"rule_family": rule_family, "llm_family": "", "llm_confidence": 0.0,
            "family_model": "", "family_reason": "", "family_quote": "", "family_source": "",
            "escalated": False}
    if args.rules_only:
        return rule_family, meta
    primary = R._worker_client(args.verify_model)
    if not primary:
        return rule_family, meta
    first = classify_family_llm(primary, ticker, anchor, docs, rule_family, rule_scores, item_hints)
    meta.update({"llm_family": first.get("family", ""), "llm_confidence": first.get("confidence", 0.0),
                 "family_model": args.verify_model, "family_reason": first.get("reason", ""),
                 "family_quote": first.get("quote", ""), "family_source": first.get("source", "")})
    chosen = first.get("family") or rule_family
    # Conflict with rule prior -> arbitrate with the stronger model.
    if args.escalate and first.get("family") and first["family"] != rule_family and args.escalate_model != args.verify_model:
        esc = R._worker_client(args.escalate_model)
        if esc:
            second = classify_family_llm(esc, ticker, anchor, docs, rule_family, rule_scores, item_hints)
            if second.get("family"):
                chosen = second["family"]
                meta.update({"family_model": args.escalate_model, "escalated": True,
                             "llm_family": second["family"], "llm_confidence": second.get("confidence", 0.0),
                             "family_reason": second.get("reason", ""), "family_quote": second.get("quote", ""),
                             "family_source": second.get("source", "")})
    return chosen, meta


def _field_roles(ev_id: str) -> dict:
    path = ROOT / "data/pit-field-roles.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text()).get(ev_id, {})
    except ValueError:
        return {}


def evaluate_pit(ev: dict, fields: dict, family: str, anchor: str, forward_days: int,
                 evidence: list[dict]) -> dict:
    """Score against the PIT GT contract: announced fields vs later-confirmation/late-disclosed fields."""
    roles = _field_roles(ev["id"])
    aliases = roles.get("field_aliases") or {}
    eval_fields = dict(fields)
    aliases_applied = {}
    for gt_field, agent_field in aliases.items():
        if eval_fields.get(agent_field) not in (None, ""):
            eval_fields[gt_field] = eval_fields[agent_field]
            aliases_applied[gt_field] = agent_field
    hits, total, detail = base.evaluate(ev["family"], ev["dates"], ev["terms"], eval_fields)
    expected = set(detail)
    future_roles = PIT_FUTURE_FIELDS.get(ev["family"], set())
    future_fields = sorted(expected & future_roles)
    late_roles = roles.get("late_disclosed") or {}
    late_disclosed_fields = sorted((expected - future_roles) & set(late_roles))
    announced_fields = sorted(expected - future_roles - set(late_roles))
    pit_hits = sum(1 for f in announced_fields if detail[f].get("ok"))
    future_hits = sum(1 for f in future_fields if detail[f].get("ok"))
    family_ok = family == ev["family"]
    late_evidence = []
    filed_by_field = {}
    for e in evidence or []:
        filed_by_field.setdefault(e.get("field"), set()).add(str(e.get("filed") or ""))
    for f in announced_fields:
        dates = {d for d in filed_by_field.get(f, set()) if d}
        if dates and all(d > anchor for d in dates):
            late_evidence.append(f)
    return {
        "family_ok": family_ok,
        "full_pass": bool(family_ok and total and hits == total),
        "pit_expected": announced_fields,
        "pit_hits": pit_hits,
        "pit_total": len(announced_fields),
        "pit_pass": bool(family_ok and announced_fields and pit_hits == len(announced_fields)),
        "pit_na": not announced_fields,
        "confirmation_fields": future_fields,
        "confirmation_hits": future_hits,
        "confirmation_total": len(future_fields),
        "late_evidence_fields": late_evidence,
        "late_disclosed_fields": late_disclosed_fields,
        "late_disclosed_evidence": {k: late_roles[k] for k in late_disclosed_fields},
        "field_aliases_applied": aliases_applied,
        "hits": hits, "total": total,
        "missing": [f for f, v in detail.items() if not v.get("ok")],
    }



def _ir_docs(ticker: str, start: str, end: str, anchor: str) -> list[dict]:
    """Issuer IR / Q4 press releases in the anchor window (auto registry, robots-respecting)."""
    try:
        from d2d.net import Fetcher, Recorder
        from d2d.model import SourceType
        from d2d.sources.q4 import Q4Adapter, strip_html
        from urllib.parse import urlsplit
    except Exception:
        return []
    reg_path = ROOT / "data/watchlists/jglo-us-46/ir_merged.json"
    if not reg_path.exists():
        return []
    home = ((json.loads(reg_path.read_text()).get(ticker) or {}).get("ir_home") or "")
    host = urlsplit(home).netloc
    if not host:
        return []
    s_date, e_date = base.dt.date.fromisoformat(start), base.dt.date.fromisoformat(end)
    cache = ROOT / "data/ca_ledger/snapshots"
    fetcher = Fetcher(cache, Recorder("pit-ir"), allowed_hosts={host}, timeout=8, content_parse=True)
    out = []
    for year in sorted({s_date.year, e_date.year}):
        try:
            releases = Q4Adapter(fetcher).releases(f"https://{host}", year)
        except Exception:
            continue
        for rel in releases:
            try:
                rd = base.dt.date.fromisoformat(rel.published)
            except (TypeError, ValueError):
                continue
            if s_date <= rd <= e_date:
                out.append({"form": "IR-PR", "filed": rel.published, "url": rel.url,
                            "text": strip_html(rel.body or ""), "items": "", "accession": ""})
    # Official issuer release leads (search navigation leads, robots+content verified)
    leads_path = ROOT / "data/non-dividend-ir-leads.json"
    leads = {}
    if leads_path.exists():
        try:
            leads = json.loads(leads_path.read_text()).get(ticker, [])
        except ValueError:
            leads = []
    for lead in leads:
        url = lead.get("url") or ""
        if not url:
            continue
        try:
            host = urlsplit(url).netloc
            lf = Fetcher(cache, Recorder("pit-ir-lead"), allowed_hosts={host}, timeout=12, content_parse=True, network_retries=1)
            d = lf.fetch(url, source_type=SourceType.ISSUER, step="pit_ir_lead")
            if d.ok and (d.text or "").strip():
                out.append({"form": "IR-PR", "filed": lead.get("announcement_date") or anchor,
                            "url": url, "text": d.text, "items": "", "accession": ""})
        except Exception:
            continue
    out.sort(key=lambda d: abs((base.dt.date.fromisoformat(d["filed"]) - base.dt.date.fromisoformat(anchor)).days))
    return out[:8]




_OTHER_ACTION_RX = re.compile(
    r"(repurchase|buy-?back|tender offer|delist|going private|rights plan|share repurchase program)", re.I)
_OTHER_STRONG_RX = re.compile(r"(terminat|discontinu|expire|authoriz|approved|additional|increase|extend)", re.I)


def _other_fields(docs: list[dict], anchor: str) -> dict:
    """Deterministic description for OTHER_CORPORATE_ACTION (buyback auth/termination, delisting...).

    Periodic reports can be the only source (PLTR 10-K: 'In January 2026, the Company terminated
    the Share Repurchase Program'); event 8-Ks are preferred (BURL 8-K: board authorized up to
    an additional $750 million repurchase).
    """
    best = None
    for d in docs:
        form = d.get("form") or ""
        event_bonus = 4 if form in ("8-K", "8-K/A", "IR-PR") else 0
        filed_gap = abs((base.dt.date.fromisoformat(d["filed"]) - base.dt.date.fromisoformat(anchor)).days)
        text = re.sub(r"\s+", " ", d.get("text") or "")
        for m in re.finditer(r"[^.]{0,220}(?:repurchase|buy-?back|tender offer|delist|share repurchase program)[^.]{0,260}\.", text, re.I):
            sent = m.group(0).strip()
            if not _OTHER_STRONG_RX.search(sent):
                continue
            low = sent.lower()
            anchor_year = anchor[:4]
            years = set(re.findall(r"\b(20\d\d)\b", sent))
            score = event_bonus + (5 if "terminat" in low or "discontinu" in low or "expire" in low else 0)
            score += 2 if "authoriz" in low or "approved" in low else 0
            score += 2 if "$" in sent else 0
            score += 5 if anchor_year in sent else 0
            score -= 6 if (years and anchor_year not in years) else 0
            score += 4 if re.search(r"(?:board|directors?).{0,90}authoriz|authoriz\w*.{0,90}(?:repurchase|buy-?back)", low) else 0
            score += 2 if "additional" in low else 0
            score -= 5 if "remaining" in low else 0
            score -= min(filed_gap, 60) * 0.02
            if best is None or score > best[0]:
                best = (score, sent[:360], d.get("url", ""), d.get("filed", ""))
    if not best:
        return {}
    return {"description": best[1]}

def process(ev: dict, cmap: dict, titles: dict, overlay: dict, args) -> dict | None:
    ticker = ev["security_id"].split(":")[1].upper()
    anchor, anchor_key, anchor_source = task_anchor(ev, overlay)
    if not anchor:
        return {"event": ev["id"], "ticker": ticker, "skipped": "no_task_announcement_date"}
    started = time.monotonic()
    base.reset_stats()
    ann = base.dt.date.fromisoformat(anchor)
    docs = base.documents_for(cmap[ticker], ann - base.dt.timedelta(days=args.back_days),
                              ann + base.dt.timedelta(days=args.forward_days), anchor=ann,
                              max_filings=args.max_filings, max_docs=args.max_docs)
    if getattr(args, "with_ir", True):
        try:
            ir_docs = _ir_docs(ticker, (ann - base.dt.timedelta(days=args.back_days)).isoformat(),
                               (ann + base.dt.timedelta(days=args.forward_days)).isoformat(), anchor)
            if ir_docs:
                # IR releases first for family detection, then SEC evidence; keep SEC first for field extraction bias.
                docs = docs + ir_docs
        except Exception:
            pass
    rule_family, all_fields, rule_scores, item_hints, kw = detect_rule_family(docs, anchor, ticker, titles)
    family, family_meta = decide_family(rule_family, rule_scores, docs, ticker, anchor, item_hints, args)
    got = dict(all_fields.get(family, {}))
    if family == "OTHER_CORPORATE_ACTION" and not got.get("description"):
        got.update(_other_fields(docs, anchor))
    if family == "MERGER" and not (got.get("target") and got.get("cash_consideration")):
        # The deal may be disclosed only in a periodic report (EW-Autus: Q1 10-Q;
        # no 8-K/press release at announcement). Prefer periodic-document merger fields
        # when event-form documents do not yield both target and cash.
        _per = [d for d in docs if d.get("form") not in ("8-K", "8-K/A", "425", "425/A", "S-4", "S-4/A",
                                                         "10-12B", "10-12B/A", "DEFA14A", "IR-PR")]
        if _per:
            _s2, _m2, _sp2, _kw2 = _signals(_per, anchor, ticker, titles)
            if _m2.get("target") and _m2.get("cash_consideration"):
                got.update({k: v for k, v in _m2.items() if v})
    rule_keys = set(got.keys())
    rule_snapshot = dict(got)
    rule_evidence = R._build_evidence(got, docs, {}, set(got.keys()))
    models_used, models_usage, escalation_reason = [], [], []
    llm_quotes, verdicts = {}, {}
    llm_skipped = True
    confirmed, corrections, verdict_log = [], [], {}
    if args.llm and not args.rules_only:
        primary = R._worker_client(args.verify_model)
        if primary:
            profile = R.PROFILE[family]
            if family == "MERGER":
                keys = ("acquire", "acquisition", "merger", "consideration", "per share",
                        "tender", "closing", "completed", "purchase price", "transaction")
                docs = sorted(docs, key=lambda d: (abs((base.dt.date.fromisoformat(d["filed"]) - ann).days),
                                                   -sum(d["text"].lower().count(k) for k in keys)))
            ctx = {"id": ev["id"], "family": family, "ticker": ticker, "anchor": anchor}
            schema_fields = set(task_profiles.fields_for(profile))
            fields, llm_quotes, verdicts, usage = R.llm_verify(primary, profile, ctx, docs, rule_snapshot, rule_evidence)
            models_used.append(usage.get("model") or args.verify_model)
            models_usage.append({k: v for k, v in usage.items() if k != "raw_head"})
            llm_skipped = False
            key_fields = {"announcement_date", "record_date", "effective_date", "legal_effective_date",
                          "market_effective_date", "completion_date", "cash_consideration", "new_per_old"}
            for k, v in (fields or {}).items():
                if k not in key_fields or v in (None, ""):
                    continue
                old = rule_snapshot.get(k)
                status = str(((verdicts or {}).get(k) or {}).get("status") or "").strip().lower()
                if old not in (None, "") and not R._same_value(k, old, v):
                    escalation_reason.append(f"{k}: rule {old!r} -> {v!r}")
                elif status == "unsupported":
                    escalation_reason.append(f"{k}: unsupported")
            if not fields and rule_snapshot:
                escalation_reason.append("primary returned no fields")
            if args.escalate and escalation_reason and args.escalate_model != (getattr(primary, "model_id", "") or ""):
                esc = R._worker_client(args.escalate_model)
                if esc:
                    f2, q2, v2, u2 = R.llm_verify(esc, profile, ctx, docs, rule_snapshot, rule_evidence)
                    if f2 or v2:
                        fields, llm_quotes, verdicts = f2, q2, v2
                        models_used.append(u2.get("model") or args.escalate_model)
                        models_usage.append({k: v for k, v in u2.items() if k != "raw_head"})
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
                    corrections.append({"field": k, "rule": None, "llm": v, "status": "added"})
                    continue
                if R._same_value(k, old, v):
                    confirmed.append(k)
                    verdict_log[k] = "confirmed"
                    continue
                if status == "unsupported":
                    verdict_log[k] = "unsupported"
                    continue
                if quote and R._role_quote_ok(k, quote):
                    got[k] = v
                    rule_keys.discard(k)
                    corrections.append({"field": k, "rule": old, "llm": v, "status": "corrected"})
                    verdict_log[k] = "corrected"
                elif quote:
                    verdict_log[k] = "override_blocked_role_mismatch"
                else:
                    verdict_log[k] = "difference_without_quote_kept_rule"
    stats = base.get_stats()
    llm_failed = bool(args.llm and not args.rules_only and not llm_skipped and not (models_usage and any(u.get("calls") for u in models_usage)))
    evidence = R._build_evidence(got, docs, llm_quotes, rule_keys)
    score = evaluate_pit(ev, got, family, anchor, args.forward_days, evidence)
    model_used = "+".join(models_used) if models_used else "rules-only"
    ledger_info = None
    if getattr(args, "ledger", ""):
        conn = L.connect(args.ledger)
        try:
            blob_dir = Path(args.ledger_blobs) if getattr(args, "ledger_blobs", "") else Path(args.ledger).parent / "blobs"
            docs_by_url = L.save_documents(conn, blob_dir, docs)
            event_key = f"{ticker}|{anchor}"
            rec = L.record_event(conn, args.run_id, event_key, ticker, family, anchor, anchor_source,
                                 got, evidence, docs_by_url=docs_by_url, model_used=model_used,
                                 gt_event_id=ev["id"], aliases=[ev["id"]])
            ledger_info = {"event_key": event_key, "version": rec["version"],
                           "changes": rec["changes"], "conflicts": rec["conflicts"]}
        finally:
            conn.close()
    return {
        "event": ev["id"], "ticker": ticker,
        "family_gt": ev["family"], "family_detected": family,
        "family_rule": family_meta.get("rule_family", rule_family),
        "family_llm": family_meta.get("llm_family", ""),
        "family_confidence": family_meta.get("llm_confidence", 0.0),
        "family_model": family_meta.get("family_model", ""),
        "family_reason": family_meta.get("family_reason", ""),
        "family_quote": family_meta.get("family_quote", ""),
        "family_source": family_meta.get("family_source", ""),
        "family_escalated": family_meta.get("escalated", False),
        "family_scores": rule_scores, "item_hints": item_hints,
        "task_anchor": anchor, "anchor_source": anchor_source,
        "fields": got, "evidence": evidence,
        "verification": {"model_used": "+".join(models_used) if models_used else "rules-only",
                         "escalated": len(models_used) > 1, "escalation_reason": escalation_reason,
                         "llm_failed": llm_failed,
                         "models": models_usage, "confirmed": sorted(confirmed),
                         "corrections": corrections, "verdicts": verdict_log},
        "metrics": {"duration_s": round(time.monotonic() - started, 2), "documents": len(docs),
                    "llm_failed": llm_failed,
                    "requests": stats.get("requests", 0), "bytes": stats.get("bytes", 0),
                    "model_calls": sum(u["calls"] for u in models_usage)
                    + (1 if family_meta.get("family_model") else 0),
                    "input_tokens": sum(u["input_tokens"] for u in models_usage),
                    "output_tokens": sum(u["output_tokens"] for u in models_usage),
                    "cost_usd": round(sum(u["cost_usd"] for u in models_usage), 6),
                    "model_used": "+".join(models_used) if models_used else "rules-only"},
        "score": score,
        "ledger": ledger_info,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--llm", action="store_true", default=True)
    ap.add_argument("--rules-only", action="store_true", help="disable LLM family classification and verification")
    ap.add_argument("--verify-model", default=R.VERIFY_MODEL_DEFAULT)
    ap.add_argument("--escalate-model", default=R.ESCALATE_MODEL_DEFAULT)
    ap.add_argument("--no-escalate", dest="escalate", action="store_false", default=True)
    ap.add_argument("--no-ir", dest="with_ir", action="store_false", default=True,
                    help="disable issuer IR/Q4 press-release discovery (SEC only)")
    ap.add_argument("--back-days", type=int, default=14)
    ap.add_argument("--forward-days", type=int, default=60)
    ap.add_argument("--max-filings", type=int, default=8)
    ap.add_argument("--max-docs", type=int, default=8)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default="")
    ap.add_argument("--ledger", default="", help="SQLite ledger path; archives documents and records observations/versions/changes")
    ap.add_argument("--ledger-blobs", default="")
    ap.add_argument("--run-id", default=time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()))
    args = ap.parse_args()
    events = [e for e in base.load_events(ROOT / "data/ground-truth.sqlite") if e["family"] != "CASH_DIVIDEND"]
    if args.only:
        events = [e for e in events if e["id"] == args.only]
    overlay = json.loads(OVERLAY_PATH.read_text()) if OVERLAY_PATH.exists() else {}
    cmap = base.cik_map()
    titles = base.title_map()
    if args.ledger:
        _conn = L.connect(args.ledger)
        L.run_start(_conn, args.run_id, args=vars(args), pipeline_version=pc.CONTRACT_VERSION)
        _conn.close()
    results: list = [None] * len(events)
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = {pool.submit(process, ev, cmap, titles, overlay, args): i for i, ev in enumerate(events)}
        for fut, i in futs.items():
            results[i] = fut.result()
    rows = [r for r in results if r]
    text = "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n"
    if args.out:
        Path(args.out).write_text(text)
    else:
        print(text, end="")
    ran = [r for r in rows if "fields" in r]
    fam_ok = sum(1 for r in ran if r["score"]["family_ok"])
    full = sum(1 for r in ran if r["score"]["full_pass"])
    pit_ran = [r for r in ran if not r["score"].get("pit_na")]
    pit = sum(1 for r in pit_ran if r["score"]["pit_pass"])
    print(f"events={len(ran)} skipped={len(rows) - len(ran)} | family_ok={fam_ok}/{len(ran)} "
          f"| full_pass={full}/{len(ran)} | pit_pass={pit}/{len(pit_ran)} (na={len(ran) - len(pit_ran)})",
          file=sys.stderr)
    if args.ledger:
        _conn = L.connect(args.ledger)
        L.run_finish(_conn, args.run_id, {"events": len(ran), "skipped": len(rows) - len(ran),
                                          "family_ok": fam_ok, "full_pass": full, "pit_pass": pit,
                                          "cost_usd": round(sum(r["metrics"]["cost_usd"] for r in ran), 6)})
        _conn.close()


if __name__ == "__main__":
    main()
