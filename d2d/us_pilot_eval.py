"""Evaluate claim-independent extraction against signed US pilot events."""

from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
import json
from pathlib import Path

from .ai.budget import Budget, BudgetConfig
from .ai.client import UnavailableClient
from .ai.references import prepare_reference_input, rule_reference_reviews
from .ai.shadow import run_shadow
from .extract import extract_from_document
from .model import Claim, Security, SourceDocument, SourceType
from .net import normalize_url
from .us_event import competing_dividends
from .us_review import _digest, _sha256, evidence_version_matches, load_review_snapshot, pilot_report


_DATES = ("record_date", "pay_date", "ex_date")
_FIELDS = ("amount", "currency", *_DATES)
_ARMS = ("rules", "reference_ai", "legacy_ai")
_USAGE_BASES = ("reported", "estimated", "simulated")


def _reference_candidate(event):
    candidate = {"component": event["component"],
            "fields": {key: evidence["value"] for key, evidence in event["field_evidence"].items() if key in _FIELDS},
            "source": event["source"], "field_evidence": event["field_evidence"],
            "component_basis": event["component_basis"], "field_errors": event["field_errors"]}
    if "binding_spans" in event:
        candidate["binding_spans"] = event["binding_spans"]
    return candidate


def _ai_candidates(shadow):
    candidates = []
    rejected = 0
    for attempt in shadow["attempts"]:
        for event in attempt.get("events", []):
            if event["grounding_rejections"] or not event["fields_grounded"]:
                rejected += 1
                continue
            if "field_evidence" in event:
                candidates.append(_reference_candidate(event))
                continue
            data = event["constraints"]
            fields = {key: str(item["date"]) for key, item in data["date_roles"].items() if key in _DATES}
            if data["amount_raw"]:
                fields["amount"] = str(data["amount_raw"]["decimal"])
            if data["currency_raw"]:
                fields["currency"] = data["currency_raw"]["value"].upper()
            candidates.append({"component": event["component"], "fields": fields})
    return candidates, rejected


def _classifications_pending(events):
    return [_reference_candidate(event) for event in events
            if event["grounding_rejections"] == ["component_needs_review"]]


def _field_scores(gold, fields):
    scores = {}
    for key in _FIELDS:
        if gold.get(key) is None:
            continue
        value = fields.get(key)
        if value is None:
            verdict = "missing"
        elif (Decimal(value) == Decimal(gold[key]) if key == "amount" else value == gold[key]):
            verdict = "correct"
        else:
            verdict = "different"
        scores[key] = {"status": verdict, "expected": gold[key], "extracted": value}
    return scores


def _compare_events(labels, candidates, *, complete):
    """Align on date roles and use component only to break ties; never match on amount."""
    forward, reverse = defaultdict(list), {}
    for index, candidate in enumerate(candidates):
        fields = candidate["fields"]
        hits = [i for i, row in enumerate(labels)
                if any(fields.get(key) and fields[key] == row["label"].get(key) for key in _DATES)]
        if len(hits) > 1:
            same_component = [i for i in hits if candidate.get("component") == labels[i]["label"]["component"]]
            hits = same_component or hits
        reverse[index] = hits
        for i in hits:
            forward[i].append(index)
    outcomes, aligned = [], set()
    for i, row in enumerate(labels):
        gold = row["label"]
        matches = forward[i]
        chosen = matches[0] if len(matches) == 1 and len(reverse[matches[0]]) == 1 else None
        fields, component = {}, "unmatched"
        status = "ambiguous" if matches else "missed"
        if chosen is not None:
            aligned.add(chosen)
            candidate = candidates[chosen]
            fields = candidate["fields"]
            component = ("unclassified" if candidate.get("component") in (None, "unknown") else
                         "correct" if candidate["component"] == gold["component"] else "different")
        scores = _field_scores(gold, fields)
        if chosen is not None:
            required = {value["status"] for key, value in scores.items() if key != "currency"}
            status = ("incorrect" if component == "different" or any(v["status"] == "different" for v in scores.values()) else
                      "incomplete" if "missing" in required or component == "unclassified" else "correct")
        outcomes.append({"status": status, "component_status": component, "candidate_index": chosen, "fields": scores})
    candidate_status = ["aligned" if j in aligned else "ambiguous" if hits else
                        "unclassified" if candidates[j].get("component") in (None, "unknown") else
                        "false_positive" if complete else "unmatched_unconfirmed" for j, hits in reverse.items()]
    counts = Counter(f"{row['status']}_events" for row in outcomes)
    counts["classification_errors"] = sum(row["component_status"] == "different" for row in outcomes)
    counts["unclassified_events"] = sum(row["component_status"] == "unclassified" for row in outcomes)
    counts["date_or_amount_errors"] = sum(any(val["status"] == "different" and key != "currency"
                                              for key, val in row["fields"].items()) for row in outcomes)
    counts["signed_events"] = len(labels)
    counts["field_complete_events"] = sum(row["status"] == "correct" and all(
        value["status"] == "correct" for value in row["fields"].values()) for row in outcomes)
    counts.update(f"{status}_candidates" for status in candidate_status)
    return {"events": outcomes, "candidate_status": candidate_status, "counts": dict(counts)}


