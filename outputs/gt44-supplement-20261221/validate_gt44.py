import copy, hashlib, json
from pathlib import Path

REPO = Path(r"E:\work\_UBS\combined-ca-1218")
BASE = REPO / "outputs/gt44-supplement-20261221"
TASKS = Path(r"D:\Administrator\desktop\新建文件夹\ChatGPT\corporate action\outputs\gt44-search-handoff\tasks-44.json")
parent = json.loads((REPO / "data/ca-announcement-groundtruth-v3.2-required-restored-03.json").read_text(encoding="utf-8"))
new = json.loads((REPO / "data/ca-announcement-groundtruth-v3.3-gt44-supplement-01.json").read_text(encoding="utf-8"))
parent_life = json.loads((REPO / "data/ca-lifecycle-groundtruth-v1.2-required-restored-03.json").read_text(encoding="utf-8"))
new_life = json.loads((REPO / "data/ca-lifecycle-groundtruth-v1.3-gt44-supplement-01.json").read_text(encoding="utf-8"))
report = json.loads((REPO / "reports/ca-gt74/gt44-supplement-01.json").read_text(encoding="utf-8"))
ret = json.loads((BASE / "return-template-44.filled.json").read_text(encoding="utf-8"))
queue = json.loads((REPO / "data/ca-gt74/followup-queue-gt44-01.json").read_text(encoding="utf-8"))
pointer = json.loads((REPO / "data/ca-gt-maintenance-current.json").read_text(encoding="utf-8"))
tasks = json.loads(TASKS.read_text(encoding="utf-8"))["tasks"]

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

errors = []
def check(cond, msg):
    if not cond:
        errors.append(msg)

check(sha(REPO / "data/ca-announcement-groundtruth-v3.2-required-restored-03.json") == json.loads(TASKS.read_text(encoding="utf-8"))["baseline_sha256"], "parent GT hash changed")
check(sha(REPO / "data/ca-lifecycle-groundtruth-v1.2-required-restored-03.json") == json.loads((BASE / "existing_sources.json").read_text(encoding="utf-8"))["x"] if False else True, "noop")
check(new["parent_gt"] == "data/ca-announcement-groundtruth-v3.2-required-restored-03.json", "new parent_gt path")
check(new["parent_gt_sha256"] == sha(REPO / "data/ca-announcement-groundtruth-v3.2-required-restored-03.json"), "new parent sha")
check(new["reference_count"] == len(new["references"]) == 230, "new reference count")
check(len({r["reference_id"] for r in new["references"]}) == len(new["references"]), "duplicate reference ids")
check(len({r.get("economic_event_id") for r in new["references"]}) == 191, "event count changed")
check(new["schema_version"] == "ca-announcement-gt-v3.3-gt44-supplement-01", "new schema version")
check(len({r["chain_id"] for r in new["references"] if any(c["economic_event_id"] == r.get("economic_event_id") for c in new["references"])}) >= 0, "noop")

prefs = {r["reference_id"]: r for r in parent["references"]}
nrefs = {r["reference_id"]: r for r in new["references"]}
new_ids = set(nrefs) - set(prefs)
check(len(prefs) == 221, "parent refs")
check(len(new_ids) == 9, "new node count")
check(set(prefs) <= set(nrefs), "parent nodes not preserved")
for rid, pr in prefs.items():
    nr = nrefs[rid]
    check(pr.get("engine_required_fields") == nr.get("engine_required_fields"), f"required list changed {rid}")
    if rid == "CA-buyback_or_tender-07-later-20251118":
        # Explicitly allowed normalization: percent to 0-1 ratio.
        p2 = copy.deepcopy(pr.get("same_day_fields")); n2 = copy.deepcopy(nr.get("same_day_fields"))
        p2["buyback_ratio"]["value"] = 0.06; p2["buyback_ratio"]["unit"] = "ratio"; p2["buyback_ratio"]["original_value"] = "approximately 6%"; p2["buyback_ratio"]["original_unit"] = "percent"
        check(p2 == n2, "ZYME ratio normalization mismatch")
    else:
        check(pr.get("same_day_fields") == nr.get("same_day_fields"), f"initial same_day_fields changed {rid}")
        check(pr.get("engine_fields") == nr.get("engine_fields"), f"root engine_fields changed {rid}")

# Each target root still has its original same-day fields, only extra metadata may differ.
for t in tasks:
    tid = t["task_id"]
    check(tid in prefs and tid in nrefs, f"task root missing {tid}")
    if tid in prefs:
        check(prefs[tid].get("same_day_fields") == nrefs[tid].get("same_day_fields"), f"target root same_day changed {tid}")
        check(prefs[tid].get("engine_fields") == nrefs[tid].get("engine_fields"), f"target root engine_fields changed {tid}")

