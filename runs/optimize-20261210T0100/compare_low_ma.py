import json
from pathlib import Path
base = Path(r"runs/optimize-20261210T0100")
targets = {"low-div-2026-10-21", "ma-div-finai-2026-12-01"}
for score in sorted(base.glob("*/score.json")):
    try:
        report = json.loads(score.read_text(encoding="utf-8-sig"))
    except Exception:
        continue
    for row in report.get("tasks") or []:
        for ref in row.get("references") or []:
            if ref.get("reference_id") not in targets:
                continue
            if ref.get("located_source") or ref.get("read_source") or ref.get("found_event"):
                print(score.parent.name, row["task"]["id"],
                      "loc", ref.get("located_source"), "read", ref.get("read_source"),
                      "found", ref.get("found_event"),
                      "fields", {k: v.get("outcome") for k, v in ((ref.get("field_result") or {}).get("fields") or {}).items()},
                      "url", ref.get("reference_url"))