def _model_usage(shadow):
    totals = {key: Counter() for key in _USAGE_BASES}
    for entry in shadow.get("cost", {}).get("entries", []):
        if entry["kind"] != "model" or not entry["units"].get("calls"):
            continue
        basis = ("simulated" if entry["note"].startswith("simulated") else
                 "estimated" if entry["estimated"] else "reported")
        totals[basis].update({key: entry["units"][key] for key in ("input_tokens", "output_tokens", "calls")})
    return {key: dict(value) for key, value in totals.items()}


def _run_arm(claim, security, doc, baseline, client, *, prepared=None):
    shadow = run_shadow(claim, security, [doc], [(doc, baseline)], production_status="unscored",
                        usage_task="pilot-reference" if prepared is not None else "pilot-legacy",
                        client=client, budget=Budget(BudgetConfig(max_ai_calls=1, max_retries=0, max_requests=1)),
                        enabled=True, priority_ids={doc.doc_id}, extraction_only=True,
                        reference_inputs={doc.doc_id: prepared} if prepared is not None else None)
    candidates, rejected = _ai_candidates(shadow)
    attempts = shadow["attempts"]
    if prepared is not None:
        candidates.extend(_classifications_pending(event for a in attempts for event in a.get("events", ())))
    status = ("scored" if any(a.get("schema_ok") is True for a in attempts) else
              "invalid_output" if any(a.get("schema_ok") is False for a in attempts) else
              "output_truncated" if "output_truncated" in shadow["skipped_reasons"] else "unavailable")
    if prepared is not None and not prepared.sources and not isinstance(client, UnavailableClient):
        status = "no_sources"
    return {"status": status, "candidates": candidates, "grounding_rejections": rejected,
            "schema_errors": sum(len(a.get("schema_errors", ())) for a in attempts),
            "latency_ms": sum(a.get("latency_ms", 0) for a in attempts),
            "model_usage": _model_usage(shadow), "shadow": shadow}


def _validate_pins(parsed, labels):
    text = parsed["text"]
    for row in labels:
        for field, pin in row["evidence"].items():
            lo, hi = pin["span"]
            if (not evidence_version_matches(parsed, pin["parser_version"]) or not 0 <= lo < hi <= len(text)
                    or _digest(text[lo:hi].encode()) != pin["quote_sha256"]):
                raise ValueError(f"signed evidence no longer resolves for {row['source_event_id']}: {field}")


