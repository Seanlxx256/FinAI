"""Compare US dividend recall policies on pinned SEC research documents."""

import argparse
from collections import Counter
from contextlib import contextmanager
from decimal import Decimal
import fcntl
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from d2d.ai.chunks import select_chunks, selection_version
from d2d.ai.client import estimate_tokens
from d2d.ai.config import configure
from d2d.ai.references import (REFERENCE_PROMPT_VERSION, REFERENCE_SCHEMA_VERSION, ReferenceInput,
                               build_reference_prompt, resolve_reference_output, rule_reference_reviews)
from d2d.content import PARSER_VERSION
from d2d.model import SourceDocument, SourceType
from d2d.us_pilot_eval import _compare_events, _reference_candidate
from d2d.us_review import _read_snapshot


_VERSION = "recall-pilot-1"
_OUTPUT_LIMIT = 700
_DECLARATION = re.compile(
    r"\b(?:declared|declares|approved|authori[sz]ed)\b[^;]{0,120}"
    r"\b(?:dividends?|distributions?)\b.{0,185}\bper\s+(?:common\s+)?share\b", re.I)
_AUDIT_DIVISOR = 10


def risk_route(case, text):
    previous = case["batch_route"]
    if previous in {"incomplete_or_ambiguous", "bounded_inventory"}:
        return previous
    if previous == "no_rule_event" and _DECLARATION.search(text):
        return "declaration_signal"
    if previous == "audit_sample" or int(case["input"]["sha256"][:8], 16) % _AUDIT_DIVISOR == 0:
        return "audit_sample"
    return None


def candidates(events):
    return [_reference_candidate(event) for event in events
            if set(event["grounding_rejections"]) <= {"component_needs_review"}]


def merge(rules, proposals):
    """Allow classification on matching facts. Keep unresolved differences visible."""
    result = list(rules)
    for proposal in proposals:
        identical = [i for i, current in enumerate(result)
                     if set(current["fields"]) == set(proposal["fields"])
                     and all(Decimal(current["fields"][k]) == Decimal(value) if k == "amount"
                             else current["fields"][k] == value for k, value in proposal["fields"].items())]
        compatible = [i for i in identical if result[i]["component"] == proposal["component"]
                      or "unknown" in {result[i]["component"], proposal["component"]}]
        if len(compatible) == 1:
            i = compatible[0]
            if result[i]["component"] == "unknown" and proposal["component"] != "unknown":
                result[i] = proposal
        else:
            result.append(proposal)
    return result


def score(case, found):
    result = _compare_events([{"label": event} for event in case["events"]], found, complete=True)
    counts = result["counts"]
    counts["expected_events"] = counts.pop("signed_events")
    counts["unexpected_candidates"] = sum(
        status in {"false_positive", "unclassified"} for status in result["candidate_status"])
    counts["negative_documents_flagged"] = int(not case["events"] and bool(found))
    return result


def prepare(case, manifest, roots):
    for root in roots:
        try:
            parsed = _read_snapshot(case["input"], root)
            break
        except (FileNotFoundError, ValueError):
            continue
    else:
        raise ValueError(f"no valid snapshot for {case['ticker']} {case['input']['sha256']}")
    text = parsed["text"]
    if parsed["evidence_text_version"] != manifest["evidence_text_version"]:
        raise ValueError("annotation evidence text version changed")
    for pin in case["evidence"]:
        a, b = pin["span"]
        if not 0 <= a < b <= len(text) or text[a:b] != pin["quote"]:
            raise ValueError(f"annotation pin changed for {case['ticker']}")
    source = case["input"]
    doc = SourceDocument(source["sha256"], source["url"],
                         SourceType(source.get("source_type", SourceType.REGULATOR)), "", 200, True,
                         sha256=source["sha256"], text=text, published_at=source["publication_date"])
    chunks = select_chunks(text, doc.doc_id)
    prepared = ReferenceInput(chunks, *build_reference_prompt(doc, chunks, parsed["tables"]))
    return prepared, risk_route(case, text)


