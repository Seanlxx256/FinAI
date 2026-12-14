import json
from pathlib import Path
base = Path(r"runs/optimize-20261210T0100")
for run in ("iter-09-final-full", "iter-10-qwen35-paid"):
    print("=" * 30, run)
    p = base / run / "ann-schw-2026-10-22/case-results.json"
    rows = json.loads(p.read_text(encoding="utf-8"))
    for row in rows:
        for doc in row.get("documents") or []:
            print("URL", doc.get("url"))
            print("ISSUES", doc.get("issues"))
            print("RULE", json.dumps(doc.get("rule_events"), ensure_ascii=False)[:4000])
            print("MODEL", json.dumps(doc.get("model_events"), ensure_ascii=False)[:2500])
        print("STATE", row.get("state"), "FOLLOWUP", json.dumps(row.get("research_followup"), ensure_ascii=False))
