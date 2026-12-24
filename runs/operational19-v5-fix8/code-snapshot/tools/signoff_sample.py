"""Sign a small cash-dividend sample into the ground-truth store.

For each sample dividend: pin the original (SHA-256), locate amount/record/pay in
the parsed text, add field evidence and sign the event. Access gaps (403 etc.)
are recorded, never signed. A non-payer is signed as a checked_no_event window.

Run from the repository root::

    python3 tools/signoff_sample.py
"""

import hashlib
import ssl
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.content.parse import parse_document
from d2d.ground_truth_db import (add_field_evidence, connect, sign_coverage,
                                 sign_event, signoff_state)

DB = ROOT / "data/ground-truth.sqlite"
REVIEWER = "sim-reviewer"

# event_id -> expected amount / record / pay, used for verification + evidence.
SAMPLE = {
    "aapl-div-2026-11-12": {"amount": "0.27", "record": "2026-11-12", "pay": "2026-11-16"},
    "msft-div-finai-2026-12-02": {"amount": "0.98", "record": "2027-02-18", "pay": "2027-03-11"},
    "nvda-div-finai-2026-11-17": {"amount": "0.25", "record": "2026-12-02", "pay": "2026-12-23"},
    "dis-div-2026-12-16": {"amount": "1.00", "record": "2026-12-16", "pay": "2027-01-22"},
    "dis-div-2027-06-11": {"amount": "1.00", "record": "2027-06-11", "pay": "2027-07-13"},
}


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


_MONTHS = ("January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December")
_MONTHS3 = tuple(m[:3] for m in _MONTHS)


def _date_forms(iso):
    """Candidate phrasings of an ISO date as they appear in issuer text."""
    d = datetime.fromisoformat(iso)
    return [iso,
            f"{_MONTHS[d.month - 1]} {d.day}, {d.year}",
            f"{_MONTHS3[d.month - 1]} {d.day}, {d.year}",
            f"{_MONTHS3[d.month - 1]}. {d.day}, {d.year}",
            f"{_MONTHS[d.month - 1]} {d.day} {d.year}",
            f"{_MONTHS3[d.month - 1]} {d.day} {d.year}"]


def _context():
    ctx = ssl.create_default_context()
    if Path("/etc/ssl/cert.pem").is_file():
        ctx.load_verify_locations(cafile="/etc/ssl/cert.pem")
    return ctx


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "CA signoff test@example.com"})
    with urllib.request.urlopen(req, timeout=20, context=_context()) as resp:
        return resp.read()


def main():
    db = connect(DB)
    signed = 0
    for event_id, exp in SAMPLE.items():
        doc = db.execute("SELECT url FROM documents WHERE id=?", (f"doc:{event_id}",)).fetchone()
        if doc is None:
            print(f"SKIP  {event_id}: no document")
            continue
        try:
            body = fetch(doc["url"])
        except urllib.error.HTTPError as exc:
            print(f"GAP   {event_id}: HTTP {exc.code}")
            continue
        except Exception as exc:  # noqa: BLE001
            print(f"GAP   {event_id}: {type(exc).__name__}")
            continue
        sha = hashlib.sha256(body).hexdigest()
        # A document is keyed by its content hash, so two installments of one
        # announcement share one document rather than violating UNIQUE(url, sha256).
        db.execute("INSERT OR IGNORE INTO documents (id, url, sha256, captured_at) VALUES (?, ?, ?, ?)",
                   (sha, doc["url"], sha, _now()))
        parsed = parse_document(body, url=doc["url"])
        text = parsed.get("text", "")
        citations, missing = [], []
        for field, value in (("amount_per_share", exp["amount"]),
                             ("record_date", exp["record"]),
                             ("payment_date", exp["pay"])):
            forms = [value] if field == "amount_per_share" else _date_forms(value)
            idx, quote = -1, None
            for form in forms:
                idx = text.find(form)
                if idx >= 0:
                    quote = form
                    break
            if idx < 0:
                missing.append(field)
                continue
            add_field_evidence(db, event_id, 1, field, sha,
                               [idx, idx + len(quote)], quote, association="regular")
            citations.append({"field": field, "quote": quote})
        if missing:
            print(f"VERIFY-FAIL {event_id}: not found in text: {missing}")
            continue
        sign_event(db, event_id, REVIEWER, sha, citations=citations)
        signed += 1
        print(f"SIGNED {event_id} {sha[:12]} ({len(citations)} fields) state={signoff_state(db, event_id)}")

    # Negative: AMZN is a non-payer over the regular window.
    sign_coverage(db, "US:AMZN:COMMON", "CASH_DIVIDEND", "announcement_date",
                  "2025-12-01", "2026-11-30", "checked_no_event", REVIEWER,
                  checked_sources=["data.sec.gov/submissions"])
    db.commit()
    db.close()
    print(f"\nsigned {signed}/{len(SAMPLE)} dividends + 1 negative window (AMZN)")


if __name__ == "__main__":
    main()
