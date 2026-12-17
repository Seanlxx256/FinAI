import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / "data/ca-pilot-candidates-20261215.json"
data = json.loads(P.read_text(encoding="utf-8"))
rows = [r for r in data["candidates"] if r.get("ticker") not in {"ADVB", "AXM", "GEV"}]

rows.extend([
    {
        "candidate_id": "demerger-hon-solstice-2024-10-08",
        "action_type": "DEMERGER_OR_SPIN_OFF", "subtype": "spin_off",
        "ticker": "HON", "company": "Honeywell International Inc.",
        "cik": "0000773840",
        "announcement_date": "2024-10-08", "sec_filing_date": "2024-10-08",
        "issuer_release_date": "2024-10-08", "date_relation": "SAME_DAY",
        "announcement_date_basis": "First announcement of Advanced Materials spin-off",
        "form": "8-K", "accession": "0000773840-24-000091",
        "filing_url": "https://www.sec.gov/Archives/edgar/data/773840/000077384024000091/exhibit991-oct8pressrelease.htm",
        "source_type": "SEC", "source_tier": 1,
        "discovery_method": "SEC EDGAR full-text search",
        "discovery_query": '"Honeywell" "spin-off"',
        "verification_status": "verified",
        "note": "Advanced Materials/Solstice spin-off announcement",
        "child": "Solstice Advanced Materials",
    },
    {
        "candidate_id": "demerger-ge-healthcare-2021-11-09",
        "action_type": "DEMERGER_OR_SPIN_OFF", "subtype": "spin_off",
        "ticker": "GE", "company": "General Electric Company",
        "cik": "0000040545",
        "announcement_date": "2021-11-09", "sec_filing_date": "2021-11-09",
        "issuer_release_date": "2021-11-09", "date_relation": "SAME_DAY",
        "announcement_date_basis": "First announcement of GE HealthCare separation",
        "form": "8-K", "accession": "0000950142-21-003661",
        "filing_url": "https://www.sec.gov/Archives/edgar/data/40545/000095014221003661/eh210200653_ex9901.htm",
        "source_type": "SEC", "source_tier": 1,
        "discovery_method": "SEC EDGAR full-text search",
        "discovery_query": '"GE HealthCare" spin-off',
        "verification_status": "verified",
        "note": "GE announced separation of GE HealthCare",
        "child": "GE HealthCare",
    },
    {
        "candidate_id": "demerger-ge-vernova-2021-11-09",
        "action_type": "DEMERGER_OR_SPIN_OFF", "subtype": "spin_off",
        "ticker": "GE", "company": "General Electric Company",
        "cik": "0000040545",
        "announcement_date": "2021-11-09", "sec_filing_date": "2021-11-09",
        "issuer_release_date": "2021-11-09", "date_relation": "SAME_DAY",
        "announcement_date_basis": "First announcement of GE Vernova separation",
        "form": "8-K", "accession": "0000950142-21-003661",
        "filing_url": "https://www.sec.gov/Archives/edgar/data/40545/000095014221003661/eh210200653_ex9901.htm",
        "source_type": "SEC", "source_tier": 1,
        "discovery_method": "SEC EDGAR full-text search",
        "discovery_query": '"GE Vernova" separation',
        "verification_status": "verified",
        "note": "GE announced separation of GE Vernova",
        "child": "GE Vernova",
    },
])

for row in rows:
    if row.get("ticker") == "SITC":
        row.update({
            "announcement_date": "2024-07-30", "sec_filing_date": "2024-07-30",
            "issuer_release_date": "2024-07-30", "date_relation": "SAME_DAY",
            "filing_url": "https://www.sec.gov/Archives/edgar/data/894315/000095017024087497/sitc-ex99_1.htm",
            "verification_status": "needs_first_announcement",
            "note": "Curbline spin-off announcement candidate; verify first disclosure",
        })
    if row.get("ticker") == "LBTYA":
        row.update({
            "announcement_date": "2024-09-09", "sec_filing_date": "2024-09-09",
            "issuer_release_date": "2024-09-09", "date_relation": "SAME_DAY",
            "filing_url": "https://www.sec.gov/Archives/edgar/data/1570585/000157058524000264/ex992-20240909xsunrisexc.htm",
            "verification_status": "needs_first_announcement",
            "note": "Sunrise spin-off announcement candidate; verify first disclosure",
        })

# Keep exactly ten spin-off events for the pilot (some may still be flagged).
spinoffs = [r for r in rows if r["action_type"] == "DEMERGER_OR_SPIN_OFF"]
assert len(spinoffs) == 10, len(spinoffs)
data["candidates"] = rows
P.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("rows", len(rows), "spinoffs", len(spinoffs))
