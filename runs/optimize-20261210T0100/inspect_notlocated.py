import json
from pathlib import Path
p = Path(r"runs/optimize-20261210T0100/iter-08-qwen38-responses/score.json")
report = json.loads(p.read_text(encoding="utf-8-sig"))
for row in report["tasks"]:
    task = row["task"]
    refs = row.get("references") or []
    bad = [r for r in refs if not r.get("located_source")]
    if not bad:
        continue
    print("=" * 25)
    print("TASK", task["id"], "refs", len(refs), "not_located", len(bad))
    for ref in bad:
        print("REF", ref.get("reference_id"), "read", ref.get("read_source"), "found", ref.get("found_event"))
    print("GAPS")
    for gap in (row.get("access_gaps") or []):
        print(" ", gap.get("step"), gap.get("outcome"), gap.get("http_status"), gap.get("detail"), gap.get("url"))
    print("GPT")
    for call in (row.get("gpt") or []):
        print(" ", call.get("operation"), call.get("state"), call.get("error_kind"), call.get("web_search_calls"))
    print("CONFIRMATION")
    for lead in ((row.get("source_confirmation") or {}).get("unresolved_leads") or []):
        print(" ", lead.get("url"))
