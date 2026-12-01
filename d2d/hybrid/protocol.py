"""P0: freeze the evaluation protocol BEFORE any prompt or rule tuning.

The point of writing this down first is that the old 91 cases cannot serve as a
generalisation sample: every split was exposed to rule tuning. They are kept as a
regression suite only. Anything claimed as improvement has to come from issuers
and events fixed here, in advance, with the acceptance thresholds left EMPTY until
a human sets them without having seen the final test results.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ..model import to_json

PROTOCOL_VERSION = "hybrid-eval-protocol-1"

METRICS = {
    "field_correctness": {
        "numerator": "output fields a human judged correct",
        "denominator": "output fields a human has checked",
        "also_report": ["missing_field_rate", "per_field_breakdown"],
        "unlabelled_handling": "reported separately, never counted as correct",
    },
    "event_match_correctness": {
        "numerator": "matches a human confirmed bind to the right event",
        "denominator": "matches a human has checked",
        "also_report": ["unmatched_event_count"],
    },
    "false_verification_rate": {
        "numerator": "released events a human confirmed carry a critical error",
        "denominator": "released events a human has checked",
        "also_report": ["unreviewed_release_count", "interval_method"],
    },
    "release_rate": {
        "numerator": "released events",
        "denominator": "events included in the evaluation",
        "must_not_be_called": "accuracy",
    },
    "over_abstention": {
        "numerator": "events a human confirmed meet the standard yet were refused",
        "denominator": "events a human confirmed are verifiable",
        "forbidden_substitute": "default expected=VERIFIED in place of a label",
    },
    "document_discovery_rate": {
        "numerator": "events where a document carrying the target evidence was found",
        "denominator": "events a human confirmed have accessible evidence",
        "must_state": "how the evidence universe was established",
    },
    "cost_per_correct_event": {
        "numerator": "cost of ALL attempts, including failures",
        "denominator": "events a human confirmed were completed correctly",
        "zero_denominator": "report not computable; fall back to cost per attempted event",
    },
    "latency": {
        "report": ["P50", "P95", "timeout_rate", "failure_elapsed"],
        "separate_columns": ["replay_cpu_ms", "modelled_model_ms", "measured_live_ms"],
    },
}

VARIANTS = {
    "R0": "handoff baseline, rules only, frozen pipeline unchanged",
    "R1": "rules only, after P1 acquisition and parsing improvements",
    "H1": "R1 plus AI extraction in shadow mode",
    "H2": "H1 plus adaptive retrieval (P3, NOT part of this round)",
}


def build_protocol(root: Path) -> dict:
    cases = json.loads((root / "data" / "cases" / "cases.json").read_text())["cases"]
    seen_issuers = sorted({c["ticker"].upper() for c in cases})
    registry = json.loads((root / "data" / "issuers.json").read_text())
    reg_issuers = sorted(k.upper() for k in registry)
    return {
        "protocol_version": PROTOCOL_VERSION,
        "frozen_before_tuning": True,
        "unit_of_analysis": "base distribution event; constructed variants inherit their base event's split",
        "legacy_dataset_role": {
            "cases": len(cases),
            "role": "regression only",
            "reason": "dev, holdout and fresh were all exposed to rule tuning by the same author",
            "must_not": "be reported as an independent generalisation result",
        },
        "new_sample_selection": {
            "status": "not yet collected",
            "market": "US common stock, cash distribution only",
            "issuer_rule": "issuer must not appear in the legacy case set nor in data/issuers.json",
            "target_issuers": "30-50 new issuers",
            "event_rule": "one declaration per issuer per quarter; newest declaration at collection time",
            "claim_source": "same vendor claim source as the legacy set, so the input contract is unchanged",
            "exclusions": [
                "special / supplemental / elective distributions: identified and refused, counted separately",
                "stock dividends, splits, rights, mergers: out of scope this round",
                "non-USD declarations and ADR/depositary lines: identified and refused, counted separately",
                "issuers whose IR and regulator documents are both inaccessible: recorded as access-limited",
            ],
            "forbidden": "changing the issuer list after seeing results",
        },
        "splits": {
            "grouping": "by base event, then by issuer; no issuer appears in two splits",
            "dev": "rule and prompt tuning allowed",
            "holdout": "one look, after dev is frozen",
            "fresh": "never touched during tuning; collected after the protocol is frozen",
            "constructed_variants": "must stay in the same split as their base event",
        },
        "comparison_controls": {
            "extraction_comparison": "identical document set for every variant",
            "retrieval_comparison": "identical accessible document universe, as-of instant and total budget",
            "live_experiment": "separate from replay; reported separately",
            "report_both": "successes AND failures for every variant; never the success subset only",
            "frozen_and_recorded": ["model_id", "prompt_version", "sampling_parameters",
                                    "rule_version", "parser_version", "price_table_version"],
        },
        "variants": VARIANTS,
        "metrics": METRICS,
        "stratification": ["real vs constructed", "market", "language", "document type",
                           "new vs previously seen issuer"],
        "clustering": "repeat events from one issuer are clustered and disclosed",
        "small_sample_rule": "zero observed errors still requires a confidence upper bound; "
                             "risk is never declared to be zero",
        "acceptance_thresholds": {
            "false_verification_upper_bound_pct": None,
            "release_rate_change_pp": None,
            "cost_per_correct_event_max": None,
            "p95_latency_max_ms": None,
            "approved_by": None,
            "approved_at": None,
            "status": "NOT SET - must be fixed by the user or business owner BEFORE seeing "
                      "final test results; an evaluating AI may not fill these in",
        },
        "ai_promotion_gate": {
            "current_mode": "off by default; shadow only when explicitly enabled",
            "required_before_auto_release": ["human-labelled evaluation", "separate explicit switch",
                                             "pre-registered thresholds above"],
        },
        "exposure_ledger": {
            "legacy_case_issuers": seen_issuers,
            "registry_issuers": reg_issuers,
            "note": "any issuer in these lists is contaminated for generalisation claims",
        },
    }


def write_protocol(root: Path, out_dir: Path) -> dict:
    proto = build_protocol(root)
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = to_json(proto)
    (out_dir / "eval_protocol.json").write_text(payload)
    digest = hashlib.sha256(payload.encode()).hexdigest()
    lines = ["# Frozen evaluation protocol", "",
             f"Version `{PROTOCOL_VERSION}` - sha256 `{digest}`", "",
             "Frozen before any prompt or rule tuning. The legacy 91 cases are a regression",
             "suite, not a generalisation sample.", "",
             "## Variants", "", "| Variant | Meaning |", "|---|---|"]
    for k, v in VARIANTS.items():
        lines.append(f"| {k} | {v} |")
    lines += ["", "## Metric definitions", "", "| Metric | Numerator | Denominator |", "|---|---|---|"]
    for name, m in METRICS.items():
        lines.append(f"| {name} | {m.get('numerator', '-')} | {m.get('denominator', '-')} |")
    lines += ["", "## Acceptance thresholds", "",
              "**NOT SET.** They must be fixed by the user or business owner before the final",
              "test results are seen. No evaluating AI may fill them in.", "",
              "## New sample", "",
              f"- issuers: {proto['new_sample_selection']['target_issuers']}, none from the legacy set",
              "- grouping: base event, then issuer; no issuer in two splits",
              "- exclusions: " + "; ".join(proto["new_sample_selection"]["exclusions"]), ""]
    (out_dir / "eval_protocol.md").write_text("\n".join(lines))
    return {"protocol_version": PROTOCOL_VERSION, "sha256": digest,
            "files": ["eval_protocol.json", "eval_protocol.md"]}