def evaluate_pilot(db, run_id, cache_dir, *, client=None, issuer_registry=None, max_documents=20,
                   compare_legacy=False, exclude_sha256=()):
    """Compare paired extractions. Signed values are used exclusively for scoring."""
    if max_documents < 1:
        raise ValueError("max_documents must be positive")
    if compare_legacy and client is None:
        raise ValueError("legacy comparison requires a model client")
    excluded_hashes = {_sha256(value) for value in exclude_sha256}
    pilot = pilot_report(db, run_id)
    scopes = {row["candidate_id"]: row for row in pilot["evaluation_documents"]}
    queue = {row["id"]: row for row in pilot["review_queue"]}
    groups = defaultdict(list)
    excluded, partial = Counter(), set()
    for row in pilot["signed_evaluation_manifest"]:
        candidate_id, label = row["candidate_id"], row["label"]
        if label["state"] != "announced":
            excluded["not_announced"] += 1
            partial.add(candidate_id)
        elif label["amount_basis"] != "gross_per_share" or label["component"] == "unknown":
            excluded["unsupported_amount_basis_or_component"] += 1
            partial.add(candidate_id)
        else:
            groups[candidate_id].append(row)
    for candidate_id, scope in scopes.items():
        if scope["action"] == "no_new_dividend":
            groups.setdefault(candidate_id, [])
    held_out = [candidate_id for candidate_id in groups if queue[candidate_id]["sha256"] in excluded_hashes]
    for candidate_id in held_out:
        del groups[candidate_id]
    reports, failures = [], []
    summaries = {name: Counter() for name in _ARMS}
    model_usage = {name: {basis: Counter() for basis in _USAGE_BASES} for name in _ARMS[1:]}
    arm_status = {name: Counter() for name in _ARMS[1:]}
    rule_fields, ai_fields, paired_rule_fields, field_transitions, event_transitions = (Counter() for _ in range(5))
    paired = Counter()
    legacy_paired = Counter()
    offline = UnavailableClient("offline_mode")
    for candidate_id, labels in list(groups.items())[:max_documents]:
        try:
            candidate, parsed = load_review_snapshot(db, candidate_id, cache_dir)
            _validate_pins(parsed, labels)
            metadata = json.loads(candidate["metadata"])
        except (ValueError, OSError) as exc:
            failures.append({"candidate_id": candidate_id, "reason": str(exc)})
            continue
        url = candidate["url"]
        key = _digest(normalize_url(url).encode())
        path = Path(cache_dir) / key[:2] / f"{key}.body"
        doc = SourceDocument(candidate_id, url, SourceType(metadata["source_type"]),
                             metadata.get("fetched_at") or "", 200, True, sha256=candidate["sha256"],
                             snapshot_path=str(path), text=parsed["text"], parser_version=parsed["parser_version"],
                             published_at=metadata.get("publication_date"), content_quality=parsed["quality_status"],
                             page_spans=parsed["pages"])
        ticker = candidate["ticker"]
        security = Security(ticker=ticker, name=(issuer_registry or {}).get(ticker, {}).get("name"), resolved=True)
        baseline = extract_from_document(doc, anchor=None)
        prepared = prepare_reference_input(doc, security, parsed["tables"])
        rule_reviews = rule_reference_reviews(prepared, doc.published_at)
        rule_candidates = [_reference_candidate(event) for event in rule_reviews if not event["grounding_rejections"]]
        rule_candidates.extend(_classifications_pending(rule_reviews))
        complete = candidate_id in scopes and candidate_id not in partial
        claim = Claim(case_id=candidate_id, ticker=ticker, as_of_date=date.today().isoformat())
        reference = _run_arm(claim, security, doc, baseline, client or offline, prepared=prepared)
        arms = {"rules": {"status": "scored", "candidates": rule_candidates, "reviews": rule_reviews},
                "reference_ai": reference}
        if compare_legacy:
            arms["legacy_ai"] = _run_arm(claim, security, doc, baseline, client)
        for name, arm in arms.items():
            if name != "rules":
                arm_status[name][arm["status"]] += 1
                arm_status[name]["schema_errors"] += arm["schema_errors"]
                arm_status[name]["latency_ms"] += arm["latency_ms"]
                for basis in _USAGE_BASES:
                    model_usage[name][basis].update(arm["model_usage"][basis])
            if arm["status"] not in ("scored", "no_sources"):
                arm_status[name]["signed_events_unscored"] += len(labels)
                continue
            arm["score"] = _compare_events(labels, arm["candidates"], complete=complete)
            summaries[name].update(arm["score"]["counts"])
            summaries[name]["scored_documents"] += 1
            summaries[name]["complete_documents"] += int(complete)
        rule = arms["rules"]["score"]
        ai = reference.get("score")
        if compare_legacy and ai is not None and "score" in arms["legacy_ai"]:
            legacy_paired["documents"] += 1
            legacy_paired["signed_events"] += len(labels)
            legacy_paired["reference_ai_correct_events"] += ai["counts"].get("correct_events", 0)
            legacy_paired["legacy_ai_correct_events"] += arms["legacy_ai"]["score"]["counts"].get("correct_events", 0)
        if ai is not None:
            paired.update(documents=1, signed_events=len(labels), complete_documents=int(complete))
            if complete:
                for name, score in (("rules", rule), ("reference_ai", ai)):
                    paired[f"{name}_false_positive_candidates"] += score["counts"].get("false_positive_candidates", 0)
        cases = []
        for index, gold in enumerate(labels):
            rule_score = rule["events"][index]
            ai_score = ai["events"][index] if ai is not None else None
            rule_fields.update(item["status"] for item in rule_score["fields"].values())
            if ai_score is not None:
                ai_fields.update(item["status"] for item in ai_score["fields"].values())
                before, after = rule_score["status"], ai_score["status"]
                event_transitions[f"{before}_to_{after}"] += 1
                paired["new_correct_events"] += int(before != "correct" and after == "correct")
                paired["recovered_missed_events"] += int(before == "missed" and after == "correct")
                paired["lost_correct_events"] += int(before == "correct" and after != "correct")
                for key, detail in ai_score["fields"].items():
                    before, after = rule_score["fields"][key]["status"], detail["status"]
                    paired_rule_fields[before] += 1
                    field_transitions[f"{before}_to_{after}"] += 1
            cases.append({"source_event_id": gold["source_event_id"], "version": gold["version"],
                          "component": gold["label"]["component"], "rule": rule_score, "ai": ai_score})
        reports.append({"candidate_id": candidate_id, "sha256": doc.sha256, "ticker": ticker,
                        "evaluation_complete": complete,
                        "rule_candidate_ambiguous": bool(competing_dividends(doc.text)),
                        "events": cases, "ai_status": reference["status"],
                        "ai_grounding_rejections": reference["grounding_rejections"],
                        "shadow": reference["shadow"],
                        "arms": {name: {key: value for key, value in arm.items()
                                       if key != "shadow" or name == "legacy_ai"} for name, arm in arms.items()}})

    net = paired["new_correct_events"] - paired["lost_correct_events"]
    reference_usage = model_usage["reference_ai"]
    used_bases = [basis for basis, units in reference_usage.items() if units["calls"]]
    token_yield = None
    if net > 0 and len(used_bases) == 1:
        basis = used_bases[0]
        units = reference_usage[basis]
        token_yield = {"basis": basis, "input": round(units["input_tokens"] / net, 2),
                       "output": round(units["output_tokens"] / net, 2)}
    comparison = None
    if paired["documents"]:
        comparison = {**paired, "net_correct_events": net, "event_transitions": dict(event_transitions),
                      "tokens_per_net_correct_event": token_yield}
    return {"run_id": run_id, "signed_event_versions": pilot["signed_event_versions"],
            "eligible_documents": len(groups), "documents_evaluated": len(reports),
            "documents_deferred": max(0, len(groups) - max_documents), "documents_excluded_by_sha256": len(held_out),
            "excluded_event_versions": dict(excluded), "documents_unavailable": failures,
            "rule_fields": dict(rule_fields),
            "ai_fields": dict(ai_fields) if summaries["reference_ai"]["scored_documents"] else None,
            "paired_rule_fields": dict(paired_rule_fields) if paired_rule_fields else None,
            "paired_field_transitions": dict(field_transitions) if field_transitions else None,
            "model_usage": {key: dict(value) for key, value in reference_usage.items()},
            "arm_summaries": {name: dict(summary) for name, summary in summaries.items()
                              if name != "legacy_ai" or compare_legacy},
            "model_arm_status": {name: dict(status) for name, status in arm_status.items()
                                 if name != "legacy_ai" or compare_legacy},
            "legacy_model_usage": {key: dict(value) for key, value in model_usage["legacy_ai"].items()}
                                  if compare_legacy else None,
            "paired_rule_vs_reference_ai": comparison,
            "paired_legacy_vs_reference_ai": dict(legacy_paired) if compare_legacy else None,
            "documents": reports,
            "note": "False-positive counts require complete human signoff. Missing currency affects field "
                    "completeness. A conflicting currency affects event correctness. No production verdict."}
