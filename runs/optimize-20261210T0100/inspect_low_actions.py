import json
import sqlite3
from pathlib import Path
base = Path(r"runs/optimize-20261210T0100/diag-qwen35-lowma-fixed2/ann-low-2026-08-28")
for f in (base / "case-journals").glob("*.sqlite"):
    con = sqlite3.connect(f)
    for body, in con.execute("select payload from batch_audit order by seq"):
        e = json.loads(body)
        action = e.get("action")
        if action in ("planned", "observed", "inventory", "case_stopped", "web_search_offered"):
            sel = e.get("selected") or {}
            obs = e.get("observation") or {}
            print(action, "STEP", e.get("step"), "TOOL", sel.get("tool"), "URL", (sel.get("url") or "")[:160],
                  "OUT", obs.get("outcome"), "CAND", bool(obs.get("candidate")))
            if action == "observed" and obs.get("options"):
                print("  OPTS", [(x.get("tool"), (x.get("url") or "")[:120]) for x in obs.get("options", [])][:8])
