import json
from pathlib import Path
base = Path(r"runs/optimize-20261210T0100")
for run, task in [("iter-08-qwen38-responses", "ann-bkr-2026-10-27"),
                  ("iter-08-qwen38-responses", "ann-googl-2026-10-28"),
                  ("iter-01-expanded", "ann-low-2026-08-28")]:
    rows = json.loads((base / run / task / "case-results.json").read_text(encoding="utf-8"))
    print(run, task)
    for d in rows[0].get("documents") or []:
        print(json.dumps({k: d.get(k) for k in ("url", "sha256", "publication_date", "issues")},
                         ensure_ascii=False, indent=2))
