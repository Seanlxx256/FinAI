import json
import sqlite3
from pathlib import Path
p = Path(r"runs/optimize-20261210T0100/diag-qwen35-stagefix/ann-low-2026-08-28/case-journals")
for f in p.glob("*.sqlite"):
    con = sqlite3.connect(f)
    for body, in con.execute("select payload from batch_audit order by seq"):
        e = json.loads(body)
        o = e.get("observation") or {}
        if o.get("provider") or o.get("unregistered_leads"):
            print("STEP", e.get("action"), "OUT", o.get("outcome"))
            print(" OPTS", [(x.get("tool"), x.get("url")) for x in (o.get("options") or [])][:10])
            print(" UNREG", o.get("unregistered_leads"))
            print(" HITS", (o.get("search_hits") or [])[:5])