def oracle(case, prepared):
    """Use answer labels to inspect attainable grounding with ideal reference selection."""
    proposals = []
    components = sorted({event["component"] for event in case["events"]})
    for source, _, _ in prepared.sources.values():
        for component in components:
            payload = {"schema_version": REFERENCE_SCHEMA_VERSION, "events": [{**source, "component": component}]}
            _, _, events = resolve_reference_output(json.dumps(payload), prepared.sources)
            proposals.extend(candidates(events))
    selected = []
    for event in case["events"]:
        best, best_rank = None, 0
        for proposal in proposals:
            scored = score({"events": [event]}, [proposal])["events"][0]
            fields = scored["fields"]
            if (scored["status"] not in {"correct", "incomplete"}
                    or fields["amount"]["status"] != "correct"):
                continue
            rank = 3 * (scored["status"] == "correct") + sum(item["status"] == "correct" for item in fields.values())
            if rank > best_rank:
                best, best_rank = proposal, rank
        if best is not None and best not in selected:
            selected.append(best)
    return selected


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    Path(stream.name).replace(path)


@contextmanager
def live_state(args, manifest_bytes):
    if not args.live_model:
        yield None, None, {"configuration": "offline"}
        return
    client, config = configure(args.model_env)
    if client is None:
        yield None, None, config
        return
    checkpoint = args.output.with_suffix(".live-checkpoint.json")
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    with checkpoint.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        signature = {"manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
                     "policy": _VERSION, "provider": config["endpoint_host"], "model": client.model_id,
                     "profile": config["request_profile"], "prompt": REFERENCE_PROMPT_VERSION,
                     "selection": selection_version(), "parser": PARSER_VERSION, "output_limit": _OUTPUT_LIMIT}
        state = json.loads(checkpoint.read_text()) if checkpoint.exists() else {"signature": signature, "calls": {}}
        if state["signature"] != signature:
            raise ValueError("checkpoint configuration changed; use a separate output path")
        def save():
            write_json(checkpoint, state)
        for row in state["calls"].values():
            if row["status"] == "in_flight":
                row["status"] = "uncertain"
        save()
        yield client, (state["calls"], save), config


def run_model(prepared, digest, client, checkpoint, args):
    from d2d.ai.usage import local_event, new_id, scope
    calls, save = checkpoint
    if digest in calls:
        row = calls[digest]
        reason = None if row["status"] in {"scored", "truncated", "invalid_output"} else "checkpoint_" + row["status"]
        local_event(client, digest, "replay_checkpoint", origin=row.get("usage_event_id"), reason=reason)
        return row
    estimate = estimate_tokens(prepared.system + prepared.user)
    reserved = estimate + _OUTPUT_LIMIT
    if len(calls) >= args.max_calls or sum(row["charge"] for row in calls.values()) + reserved > args.token_budget:
        return {"status": "deferred_by_budget"}
    origin = new_id()
    calls[digest] = {"status": "in_flight", "charge": reserved, "usage_event_id": origin}
    save()
    with scope(event_id=origin):
        response = client.complete(system=prepared.system, user=prepared.user,
                                   max_output_tokens=_OUTPUT_LIMIT, timeout=20)
    result = {"status": "failed", "charge": reserved, "usage_event_id": response.usage_event_id}
    if response.skipped:
        result.update(status="skipped", charge=0)
    else:
        if response.usage_known:
            result.update(charge=response.input_tokens + response.output_tokens,
                          usage={"basis": "simulated" if response.simulated else "reported",
                                 "input_tokens": response.input_tokens,
                                 "output_tokens": response.output_tokens})
        else:
            result["usage"] = {"basis": "estimated", "reserved_tokens": reserved}
        result["latency_ms"] = response.latency_ms
        if response.ok and response.finish_reason != "length":
            valid, errors, reviews = resolve_reference_output(response.text, prepared.sources)
            result.update(status="scored" if valid else "invalid_output", errors=errors,
                          grounding_rejections=sum(bool(set(row["grounding_rejections"]) - {"component_needs_review"})
                                                   for row in reviews),
                          candidates=candidates(reviews))
        elif response.finish_reason == "length":
            result["status"] = "truncated"
    calls[digest] = result
    save()
    return result


