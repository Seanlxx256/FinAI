import json
from pathlib import Path

base = Path(r"runs/optimize-20261210T0100")
best = {}
for score in sorted(base.glob("*/score.json")):
    try:
        report = json.loads(score.read_text(encoding="utf-8-sig"))
    except Exception:
        continue
    run = score.parent.name
    for row in report.get("tasks") or []:
        task = row.get("task") or {}
        for ref in row.get("references") or []:
            rid = ref.get("reference_id")
            if not rid:
                continue
            fr = ref.get("field_result") or {}
            fields = fr.get("fields") or {}
            expected = ref.get("expected_fields") or {}
            field_pass = bool(fields) and len(fields) == len(expected) and all(
                (v or {}).get("outcome") == "pass" for v in fields.values())
            item = best.setdefault(rid, {
                "ticker": task.get("ticker"), "task": task.get("id"),
                "located": False, "read": False, "found": False, "fields": False,
                "url": None, "run": None,
            })
            for key in ("located", "read", "found", "fields"):
                value = {"located": ref.get("located_source"), "read": ref.get("read_source"),
                         "found": ref.get("found_event"), "fields": field_pass}[key]
                if value and not item[key]:
                    item[key] = True
                    if key in ("found", "fields"):
                        item["run"] = run
                        item["url"] = fr.get("url")

print("TOTAL", len(best))
for rid, x in sorted(best.items(), key=lambda kv: (kv[1]["ticker"] or "", kv[0])):
    stage = ("FULL" if x["found"] and x["fields"] else
             "FOUND_FIELDS" if x["found"] else
             "READ_NOT_FOUND" if x["read"] else
             "LOCATED_NOT_READ" if x["located"] else "NOT_LOCATED")
    print(f"{rid}\t{x['ticker']}\t{x['task']}\t{x['located']}\t{x['read']}\t{x['found']}\t{x['fields']}\t{stage}\t{x['run']}\t{x['url']}")
