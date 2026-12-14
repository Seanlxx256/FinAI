import json
from pathlib import Path
base = Path(r"runs/optimize-20261210T0100")
old = json.loads((base / "iter-07-aligned-w37" / "score.json").read_text(encoding="utf-8-sig"))
new = json.loads((base / "iter-08-qwen38-responses" / "score.json").read_text(encoding="utf-8-sig"))

def flags(report):
    out = {}
    for row in report["tasks"]:
        for ref in row.get("references") or []:
            out[ref["reference_id"]] = bool(ref.get("found_event"))
    return out
a, b = flags(old), flags(new)
for key in sorted(set(a) | set(b)):
    if a.get(key) != b.get(key):
        print(("GAIN" if b.get(key) else "LOSS"), key)
print("old", sum(a.values()), "new", sum(b.values()), "net", sum(b.values()) - sum(a.values()))