def summarize(documents, active):
    result = {}
    for split in ("all", "calibration", "retrospective_check"):
        rows = [d for d in documents if split == "all" or d["split"] == split]
        arms = {}
        for name in ("rules", "rules_plus_risk_ai", "full_ai", "risk_oracle", "full_oracle"):
            counts = Counter()
            ready = [d for d in rows if name in d["scores"]]
            for d in ready:
                counts.update(d["scores"][name]["counts"])
            # Compare lift on exactly the same document subset when requests fail or are deferred.
            baseline = sum(d["scores"]["rules"]["counts"].get("correct_events", 0) for d in ready)
            recovered = sum(
                raw["status"] != "correct" and arm["status"] == "correct"
                for d in ready
                for raw, arm in zip(d["scores"]["rules"]["events"], d["scores"][name]["events"], strict=True)
            )
            usage = Counter()
            for d in rows:
                if name not in {"rules_plus_risk_ai", "full_ai"} or d["model"]["status"] in {
                        "offline", "no_sources", "deferred_by_budget", "skipped"} or (
                        name == "rules_plus_risk_ai" and d["risk_route"] is None):
                    continue
                usage["attempted_or_uncertain_calls"] += 1
                units = d["model"].get("usage", {})
                if units.get("basis") == "reported":
                    usage["reported_calls"] += 1
                    usage["reported_tokens"] += units["input_tokens"] + units["output_tokens"]
                elif units.get("basis") == "simulated":
                    usage["simulated_tokens"] += units["input_tokens"] + units["output_tokens"]
                else:
                    usage["unreconciled_reserved_tokens"] += d["model"].get("charge", 0)
            if name in {"rules_plus_risk_ai", "full_ai"} and not active:
                arms[name] = {"status": "model_not_run"}
                continue
            cost = (round(usage["reported_tokens"] / recovered, 2)
                    if recovered and usage["reported_calls"]
                    and usage["reported_calls"] == usage["attempted_or_uncertain_calls"] else None)
            arms[name] = {"scored_documents": len(ready), "total_documents": len(rows),
                          "counts": dict(counts), "exact_event_recall": (
                              counts["correct_events"] / counts["expected_events"] if counts["expected_events"] else None),
                          "rules_correct_same_subset": baseline,
                          "recovered_events": recovered, "lost_correct_events": baseline + recovered -
                          counts["correct_events"], "model_usage": dict(usage), "reported_tokens_per_recovery": cost}
        result[split] = arms
    return result


