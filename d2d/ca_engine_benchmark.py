"""Evaluation for the US-only engine-required-term GT (ca-engine-groundtruth-v2)."""
from __future__ import annotations

from .ca_benchmark import field_matches, _name_match, _norm_ratio, _norm_text
from .ca_engine_spec import ENGINE_REQUIRED_FIELDS, engine_type, required_fields
from .ca_region_spec import region_for_reference, required_fields_for_region
from .ca_completeness import classify_completeness, summarize_completeness

IDENTITY_FIELDS = {"issuer_identity", "parent_identity", "target_identity", "acquirer_identity"}


def _identity_matches(expected, predicted) -> bool:
    if not isinstance(expected, dict):
        return field_matches("issuer_identity", expected, predicted)
    if isinstance(predicted, dict):
        return any(
            expected.get(key) not in (None, "") and _identity_matches(expected.get(key), predicted.get(key))
            for key in ("ticker", "cik", "name")
        )
    text = _norm_text(predicted)
    if not text:
        return False
    for key in ("ticker", "name", "cik"):
        value = expected.get(key)
        if value not in (None, "") and (_norm_text(value) in text or text in _norm_text(value)):
            return True
    return False


def engine_value_matches(field: str, expected, predicted) -> bool:
    if field in {'halt_start_at','trading_resumption_at','delisting_effective_date','regulatory_suspension_end_at'}:
        if isinstance(expected,str) and len(expected)==10 and isinstance(predicted,str):
            return field_matches('ex_date',expected,predicted[:10])
    if field in IDENTITY_FIELDS:
        return _identity_matches(expected, predicted)
    if field == "event_dates":
        if isinstance(expected, dict) and isinstance(predicted, dict):
            return any(field_matches("ex_date", value, predicted.get(key))
                       for key, value in expected.items() if value)
        return field_matches("ex_date", expected, predicted)
    return field_matches(field, expected, predicted)



def _required_for_ref(ref: dict) -> tuple[str, ...]:
    """Region-aware required fields; unknown actions keep the legacy empty set."""
    action = str(ref.get("action_type") or "").strip().upper()
    if action not in ENGINE_REQUIRED_FIELDS:
        return ()
    return required_fields_for_region(action, region_for_reference(ref))

def validate_reference_required_fields(ref: dict) -> dict:
    """Validate a GT reference's engine_fields / same_day_fields against ENGINE_REQUIRED_FIELDS."""
    action = str(ref.get("action_type") or "").strip().upper()
    spec_req = _required_for_ref(ref)
    if action in {"DELISTING", "TRADING_SUSPENSION"} and ref.get('engine_applicable') is False:
        spec_req = ()  # Frozen legacy D records retain their historical contract.
    spec_set = set(spec_req)
    engine_f = ref.get("engine_fields")
    same_day_f = ref.get("same_day_fields")
    issues: list[str] = []

    if action not in ENGINE_REQUIRED_FIELDS:
        issues.append(f"unknown_action_type:{action}")
    if isinstance(engine_f, dict):
        missing = [f for f in spec_req if f not in engine_f]
        unknown = sorted(k for k in engine_f if k not in spec_set)
        if missing:
            issues.append("missing_required_in_engine_fields:" + ",".join(missing))
        if unknown:
            issues.append("unknown_fields_in_engine_fields:" + ",".join(unknown))
    elif spec_req and not isinstance(same_day_f, dict):
        issues.append("missing_required_in_engine_fields:" + ",".join(spec_req))

    is_same_day_subset = False
    if isinstance(same_day_f, dict):
        unknown_sd = sorted(k for k in same_day_f if k not in spec_set)
        if unknown_sd:
            issues.append("unknown_fields_in_same_day_fields:" + ",".join(unknown_sd))
        if set(same_day_f.keys()) < spec_set:
            is_same_day_subset = True

    return {
        "spec_required": spec_req,
        "schema_issues": issues,
        "is_same_day_subset": is_same_day_subset,
    }


def _resolved_expected_fields(ref: dict, spec_req: tuple[str, ...]) -> dict:
    """Return expected fields ordered by ENGINE_REQUIRED_FIELDS.

    Uses same_day_fields when present (for same-day follow-up update records),
    otherwise engine_fields, strictly constrained to canonical ENGINE_REQUIRED_FIELDS.
    """
    raw = ref.get("same_day_fields") or ref.get("engine_fields") or {}
    if not isinstance(raw, dict):
        return {}
    if not spec_req:
        return {}
    return {field: raw[field] for field in spec_req if field in raw}


