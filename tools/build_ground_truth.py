"""Build the 46-stock corporate-action ground-truth candidate.

Consolidates the teammate's sourced holdings-history (46 events with citations)
and FinAI's JGLO research records into a canonical per-ticker ground-truth
candidate, then cross-checks dividends against FinAI's supplier claims. The
output is a PROVISIONAL reference: every record is sourced but not yet
independently signed off, so ``signoff`` stays ``pending`` until a human attests
each event.

Run from the repository root::

    python3 tools/build_ground_truth.py
"""

import json
import re
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOLDINGS = ROOT / "integrations/corporate-action/data/ca-overview/holdings-history.json"
CLAIMS_DIR = ROOT / "reports/jglo-us-46/latest-2026-12-03/claims"
RESULTS = ROOT / "reports/jglo-us-46/latest-2026-12-03/results.json"
UNIVERSE = ROOT / "data/watchlists/jglo-us-46/universe.txt"
BACKFILL = ROOT / "data/rare-events-backfill.json"
OUTPUT = ROOT / "data/ground-truth-46.json"

FAMILIES = {"CASH_DIVIDEND", "STOCK_SPLIT", "REVERSE_STOCK_SPLIT", "SPIN_OFF", "CASH_MERGER"}


def parse_amount(raw):
    if raw is None:
        return None
    match = re.match(r"^\$?(\d+(?:\.\d+)?)$", str(raw).strip())
    return match.group(1) if match else None


