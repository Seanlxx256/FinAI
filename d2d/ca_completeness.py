"""Event-level required-field completeness; independent of field-weighted accuracy."""
from __future__ import annotations

GROUP_LABELS = {
    "A": "全部适用 required 均有正确值",
    "B": "当日可得 required 已找全，部分 required 未披露",
    "C": "当日可得 required 未找全或取错",
    "D": "不参与引擎字段评分",
}


def classify_completeness(row: dict) -> str:
    fields = row.get("fields") or {}
    if not fields and not row.get("schema_issues"):
        return "D"
    if row.get("action_type") in {"DELISTING", "TRADING_SUSPENSION"} and fields:
        absences = [f for f in fields.values() if f.get("gt_status") == "NOT_DISCLOSED_AT_ANNOUNCEMENT"]
        if any(f.get("predicted_value") not in (None, "", [], {}) for f in absences):
            return "C"
        if (len(absences) == len(fields) and row.get("event_found") and not row.get("schema_issues")):
            return "B"  # Verified original-source absence; event detection still required.
    # Empty/unknown value sets and invalid GT must never pass vacuously.
    if (not row.get("event_found") or not row.get("value_total")
            or row.get("value_hits") != row.get("value_total")
            or row.get("schema_issues")):
        return "C"
    return ("B" if any(f.get("gt_status") == "NOT_DISCLOSED_AT_ANNOUNCEMENT"
                       for f in fields.values()) else "A")


def summarize_completeness(rows) -> dict:
    rows = list(rows)
    counts = dict.fromkeys(GROUP_LABELS, 0)
    clean = full_with_issues = event_missing = field_incomplete = 0
    for row in rows:
        group = classify_completeness(row)
        counts[group] += 1
        if group in {"A", "B"}:
            if row.get("status_hits") == row.get("status_total") and not row.get("fabricated_fields"):
                clean += 1
            else:
                full_with_issues += 1
        elif group == "C":
            if not row.get("event_found"):
                event_missing += 1
            else:
                field_incomplete += 1
    evaluated = counts["A"] + counts["B"] + counts["C"]
    passed = counts["A"] + counts["B"]
    return {
        **counts, "evaluated": evaluated, "passed": passed,
        "accuracy": passed / evaluated if evaluated else None,
        "value_and_status_passed": clean,
        "complete_with_status_issues": full_with_issues,
        "event_missing": event_missing,
        "event_found_fields_incomplete": field_incomplete,
        "metric_version": "required-completeness-v1",
    }


def render_completeness_markdown(evaluation: dict) -> str:
    overall = evaluation.get("overall") or {}
    score = overall.get("completeness") or summarize_completeness(evaluation.get("rows") or [])
    rate = f"{score['accuracy']:.1%}" if score["accuracy"] is not None else "N/A"
    lines = ["## Required 字段完整性（主评分）", "",
             f"- 正确率 **(A+B)/(A+B+C) = {score['passed']}/{score['evaluated']} ({rate})**；D={score['D']} 不计分母。",
             f"- A={score['A']}，B={score['B']}，C={score['C']}；值与状态全通过={score['value_and_status_passed']}；已找全但状态/误填有问题={score['complete_with_status_issues']}。",
             f"- C 中事件未检出={score['event_missing']}；事件已检出但字段未全对={score['event_found_fields_incomplete']}。",
             "- Contract 口径含允许推导；A/B 不自动代表无误填、证据全通过或可生产交付。", "",
             "| CA 类型 | 总数 | A | B | C | D | 正确率 (A+B)/可评 |", "|---|---:|---:|---:|---:|---:|---:|"]
    for action, bucket in sorted((evaluation.get("by_action_type") or {}).items()):
        c = bucket.get("completeness") or summarize_completeness(
            r for r in evaluation.get("rows", []) if r.get("action_type") == action)
        rate = f"{c['passed']}/{c['evaluated']} ({c['accuracy']:.1%})" if c["accuracy"] is not None else "N/A"
        lines.append(f"| {action} | {bucket['events']} | {c['A']} | {c['B']} | {c['C']} | {c['D']} | {rate} |")
    return "\n".join(lines)
