import json
from pathlib import Path
base = Path(r"runs/optimize-20261210T0100")
runs = {
    "initial": "iter-00-baseline",
    "prev": "iter-08-qwen38-responses",
    "final": "iter-09-final-full",
}
def flags(name):
    p = base / name / "score.json"
    r = json.loads(p.read_text(encoding="utf-8-sig"))
    out = {}
    for row in r["tasks"]:
        for ref in row.get("references") or []:
            out[ref["reference_id"]] = bool(ref.get("found_event"))
    return out
a, b, c = flags(runs["initial"]), flags(runs["prev"]), flags(runs["final"])
print("initial", sum(a.values()), "prev", sum(b.values()), "final", sum(c.values()))
for key in sorted(set(a) | set(b) | set(c)):
    if b.get(key) != c.get(key):
        print(("GAIN" if c.get(key) else "LOSS"), key)
print("gains", sum(1 for k in c if c[k] and not b.get(k)), "losses", sum(1 for k in c if b.get(k) and not c[k]))
