import json
from pathlib import Path
p = Path(r"runs/optimize-20261210T0100/iter-09-final-full/score.json")
r = json.loads(p.read_text(encoding="utf-8-sig"))
for row in r["tasks"]:
    refs = row.get("references") or []
    bad = [x for x in refs if not x.get("located_source")]
    if not bad:
        continue
    print("=" * 20)
    print("TASK", row["task"]["id"], "bad", len(bad))
    for x in bad:
        print(" REF", x.get("reference_id"), "read", x.get("read_source"), "found", x.get("found_event"))
    for g in row.get("access_gaps") or []:
        print(" GAP", g.get("step"), g.get("outcome"), g.get("http_status"), (g.get("detail") or "")[:160], g.get("url"))
    for c in row.get("gpt") or []:
        if c.get("state") != "succeeded":
            print(" GPT", c.get("operation"), c.get("state"), c.get("error_kind"))
    for lead in ((row.get("source_confirmation") or {}).get("unresolved_leads") or []):
        print(" LEAD", lead.get("url"))
