import json
from pathlib import Path
p = Path(r"runs/optimize-20261210T0100/diag-qwen35-lowma-fixed2/score.json")
r = json.loads(p.read_text(encoding="utf-8-sig"))
for row in r["tasks"]:
    for ref in row.get("references") or []:
        if ref.get("reference_id") not in {"low-div-2026-10-21", "ma-div-finai-2026-12-01"}:
            continue
        print(row["task"]["id"], "loc", ref.get("located_source"), "read", ref.get("read_source"),
              "found", ref.get("found_event"), "url", ref.get("reference_url"))
        print(json.dumps(ref.get("field_result"), ensure_ascii=False)[:1000])
