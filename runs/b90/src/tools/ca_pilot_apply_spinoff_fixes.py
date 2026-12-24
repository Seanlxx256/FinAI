import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / "data/ca-pilot-candidates-20261215.json"
data = json.loads(P.read_text(encoding="utf-8"))
rows = data["candidates"]

# Remove the duplicate FedEx Freight spinco filing; the parent FDX event is kept.
rows = [r for r in rows if r.get("ticker") != "FDXF"]
assert not any(r.get("ticker") == "DD" and r.get("action_type") == "DEMERGER_OR_SPIN_OFF" for r in rows)
rows.append({
    "candidate_id": "demerger-dd-11",
    "action_type": "DEMERGER_OR_SPIN_OFF",
    "subtype": "spin_off",
    "ticker": "DD",
    "company": "DuPont de Nemours, Inc.",
    "cik": "0001666700",
    "announcement_date": "2024-05-22",
    "sec_filing_date": "2024-05-22",
    "issuer_release_date": "2024-05-22",
    "date_relation": "SAME_DAY",
    "announcement_date_basis": "SEC filing date; issuer announcement date to verify",
    "form": "8-K",
    "accession": "0001193125-24-145041",
    "filing_url": "https://www.sec.gov/Archives/edgar/data/1666700/000119312524145041/d650562dex992.htm",
    "source_type": "SEC", "source_tier": 1,
    "discovery_method": "SEC EDGAR full-text search",
    "discovery_query": '"DuPont" electronics separation',
    "verification_status": "needs_first_announcement",
    "note": "DuPont Electronics separation announcement; verify this is the first public announcement",
})

# Update ILMN to the official 8-K that approved the GRAIL spin-off; keep a flag
# because an earlier announcement may exist.
for row in rows:
    if row.get("ticker") == "ILMN":
        row.update({
            "announcement_date": "2024-06-03",
            "sec_filing_date": "2024-06-03",
            "issuer_release_date": "2024-06-03",
            "date_relation": "SAME_DAY",
            "filing_url": "https://www.sec.gov/Archives/edgar/data/1110803/000119312524153239/d700243d8k.htm",
            "verification_status": "needs_first_announcement",
            "note": "8-K board approval of GRAIL spin-off; confirm no earlier issuer announcement",
        })
    if row.get("ticker") == "LBTYA":
        row.update({
            "announcement_date": "2024-10-29",
            "sec_filing_date": "2024-10-29",
            "issuer_release_date": "2024-10-29",
            "date_relation": "SAME_DAY",
            "filing_url": "https://www.sec.gov/Archives/edgar/data/1570585/000157058524000309/ex991-investorcalltodiscus.htm",
            "verification_status": "needs_first_announcement",
            "note": "Investor call announcement; confirm whether first Sunrise spin-off announcement",
        })

P.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("rows", len(rows), "spinoffs", sum(1 for r in rows if r["action_type"] == "DEMERGER_OR_SPIN_OFF"))
