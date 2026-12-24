"""Compute whole-GT counts for the current maintenance candidate.

Definitions
-----------
GT: one announcement reference node (references[] entry).
Event: one economic_event_id (one economic event; may have several GT nodes).
Required complete: every engine_required_fields item is known
(PRESENT/DERIVED with a value, or explicitly NOT_APPLICABLE).
Operational-excluded nodes have no required-field contract and are reported separately.
Flagged conflict candidates (ONIT 6%, SPRU $2.70) are not counted as accepted values.
"""
from __future__ import annotations

import collections
import json
from pathlib import Path

ROOT = Path(r"E:\work\_UBS\combined-ca-1218")
GT_PATH = ROOT / "data/ca-announcement-groundtruth-v3.3-gt44-supplement-01.json"
OUT_DIR = ROOT / "outputs/gt44-supplement-20261221"
VERSION = "ca-announcement-gt-v3.3-gt44-supplement-01"


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def known(v):
    if not v:
        return False
    if v.get("status") == "NOT_APPLICABLE":
        return True
    return v.get("status") in ("PRESENT", "DERIVED") and v.get("value") not in (None, "", [], {})


def accepted_values(node):
    vals = dict(node.get("engine_fields", {}))
    review = node.get("gt44_review") or {}
    if review.get("decision") == "FLAGGED_CONFLICT":
        f = (review.get("conflict") or {}).get("field")
        if f:
            vals[f] = {"value": None, "status": "UNRESOLVED", "conflict": True}
    return vals


def missing(node, values=None):
    vals = values if values is not None else accepted_values(node)
    return [f for f in node.get("engine_required_fields", []) if not known(vals.get(f, {}))]


gt = load(GT_PATH)
refs = gt["references"]

nodes = {
    "total": len(refs),
    "engine_applicable": sum(bool(r.get("engine_applicable")) for r in refs),
    "operational_excluded": sum(not bool(r.get("engine_applicable")) for r in refs),
    "required_contract_empty": sum(not r.get("engine_required_fields") for r in refs),
    "required_complete": 0,
    "required_incomplete": 0,
    "ex_date_missing": 0,
    "only_ex_date_missing": 0,
    "complete_by_review_status": {},
}
complete_review = collections.Counter()
for r in refs:
    if not r.get("engine_applicable"):
        continue
    req = r.get("engine_required_fields", [])
    m = missing(r)
    if req and not m:
        nodes["required_complete"] += 1
        complete_review[r.get("review_status")] += 1
    elif req:
        nodes["required_incomplete"] += 1
    if "ex_date" in m:
        nodes["ex_date_missing"] += 1
    if m == ["ex_date"]:
        nodes["only_ex_date_missing"] += 1
nodes["complete_by_review_status"] = dict(complete_review)

# Event grouping
by_event = collections.defaultdict(list)
for r in refs:
    by_event[r["economic_event_id"]].append(r)
for nodes_list in by_event.values():
    nodes_list.sort(key=lambda r: (r["announcement_date"], r.get("sequence") or 0, r["reference_id"]))


def root_node(nodes_list):
    for r in nodes_list:
        if r["reference_id"] == r.get("root_reference_id"):
            return r
    return nodes_list[0]


def merged(nodes_list):
    out = {}
    for r in nodes_list:
        for f, v in accepted_values(r).items():
            if known(v):
                out[f] = v
    return out


events = {
    "total": len(by_event),
    "engine_applicable": 0,
    "operational_excluded": 0,
    "initial_complete": 0,
    "initial_missing": 0,
    "initial_missing_to_full": 0,
    "initial_missing_to_partial": 0,
    "always_missing_no_initial_gap_filled": 0,
    "currently_full_required": 0,
    "currently_missing_any_required": 0,
    "ex_date_missing": 0,
    "only_ex_date_missing": 0,
}
full_events = []
partial_events = []
always_events = []
only_ex_events = []
for eid, nodes_list in by_event.items():
    root = root_node(nodes_list)
    if not root.get("engine_applicable"):
        events["operational_excluded"] += 1
        continue
    events["engine_applicable"] += 1
    req = root.get("engine_required_fields", [])
    init = missing(root)
    current = merged(nodes_list)
    cur = [f for f in req if not known(current.get(f, {}))]
    if not init:
        events["initial_complete"] += 1
    else:
        events["initial_missing"] += 1
        if not cur:
            events["initial_missing_to_full"] += 1
            full_events.append({"event_id": eid, "ticker": root["ticker"], "action_type": root["action_type"]})
        elif len(cur) < len(init):
            events["initial_missing_to_partial"] += 1
            partial_events.append({
                "event_id": eid,
                "ticker": root["ticker"],
                "action_type": root["action_type"],
                "initial_missing": init,
                "pending_required_fields": cur,
            })
        else:
            events["always_missing_no_initial_gap_filled"] += 1
            always_events.append({
                "event_id": eid,
                "ticker": root["ticker"],
                "action_type": root["action_type"],
                "initial_missing": init,
                "pending_required_fields": cur,
            })
    if not cur:
        events["currently_full_required"] += 1
    else:
        events["currently_missing_any_required"] += 1
    if "ex_date" in cur:
        events["ex_date_missing"] += 1
        if cur == ["ex_date"]:
            events["only_ex_date_missing"] += 1
            only_ex_events.append({"event_id": eid, "ticker": root["ticker"], "action_type": root["action_type"]})
    if cur == ["ex_date"] and "ex_date" not in init:
        # only-ex-date is current, even if an initial ex_date gap is not the only one.
        pass

