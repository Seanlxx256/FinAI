import json
from pathlib import Path
base = Path(r"runs/optimize-20261210T0100")
targets = {"axp-div-2026-10-09", "jnj-div-2026-11-24", "mar-div-2026-11-19"}
for score in sorted(base.glob("*/score.json")):
    try:
        report = json.loads(score.read_text(encoding="utf-8-sig"))
    except Exception:
        continue
    for row in report.get("tasks") or []:
        for ref in row.get("references") or []:
            if ref.get("reference_id") not in targets or not ref.get("located_source"):
                continue
            print("=" * 25)
            print("RUN", score.parent.name, "TASK", (row.get("task") or {}).get("id"))
            print("REF", ref.get("reference_id"), "read", ref.get("read_source"), "found", ref.get("found_event"))
            print("REF_URL", ref.get("reference_url"))
            print("ACTUAL", (ref.get("field_result") or {}).get("url"))
            for g in row.get("access_gaps") or []:
                print(" GAP", g.get("step"), g.get("outcome"), g.get("http_status"), (g.get("detail") or "")[:250], g.get("url"))
            for c in row.get("gpt") or []:
                if c.get("state") != "succeeded":
                    print(" GPT", c.get("operation"), c.get("state"), c.get("error_kind"))
