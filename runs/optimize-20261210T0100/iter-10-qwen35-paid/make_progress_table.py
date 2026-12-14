import json
from pathlib import Path

base = Path(r"runs/optimize-20261210T0100")
full = json.loads((base / "iter-10-qwen35-paid/score.json").read_text(encoding="utf-8-sig"))
searchfix = json.loads((base / "diag-qwen35-searchfix/score.json").read_text(encoding="utf-8-sig"))

# Latest targeted results that supersede the full run's stage for these refs.
latest = {}
for row in searchfix["tasks"]:
    for ref in row.get("references") or []:
        if ref.get("reference_id") in {"yum-div-2026-11-27", "low-div-2026-10-21"}:
            latest[ref["reference_id"]] = ref

rows = []
for row in full["tasks"]:
    refs = row.get("references") or []
    for idx, ref in enumerate(refs, 1):
        rid = ref.get("reference_id")
        if not rid:
            continue
        item = latest.get(rid, ref)
        task = row["task"]
        label = f"{task['ticker']} {task['target']}"
        if len(refs) > 1:
            label += f" #{idx}"
        loc = item.get("located_source")
        read = item.get("read_source")
        found = item.get("found_event")
        fr = item.get("field_result") or {}
        fields = fr.get("fields") or {}
        passed = sum(1 for v in fields.values() if v.get("outcome") == "pass")
        total = len(fields) or (4 if task.get("ticker") in ("ABBV",) else 3)
        field_text = f"{passed}/{len(fields)}" if fields else "—"
        result = "✅" if found and fields and passed == len(fields) else "❌"
        rows.append((label, rid, loc, read, found, field_text, result))

print("| 题目 | 定位 | 读到 | 事件 | 字段 | 结果 |")
print("|---|---|---|---|---|---|")
for label, rid, loc, read, found, field_text, result in rows:
    print(f"| **{label}** | {'✅' if loc else '❌'} | {'✅' if read else '❌'} | {'✅' if found else '❌'} | {field_text} | {result} |")
print("ROWS", len(rows))