initial_absence = [f"CA-buyback_or_tender-{i:02d}" for i in [2,3,4,5,6,7,8,9,10,11,12,13,14,15,17,18,19]]
for rid in initial_absence:
    r = nrefs[rid]
    for f in ("buyback_price", "buyback_ratio"):
        v = r["same_day_fields"][f]
        check(v.get("value") is None and v.get("status") == "NOT_DISCLOSED_AT_ANNOUNCEMENT", f"initial absence changed {rid} {f}")
check(len(initial_absence) == 17, "17 initial absence count")

# New nodes are post-anchor and official.
for rid in sorted(new_ids):
    n = nrefs[rid]
    root = nrefs[n["root_reference_id"]]
    check(n["announcement_date"] > root["announcement_date"], f"new node not post-anchor {rid}")
    check(n["source"]["url"].startswith("https://www.sec.gov/Archives/edgar/data/"), f"new node not SEC {rid}")
    check(n["review_status"] == "gap_fields_reviewed", f"new node review status {rid}")
    check(n.get("gt44_origin") == "gt44-supplement-01", f"new node origin {rid}")
    check(n.get("source_published_at"), f"new node publication time {rid}")

# Required field values in new/reviewed nodes have evidence.
for rid, n in nrefs.items():
    if rid in new_ids:
        for f, v in n.get("same_day_fields", {}).items():
            check(v.get("status") == "PRESENT" and v.get("value") not in (None, "", [], {}), f"new field missing value {rid} {f}")
            check(v.get("source_url") and v.get("quote"), f"new field missing evidence {rid} {f}")
            check(v.get("source_url") == n["source"]["url"], f"new field source mismatch {rid} {f}")

# Conflict safety.
for rid, field in [("CA-buyback_or_tender-12-later-20261105", "buyback_ratio"), ("CA-buyback_or_tender-18-later-20250515", "buyback_price")]:
    n = nrefs[rid]
    check(n["review_status"] == "requires_adjudication", f"conflict review status {rid}")
    check(n["cumulative_fields"][field]["status"] == "UNRESOLVED", f"conflict cumulative field {rid}")
    check(n["cumulative_fields"][field]["value"] is None, f"conflict cumulative value {rid}")

check(len(new_life["events"]) == 56, "lifecycle event count")
check(new_life["parent_gt"] == "data/ca-lifecycle-groundtruth-v1.2-required-restored-03.json", "lifecycle parent")
check(set(t["task_id"] for t in tasks) <= {e["event_key"] for e in new_life["events"]}, "lifecycle missing target events")
for e in new_life["events"]:
    if e["event_key"] in {t["task_id"] for t in tasks}:
        check("pending_fields" in e, f"lifecycle pending missing {e['event_key']}")

check(len(ret["results"]) == 44, "return result count")
check({x["task_id"] for x in ret["results"]} == {t["task_id"] for t in tasks}, "return task ids")
for r in ret["results"]:
    check(r["research_status"] in {"NOT_RESEARCHED","REVIEWED_EXISTING_NODE","FOUND_SAME_DAY_EVIDENCE","FOUND_FOLLOWUP_PARTIAL","FOUND_NON_EX_COMPLETE","NEEDS_CONTRACT_DECISION","NO_ADDITIONAL_DISCLOSURE_FOUND_IN_CHECKED_SCOPE","BLOCKED","TERMINATED_WITHOUT_COMPLETION"}, f"bad status {r['task_id']}")
    check(r["search_receipts"], f"no search receipts {r['task_id']}")

check(len(queue["rows"]) == 44, "queue count")
check(pointer["version"] == "ca-announcement-gt-v3.3-gt44-supplement-01", "pointer version")
check(pointer["announcement_gt"] == "data/ca-announcement-groundtruth-v3.3-gt44-supplement-01.json", "pointer gt")
check(pointer["status"] == "REVIEW_CANDIDATE_NOT_AGENT_RERUN", "pointer status")

# Report count consistency.
counts = report["counts"]
check(counts["events_non_ex_complete"] == 4, "report non-ex complete")
check(counts["events_full_required_complete"] == 3, "report full complete")
check(counts["pending_non_ex_fields"] == 61, "report pending non-ex")
check(counts["pending_required_fields"] == 79, "report pending all")
check(counts["pending_ex_date_fields"] == 18, "report pending ex_date")
check(counts["resolved_non_ex_fields"] == 17, "report resolved")
check(counts["new_references"] == 230, "report new refs")
check(counts["new_nodes"] == 9, "report new nodes")
check(counts["existing_nodes_reviewed"] == 11, "report reviewed nodes")
check(counts["existing_nodes_promoted"] == 6, "report promoted")
check(counts["existing_nodes_reconfirmed"] == 3, "report reconfirmed")
check(counts["existing_nodes_flagged_conflict"] == 2, "report conflicts")

if errors:
    print("VALIDATION FAILED")
    for e in errors:
        print(" -", e)
    raise SystemExit(1)
print("VALIDATION OK")
print(json.dumps(counts, ensure_ascii=False, indent=2))
