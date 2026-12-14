import json
from pathlib import Path
base = Path(r"runs/optimize-20261210T0100")
for score in sorted(base.glob("*/score.json")):
    try:
        report = json.loads(score.read_text(encoding="utf-8-sig"))
    except Exception:
        continue
    for row in report.get("tasks") or []:
        for ref in row.get("references") or []:
            if ref.get("reference_id") != "schw-div-2026-11-13":
                continue
            if ref.get("read_source") or ref.get("located_source") or ref.get("found_event"):
                print(score.parent.name, row["task"]["id"],
                      "loc", ref.get("located_source"), "read", ref.get("read_source"),
                      "found", ref.get("found_event"),
                      "fields", {k: v.get("outcome") for k, v in ((ref.get("field_result") or {}).get("fields") or {}).items()},
                      "matched", json.dumps(ref.get("matched_sources"), ensure_ascii=False)[:400])
