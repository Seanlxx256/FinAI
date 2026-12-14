import json
from pathlib import Path
p = Path(r"runs/optimize-20261210T0100/iter-10-qwen35-paid/score.json")
r = json.loads(p.read_text(encoding="utf-8-sig"))
print("TOTAL", r["overall"])
for row in r["tasks"]:
    for ref in row.get("references") or []:
        if ref.get("found_event") and all(
                v.get("outcome") == "pass" for v in ((ref.get("field_result") or {}).get("fields") or {}).values()):
            continue
        print("-" * 20)
        print(row["task"]["id"], ref.get("reference_id"))
        print("loc", ref.get("located_source"), "read", ref.get("read_source"), "found", ref.get("found_event"))
        print("url", ref.get("reference_url"))
        print("fields", json.dumps(ref.get("field_result"), ensure_ascii=False)[:900])
print("--- access gaps")
for row in r["tasks"]:
    gaps = row.get("access_gaps") or []
    if gaps:
        print(row["task"]["id"], [(g.get("step"), g.get("outcome"), g.get("http_status"), (g.get("detail") or "")[:80]) for g in gaps][:8])
