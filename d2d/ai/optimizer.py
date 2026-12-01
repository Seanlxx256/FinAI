"""Observe shadow runs and replay proposed changes to the model routing policy."""

from collections import Counter


def rule_for(record):
    """First candidate: send completed cases with weak ambiguity signals to review.

    This predicate is for counterfactual replay only. A complete rule result can
    still be wrong, and the model can still contribute new evidence.
    """
    gap = record.get("gap", {})
    return (gap.get("trigger") is True
            and gap.get("reasons") == ["multiple_amounts"]
            and gap.get("missing_fields") == []
            and record.get("production_status") == "VERIFIED")


class OptimizationAgent:
    def __init__(self):
        self.matches = []
        self.triggers = Counter()
        self.total = 0

    def observe(self, case, shadow):
        self.total += 1
        gap = shadow.get("gap", {})
        if not gap.get("trigger"):
            return
        self.triggers.update(gap.get("reasons", []))
        if not rule_for(shadow):
            return
        # An unavailable model can equal the rule verdict by construction.
        # A successful, grounded real response is needed for any comparison.
        evaluated = (shadow.get("simulated") is False and bool(shadow.get("ai_evidence"))
                     and shadow.get("shadow_status") in {"VERIFIED", "INDICATIVE", "BLOCKED"})
        entries = [entry for entry in shadow.get("cost", {}).get("entries", [])
                   if entry["kind"] == "model" and entry["units"].get("calls")
                   and not entry["estimated"] and not entry.get("note", "").startswith("simulated")]
        self.matches.append({
            "case_id": case["case_id"], "ticker": case["ticker"],
            "base_case_id": case.get("base_case_id") or case["case_id"],
            "split": case.get("split"), "category": case.get("category"),
            "real_model_evidence_observed": evaluated,
            "shadow_status_differs": (shadow["shadow_status"] != shadow["production_status"]
                                      if evaluated else None),
            "measured_input_tokens": sum(entry["units"]["input_tokens"] for entry in entries) if entries else None,
            "measured_output_tokens": sum(entry["units"]["output_tokens"] for entry in entries) if entries else None,
        })

    def report(self):
        normal = [row for row in self.matches if row["category"] == "normal"]
        return {
            "agent_version": 1,
            "cases_observed": self.total,
            "trigger_counts": dict(self.triggers),
            "candidate": {
                "id": "review_multiple_amounts_with_complete_rule_result",
                "decision": "requires_review",
                "description": "Audit cases where rules verified every field but multiple amounts triggered shadow. Explain the extra amounts before considering a routing change.",
                "matched_cases": len(self.matches),
                "distinct_base_cases": len({row["base_case_id"] for row in self.matches}),
                "normal_cases": len(normal),
                "distinct_normal_issuers": len({row["ticker"] for row in normal}),
                "real_model_evidence_cases": sum(row["real_model_evidence_observed"] for row in self.matches),
                "observed_shadow_status_changes": sum(row["shadow_status_differs"] is True for row in self.matches),
                "examples": self.matches,
                "required_validation": "Review evidence changes and wrong releases on a labelled issuer holdout before enabling this candidate. Status agreement on replay is not ground truth.",
            },
            "applied": False,
        }
