import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / "data/ca-pilot-candidates-20261215.json"
data = json.loads(P.read_text(encoding="utf-8"))
rows = data["candidates"]

SEC = "https://www.sec.gov/Archives/edgar/data/"

# Candidate-level date/source corrections, all based on official SEC documents
# or the issuer release filed as an SEC exhibit.
fixes = {
    "COKE": {
        "filing_url": SEC + "317540/000031754025000030/cokepressrelease030425.htm",
        "announcement_date": "2025-03-04",
        "sec_filing_date": "2025-03-04",
        "issuer_release_date": "2025-03-04",
        "date_relation": "SAME_DAY",
        "verification_status": "verified",
        "note": "2025-05-16 was split finalization; 2025-03-04 is first announcement",
    },
    "FLEX": {
        "filing_url": SEC + "866374/000086637426000009/flexex992-3312026.htm",
        "announcement_date": "2026-05-05",
        "sec_filing_date": "2026-05-05",
        "issuer_release_date": "2026-05-05",
        "date_relation": "SAME_DAY",
        "verification_status": "verified",
        "note": "First announcement of intent to spin off Cloud and Power Infrastructure",
    },
    "FDX": {
        "filing_url": SEC + "1048911/000095017024138448/fdx-ex99_1.htm",
        "announcement_date": "2024-12-19",
        "sec_filing_date": "2024-12-19",
        "issuer_release_date": "2024-12-19",
        "date_relation": "SAME_DAY",
        "verification_status": "verified",
        "note": "First announcement of FedEx Freight separation",
    },
    "HON": {
        "filing_url": SEC + "773840/000077384025000005/exhibit992-winter.htm",
        "announcement_date": "2025-02-06",
        "sec_filing_date": "2025-02-06",
        "issuer_release_date": "2025-02-06",
        "date_relation": "SAME_DAY",
        "verification_status": "verified",
        "note": "First announcement of Automation and Aerospace separation; 2026-03-06 was notes offering",
    },
    "HBIA": {
        "announcement_date": "2026-04-20",
        "sec_filing_date": "2026-04-24",
        "issuer_release_date": "2026-04-20",
        "date_relation": "ISSUER_FIRST",
        "verification_status": "verified",
        "note": "Issuer shareholder letter dated 2026-04-20; SEC filing 2026-04-24",
    },
    "NRIM": {
        "announcement_date": "2025-08-22",
        "sec_filing_date": "2025-08-25",
        "issuer_release_date": "2025-08-22",
        "date_relation": "ISSUER_FIRST",
        "verification_status": "verified",
        "note": "Issuer release dated 2025-08-22; SEC filing 2025-08-25",
    },
    "CSPI": {
        "announcement_date": "2024-02-21",
        "sec_filing_date": "2024-02-22",
        "issuer_release_date": "2024-02-21",
        "date_relation": "ISSUER_FIRST",
        "verification_status": "verified",
        "note": "Issuer release dated 2024-02-21; SEC filing 2024-02-22",
    },
    "FTLF": {
        "sec_filing_date": "2025-02-05",
        "issuer_release_date": "2025-02-05",
        "date_relation": "SAME_DAY",
        "verification_status": "verified",
    },
    "YOSH": {
        "sec_filing_date": "2025-07-18",
        "issuer_release_date": "2025-07-18",
        "date_relation": "SAME_DAY",
        "verification_status": "verified",
    },
    "LMED": {
        "sec_filing_date": "2026-07-15",
        "issuer_release_date": "2026-07-15",
        "date_relation": "SAME_DAY",
        "verification_status": "verified",
    },
    "PRG": {
        "subtype": "authorization_or_program",
        "verification_status": "reclassified",
        "note": "Accelerated share repurchase / share repurchase program, not a tender offer",
    },
    "OPY": {
        "subtype": "authorization_or_program",
        "verification_status": "reclassified",
        "note": "Share repurchase program authorization, not a tender offer",
    },
    "LBTYA": {
        "verification_status": "needs_first_announcement",
        "note": "Current 2024-11-15 document is tax opinion/pro forma; find first Sunrise spin-off announcement",
    },
    "ILMN": {
        "verification_status": "needs_first_announcement",
        "note": "Current 2024-06-27 document is pro forma financials; find first GRAIL spin-off announcement",
    },
    "GEV": {
        "verification_status": "needs_first_announcement",
        "note": "Current 2024-04-02 document is completion; find first GE Vernova spin-off announcement",
    },
    "FDXF": {
        "verification_status": "duplicate_event",
        "note": "Same FedEx Freight separation event as FDX; keep one event",
        "duplicate_of": "FDX",
    },
    "AXM": {
        "verification_status": "needs_review",
        "note": "Spin-off related officer appointment; verify whether issuer-level spin-off event",
    },
    "ADVB": {
        "verification_status": "needs_review",
        "note": "Spin-off agreement; verify whether public distribution announcement",
    },
}

for row in rows:
    row.setdefault("sec_filing_date", row.get("announcement_date"))
    row.setdefault("issuer_release_date", None)
    row.setdefault("date_relation", "UNKNOWN")
    row.setdefault("verification_status", "unreviewed")
    row.setdefault("note", "")
    fix = fixes.get(row["ticker"])
    if fix:
        row.update(fix)

P.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("updated", len(rows))
