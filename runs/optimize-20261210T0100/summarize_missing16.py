import json
from pathlib import Path
for name in ("diag-qwen38-missing16", "diag-qwen38-final-bmy-syk-wfc"):
    p = Path(r"runs/optimize-20261210T0100") / name / "score.json"
    report = json.loads(p.read_text(encoding="utf-8-sig"))
    print("RUN", name)
    for row in report["tasks"]:
        task = row["task"]
        refs = row.get("references") or []
        found = sum(bool(r.get("found_event")) for r in refs)
        read = sum(bool(r.get("read_source")) for r in refs)
        located = sum(bool(r.get("located_source")) for r in refs)
        fields = sum(bool((r.get("field_result") or {}).get("all_known_fields_pass")) for r in refs)
        print(f"{task['id']}: located={located}/{len(refs)} read={read}/{len(refs)} found={found}/{len(refs)} fields={fields}/{len(refs)}")
