"""Build an experience trace from a discovery run.

The trace feeds ``d2d.experience.proposals``: for each calibration document it
records the RULES output and the MODEL field evidence (grounded span/quote/value),
so repeated model-only reads can be mined into new rules.

    python3 tools/build_experience_trace.py \
        --run runs/model-local/jglo-rules-recall-v5 \
        --model-env .env.ca-evidence \
        --out data/experience-trace.json
"""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ai.config import configure
from d2d.ai.references import prepare_reference_input, rule_reference_reviews
from d2d.extract import extract_from_document
from d2d.model import Security, SourceDocument, SourceType
from d2d.research_resolution import semantic_check
from d2d.us_review import _read_snapshot


def _load_candidates(run_dir):
    db = run_dir / "events.sqlite"
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    rows = [dict(row) for row in conn.execute(
        "SELECT id, ticker, url, sha256, metadata FROM discovery_candidate")]
    conn.close()
    return rows


def _rule_candidates(doc):
    prepared = prepare_reference_input(doc, None, [])
    reviews = rule_reference_reviews(prepared, doc.published_at)
    return [{"fields": {k: v["value"] for k, v in e.get("field_evidence", {}).items()},
             "component": e.get("component")}
            for e in reviews if not e.get("grounding_rejections")]


def build_trace(run_dir, model, *, max_documents=40):
    cache = run_dir / "snapshots"
    documents = []
    skipped = {"no_snapshot": 0, "no_text": 0, "model_failed": 0}
    for row in _load_candidates(run_dir)[:max_documents]:
        metadata = json.loads(row["metadata"] or "{}")
        candidate = dict(row, publication_date=metadata.get("publication_date"))
        try:
            parsed = _read_snapshot({"url": row["url"], "sha256": row["sha256"]}, cache)
        except (ValueError, OSError):
            skipped["no_snapshot"] += 1
            continue
        if not parsed["text"]:
            skipped["no_text"] += 1
            continue
        doc = SourceDocument(row["sha256"], row["url"], SourceType(metadata.get("source_type", "ISSUER")),
                             metadata.get("fetched_at") or "", 200, True, sha256=row["sha256"],
                             text=parsed["text"], published_at=metadata.get("publication_date"),
                             content_quality=parsed["quality_status"])
        try:
            rule_candidates = _rule_candidates(doc)
        except (ValueError, KeyError, TypeError):
            rule_candidates = []
        read = semantic_check(model, row["ticker"], row["id"], candidate, parsed["text"])
        if read.get("status") != "grounded_proposal" or not read.get("proposed_terms"):
            skipped["model_failed"] += 1
            continue
        field_evidence = {field: {"span": detail.get("span"), "quote": detail.get("quote"),
                                  "value": detail.get("value")}
                          for field, detail in read["proposed_terms"].items()}
        documents.append({
            "split": "calibration",
            "ticker": row["ticker"],
            "input": {"url": row["url"], "sha256": row["sha256"]},
            "model": {"status": "scored", "candidates": [
                {"fields": {field: detail["value"] for field, detail in field_evidence.items()},
                 "field_evidence": field_evidence}]},
            "rule_candidates": rule_candidates,
        })
    trace = {"policy": "us-dividend-experience-trace-1", "documents": documents,
             "skipped": skipped}
    return trace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--model-env", type=Path, default=ROOT / ".env.ca-evidence")
    parser.add_argument("--out", type=Path, default=ROOT / "data/experience-trace.json")
    parser.add_argument("--max-documents", type=int, default=40)
    args = parser.parse_args()

    model, config = configure(args.model_env)
    if model is None:
        print(f"model unavailable: {config}")
        sys.exit(1)
    trace = build_trace(args.run, model, max_documents=args.max_documents)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(trace, ensure_ascii=False, indent=2))
    print(f"wrote {args.out}: {len(trace['documents'])} calibration documents, skipped {trace['skipped']}")


if __name__ == "__main__":
    main()
