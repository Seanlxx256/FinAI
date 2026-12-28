import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GT = ROOT / "data/ca-pilot-groundtruth-20261215.json"
SHA = ROOT / "data/ca-pilot-groundtruth-20261215.sha256"

data = json.loads(GT.read_text(encoding="utf-8"))
for ref in data["references"]:
    ref["freeze_version"] = "ca-pilot-20261215-v1"
    ref["groundtruth_status"] = "partial_not_disclosed" if ref.get("missing_required_fields") else "frozen"

canonical = json.dumps(data["references"], ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")).encode("utf-8")
digest = hashlib.sha256(canonical).hexdigest()
data["schema_version"] = "ca-pilot-groundtruth-v1"
data["dataset_status"] = "frozen"
data["frozen_at"] = "2026-12-15"
data["reference_count"] = len(data["references"])
data["content_sha256"] = digest
data["freeze_notes"] = (
    "Frozen v1. First-announcement fields; fields not disclosed at the first "
    "announcement remain null with field_status=not_disclosed_at_announcement. "
    "Split effective dates GLAI/HBIA/CSPI/SGN completed from official filings; "
    "HBIA uses the 2026-05-20 8-K as the later field source. "
    "11 references remain partial_not_disclosed for later-disclosed terms."
)
GT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
SHA.write_text(f"{digest}  ca-pilot-groundtruth-20261215.json\n", encoding="utf-8")
print("frozen", len(data["references"]), "sha256", digest)