def _select_engine_prediction(ref: dict, predictions: list[dict]):
    action = str(ref.get("action_type") or "").upper()
    candidates = [p for p in predictions
                  if str(p.get("action_type") or "").upper() == action]
    if not candidates:
        return None
    subtype = (ref.get("subtype") or "").lower()
    if subtype:
        same = [p for p in candidates
                if str(p.get("subtype") or "").lower() == subtype]
        candidates = same or candidates
    spec_req = _required_for_ref(ref)
    expected_fields = _resolved_expected_fields(ref, spec_req)
    expected = {k: v["value"] for k, v in expected_fields.items()
                if v.get("status") in {"PRESENT", "DERIVED"} and v.get("value") not in (None, "", [], {})}

    def score(pred):
        fields = pred.get("fields") or {}
        return sum(1 for key, value in expected.items()
                   if engine_value_matches(key, value, fields.get(key)))

    return max(candidates, key=score)


def evaluate_engine_reference(ref: dict, predictions: list[dict],
                              *, strict_schema: bool = False) -> dict:
    schema = validate_reference_required_fields(ref)
    if strict_schema and schema["schema_issues"]:
        raise ValueError(
            f"GT schema mismatch for {ref.get('reference_id')}: {schema['schema_issues']}"
        )
    prediction = _select_engine_prediction(ref, predictions)
    expected_fields = _resolved_expected_fields(ref, schema["spec_required"])
    predicted_fields = (prediction or {}).get("fields") or {}
    predicted_status = (prediction or {}).get("field_status") or {}
    predicted_basis = (prediction or {}).get("field_basis") or {}
    details = {}
    value_hits = value_total = 0
    strict_value_hits = 0
    status_hits = status_total = 0
    fabricated = 0
    derived_count = 0
    for field, item in expected_fields.items():
        gt_status = item.get("status")
        gt_value = item.get("value")
        got = predicted_fields.get(field)
        got_status = predicted_status.get(field)
        got_basis = predicted_basis.get(field)
        if got_status is None:
            got_status = ("PRESENT" if got not in (None, "", [], {})
                          else "NOT_DISCLOSED_AT_ANNOUNCEMENT")
        is_derived = (
            got_status == "DERIVED"
            or (isinstance(got_basis, str) and got_basis != "explicit" and got_basis.endswith("derived"))
        )
        if is_derived and got not in (None, "", [], {}):
            derived_count += 1
        value_scored = gt_status in {"PRESENT", "DERIVED"} and gt_value not in (None, "", [], {})
        if value_scored:
            value_total += 1
            ok = engine_value_matches(field, gt_value, got)
            value_hits += int(ok)
            strict_ok = bool(ok and not is_derived)
            strict_value_hits += int(strict_ok)
        else:
            ok = None
            strict_ok = None
        if gt_status == "NOT_DISCLOSED_AT_ANNOUNCEMENT":
            status_ok = got in (None, "", [], {}) and got_status == "NOT_DISCLOSED_AT_ANNOUNCEMENT"
        elif gt_status == "NOT_APPLICABLE":
            status_ok = got in (None, "", [], {}) and got_status in {
                "NOT_APPLICABLE", "NOT_DISCLOSED_AT_ANNOUNCEMENT"}
        else:
            status_ok = got_status in {"PRESENT", "DERIVED"} and got not in (None, "", [], {})
        status_total += 1
        status_hits += int(status_ok)
        if gt_status in {"NOT_DISCLOSED_AT_ANNOUNCEMENT", "NOT_APPLICABLE"} and got not in (None, "", [], {}):
            fabricated += 1
        details[field] = {
            "gt_value": gt_value,
            "gt_status": gt_status,
            "predicted_value": got,
            "predicted_status": got_status,
            "predicted_basis": got_basis,
            "value_ok": ok,
            "strict_explicit_ok": strict_ok,
            "status_ok": status_ok,
        }
    result = {
        "reference_id": ref.get("reference_id"),
        "action_type": ref.get("action_type"),
        "engine_action_type": engine_type(str(ref.get("action_type") or "")),
        "event_found": prediction is not None,
        "prediction_count": len(predictions),
        "direct_evidence": (prediction or {}).get("direct_evidence", derived_count == 0) if prediction is not None else False,
        "derived_field_count": derived_count,
        "fields": details,
        "value_hits": value_hits,
        "value_total": value_total,
        "value_accuracy": (value_hits / value_total) if value_total else None,
        "strict_explicit_value_hits": strict_value_hits,
        "strict_explicit_value_accuracy": (strict_value_hits / value_total) if value_total else None,
        "status_hits": status_hits,
        "status_total": status_total,
        "status_accuracy": (status_hits / status_total) if status_total else None,
        "fabricated_fields": fabricated,
        "engine_scorable": bool(expected_fields),
        "schema_issues": schema["schema_issues"],
        "same_day_subset": schema["is_same_day_subset"],
    }
    result["completeness_group"] = classify_completeness(result)
    return result


