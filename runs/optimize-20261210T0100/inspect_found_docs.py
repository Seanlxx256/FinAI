import json
from pathlib import Path
base = Path(r"runs/optimize-20261210T0100")
pairs = [
    ("iter-08-qwen38-responses", "ann-bkr-2026-10-27"),
    ("iter-08-qwen38-responses", "ann-googl-2026-10-28"),
    ("iter-01-expanded", "ann-low-2026-08-28"),
    ("iter-09-final-full", "ann-bkr-2026-10-27"),
    ("iter-09-final-full", "ann-googl-2026-10-28"),
]
for run, task in pairs:
    p = base / run / task / "case-results.json"
    print("=" * 30, run, task)
    if not p.is_file():
        print("MISSING")
        continue
    for row in json.loads(p.read_text(encoding="utf-8")):
        print("STATE", row.get("state"))
        for d in row.get("documents") or []:
            print("DOC", d.get("url"))
            print(" ISSUES", d.get("issues"))
            print(" RULE", json.dumps(d.get("rule_events"), ensure_ascii=False)[:2200])
            print(" MODEL", json.dumps(d.get("model_events"), ensure_ascii=False)[:2200])
