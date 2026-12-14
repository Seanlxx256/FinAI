import json
from pathlib import Path
base = Path(r"runs/optimize-20261210T0100")
for ref_id in ("abbv-div-2026-10-15", "yumc-div-2026-12-01"):
    print("=" * 20, ref_id)
    for name in ("iter-07-aligned-w37", "iter-08-qwen38-responses"):
        report = json.loads((base / name / "score.json").read_text(encoding="utf-8-sig"))
        for row in report["tasks"]:
            refs = row.get("references") or []
            if not any(r.get("reference_id") == ref_id for r in refs):
                continue
            print("RUN", name, "TASK", row["task"]["id"])
            for ref in refs:
                print(json.dumps({
                    "reference_id": ref.get("reference_id"),
                    "located": ref.get("located_source"),
                    "read": ref.get("read_source"),
                    "found": ref.get("found_event"),
                    "actual_url": ref.get("actual_url"),
                    "reference_url": ref.get("reference_url"),
                    "field_result": ref.get("field_result"),
                    "access_gaps": row.get("access_gaps"),
                    "gpt": row.get("gpt"),
                    "verdicts": row.get("verdicts"),
                }, ensure_ascii=False, indent=2)[:6000])
