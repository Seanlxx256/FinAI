import json
from pathlib import Path
p = Path(r"runs/optimize-20261210T0100/diag-qwen3827b-site5b/score.json")
r = json.loads(p.read_text(encoding="utf-8-sig"))
for row in r["tasks"]:
    refs = row.get("references") or []
    print(row["task"]["id"])
    for x in refs:
        print(" ", x.get("reference_id"), "loc", x.get("located_source"), "read", x.get("read_source"),
              "found", x.get("found_event"), "fields", (x.get("field_result") or {}).get("fields"))
