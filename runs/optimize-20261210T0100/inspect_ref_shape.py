import json
from pathlib import Path
p = Path(r"runs/optimize-20261210T0100/iter-09-final-full/score.json")
r = json.loads(p.read_text(encoding="utf-8-sig"))
for row in r["tasks"]:
    refs = row.get("references") or []
    if refs:
        print(json.dumps(refs[0], ensure_ascii=False, indent=2)[:4000])
        break
