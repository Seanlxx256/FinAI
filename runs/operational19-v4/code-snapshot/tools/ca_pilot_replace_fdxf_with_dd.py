import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / "data/ca-pilot-candidates-20261215.json"
data = json.loads(P.read_text(encoding="utf-8"))
rows = [r for r in data["candidates"] if r.get("ticker") != "FDXF"]
if not any(r.get("ticker") == "DD" and r.get("action_type") == "DEMERGER_OR_SPIN_OFF" for r in rows):
    rows.append({
        "candidate_id": "demerger-dd-11", "action_type": "DEMERGER_OR_SPIN_OFF",
        "subtype": "spin_off", "ticker": "DD", "company": "DuPont de Nemours, Inc.",
        "cik": "0001666700", "announcement_date": "2024-05-22",
        "sec_filing_date": "2024-05-22", "issuer_release_date": "2024-05-22",
        "date_relation": "SAME_DAY",
        "announcement_date_basis": "First announcement of planned three-company separation",
        "form": "8-K", "accession": "0001193125-24-145041",
        "filing_url": "https://www.sec.gov/Archives/edgar/data/1666700/000119312524145041/d650562dex992.htm",
        "source_type": "SEC", "source_tier": 1,
        "discovery_method": "SEC EDGAR full-text search",
        "discovery_query": '"DuPont" electronics separation',
        "verification_status": "verified",
        "note": "Electronics/Qnity and Water separations announced; verify event split",
    })
assert len(rows) == 50
assert sum(1 for r in rows if r["action_type"] == "DEMERGER_OR_SPIN_OFF") == 10
data["candidates"] = rows
P.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("rows", len(rows))
