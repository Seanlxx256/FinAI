"""Build the 46-stock corporate-action ground-truth candidate.

Consolidates the teammate's sourced holdings-history (46 events with citations)
into a canonical per-ticker ground-truth candidate and cross-checks it against
FinAI's JGLO research records and supplier claims. The output is a PROVISIONAL
reference: every record is sourced but not yet independently signed off, so
``signoff`` stays ``pending`` until a human attests each event.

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
    """Ticker -> FinAI research record (verdict, qualification, types, disclosed)."""
    rows = json.loads(results_file.read_text(encoding="utf-8"))["stocks"]
    return {row["ticker"]: row for row in rows}


def load_finai_claims(directory):
    """Ticker -> structured supplier claim fields."""
    claims = {}
    for path in sorted(directory.glob("*.json")):
        row = json.loads(path.read_text(encoding="utf-8"))
        claims[row["ticker"]] = row.get("fields", {})
    return claims


def latest_dividend(records):
    """The sourced dividend record with the latest record date for a ticker."""
    dividends = [r for r in records if r["family"] == "CASH_DIVIDEND"]
    if not dividends:
        return None
    return max(dividends, key=lambda r: r["dates"].get("record_date", ""))


def align_dividend(record, claim_fields):
    """True/False/None: does the sourced dividend agree with the FinAI claim on
    amount, record and pay date? None when there is no comparable claim."""
    if record is None or not claim_fields:
        return None
    if not all(claim_fields.get(k) for k in ("record_date", "pay_date", "distribution_amount")):
        return None
    amount_ok = _decimal(record["terms"].get("amount_per_share")) == _decimal(claim_fields["distribution_amount"])
    record_ok = record["dates"].get("record_date") == claim_fields.get("record_date")
    pay_ok = record["dates"].get("payment_date") == claim_fields.get("pay_date")
    return amount_ok and record_ok and pay_ok


def main():
    events = [normalize(e) for e in json.loads(HOLDINGS.read_text(encoding="utf-8"))["events"]]
    stocks = load_finai_stocks(RESULTS)
    claims = load_finai_claims(CLAIMS_DIR)

    by_ticker = defaultdict(list)
    for record in events:
        by_ticker[record["ticker"]].append(record)
        stock = stocks.get(record["ticker"], {})
        record["finai_verdict"] = stock.get("verdict")
        record["finai_qualification"] = stock.get("qualification")

    # Cross-check the latest sourced dividend per ticker against the FinAI claim.
    matches, mismatches, no_claim = [], [], []
    for ticker, records in sorted(by_ticker.items()):
        latest = latest_dividend(records)
        match = align_dividend(latest, claims.get(ticker))
        if match is True:
            matches.append(ticker)
        elif match is False:
            mismatches.append(ticker)
        elif latest is not None:
            no_claim.append(ticker)

    family_counts = Counter(r["family"] for r in events)
    universe = [line.strip() for line in UNIVERSE.read_text().split() if line.strip()]
    missing = sorted(set(universe) - set(by_ticker))
    payload = {
        "as_of": date.today().isoformat(), "universe": len(universe),
        "covered_tickers": len(by_ticker), "missing_tickers": missing,
        "signoff": "pending_independent_review",
        "source": ["teammate-holdings-history", "finai-jglo-stocks-and-claims"],
        "family_counts": dict(family_counts),
        "alignment": {
            "latest_dividend_match": sorted(matches),
            "latest_dividend_mismatch": sorted(mismatches),
            "latest_dividend_no_comparable_claim": sorted(no_claim),
            "finai_verdicts": dict(Counter(r["finai_verdict"] for r in events)),
        },
        "events": events,
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"universe: {len(universe)}  covered: {len(by_ticker)}  events: {len(events)}  (signoff: 0 signed / {len(events)} pending)")
    if missing:
        print(f"missing from holdings-history: {missing}")
    print("family_counts:", dict(family_counts))
    print(f"latest-dividend cross-check: match {len(matches)} / mismatch {len(mismatches)} / no-claim {len(no_claim)}")
    print("finai verdicts:", dict(Counter(r["finai_verdict"] for r in events)))
    if mismatches:
        print("mismatched tickers:", sorted(mismatches))
    print(f"wrote {OUTPUT}")


if __name__ == "__main__":
    main()
