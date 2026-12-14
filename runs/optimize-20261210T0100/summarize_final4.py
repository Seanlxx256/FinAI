import json
from pathlib import Path
p = Path(r"runs/optimize-20261210T0100/diag-qwen3827b-final4/score.json")
r = json.loads(p.read_text(encoding="utf-8-sig"))
for row in r["tasks"]:
    refs = row.get("references") or []
    if not refs:
        continue
    print(row["task"]["id"])
    for x in refs:
        f = (x.get("field_result") or {}).get("fields") or {}
        print(" ", x.get("reference_id"), "loc", x.get("located_source"), "read", x.get("read_source"),
              "found", x.get("found_event"), "fields", {k: v.get("outcome") for k, v in f.items()})
