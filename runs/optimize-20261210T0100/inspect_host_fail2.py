import json
from pathlib import Path
for run in ("diag-deepseek-prefix2", "diag-deepseek-officialhost2"):
    print("=" * 30, run)
    for task in ("ann-axp-2026-09-28", "ann-mar-2026-11-05"):
        p = Path(r"runs/optimize-20261210T0100") / run / task / "case-results.json"
        if not p.is_file():
            continue
        rows = json.loads(p.read_text(encoding="utf-8"))
        row = rows[0]
        print("TASK", task)
        print("BLOCKED", (row.get("search_continuation") or {}).get("blocked_hosts"))
        print("STOP", row.get("search_stop"))
        for g in row.get("access_gaps") or []:
            print(" GAP", g.get("step"), g.get("outcome"), g.get("http_status"), (g.get("detail") or "")[:180], g.get("url"))
