import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
refs = json.loads((root / "data/ca-all-groundtruth-20261215.json").read_text(encoding="utf-8"))["references"]
ref_by_task = {f"ca-{i:04d}": r for i, r in enumerate(refs)}
rows = [json.loads(line) for line in (root / "runs/ca-all-20261215-llm/progress.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
eval_list = json.loads((root / "runs/ca-all-20261215-llm/evaluation.json").read_text(encoding="utf-8"))["references"]
eval_rows = {f"ca-{i:04d}": row for i, row in enumerate(eval_list)}

def norm(url):
    url = (url or "").split("#")[0]
    # SEC's suspension index links to 34-xxxxx.pdf while the frozen reference
    # uses the equivalent 34-xxxxx-ts.pdf PDF.
    return url.replace("-ts.pdf", ".pdf")

out = []
for row in rows:
    ref = ref_by_task[row["task_id"]]
    source_url = norm((ref.get("source") or {}).get("url"))
    doc_urls = {norm(d.get("url")) for d in row.get("documents", [])}
    located = bool(source_url and source_url in doc_urls)
    docs_nonempty = bool(row.get("documents"))
    # If the exact source URL is not in the document list, report both variants.
    ev = eval_rows.get(row["task_id"], {})
    out.append({
        "task_id": row["task_id"], "cohort": row.get("cohort"),
        "ticker": ref["ticker"], "action_type": ref["action_type"],
        "source_url": source_url, "located": located,
        "docs_nonempty": docs_nonempty, "doc_count": len(row.get("documents", [])),
        "event_found": bool(ev.get("event_found")),
        "fields_hit": ev.get("fields_hit"), "fields_total": ev.get("fields_total"),
        "all_fields": ev.get("fields_total", 0) > 0 and ev.get("fields_hit") == ev.get("fields_total"),
    })

def summary(items):
    return {
        "n": len(items),
        "located": sum(x["located"] for x in items),
        "docs_nonempty": sum(x["docs_nonempty"] for x in items),
        "event_found": sum(x["event_found"] for x in items),
        "all_fields": sum(x["all_fields"] for x in items),
    }
print("ALL", summary(out))
print("SOURCE_BACKED", summary([x for x in out if x["cohort"] == "source_backed"]))
print("LEGACY", summary([x for x in out if x["cohort"] == "legacy_regular_dividend"]))
print("source-backed by type")
for action in sorted({x["action_type"] for x in out if x["cohort"] == "source_backed"}):
    print(action, summary([x for x in out if x["cohort"] == "source_backed" and x["action_type"] == action]))
print("source-backed located=0 sample")
for x in [x for x in out if x["cohort"] == "source_backed" and x["doc_count"] > 0 and not x["located"]][:12]:
    print(x["task_id"], x["ticker"], x["action_type"], "docs", x["doc_count"], "source", x["source_url"])
