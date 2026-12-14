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
        for ref in row.get("references") or []:
            rid = ref.get("reference_id")
            if not rid:
                continue
            fr = ref.get("field_result") or {}
            fields = fr.get("fields") or {}
            expected = ref.get("expected_fields") or {}
            field_pass = bool(fields) and len(fields) == len(expected) and all(
                (v or {}).get("outcome") == "pass" for v in fields.values())
            cur = best.setdefault(rid, {"ticker": (row.get("task") or {}).get("ticker"),
                                        "task": (row.get("task") or {}).get("id"),
                                        "located": False, "read": False, "found": False,
                                        "fields": False, "run": None, "url": None,
                                        "field_detail": None})
            vals = {"located": ref.get("located_source"), "read": ref.get("read_source"),
                    "found": ref.get("found_event"), "fields": field_pass}
            for k, v in vals.items():
                if v and not cur[k]:
                    cur[k] = True
                    if k in ("found", "fields"):
                        cur["run"] = run
                        cur["url"] = fr.get("url")
                        cur["field_detail"] = {name: (detail or {}).get("outcome")
                                               for name, detail in fields.items()}
for rid, x in sorted(best.items(), key=lambda kv: (kv[1]["ticker"] or "", kv[0])):
    stage = ("FULL" if x["found"] and x["fields"] else
             "FOUND_FIELDS" if x["found"] else
             "READ_NOT_FOUND" if x["read"] else
             "LOCATED_NOT_READ" if x["located"] else "NOT_LOCATED")
    print(rid, x["ticker"], stage, x["field_detail"])