out = {
    "schema_version": "ca-gt-overall-stats-v1",
    "version": VERSION,
    "definitions": {
        "gt": "one announcement reference node; one economic event can have multiple GT nodes",
        "event": "one economic_event_id",
        "required_complete": "all engine_required_fields are PRESENT/DERIVED with a value, or explicitly NOT_APPLICABLE",
        "conflict_handling": "ONIT 6% and SPRU $2.70 are flagged requires_adjudication and excluded from accepted values",
        "always_missing": "initial required gap existed and no initial gap field has been filled",
        "currently_missing_any_required": "still missing at least one required field (includes partial and always-missing)",
    },
    "nodes": nodes,
    "events": events,
    "full_events": full_events,
    "partial_events": partial_events,
    "always_missing_events": always_events,
    "only_ex_date_events": only_ex_events,
    "notes": [
        "Operational-excluded nodes have no required-field contract.",
        "The 5 complete nodes marked requires_adjudication have field values present but remain flagged for decision.",
        "This summary covers all 230 GT nodes / 191 events, not only the 44-event supplement subset.",
    ],
}
(OUT_DIR / "overall-stats.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

lines = [
    "# 现有 GT 总量与 required 完整性说明",
    "",
    f"- 版本：`{VERSION}`",
    "- 统计对象：全部 GT，不是仅本次 44 个补充事件。",
    "- GT 口径：一个公告节点 = 一条 GT；同一经济事件可以有多个公告节点。",
    "- 事件口径：一个 `economic_event_id` = 一个经济事件。",
    "- required 完整：该节点/事件所有 required 字段均有 `PRESENT` / `DERIVED` 值，或已明确 `NOT_APPLICABLE`。",
    "- 冲突处理：ONIT `6%`、SPRU `$2.70` 已标 `requires_adjudication`，不计入已补齐值。",
    "",
    "## 一、GT（公告节点）",
    "",
    f"- 现有 GT 总数：**{nodes['total']} 条**",
    f"- 其中 engine-applicable：**{nodes['engine_applicable']} 条**",
    f"- 其中 operational-excluded：**{nodes['operational_excluded']} 条**（required 字段合同为空，单列，不当作 required 完整）",
    f"- applicable 中 required 完整：**{nodes['required_complete']} 条**",
    f"- applicable 中 required 不完整：**{nodes['required_incomplete']} 条**",
    f"- required 完整的 {nodes['required_complete']} 条中：`inherited_unreviewed` {complete_review.get('inherited_unreviewed', 0)} 条、`source_reviewed` {complete_review.get('source_reviewed', 0)} 条、`gap_fields_reviewed` {complete_review.get('gap_fields_reviewed', 0)} 条、`requires_adjudication` {complete_review.get('requires_adjudication', 0)} 条。",
    "",
    "即：**字段完整 ≠ 已复核**。有 5 条 required 字段齐全但仍标为 `requires_adjudication`。",
    "",
    "## 二、事件（经济事件）",
    "",
    f"- 现有事件总数：**{events['total']} 个**",
    f"- 其中 engine-applicable：**{events['engine_applicable']} 个**",
    f"- 其中 operational-excluded：**{events['operational_excluded']} 个**",
    "",
    f"在 {events['engine_applicable']} 个 applicable 事件中：",
    "",
    f"- 初始 required 就完整：**{events['initial_complete']} 个**",
    f"- 初始缺失 required：**{events['initial_missing']} 个**",
    f"  - 现在已补齐全部 required：**{events['initial_missing_to_full']} 个**",
    f"  - 现在只补齐部分 required：**{events['initial_missing_to_partial']} 个**",
    f"  - 一直缺失、初始缺口未有任何一项被补齐：**{events['always_missing_no_initial_gap_filled']} 个**",
    "",
    f"- 当前全部 required 完整的事件：**{events['currently_full_required']} 个**（{events['initial_complete']} + {events['initial_missing_to_full']}）",
    f"- 当前仍缺至少一个 required 的事件：**{events['currently_missing_any_required']} 个**（部分补齐 {events['initial_missing_to_partial']} + 一直缺失 {events['always_missing_no_initial_gap_filled']}）",
    "",
    "注意：如果你说的“一直缺失”是指“当前仍缺 required”，应取 **"
    + str(events["currently_missing_any_required"])
    + " 个**；如果是指“初始缺口一项都没补上”，应取 **"
    + str(events["always_missing_no_initial_gap_filled"])
    + " 个**。本表同时列出两者，避免歧义。",
    "",
    "## 三、缺失 ex_date 的 GT 和事件",
    "",
    f"- 缺 ex_date 的 GT：**{nodes['ex_date_missing']} 条**",
    f"  - 其中只缺 ex_date：**{nodes['only_ex_date_missing']} 条**",
    f"- 缺 ex_date 的事件：**{events['ex_date_missing']} 个**",
    f"  - 其中只缺 ex_date：**{events['only_ex_date_missing']} 个**",
    "",
    "## 口径提醒",
    "",
    f"- 本说明的 {nodes['total']} 条 GT / {events['total']} 个事件，是全体口径。",
    "- 本次 44 个补充目标的逐条结果见 `reports/ca-gt74/gt44-supplement-01.json`；那 44 个事件的非 ex 完整/部分/无新增/待裁决分布与全体口径不同（非 ex 完整 4、部分 8、无新增 9、待裁决 22、复核现有 1；ex_date 仍缺 18）。",
    "",
]
(OUT_DIR / "GT总量与完整性说明.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

print(json.dumps({
    "nodes": nodes,
    "events": events,
    "only_ex_date_events": len(only_ex_events),
    "partial_events": len(partial_events),
    "always_missing_events": len(always_events),
}, ensure_ascii=False, indent=2))
