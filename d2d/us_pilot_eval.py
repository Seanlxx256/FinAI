"""Evaluate claim-independent extraction against signed US pilot events."""

from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
import json
from pathlib import Path

from .ai.budget import Budget
from .ai.client import UnavailableClient
from .ai.shadow import run_shadow
from .extract import extract_from_document
from .model import Claim, Security, SourceDocument, SourceType
from .net import normalize_url
from .us_event import competing_dividends
from .us_review import _digest, load_review_snapshot, pilot_report


_DATES = ("record_date", "pay_date", "ex_date")
_FIELDS = ("amount", "currency", *_DATES)


def _fields(raws):
    values = defaultdict(set)
    for raw in raws:
        key = "amount" if raw.field_name == "distribution_amount" else raw.field_name
        if key in _FIELDS:
            values[key].add(str(raw.value))
    return {key: next(iter(items)) for key, items in values.items() if len(items) == 1}


def _ai_candidates(shadow):
    candidates = []
    rejected = 0
    for attempt in shadow["attempts"]:
        for event in attempt.get("events", []):
            if event["grounding_rejections"] or not event["fields_grounded"]:
                rejected += 1
                continue
            data = event["constraints"]
            fields = {key: str(item["date"]) for key, item in data["date_roles"].items() if key in _DATES}
            if data["amount_raw"]:
                fields["amount"] = str(data["amount_raw"]["decimal"])
            if data["currency_raw"]:
                fields["currency"] = data["currency_raw"]["value"].upper()
            candidates.append({"component": event["component"], "fields": fields})
    return candidates, rejected


def _scores(labels, candidates):
    """Compare only uniquely aligned candidates. Never select by the amount."""
    forward, reverse = defaultdict(list), defaultdict(list)
    for i, row in enumerate(labels):
        gold = row["label"]
        for j, candidate in enumerate(candidates):
            fields = candidate["fields"]
            if candidate.get("component") not in (None, gold["component"]):
                continue
            if any(fields.get(k) and fields[k] == gold.get(k) for k in _DATES):
                forward[i].append(j)
                reverse[j].append(i)
    results = []
    for i, row in enumerate(labels):
        matched = forward[i]
        fields = {}
        status = "no_date_anchor"
        if len(matched) == 1 and len(reverse[matched[0]]) == 1:
            status = "matched"
            fields = candidates[matched[0]]["fields"]
        elif matched:
            status = "ambiguous"
        gold = row["label"]
        scores = {}
        for key in _FIELDS:
            if key not in gold:
                continue
            value = fields.get(key)
            if value is None:
                verdict = "missing"
            elif (Decimal(value) == Decimal(gold[key]) if key == "amount" else value == gold[key]):
                verdict = "correct"
            else:
                verdict = "different"
            scores[key] = {"status": verdict, "expected": gold[key], "extracted": value}
        results.append({"match": status, "fields": scores})
    return results


def _validate_pins(parsed, labels):
    text = parsed["text"]
    for row in labels:
        for field, pin in row["evidence"].items():
            lo, hi = pin["span"]
            if (pin["parser_version"] != parsed["parser_version"] or not 0 <= lo < hi <= len(text)
                    or _digest(text[lo:hi].encode()) != pin["quote_sha256"]):
                raise ValueError(f"signed evidence no longer resolves for {row['source_event_id']}: {field}")


def evaluate_pilot(db, run_id, cache_dir, *, client=None, issuer_registry=None, max_documents=20):
    """Extract once per document. Signed values are used exclusively for scoring."""
    if max_documents < 1:
        raise ValueError("max_documents must be positive")
    pilot = pilot_report(db, run_id)
    groups = defaultdict(list)
    excluded = Counter()
    for row in pilot["signed_evaluation_manifest"]:
        label = row["label"]
        if label["state"] != "announced":
            excluded["not_announced"] += 1
        elif label["amount_basis"] != "gross_per_share" or label["component"] == "unknown":
            excluded["unsupported_amount_basis_or_component"] += 1
        else:
            groups[row["candidate_id"]].append(row)
    reports, failures = [], []
    rule_counts, ai_counts = Counter(), Counter()
    paired_rule_counts, transitions = Counter(), Counter()
    model_usage = {"reported": Counter(), "estimated": Counter(), "simulated": Counter()}
    client = client if client is not None else UnavailableClient("offline_mode")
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
        grounded_fields = _fields(baseline)
        ambiguous = bool(competing_dividends(doc.text)) or any(
            sum(raw.field_name == field for raw in baseline) > 1 for field in ("distribution_amount", *_DATES))
        rule_candidates = [{"fields": grounded_fields}] if grounded_fields and not ambiguous else []
        claim = Claim(case_id=candidate_id, ticker=ticker, as_of_date=date.today().isoformat())
        shadow = run_shadow(claim, security, [doc], [(doc, baseline)], production_status="unscored",
                            client=client, budget=Budget(), enabled=True, priority_ids={candidate_id},
                            extraction_only=True)
        for entry in shadow.get("cost", {}).get("entries", []):
            if entry["kind"] != "model" or not entry["units"].get("calls"):
                continue
            bucket = ("simulated" if entry["note"].startswith("simulated") else
                      "estimated" if entry["estimated"] else "reported")
            model_usage[bucket].update({key: entry["units"][key]
                                        for key in ("calls", "input_tokens", "output_tokens")})
        ai_candidates, rejected = _ai_candidates(shadow)
        rule = _scores(labels, rule_candidates)
        ai_available = any(a.get("schema_ok") is True for a in shadow["attempts"])
        ai = _scores(labels, ai_candidates) if ai_available else [None] * len(labels)
        cases = []
        for gold, rule_score, ai_score in zip(labels, rule, ai):
            rule_counts.update(s["status"] for s in rule_score["fields"].values())
            if ai_score:
                ai_counts.update(s["status"] for s in ai_score["fields"].values())
                for key, detail in ai_score["fields"].items():
                    before, after = rule_score["fields"][key]["status"], detail["status"]
                    paired_rule_counts[before] += 1
                    transitions[f"{before}_to_{after}"] += 1
            cases.append({"source_event_id": gold["source_event_id"], "version": gold["version"],
                          "component": gold["label"]["component"], "rule": rule_score, "ai": ai_score})
        invalid = any(a.get("schema_ok") is False for a in shadow["attempts"])
        reports.append({"candidate_id": candidate_id, "sha256": doc.sha256, "ticker": ticker,
                        "rule_candidate_ambiguous": ambiguous, "events": cases,
                        "ai_status": "scored" if ai_available else "invalid_output" if invalid else "unavailable",
                        "ai_grounding_rejections": rejected, "shadow": shadow})
    return {"run_id": run_id, "signed_event_versions": pilot["signed_event_versions"],
            "eligible_documents": len(groups), "documents_evaluated": len(reports),
            "documents_deferred": max(0, len(groups) - max_documents), "excluded_event_versions": dict(excluded),
            "documents_unavailable": failures, "rule_fields": dict(rule_counts),
            "ai_fields": dict(ai_counts) if any(r["ai_status"] == "scored" for r in reports) else None,
            "paired_rule_fields": dict(paired_rule_counts) if paired_rule_counts else None,
            "paired_field_transitions": dict(transitions) if transitions else None,
            "model_usage": {key: dict(counts) for key, counts in model_usage.items()},
            "documents": reports,
            "note": "Field extraction benchmark on signed documents. No production verdict or market coverage estimate."}
