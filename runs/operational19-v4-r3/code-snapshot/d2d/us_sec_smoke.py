"""Two public SEC documents for a bounded shadow integration smoke run."""

from collections import Counter
from datetime import date
import json

from .ai.budget import Budget, BudgetConfig
from .ai.client import UnavailableClient
from .ai.chunks import selection_version
from .ai.references import REFERENCE_PROMPT_VERSION, REFERENCE_SCHEMA_VERSION, prepare_reference_input
from .ai.shadow import run_shadow
from .extract import extract_dividend_table, extract_from_document
from .model import Claim, Security, SourceDocument, SourceType
from .us_pilot_eval import _ai_candidates
from .us_review import _digest, _read_snapshot


_FIXTURES = {
    "AAPL": ("Apple Inc.", "https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm"),
    "MAIN": ("Main Street Capital Corporation", "https://www.sec.gov/Archives/edgar/data/1396440/000139644026000142/main-q32026xdividendprxexx.htm"),
}
_MAX_OUTPUT_TOKENS = 700


def load_sec_documents(root, tickers):
    """Validate each requested EDGAR fixture against its pinned review reference."""
    pilot_path = root / "implementation_handoff" / "us_pilot_20261201.json"
    review_queue = json.loads(pilot_path.read_text(encoding="utf-8"))["review_queue"]
    cache = root / "data" / "snapshots"
    documents = []
    for ticker in tickers:
        name, url = _FIXTURES[ticker]
        reference = next((row for row in review_queue if row["ticker"] == ticker and row["url"] == url
                          and row["source_type"] == "REGULATOR"), None)
        if reference is None:
            raise ValueError(f"missing pinned SEC reference for {ticker}")
        key = _digest(url.encode())
        path = cache / key[:2] / f"{key}.body"
        raw = path.read_bytes()
        parsed = _read_snapshot(reference, cache, raw=raw)
        doc = SourceDocument(
            reference["id"], url, SourceType.REGULATOR,
            "", 200, True, sha256=reference["sha256"],
            snapshot_path=str(path), text=parsed["text"],
            parser_version=parsed["parser_version"], content_quality=parsed["quality_status"],
            published_at=reference["publication_date"], page_spans=parsed["pages"])
        table_rows = []
        extract_dividend_table(raw.decode("utf-8", "replace"), doc.text, competing_rows=table_rows)
        documents.append((Security(ticker=ticker, name=name, resolved=True), doc, table_rows, parsed["tables"]))
    return documents


def run_sec_smoke(root, client=None):
    """Read two pinned EDGAR documents without a vendor or signed claim."""
    documents = load_sec_documents(root, _FIXTURES)
    reports = []
    model_calls = 0
    usage = {key: Counter() for key in ("reported", "estimated", "simulated")}
    for security, doc, table_rows, parsed_tables in documents:
        baseline = extract_from_document(doc)
        claim = Claim(case_id=doc.doc_id, ticker=security.ticker, as_of_date=date.today().isoformat())
        budget = Budget(BudgetConfig(max_ai_calls=1, max_retries=0, max_requests=1,
                                     max_output_tokens=_MAX_OUTPUT_TOKENS))
        prepared = prepare_reference_input(doc, security, parsed_tables)
        shadow = run_shadow(claim, security, [doc], [(doc, baseline)], production_status="unscored",
                            usage_task="sec-shadow-smoke",
                            client=client if client is not None else UnavailableClient("offline_mode"),
                            enabled=True, budget=budget, priority_ids={doc.doc_id}, extraction_only=True,
                            max_output_tokens=_MAX_OUTPUT_TOKENS, reference_inputs={doc.doc_id: prepared})
        ai_candidates, rejected = _ai_candidates(shadow)
        attempt = next(iter(shadow["attempts"]), {})
        finish = attempt.get("finish_reason")
        status = {True: "schema_valid", False: "invalid_output"}.get(attempt.get("schema_ok"), "not_available")
        if status == "schema_valid" and attempt.get("schema_errors"):
            status = "partial_output"
        if attempt.get("skipped") == "output_truncated":
            status = "output_truncated"
        for entry in shadow.get("cost", {}).get("entries", []):
            if entry["kind"] != "model" or not entry["units"].get("calls"):
                continue
            category = ("simulated" if entry["note"].startswith("simulated") else
                        "estimated" if entry["estimated"] else "reported")
            usage[category].update({key: entry["units"][key] for key in ("calls", "input_tokens", "output_tokens")})
            if category != "simulated":
                model_calls += entry["units"]["calls"]
        reports.append({
            "ticker": security.ticker, "url": doc.url, "document_sha256": doc.sha256,
            "rule_fields": [{"field": row.field_name, "value": str(row.value)} for row in baseline],
            "rule_competing_table_rows": table_rows,
            "ai_candidates": ai_candidates,
            "reference_coverage": attempt.get("reference_coverage"),
            "table_alignment_issues": attempt.get("table_alignment_issues", []),
            "unresolved_table_rows": attempt.get("unresolved_table_rows", []),
            "ai_reference_reviews": attempt.get("events", []),
            "ai_rejected_candidates": rejected,
            "ai_rejection_reasons": sorted({reason for attempt in shadow["attempts"]
                                             for event in attempt.get("events", [])
                                             for reason in event["grounding_rejections"]}),
            "ai_status": status,
            "finish_reason": finish or None,
            "schema_errors": [error[:240] for error in attempt.get("schema_errors", [])[:12]],
            "skipped_reasons": shadow["skipped_reasons"],
        })
    return {"scope": "two pinned SEC disclosure snapshots", "documents": reports,
            "prompt_version": REFERENCE_PROMPT_VERSION, "schema_version": REFERENCE_SCHEMA_VERSION,
            "chunk_selection_version": selection_version(),
            "max_output_tokens_per_document": _MAX_OUTPUT_TOKENS,
            "real_model_calls": model_calls, "usage_by_basis": {key: dict(value) for key, value in usage.items()},
            "note": "Integration smoke only. This run does not use signed truth or issue verification verdicts."}
