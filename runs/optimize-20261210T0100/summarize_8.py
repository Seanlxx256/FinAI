import json
from pathlib import Path
p = Path(r"runs/optimize-20261210T0100/diag-qwen3827b-notlocated8/score.json")
report = json.loads(p.read_text(encoding="utf-8-sig"))
for row in report["tasks"]:
    task = row["task"]
    refs = row.get("references") or []
    for ref in refs:
        print(json.dumps({
            "task": task["id"],
            "ref": ref.get("reference_id"),
            "located": ref.get("located_source"),
            "read": ref.get("read_source"),
            "found": ref.get("found_event"),
            "fields": (ref.get("field_result") or {}).get("fields"),
            "url": (ref.get("field_result") or {}).get("url"),
            "access_gaps": row.get("access_gaps"),
        }, ensure_ascii=False, indent=2)[:3500])