def evaluate(args):
    raw = args.answers.read_bytes()
    manifest = json.loads(raw)
    roots = args.cache or [ROOT / "data" / "snapshots",
                           ROOT / "runs" / "model-local" / "us-holdout-20261201" / "snapshots"]
    prepared_cases = [(case, *prepare(case, manifest, roots)) for case in manifest["cases"]]
    if len({case["input"]["sha256"] for case, _, _ in prepared_cases}) != len(prepared_cases):
        raise ValueError("expected one answer per distinct document digest")
    if max(args.max_calls, args.token_budget) <= 0 or min(args.max_calls, args.token_budget) < 0:
        raise ValueError("model budgets must be nonnegative, with at least one positive ceiling")
    documents = []
    with live_state(args, raw) as (client, checkpoint, configuration):
        # Score high-risk samples first if the call budget only covers part of the cohort.
        for case, prepared, route in sorted(prepared_cases, key=lambda row: (row[2] is None, row[0]["ticker"])):
            diagnostics = []
            rules = candidates(rule_reference_reviews(prepared, case["input"]["publication_date"],
                                                      diagnostics=diagnostics))
            ideal = oracle(case, prepared)
            scores = {"rules": score(case, rules), "full_oracle": score(case, ideal),
                      "risk_oracle": score(case, merge(rules, ideal) if route else rules)}
            model = {"status": "offline" if prepared.sources else "no_sources"}
            if client is not None and prepared.sources:
                from d2d.ai.usage import scope
                with scope(task="us-batch-recall", task_id=args.output.stem, tickers=(case["ticker"],),
                           document_id=case["input"]["sha256"]):
                    model = run_model(prepared, case["input"]["sha256"], client, checkpoint, args)
            if client is not None:
                if model["status"] in {"scored", "no_sources"}:
                    scores["full_ai"] = score(case, model.get("candidates", []))
                    if route:
                        scores["rules_plus_risk_ai"] = score(case, merge(rules, model.get("candidates", [])))
                if not route:
                    scores["rules_plus_risk_ai"] = scores["rules"]
            documents.append({"ticker": case["ticker"], "split": case["split"], "input": case["input"],
                              "label": case["label"], "batch_route": case["batch_route"], "risk_route": route,
                              "references": len(prepared.sources), "omitted_rows": prepared.omitted_rows,
                              "estimated_input_tokens": estimate_tokens(prepared.system + prepared.user) if prepared.sources else 0,
                              "rule_candidates": rules, "oracle_candidates": ideal,
                              "prose_stages": diagnostics,
                              "scores": scores, "model": model})
    summary = summarize(documents, client is not None)
    eligible = [doc for doc in documents if doc["references"]]
    plans = {
        "previous_batch": [doc for doc in eligible if doc["batch_route"]],
        "risk_policy": [doc for doc in eligible if doc["risk_route"]],
        "full_ai": eligible,
    }
    report = {"policy": _VERSION, "prompt": REFERENCE_PROMPT_VERSION, "answers_sha256": hashlib.sha256(raw).hexdigest(),
              "model_configuration": configuration, "documents": documents, "summary": summary,
              "model_statuses": dict(Counter(doc["model"]["status"] for doc in documents)),
              "planned_model_work": {name: {"eligible_calls": len(rows),
                                           "estimated_input_tokens": sum(d["estimated_input_tokens"] for d in rows)}
                                     for name, rows in plans.items()},
              "routing": {"previous_batch": sum(bool(doc["batch_route"]) for doc in documents),
                          "risk_policy": sum(bool(doc["risk_route"]) for doc in documents),
                          "full_eligible": sum(bool(doc["references"]) for doc in documents),
                          "missing_rule_labels": dict(Counter(doc["label"] for doc in documents
                                                          if doc["batch_route"] == "no_rule_event"))},
              "oracle_scope": "Uses gold labels to select from existing references. No model calls, precision estimates or real token savings may be inferred from oracle outcomes."}
    write_json(args.output, report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--answers", type=Path, default=Path(__file__).with_name("answers.json"))
    parser.add_argument("--cache", action="append", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "runs/model-local/us-batch-recall/offline.json")
    parser.add_argument("--live-model", action="store_true")
    parser.add_argument("--model-env", type=Path)
    parser.add_argument("--max-calls", type=int, default=36)
    parser.add_argument("--token-budget", type=int, default=40_000)
    args = parser.parse_args()
    if args.live_model and args.output.name == "offline.json":
        parser.error("choose a separate --output path for live evaluation")
    result = evaluate(args)
    print(f"Saved {args.output}")
    print(json.dumps({"routing": result["routing"], "model_statuses": result["model_statuses"],
                      "summary": result["summary"]["all"]}, ensure_ascii=False, indent=2))
    if args.live_model and result["model_configuration"]["configuration"] != "ready":
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
