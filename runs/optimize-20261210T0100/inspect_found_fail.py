import json
from pathlib import Path
base = Path(r"runs/optimize-20261210T0100")
targets = {"bkr-div-2026-11-10", "googl-div-2026-12-07", "low-div-2026-10-21"}
for score in sorted(base.glob("*/score.json")):
    try:
        report = json.loads(score.read_text(encoding="utf-8-sig"))
    except Exception:
        continue
    for row in report.get("tasks") or []:
        for ref in row.get("references") or []:
            if ref.get("reference_id") not in targets or not ref.get("read_source"):
                continue
            print("=" * 30)
            print("RUN", score.parent.name, "TASK", (row.get("task") or {}).get("id"))
            print("REF", ref.get("reference_id"), "found", ref.get("found_event"))
            print("REFERENCE_URL", ref.get("reference_url"))
            print("EXPECTED", json.dumps(ref.get("expected_fields"), ensure_ascii=False))
            print("FIELD_RESULT", json.dumps(ref.get("field_result"), ensure_ascii=False, indent=2)[:5000])
            print("MATCHED_SOURCES", json.dumps(ref.get("matched_sources"), ensure_ascii=False, indent=2)[:5000])
            print("REVIEW_LEADS", json.dumps(row.get("review_leads"), ensure_ascii=False)[:1500])