def evaluate_engine_dataset(references, predictions_by_task: dict[str, list[dict]],
                            task_ids=None, *, strict_schema: bool = False) -> dict:
    refs = list(references)
    ids = list(task_ids) if task_ids is not None else [str(r["reference_id"]) for r in refs]
    if len(ids) != len(refs):
        raise ValueError("task_ids must align with references")
    rows = [
        evaluate_engine_reference(ref, predictions_by_task.get(task_id, []), strict_schema=strict_schema)
        for ref, task_id in zip(refs, ids)
    ]
    by_type = {}
    for row in rows:
        bucket = by_type.setdefault(row["action_type"], {
            "events": 0, "event_found": 0, "value_hits": 0, "value_total": 0,
            "strict_explicit_value_hits": 0, "derived_field_count": 0,
            "direct_evidence_events": 0,
            "status_hits": 0, "status_total": 0, "fabricated_fields": 0,
        })
        bucket["events"] += 1
        bucket["event_found"] += int(row["event_found"])
        bucket["value_hits"] += row["value_hits"]
        bucket["value_total"] += row["value_total"]
        bucket["strict_explicit_value_hits"] += row["strict_explicit_value_hits"]
        bucket["derived_field_count"] += row["derived_field_count"]
        bucket["direct_evidence_events"] += int(bool(row["direct_evidence"]))
        bucket["status_hits"] += row["status_hits"]
        bucket["status_total"] += row["status_total"]
        bucket["fabricated_fields"] += row["fabricated_fields"]
    for bucket in by_type.values():
        bucket["event_recall"] = bucket["event_found"] / bucket["events"] if bucket["events"] else 0
        bucket["value_accuracy"] = (bucket["value_hits"] / bucket["value_total"]
                                    if bucket["value_total"] else None)
        bucket["strict_explicit_value_accuracy"] = (
            bucket["strict_explicit_value_hits"] / bucket["value_total"]
            if bucket["value_total"] else None
        )
        bucket["status_accuracy"] = (bucket["status_hits"] / bucket["status_total"]
                                     if bucket["status_total"] else None)
    overall = {
        "events": len(rows),
        "event_found": sum(r["event_found"] for r in rows),
        "value_hits": sum(r["value_hits"] for r in rows),
        "value_total": sum(r["value_total"] for r in rows),
        "strict_explicit_value_hits": sum(r["strict_explicit_value_hits"] for r in rows),
        "derived_field_count": sum(r["derived_field_count"] for r in rows),
        "direct_evidence_events": sum(1 for r in rows if r["direct_evidence"]),
        "status_hits": sum(r["status_hits"] for r in rows),
        "status_total": sum(r["status_total"] for r in rows),
        "fabricated_fields": sum(r["fabricated_fields"] for r in rows),
    }
    overall["event_recall"] = overall["event_found"] / overall["events"] if overall["events"] else 0
    overall["value_accuracy"] = (overall["value_hits"] / overall["value_total"]
                                 if overall["value_total"] else None)
    overall["strict_explicit_value_accuracy"] = (
        overall["strict_explicit_value_hits"] / overall["value_total"]
        if overall["value_total"] else None
    )
    overall["status_accuracy"] = (overall["status_hits"] / overall["status_total"]
                                  if overall["status_total"] else None)
    overall["completeness"] = summarize_completeness(rows)
    for action, bucket in by_type.items():
        bucket["completeness"] = summarize_completeness(
            row for row in rows if row["action_type"] == action)
    dual_metrics = {
        "contract": {
            "description": "Allows US T+1 ex_date derivation and amount-adjacent symbol currency derivation",
            "value_hits": overall["value_hits"],
            "value_total": overall["value_total"],
            "value_accuracy": overall["value_accuracy"],
        },
        "strict_explicit": {
            "description": "Counts only explicit/direct evidence (excludes symbol_derived, context_derived, t_plus_1_derived)",
            "value_hits": overall["strict_explicit_value_hits"],
            "value_total": overall["value_total"],
            "value_accuracy": overall["strict_explicit_value_accuracy"],
            "derived_field_count": overall["derived_field_count"],
            "direct_evidence_events": overall["direct_evidence_events"],
        },
    }
    schema_issue_rows = [
        {
            "reference_id": r["reference_id"],
            "action_type": r["action_type"],
            "schema_issues": r["schema_issues"],
        }
        for r in rows if r.get("schema_issues")
    ]
    schema_validation = {
        "valid": not schema_issue_rows,
        "issue_rows": len(schema_issue_rows),
        "same_day_subset_rows": sum(1 for r in rows if r.get("same_day_subset")),
        "issues": schema_issue_rows,
    }
    return {
        "overall": overall,
        "dual_metrics": dual_metrics,
        "by_action_type": by_type,
        "rows": rows,
        "schema_validation": schema_validation,
    }