def _decimal(value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None


def normalize(event):
    family = event.get("event_type")
    if family not in FAMILIES:
        raise ValueError(f"unknown event_type: {family}")
    dates = {role: event[role] for role in ("announcement_date", "record_date", "payment_date")
             if event.get(role) is not None}
    terms = {}
    amount = parse_amount(event.get("amount_per_share"))
    if amount is not None:
        terms["amount_per_share"] = amount
        terms["currency"] = "USD"
    return {
        "ticker": event["ticker"], "family": family, "event_id": event["event_id"],
        "dates": dates, "terms": terms,
        "source": {k: event.get(k) for k in ("source_url", "source_title", "source_access",
                                             "observed_on", "public_date", "locator", "evidence_text")},
        "provenance": "teammate-holdings-history", "signoff": "pending",
    }


def load_finai_stocks(results_file):
    """Ticker -> FinAI research record (verdict, qualification, types, terms)."""
    rows = json.loads(results_file.read_text(encoding="utf-8"))["stocks"]
    return {row["ticker"]: row for row in rows}


def load_finai_claims(directory):
    """Ticker -> {fields, case_id} for the supplier claim."""
    claims = {}
    for path in sorted(directory.glob("*.json")):
        row = json.loads(path.read_text(encoding="utf-8"))
        claims[row["ticker"]] = {"fields": row.get("fields", {}), "case_id": row.get("case_id")}
    return claims


def latest_dividend(records):
    """The sourced dividend record with the latest record date for a ticker."""
    dividends = [r for r in records if r["family"] == "CASH_DIVIDEND"]
    if not dividends:
        return None
    return max(dividends, key=lambda r: r["dates"].get("record_date", ""))


def align_dividend(record, claim_fields):
    """True/False/None: does the sourced dividend agree with the FinAI claim on
    amount and pay date? None when there is no comparable claim (a different
    dividend period or missing claim fields)."""
    if record is None or not claim_fields:
        return None
    if not all(claim_fields.get(k) for k in ("record_date", "pay_date", "distribution_amount")):
        return None
    if record["dates"].get("record_date") != claim_fields.get("record_date"):
        return None  # a different dividend period, not a comparable conflict
    amount_ok = _decimal(record["terms"].get("amount_per_share")) == _decimal(claim_fields["distribution_amount"])
    pay_ok = record["dates"].get("payment_date") == claim_fields.get("pay_date")
    return amount_ok and pay_ok


def parse_finai_terms(types, terms):
    """Extract (amount, record_date, pay_date) from FinAI's human-readable terms."""
    if not types or "现金派息" not in types:
        return None
    amount = re.search(r"每股 \$?([\d.]+)", terms or "")
    record = re.search(r"登记 (\d{4}-\d{2}-\d{2})", terms or "")
    pay = re.search(r"支付 (\d{4}-\d{2}-\d{2})", terms or "")
    return {
        "amount_per_share": amount.group(1) if amount else None,
        "record_date": record.group(1) if record else None,
        "payment_date": pay.group(1) if pay else None,
    }


def from_finai_stock(stock):
    """Build a canonical record for a ticker covered only by FinAI's research row."""
    ticker = stock["ticker"]
    types = stock.get("types") or ""
    terms = stock.get("terms") or ""
    disclosed = stock.get("disclosed")
    source_url = (stock.get("urls") or [None])[0]
    parsed = parse_finai_terms(types, terms)
    if parsed:
        dates = {role: value for role, value in (
            ("announcement_date", disclosed), ("record_date", parsed["record_date"]),
            ("payment_date", parsed["payment_date"])) if value}
        gt_terms = {"amount_per_share": parsed["amount_per_share"], "currency": "USD"}
        return {
            "ticker": ticker, "family": "CASH_DIVIDEND",
            "event_id": f"{ticker.lower()}-div-finai-{disclosed or 'undated'}",
            "dates": dates, "terms": gt_terms,
            "source": {"source_url": source_url, "source_title": types,
                       "observed_on": disclosed, "public_date": disclosed},
            "provenance": "finai-jglo-stocks", "signoff": "pending",
        }
    # A non-dividend corporate action (e.g. a buyback) outside the five families.
    return {
        "ticker": ticker, "family": "OUT_OF_SCOPE",
        "event_id": f"{ticker.lower()}-other-{disclosed or 'undated'}",
        "dates": {"announcement_date": disclosed} if disclosed else {},
        "terms": {"description": terms} if terms else {},
        "source": {"source_url": source_url, "source_title": types,
                   "observed_on": disclosed, "public_date": disclosed},
        "provenance": "finai-jglo-stocks", "signoff": "pending",
    }


_DATE_ROLE_BY_FAMILY = {
    "STOCK_SPLIT": "effective_date", "CASH_MERGER": "completion_date",
    "MERGER": "completion_date", "SPIN_OFF": "completion_date",
}


def _event_id_date(event_id):
    """Extract a YYYY-MM-DD (or year) from a trailing date in an event id."""
    match = re.search(r"((?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:[0-2]\d|3[01]))$", event_id or "")
    if match:
        s = match.group(1)
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    match = re.search(r"((?:19|20)\d{2})$", event_id or "")
    if match:
        return f"{match.group(1)}-01-01"
    return None


def fill_missing_dates(events):
    """Give marker-only rare events (split/merger/spin-off) a structured date
    derived from their event id, so they land inside/outside the right window
    instead of staying undated."""
    for event in events:
        if event.get("dates"):
            continue
        role = _DATE_ROLE_BY_FAMILY.get(event.get("family"))
        if role is None:
            continue
        value = _event_id_date(event.get("event_id"))
        if value:
            event["dates"] = {role: value}
    return events


def main():
    universe = [line.strip() for line in UNIVERSE.read_text().split() if line.strip()]
    events = [normalize(e) for e in json.loads(HOLDINGS.read_text(encoding="utf-8"))["events"]]
    events += json.loads(BACKFILL.read_text(encoding="utf-8"))["events"]
    fill_missing_dates(events)
    stocks = load_finai_stocks(RESULTS)
    claims = load_finai_claims(CLAIMS_DIR)

    by_ticker = defaultdict(list)
    for record in events:
        by_ticker[record["ticker"]].append(record)

    # Fill dividend gaps keyed on "has no CASH_DIVIDEND" so a backfilled split or
    # merger does not mask a missing dividend.
    dividend_tickers = {r["ticker"] for r in events if r["family"] == "CASH_DIVIDEND"}
    for ticker in sorted(set(universe) - dividend_tickers):
        stock = stocks.get(ticker)
        if stock is None:
            continue
        record = from_finai_stock(stock)
        if record["family"] != "CASH_DIVIDEND":
            continue  # non-dividend rows are only used for fully-uncovered tickers
        events.append(record)
        by_ticker[ticker].append(record)
    # Fully-uncovered tickers still get their FinAI record (e.g. a buyback).
    for ticker in sorted(set(universe) - set(by_ticker)):
        stock = stocks.get(ticker)
        if stock is None:
            continue
        record = from_finai_stock(stock)
        events.append(record)
        by_ticker[ticker].append(record)
    still_missing = sorted(set(universe) - set(by_ticker))

    # Supplier claims and their verdicts live separately from event answers: a
    # verdict belongs to one claim/event version, not to every event of a ticker.
    supplier_claims = {}
    for ticker in sorted(set(universe)):
        entry = claims.get(ticker) or {}
        supplier_claims[ticker] = {
            "source": "stockanalysis",
            "source_event_id": entry.get("case_id"),
            "claim_version": 1,
            "fields": entry.get("fields", {}),
            "verdict": (stocks.get(ticker) or {}).get("verdict"),
            "qualification": (stocks.get(ticker) or {}).get("qualification"),
        }

    # Cross-check the latest sourced dividend per ticker against the FinAI claim.
    matches, mismatches, no_claim, different_period = [], [], [], []
    for ticker, records in sorted(by_ticker.items()):
        latest = latest_dividend(records)
        if latest is None:
            continue
        claim = (claims.get(ticker) or {}).get("fields", {})
        if not all(claim.get(k) for k in ("record_date", "pay_date", "distribution_amount")):
            no_claim.append(ticker)
            continue
        if latest["dates"].get("record_date") != claim.get("record_date"):
            different_period.append(ticker)
            continue
        match = align_dividend(latest, claim)
        (matches if match is True else mismatches).append(ticker)

    family_counts = Counter(r["family"] for r in events)
    payload = {
        "as_of": date.today().isoformat(), "universe": len(universe),
        "covered_tickers": len(by_ticker), "missing_tickers": still_missing,
        "signoff": "pending_independent_review",
        "source": ["teammate-holdings-history", "finai-jglo-stocks-and-claims", "research-backfill"],
        "family_counts": dict(family_counts),
        "supplier_claims": supplier_claims,
        "alignment": {
            "latest_dividend_match": sorted(matches),
            "latest_dividend_mismatch": sorted(mismatches),
            "latest_dividend_different_period": sorted(different_period),
            "latest_dividend_no_comparable_claim": sorted(no_claim),
        },
        "events": events,
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"universe: {len(universe)}  covered: {len(by_ticker)}  events: {len(events)}  (signoff: 0 / {len(events)} pending)")
    if still_missing:
        print(f"still missing: {still_missing}")
    print("family_counts:", dict(family_counts))
    print(f"latest-dividend cross-check: match {len(matches)} / mismatch {len(mismatches)} / different-period {len(different_period)} / no-claim {len(no_claim)}")
    print("supplier verdicts:", dict(Counter(v["verdict"] for v in supplier_claims.values())))
    if mismatches:
        print("mismatched tickers:", sorted(mismatches))
    if different_period:
        print("different-period tickers (research newer than claim):", sorted(different_period))
    print(f"wrote {OUTPUT}")


if __name__ == "__main__":
    main()
