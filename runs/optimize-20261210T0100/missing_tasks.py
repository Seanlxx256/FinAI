import json
from pathlib import Path
p = Path(r"runs/optimize-20261210T0100/iter-07-aligned-w37/score.json")
report = json.loads(p.read_text(encoding="utf-8-sig"))
missing = []
for row in report["tasks"]:
    refs = row.get("references") or []
    if refs and not any(ref.get("found_event") for ref in refs):
        missing.append(row["task"]["id"])
print(" ".join(missing))
print("COUNT", len(missing))
