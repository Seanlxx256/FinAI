#!/usr/bin/env python3
"""Multi-market registry + RIC normalization + GT event validation (foundation).

Source of truth: data/markets/markets.json (transcribed from the user-provided
Country/Exchange/RIC-suffix table, 25 markets).
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "data/markets/markets.json"
SEED_PATH = ROOT / "data/markets/seed-universe.csv"
SCHEMA_PATH = ROOT / "data/markets/ca-gt.schema.json"
DATE_RX = re.compile(r"^20\d\d-\d\d-\d\d$")
FAMILIES = {"CASH_DIVIDEND", "STOCK_SPLIT", "MERGER", "SPIN_OFF", "OTHER_CORPORATE_ACTION"}
TIERS = {"T1_SEC", "T1_EXCHANGE", "T1_REGULATOR", "T1_EXCHANGE_DATA", "T2_EXCHANGE_QUOTE", "T3_ISSUER_Q4", "T3_ISSUER_IR_LEAD"}
STATUSES = {"verified", "partial", "blocked", "needs_review"}
FREQUENCIES = {"quarterly", "semi_annual", "annual", "monthly", "irregular", None}


def load_registry(path: Path = REGISTRY_PATH) -> dict:
    return json.loads(path.read_text())


_REG = None


def registry() -> dict:
    global _REG
    if _REG is None:
        _REG = load_registry()
    return _REG


def markets() -> list[dict]:
    return registry()["markets"]


def market(market_id: str) -> dict | None:
    mid = (market_id or "").strip().upper()
    for m in markets():
        if m["market_id"].upper() == mid or m["country"].lower() == (market_id or "").strip().lower():
            return m
    return None


def ric_suffix_index() -> dict[str, str]:
    return registry()["ric_suffix_index"]


def suffixes_for(market_id: str) -> list[str]:
    m = market(market_id)
    if not m:
        raise KeyError(f"unknown market: {market_id}")
    return [e["ric_suffix"] for e in m["exchanges"]]


def _exchange_suffix(m: dict, exchange: str | None) -> str:
    if not exchange:
        prim = [e for e in m["exchanges"] if e["primary"]] or m["exchanges"]
        if len(prim) > 1:
            raise ValueError(f"exchange required for multi-venue market {m['market_id']}: {[e['name'] for e in prim]}")
        return prim[0]["ric_suffix"]
    q = exchange.strip().lower()
    for e in m["exchanges"]:
        if q in {e["name"].lower(), (e.get("mic") or "").lower(), e["ric_suffix"].lower(), e["ric_suffix"].lstrip(".").lower()}:
            return e["ric_suffix"]
    # common venue aliases
    aliases = {
        "nyse": ".N", "nasdaq": ".OQ", "otc": ".PK", "otc pink": ".PK", "pink": ".PK",
        "tokyo": ".T", "fukuoka": ".FU", "xetra": ".DE", "frankfurt": ".DE", "börse frankfurt": ".DE",
    }
    if q in aliases and aliases[q] in suffixes_for(m["market_id"]):
        return aliases[q]
    raise ValueError(f"exchange {exchange!r} not in market {m['market_id']} venues: {[e['name'] for e in m['exchanges']]}")


def ric_for(ticker: str, market_id: str, exchange: str | None = None) -> str:
    """Build a RIC from a local ticker + market (and optional exchange for multi-venue markets)."""
    t = (ticker or "").strip()
    if not t:
        raise ValueError("empty ticker")
    if re.search(r"\.[A-Za-z]{1,3}$", t):
        # already looks like a RIC; validate its suffix against the requested market
        parsed = parse_ric(t)
        if not parsed:
            raise ValueError(f"unknown RIC suffix in {t!r}")
        if parsed["market_id"] != market(market_id)["market_id"]:
            raise ValueError(f"RIC {t!r} belongs to {parsed['market_id']}, not {market_id}")
        return t.upper() if parsed["suffix"] not in (".OQ", ".PK", ".N") else t
    m = market(market_id)
    if not m:
        raise KeyError(f"unknown market: {market_id}")
    suffix = _exchange_suffix(m, exchange)
    return f"{t}{suffix}"


def parse_ric(ric: str) -> dict | None:
    """Parse '<local_ticker><RIC suffix>' -> market/exchange metadata (longest suffix first)."""
    r = (ric or "").strip()
    if not r or "." not in r:
        return None
    suffix_map = ric_suffix_index()
    # match longest suffix first (e.g. .OQ before .Q if ever added)
    for suffix in sorted(suffix_map, key=len, reverse=True):
        if r.upper().endswith(suffix.upper()):
            local = r[: -len(suffix)]
            if not local:
                return None
            mid = suffix_map[suffix]
            m = market(mid)
            venues = [e["name"] for e in m["exchanges"] if e["ric_suffix"] == suffix]
            return {"ric": r, "local_ticker": local, "suffix": suffix, "market_id": mid,
                    "country": m["country"], "currency": m["currency"],
                    "exchanges": venues, "mic": ([e.get("mic") for e in m["exchanges"] if e["ric_suffix"] == suffix] or [None])[0]}
    return None


def validate_gt_event(ev: dict, check_market_currency: bool = False) -> tuple[list[str], list[str]]:
    """Validate one multi-market GT event against data/markets/ca-gt.schema.json semantics.

    Returns (errors, warnings). Pure-Python (no jsonschema dependency).
    """
    errors: list[str] = []
    warnings: list[str] = []
    required = ["event_id", "market_id", "exchange", "ric", "company", "family", "currency",
                "source_tier", "evidence_url", "as_of", "verification_status"]
    for k in required:
        if ev.get(k) in (None, ""):
            errors.append(f"missing required field: {k}")
    if ev.get("family") and ev["family"] not in FAMILIES:
        errors.append(f"invalid family: {ev['family']}")
    if ev.get("source_tier") and ev["source_tier"] not in TIERS:
        errors.append(f"invalid source_tier: {ev['source_tier']}")
    if ev.get("verification_status") and ev["verification_status"] not in STATUSES:
        errors.append(f"invalid verification_status: {ev['verification_status']}")
    if "frequency" in ev and ev["frequency"] not in FREQUENCIES:
        errors.append(f"invalid frequency: {ev['frequency']}")
    if ev.get("currency") and not re.fullmatch(r"[A-Z]{3}", str(ev["currency"])):
        errors.append(f"currency must be ISO 4217 alpha-3: {ev.get('currency')}")
    for d in ("announcement_date", "ex_date", "record_date", "payment_date", "as_of"):
        v = ev.get(d)
        if v not in (None, "") and not DATE_RX.match(str(v)):
            errors.append(f"{d} must be YYYY-MM-DD: {v}")
    # date ordering sanity (announcement <= ex/record < pay) when present
    def dt(k):
        return str(ev.get(k)) if ev.get(k) and DATE_RX.match(str(ev.get(k))) else None
    rec, pay, ann = dt("record_date"), dt("payment_date"), dt("announcement_date")
    if ann and rec and ann > rec:
        errors.append(f"announcement_date {ann} after record_date {rec}")
    if rec and pay and rec > pay:
        errors.append(f"record_date {rec} after payment_date {pay}")
    # RIC must parse and belong to declared market
    parsed = parse_ric(ev.get("ric", ""))
    if not parsed:
        errors.append(f"cannot parse RIC: {ev.get('ric')}")
    elif ev.get("market_id") and parsed["market_id"] != str(ev["market_id"]).upper():
        errors.append(f"RIC {ev['ric']} belongs to {parsed['market_id']}, event market_id={ev['market_id']}")
    # RIC suffix must be a listed venue for the market
    m = market(str(ev.get("market_id", "")))
    if m and parsed and parsed["suffix"] not in suffixes_for(m["market_id"]):
        errors.append(f"RIC suffix {parsed['suffix']} not in market {m['market_id']} table")
    if m and ev.get("currency") and check_market_currency and ev["currency"] != m["currency"]:
        warnings.append(f"currency {ev['currency']} differs from market primary {m['currency']} (allowed for USD-declaring issuers; verify)")
    if ev.get("evidence_url") and not re.match(r"^https?://", str(ev["evidence_url"])):
        errors.append("evidence_url must be http(s)")
    if ev.get("family") == "CASH_DIVIDEND":
        ap = ev.get("amount_per_share")
        if ap is None:
            errors.append("CASH_DIVIDEND requires amount_per_share")
        elif not isinstance(ap, (int, float)) or ap <= 0:
            errors.append(f"amount_per_share must be a positive number: {ap}")
        for k in ("record_date", "payment_date"):
            if ev.get(k) in (None, ""):
                warnings.append(f"CASH_DIVIDEND missing {k}")
    return errors, warnings


V2_REQUIRED = ["event_id", "issuer_event_id", "market_id", "ric", "company", "family", "currency",
               "announcement_date", "announcement_type", "approval_required", "event_status", "period_type",
               "source_tier", "evidence_url", "as_of", "verification_status"]
V2_ANNOUNCEMENT_TYPES = {"board_declaration", "results_proposal", "agm_notice", "agm_resolution", "exchange_notice", "other"}
V2_EVENT_STATUS = {"proposed", "approved", "paid", "cancelled"}
V2_PERIOD_TYPES = {"interim", "final", "special", "annual", "quarterly", "monthly", "irregular", "other"}
V2_LISTING_ROLES = {"primary", "secondary", "dual_primary", "adr", "otc"}
V2_ANNOUNCEMENT_STATUS = {"proposed", "approved", "declared"}
V2_UNITS = {"major", "GBp", "cents", "pence"}
V2_PAYMENT_FORMS = {"cash", "stock", "scrip", "mixed", "unknown"}
V2_METHODS = {"rule", "llm_verified", "lead_table", "lead_label_block", "manual"}


def _business_days_between(earlier: str, later: str) -> int:
    """Whole business days (Mon-Fri) from earlier date to later date (later >= earlier)."""
    import datetime as _dt
    a, b = _dt.date.fromisoformat(earlier), _dt.date.fromisoformat(later)
    n = 0
    cur = a
    while cur < b:
        cur += _dt.timedelta(days=1)
        if cur.weekday() < 5:
            n += 1
    return n


def validate_gt_event_v2(ev: dict, check_ex_record: bool = True) -> tuple[list[str], list[str]]:
    """Validate a multi-market GT v2 event (listing + issuer grouping + AGM lifecycle).

    Returns (errors, warnings). Also checks ex/record offset against market registry defaults.
    """
    errors: list[str] = []
    warnings: list[str] = []
    for k in V2_REQUIRED:
        if ev.get(k) in (None, ""):
            errors.append(f"missing required field: {k}")
    if ev.get("announcement_type") and ev["announcement_type"] not in V2_ANNOUNCEMENT_TYPES:
        errors.append(f"invalid announcement_type: {ev['announcement_type']}")
    if ev.get("event_status") and ev["event_status"] not in V2_EVENT_STATUS:
        errors.append(f"invalid event_status: {ev['event_status']}")
    if ev.get("period_type") and ev["period_type"] not in V2_PERIOD_TYPES:
        errors.append(f"invalid period_type: {ev['period_type']}")
    if ev.get("listing_role") and ev["listing_role"] not in V2_LISTING_ROLES:
        errors.append(f"invalid listing_role: {ev['listing_role']}")
    if ev.get("announcement_status") and ev["announcement_status"] not in V2_ANNOUNCEMENT_STATUS:
        errors.append(f"invalid announcement_status: {ev['announcement_status']}")
    if ev.get("declared_unit") and ev["declared_unit"] not in V2_UNITS:
        errors.append(f"invalid declared_unit: {ev['declared_unit']}")
    if ev.get("payment_form") and ev["payment_form"] not in V2_PAYMENT_FORMS:
        errors.append(f"invalid payment_form: {ev['payment_form']}")
    if ev.get("extraction_method") and ev["extraction_method"] not in V2_METHODS:
        errors.append(f"invalid extraction_method: {ev['extraction_method']}")
    if ev.get("currency") and not re.fullmatch(r"[A-Z]{3}", str(ev["currency"])):
        errors.append(f"currency must be ISO 4217 alpha-3: {ev.get('currency')}")
    if not isinstance(ev.get("approval_required"), bool):
        errors.append("approval_required must be boolean")
    for d in ("announcement_date", "approval_date", "ex_date", "record_date", "payment_date", "as_of"):
        v = ev.get(d)
        if v not in (None, "") and not DATE_RX.match(str(v)):
            errors.append(f"{d} must be YYYY-MM-DD: {v}")
    def dt(k):
        return str(ev.get(k)) if ev.get(k) and DATE_RX.match(str(ev.get(k))) else None
    ann, appr, exd, rec, pay = dt("announcement_date"), dt("approval_date"), dt("ex_date"), dt("record_date"), dt("payment_date")
    if ann and appr and appr < ann:
        errors.append(f"approval_date {appr} before announcement_date {ann}")
    if ann and pay and pay < ann:
        errors.append(f"payment_date {pay} before announcement_date {ann}")
    if rec and pay and rec > pay:
        errors.append(f"record_date {rec} after payment_date {pay}")
    if ev.get("event_status") == "approved" and ev.get("approval_required") and not appr:
        warnings.append("event_status=approved with approval_required=true but no approval_date")
    if ev.get("event_status") == "proposed" and appr:
        warnings.append("event_status=proposed but approval_date present")
    if ev.get("announcement_status") == "proposed" and ev.get("approval_required") is False:
        warnings.append("announcement_status=proposed but approval_required=false")
    if ev.get("approval_required") is True and ev.get("announcement_status") == "approved":
        warnings.append("approval_required=true but announcement_status=approved (should be proposed at first disclosure)")
    for se in ev.get("supporting_evidence") or []:
        if not isinstance(se, dict) or not se.get("url") or not se.get("quote"):
            errors.append("supporting_evidence items require url and quote")
        elif not re.match(r"^https?://", str(se.get("url"))):
            errors.append(f"supporting_evidence url must be http(s): {se.get('url')}")
    if ev.get("approval_required") and ev.get("approval_body") == "board":
        warnings.append("approval_required=true but approval_body=board")
    if ev.get("event_status") in ("approved", "paid") and ev.get("approval_required") and not appr:
        warnings.append("approved/paid AGM-required event should record approval_date")
    # RIC / market / venue checks
    parsed = parse_ric(ev.get("ric", ""))
    if not parsed:
        errors.append(f"cannot parse RIC: {ev.get('ric')}")
    elif ev.get("market_id") and parsed["market_id"] != str(ev["market_id"]).upper():
        errors.append(f"RIC {ev['ric']} belongs to {parsed['market_id']}, event market_id={ev['market_id']}")
    m = market(str(ev.get("market_id", "")))
    if m and parsed and parsed["suffix"] not in suffixes_for(m["market_id"]):
        errors.append(f"RIC suffix {parsed['suffix']} not in market {m['market_id']} table")
    if ev.get("evidence_url") and not re.match(r"^https?://", str(ev["evidence_url"])):
        errors.append("evidence_url must be http(s)")
    if ev.get("family") == "CASH_DIVIDEND":
        ap = ev.get("amount_per_share")
        if ap is None:
            errors.append("CASH_DIVIDEND requires amount_per_share")
        elif not isinstance(ap, (int, float)) or ap <= 0:
            errors.append(f"amount_per_share must be a positive number: {ap}")
        if ev.get("declared_unit") == "GBp" and ev.get("currency") != "GBP":
            errors.append("declared_unit=GBp requires currency=GBP")
        if ev.get("period_type") in (None, ""):
            warnings.append("CASH_DIVIDEND missing period_type")
        if ev.get("event_status") == "proposed" and ev.get("approval_required") is False:
            warnings.append("proposed dividend with approval_required=false (check board vs AGM)")
        if ev.get("event_status") == "paid" and pay is None:
            warnings.append("event_status=paid but payment_date missing")
    # AGM approval consistency
    if ev.get("approval_required") is True and ev.get("event_status") == "approved" and not ev.get("approval_date"):
        warnings.append("approval_required=true and event_status=approved: approval_date recommended")
    # ex/record offset against market rule
    if check_ex_record and exd and rec and m:
        expected = m.get("ex_record_offset_business_days")
        diff = _business_days_between(exd, rec)
        if expected is not None:
            actual = -diff if exd < rec else (diff if exd > rec else 0)
            # registry offset is ex - record in business days (negative when ex earlier)
            if actual != int(expected) and not ev.get("ex_record_exception"):
                warnings.append(f"ex/record offset {actual} bd (ex {exd}, record {rec}) differs from market default {expected}; set ex_record_exception with reason if intentional")
    if ev.get("ex_date") and ev.get("record_date") and ev["ex_date"] > ev["record_date"] and not ev.get("ex_record_exception"):
        warnings.append("ex_date after record_date (unusual; set ex_record_exception with reason if intentional)")
    return errors, warnings


def validate_any_gt_event(ev: dict) -> tuple[list[str], list[str]]:
    """Validate either v1/v2 GT event depending on presence of issuer_event_id."""
    if "issuer_event_id" in ev:
        return validate_gt_event_v2(ev)
    return validate_gt_event(ev)


def export_csv(out: Path | None = None) -> Path:
    out = out or ROOT / "data/markets/markets.csv"
    rows = markets()
    with out.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["market_id", "country", "iso3", "region", "wave", "coverage_status",
                    "exchanges", "ric_suffixes", "currency", "timezone", "languages", "regulator", "existing_assets"])
        for m in rows:
            w.writerow([m["market_id"], m["country"], m["iso3"], m["region"], m["wave"], m["coverage_status"],
                        "; ".join(f'{e["name"]} ({e.get("mic") or "MIC?"})' for e in m["exchanges"]),
                        "; ".join(m["ric_suffixes"]), m["currency"], m["timezone"],
                        "/".join(m["languages"]), m["regulator"], m.get("existing_assets", "")])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--ric", nargs=2, metavar=("TICKER", "MARKET"), help="build RIC: ticker + market_id (optional --exchange)")
    ap.add_argument("--exchange", default="")
    ap.add_argument("--parse", metavar="RIC")
    ap.add_argument("--validate", metavar="JSONL_OR_JSON", help="validate GT event file(s)")
    ap.add_argument("--v2", action="store_true", help="validate as multi-market GT v2 (listing+issuer+AGM lifecycle)")
    ap.add_argument("--export-csv", action="store_true")
    args = ap.parse_args()
    if args.list:
        for m in markets():
            print(f"{m['market_id']:2} {m['country']:15} {';'.join(m['ric_suffixes']):14} {m['currency']} {m['timezone']:20} wave={m['wave']} {m['coverage_status']}")
    if args.ric:
        print(ric_for(args.ric[0], args.ric[1], args.exchange or None))
    if args.parse:
        print(json.dumps(parse_ric(args.parse), ensure_ascii=False))
    if args.export_csv:
        print(export_csv())
    if args.validate:
        p = Path(args.validate)
        items = []
        if p.suffix == ".jsonl":
            items = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
        else:
            raw = json.loads(p.read_text())
            items = raw if isinstance(raw, list) else (raw.get("markets") if isinstance(raw, dict) and "markets" in raw else [raw])
        bad = 0
        for i, ev in enumerate(items):
            errs, warns = validate_gt_event_v2(ev) if args.v2 else validate_gt_event(ev)
            if errs:
                bad += 1
                print(f"[{i}] {ev.get('event_id') or ev.get('ric')}: ERRORS {errs}")
            for w in warns:
                print(f"[{i}] {ev.get('event_id') or ev.get('ric')}: WARN {w}")
        print(f"validated {len(items)} events: {len(items)-bad} ok, {bad} with errors")
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
