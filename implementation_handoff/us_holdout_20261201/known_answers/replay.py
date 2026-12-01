"""Score the current reference rules against public answers, without signing or network I/O."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from d2d.ai.references import prepare_reference_input, rule_reference_reviews
from d2d.model import Security, SourceDocument, SourceType
from d2d.sources.issuer import load_registry
from d2d.us_pilot_eval import _classifications_pending, _compare_events, _reference_candidate
from d2d.us_review import _read_snapshot


_OUTCOME_COUNTS = ("correct_events", "incomplete_events", "missed_events", "incorrect_events",
                   "ambiguous_events", "false_positive_candidates")


def replay(manifest, cache, issuer_registry):
    documents, counts = [], Counter(dict.fromkeys(_OUTCOME_COUNTS, 0))
    for case in manifest["cases"]:
        source = case["input"]
        parsed = _read_snapshot(source, cache)
        ticker = case["ticker"]
        doc = SourceDocument(source["candidate_id"], source["url"], SourceType.REGULATOR, "", 200, True,
                             sha256=source["sha256"], text=parsed["text"],
                             published_at=source["publication_date"], parser_version=parsed["parser_version"])
        security = Security(ticker=ticker, name=issuer_registry.get(ticker, {}).get("name"), resolved=True)
        prepared = prepare_reference_input(doc, security, parsed["tables"])
        rule_reviews = rule_reference_reviews(prepared, doc.published_at)
        candidates = [_reference_candidate(event) for event in rule_reviews if not event["grounding_rejections"]]
        candidates.extend(_classifications_pending(rule_reviews))
        result = _compare_events([{"label": event} for event in case["events"]], candidates, complete=True)
        result["counts"]["expected_events"] = result["counts"].pop("signed_events")
        for key in _OUTCOME_COUNTS:
            result["counts"].setdefault(key, 0)
        counts.update(result["counts"])
        table_rows = [
            {"source": ref, "fields": {name: item["value"] for name, item in fields.items()},
             "errors": errors}
            for ref, _, detail in prepared.sources.values() if detail is not None
            for fields, errors in (detail,)
        ]
        documents.append({"ticker": ticker, "input": source, "parser_version": parsed["parser_version"],
                          "answer_sources": case["answer_sources"], "expected": case["events"],
                          "out_of_document_events": case.get("out_of_document_events", []),
                          "answer_fields_absent_from_input": case.get("answer_fields_absent_from_input", []),
                          "rule_reviews": rule_reviews, "rule_candidates": candidates,
                          "reference_table_rows": table_rows,
                          "result": result})
    return {"answer_origin": manifest["answer_origin"], "scope": manifest["scope"],
            "documents_evaluated": len(documents), "negative_documents": sum(not d["expected"] for d in documents),
            "real_model_calls": 0, "counts": dict(counts), "documents": documents}


def main():
    local = ROOT / "runs" / "model-local" / "us-holdout-20261201"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=local / "snapshots")
    parser.add_argument("--output", type=Path, default=local / "known-answer-rules.json")
    args = parser.parse_args()
    manifest = json.loads(Path(__file__).with_name("answers.json").read_text(encoding="utf-8"))
    report = replay(manifest, args.cache, load_registry(ROOT / "data" / "issuers.json"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {args.output}")
    print(json.dumps(report["counts"], ensure_ascii=False))


if __name__ == "__main__":
    main()
