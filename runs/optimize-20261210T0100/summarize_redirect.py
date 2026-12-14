import json
from pathlib import Path
p = Path(r"runs/optimize-20261210T0100/diag-qwen35-redirect/score.json")
r = json.loads(p.read_text(encoding="utf-8-sig"))
for row in r["tasks"]:
    for ref in row.get("references") or []:
        print(row["task"]["id"], "loc", ref.get("located_source"), "read", ref.get("read_source"),
              "found", ref.get("found_event"), "url", ref.get("reference_url"))
        fr = ref.get("field_result") or {}
        print("  fields", {k: v.get("outcome") for k, v in (fr.get("fields") or {}).items()})
