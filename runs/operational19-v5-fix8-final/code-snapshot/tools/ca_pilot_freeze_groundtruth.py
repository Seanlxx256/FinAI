import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CANDIDATES = ROOT / "data/ca-pilot-candidates-20261215.json"
GT = ROOT / "data/ca-pilot-groundtruth-20261215.json"

# Split effective-date completion from official filings.
# GLAI/CSPI/SGN: dates disclosed in the original announcement.
# HBIA: date disclosed in the later 2026-05-20 8-K.
fallback_sources = {
    "GLAI": {
        "value": "2024-01-29",
        "source_url": "https://www.sec.gov/Archives/edgar/data/1473490/000149315224004439/form8-k.htm",
        "source_date": "2024-01-31",
        "field_as_of": "2024-01-31",
        "quote": "effective as of 11:45 a.m. (Eastern time) on January 29, 2024",
    },
    "HBIA": {
        "value": "2026-05-15",
        "source_url": "https://www.sec.gov/Archives/edgar/data/732417/000073241726000065/hbia-20260515.htm",
        "source_date": "2026-05-20",
        "field_as_of": "2026-05-20",
        "quote": "Articles of Amendment ... filed with the Iowa Secretary of State to effect the Amendment on May 15, 2026",
    },
    "CSPI": {
        "value": "2024-03-20",
        "market_value": "2024-03-21",
        "source_url": "https://www.sec.gov/Archives/edgar/data/356037/000035603724000020/cspi-20240221xex99d1.htm",
        "source_date": "2024-02-21",
        "field_as_of": "2024-02-21",
        "quote": "distribution date ... March 20, 2024 ... expected to trade on a post-split basis at the market open on March 21, 2024",
    },
    "SGN": {
        "value": "2024-11-16",
        "source_url": "https://www.sec.gov/Archives/edgar/data/1898474/000121390024099326/ea0221569-8k_signing.htm",
        "source_date": "2024-11-18",
        "field_as_of": "2024-11-18",
        "quote": "approved a 1-for-48 reverse stock split ... effective on November 16, 2024",
    },
}

# SGN's first public announcement was the 2024-11-06 press release, referenced
# by the later 8-K; the 2024-11-18 8-K is the SEC filing.
cand_data = json.loads(CANDIDATES.read_text(encoding="utf-8"))
for row in cand_data["candidates"]:
    if row.get("ticker") == "SGN":
        row.update({
            "announcement_date": "2024-11-06",
            "sec_filing_date": "2024-11-18",
            "issuer_release_date": "2024-11-06",
            "issuer_release_url": "https://www.sec.gov/Archives/edgar/data/1898474/000121390024094996/ea022018801ex99-1_signing.htm",
            "date_relation": "ISSUER_FIRST",
            "verification_status": "verified",
            "note": "2024-11-06 press release announced the reverse split; 2024-11-18 8-K confirms effective date",
        })
CANDIDATES.write_text(json.dumps(cand_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

gt = json.loads(GT.read_text(encoding="utf-8"))
for ref in gt["references"]:
    ticker = ref.get("ticker")
    if ticker not in fallback_sources:
        continue
    fix = fallback_sources[ticker]
    fields = ref["required_fields"]
    fields["effective_date"] = fix["value"]
    if "market_value" in fix:
        fields["market_effective_date"] = fix["market_value"]
    if ticker == "SGN":
        ref["announcement_date"] = "2024-11-06"
        ref["issuer_release_date"] = "2024-11-06"
        ref["date_relation"] = "ISSUER_FIRST"
    missing = [m for m in ref.get("missing_required_fields", []) if m != "effective_date"]
    ref["missing_required_fields"] = missing
    ref.setdefault("field_status", {})["effective_date"] = "present"
    ref.setdefault("field_sources", []).append({
        "field": "effective_date",
        "value": fix["value"],
        "source_url": fix["source_url"],
        "source_date": fix["source_date"],
        "field_as_of": fix["field_as_of"],
        "quote": fix["quote"],
    })
    if "market_value" in fix:
        ref["field_sources"].append({
            "field": "market_effective_date",
            "value": fix["market_value"],
            "source_url": fix["source_url"],
            "source_date": fix["source_date"],
            "field_as_of": fix["field_as_of"],
            "quote": fix["quote"],
        })
    ref["groundtruth_status"] = "frozen" if not missing else "partial_not_disclosed"
    ref["freeze_version"] = "ca-pilot-20261215-v1"

# Freeze metadata. Hash the reference list (excluding this envelope checksum).
canonical = json.dumps(gt["references"], ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")).encode("utf-8")
gt["schema_version"] = "ca-pilot-groundtruth-v1"
gt["dataset_status"] = "frozen"
gt["frozen_at"] = "2026-12-15"
gt["reference_count"] = len(gt["references"])
gt["content_sha256"] = hashlib.sha256(canonical).hexdigest()
gt["freeze_notes"] = (
    "Frozen v1. First-announcement fields; fields not disclosed at the first "
    "announcement remain null with field_status=not_disclosed_at_announcement. "
    "Split effective dates GLAI/HBIA/CSPI/SGN completed from official filings; "
    "HBIA uses the 2026-05-20 8-K as the later field source."
)
GT.write_text(json.dumps(gt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("frozen", len(gt["references"]), "sha256", gt["content_sha256"])
