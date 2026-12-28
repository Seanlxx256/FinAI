"""P0: classify why each real case ended where it did, with a pointer per claim.

Ten buckets, matching the handoff: identity, discovery, access, content_quality,
parse, extraction, event_match, evidence_conflict, as_of, market_rule. A case can
carry a primary cause and several secondary ones; the primary is the EARLIEST
stage in the pipeline that blocked it, because fixing a later stage cannot help
while an earlier one is still broken.

Two honesty rules baked in:

* ``NO_SNAPSHOT`` in replay mode is a corpus gap in THIS experiment, not a
  statement about the live site. It is recorded separately and never promoted
  to an access failure.
* A BLOCKED outcome is not automatically a defect. Refusing an unsupported event
  shape is the designed behaviour. Without human labels we cannot call a block
  correct or incorrect, so ``appropriateness`` stays "unlabelled".

The content probe here is OBSERVATIONAL (p0-observational). It exists to size the
problem before P1 changes any fetching or parsing code; the production classifier
arrives in P1 and is reported separately.
"""

from __future__ import annotations

import collections
import json
import re
from pathlib import Path

from ..embedded import looks_js_rendered, is_template_shell

PROBE_VERSION = "p0-observational"

STAGES = ("identity", "access", "discovery", "content_quality", "parse",
          "extraction", "event_match", "evidence_conflict", "as_of", "market_rule")

REQUIRED = ("distribution_amount", "currency", "ex_date", "record_date", "pay_date")

_ACCESS_OUTCOMES = {"ACCESS_DENIED", "ROBOTS_DISALLOWED", "HTTP_ERROR", "TIMEOUT"}
_CONFLICT_REASONS = {"CONFLICTING_EVIDENCE", "GENUINE_VALUE_CONFLICT",
                     "UNIT_MISMATCH_UNRESOLVED", "SCOPE_DIFFERENCE_UNRESOLVED"}
_ASOF_REASONS = {"FUTURE_EVIDENCE_EXCLUDED", "AVAILABILITY_UNPROVEN"}
_IDENTITY_REASONS = {"SECURITY_AMBIGUOUS", "SECURITY_UNRESOLVED", "SECURITY_CLASS_MISMATCH"}

_ERROR_PAGE_RX = re.compile(
    r"<title[^>]*>\s*(?:4\d\d|5\d\d|error|not found|access denied|forbidden|"
    r"page not found|just a moment|attention required)", re.I)
_PDF_MAGIC = b"%PDF-"


def probe_document(doc: dict) -> dict:
    """Observational content/parse signals straight from the immutable bytes."""
    out = {"doc_id": doc.get("doc_id"), "url": doc.get("url"),
           "http_status": doc.get("http_status"), "ok": bool(doc.get("ok")),
           "signals": []}
    sp = doc.get("snapshot_path") or ""
    p = Path(sp)
    if not p.exists():
        out["signals"].append("snapshot_missing")
        return out
    raw = p.read_bytes()
    out["bytes"] = len(raw)
    if raw[:5] == _PDF_MAGIC:
        out["signals"].append("pdf_bytes")
        if not (doc.get("text") or "").strip():
            out["signals"].append("pdf_no_text_extracted")
    if raw[:2] == b"\x1f\x8b":
        out["signals"].append("gzip_magic_not_decompressed")
    if raw[:2] in (b"\x78\x9c", b"\x78\x01", b"\x78\xda"):
        out["signals"].append("zlib_magic_not_decompressed")
    text = doc.get("text") or ""
    out["text_chars"] = len(text)
    if raw and not text.strip():
        out["signals"].append("bytes_but_empty_text")
    if text:
        bad = text.count("\ufffd")
        out["replacement_chars"] = bad
        if bad / max(len(text), 1) > 0.02:
            out["signals"].append("high_decode_replacement_ratio")
    head = raw[:4096].decode("utf-8", "replace")
    if _ERROR_PAGE_RX.search(head):
        out["signals"].append("html_error_page")
    try:
        whole = raw.decode("utf-8", "replace")
    except Exception:
        whole = ""
    if whole and is_template_shell(whole):
        out["signals"].append("template_shell")
    elif whole and looks_js_rendered(whole):
        out["signals"].append("js_shell")
    if len(raw) > 0 and len(text.strip()) < 200 and not out["signals"]:
        out["signals"].append("very_short_text")
    return out


def _add(bucket: dict, stage: str, why: str, evidence: dict) -> None:
    bucket.setdefault(stage, []).append({"why": why, **evidence})


_REASON_STAGE = {
    "SECURITY_AMBIGUOUS": "identity", "SECURITY_UNRESOLVED": "identity",
    "SECURITY_CLASS_MISMATCH": "identity",
    "SOURCE_UNAVAILABLE": "access",
    "NO_EVIDENCE_FOUND": "discovery",
    "EVENT_IDENTITY_UNMATCHED": "event_match",
    "FIELD_MISSING": "extraction",
    "CONFLICTING_EVIDENCE": "evidence_conflict",
    "GENUINE_VALUE_CONFLICT": "evidence_conflict",
    "UNIT_MISMATCH_UNRESOLVED": "evidence_conflict",
    "SCOPE_DIFFERENCE_UNRESOLVED": "evidence_conflict",
    "FUTURE_EVIDENCE_EXCLUDED": "as_of", "AVAILABILITY_UNPROVEN": "as_of",
    "CURRENCY_MISMATCH": "market_rule", "EVENT_TYPE_CONFLICT": "market_rule",
    "UNRECOGNISED_EVENT_SHAPE": "market_rule",
    "EX_DATE_UNRESOLVED": "event_match", "DATE_ROLE_AMBIGUOUS": "event_match",
    "EVIDENCE_SUPERSEDED": "evidence_conflict",
}


def _implicated_stages(payload, reasons, fields, missing, matched_any,
                       wrong_event, corrob_only, probes) -> set:
    """Which stages the verdict actually depends on, as opposed to merely observed."""
    imp = {_REASON_STAGE[r] for r in reasons if r in _REASON_STAGE}
    if missing and (wrong_event or not matched_any or corrob_only):
        imp.add("discovery")
    if missing and matched_any:
        imp.add("extraction")
    if "CONFLICT" in fields.values():
        imp.add("evidence_conflict")
    readable = [p for p in probes if p.get("text_chars", 0) >= 200
                and not (set(p["signals"]) & {"js_shell", "template_shell", "html_error_page"})]
    if not readable and probes:
        imp.add("content_quality")
    if not probes:
        imp.add("access")
    return imp


def classify(payload: dict, probes: list[dict]) -> dict:
    dg = payload.get("diagnostics") or {}
    reasons = set(payload.get("reason_codes") or [])
    fields = {f["field_name"]: f["status"] for f in payload.get("fields") or []}
    missing = [f for f in REQUIRED if fields.get(f) == "MISSING"]
    attempts = payload.get("attempts") or []
    outcomes = collections.Counter(a["outcome"] for a in attempts)
    sec = payload.get("security") or {}
    b: dict = {}

    # ---- identity -------------------------------------------------------
    if not sec.get("resolved"):
        _add(b, "identity", "ticker did not resolve to a CIK",
             {"resolution_note": sec.get("resolution_note", "")})
    if reasons & _IDENTITY_REASONS:
        _add(b, "identity", "security identity reason raised",
             {"reasons": sorted(reasons & _IDENTITY_REASONS)})
    if dg.get("security_class_flags"):
        _add(b, "identity", "share-class flag raised",
             {"flags": dg["security_class_flags"]})

    # ---- access (live failures only) ------------------------------------
    live_access = [a for a in attempts if a["outcome"] in _ACCESS_OUTCOMES]
    if live_access:
        _add(b, "access", "request denied, blocked or failed",
             {"attempts": [{"seq": a["seq"], "url": a["url"], "outcome": a["outcome"],
                            "http_status": a.get("http_status")} for a in live_access]})

    # ---- content quality / parse (from the bytes) -----------------------
    cq = [p for p in probes if set(p["signals"]) &
          {"js_shell", "template_shell", "html_error_page", "very_short_text"}]
    if cq:
        _add(b, "content_quality", "fetched page is a shell, error page or near-empty",
             {"docs": [{"doc_id": p["doc_id"], "url": p["url"], "signals": p["signals"]}
                       for p in cq]})
    pz = [p for p in probes if set(p["signals"]) &
          {"gzip_magic_not_decompressed", "zlib_magic_not_decompressed",
           "high_decode_replacement_ratio", "bytes_but_empty_text",
           "pdf_no_text_extracted"}]
    if pz:
        _add(b, "parse", "bytes present but decoding or format handling lost content",
             {"docs": [{"doc_id": p["doc_id"], "url": p["url"], "signals": p["signals"]}
                       for p in pz]})

    # ---- extraction vs discovery ----------------------------------------
    # An amount from XBRL or a periodic footnote is period-scoped: it never
    # establishes that THIS declaration was read. Counting it as an event match
    # would relabel a discovery failure as an extraction failure.
    from ..verify import _CORROB_ONLY_EXTRACTORS
    event_evidence = [e for e in payload.get("evidence") or []
                      if e.get("extractor") not in _CORROB_ONLY_EXTRACTORS]
    matched_any = bool(event_evidence)
    wrong_event = bool(dg.get("wrong_event_docs") or dg.get("unmatched_docs"))
    content_gap = bool(dg.get("content_no_extraction"))
    corrob_only = bool(dg.get("corroboration_only_docs"))

    if content_gap:
        _add(b, "extraction", "document carries distribution content but no field was extracted",
             {"docs": dg["content_no_extraction"]})
    if missing and matched_any:
        _add(b, "extraction", "an event-anchored document was read yet required fields are missing",
             {"missing": missing})
    if missing and (wrong_event or not matched_any):
        kind = ("only other-event documents were retrieved" if wrong_event
                else "no document describing this event was retrieved")
        _add(b, "discovery", kind,
             {"missing": missing,
              "wrong_event_docs": dg.get("wrong_event_docs", []),
              "amount_only_channel": corrob_only})
    if corrob_only and missing:
        _add(b, "discovery", "only an amount-only channel answered; the declaration itself was never read",
             {"corroboration_only_docs": dg["corroboration_only_docs"], "missing": missing})

    # ---- event matching --------------------------------------------------
    if "EVENT_IDENTITY_UNMATCHED" in reasons or wrong_event:
        _add(b, "event_match", "date anchoring rejected the retrieved documents",
             {"unmatched_docs": dg.get("unmatched_docs", []),
              "wrong_event_docs": dg.get("wrong_event_docs", [])})
    if dg.get("date_role_problems"):
        _add(b, "event_match", "date role could not be assigned unambiguously",
             {"problems": dg["date_role_problems"]})

    # ---- evidence conflict ----------------------------------------------
    if reasons & _CONFLICT_REASONS or "CONFLICT" in fields.values():
        _add(b, "evidence_conflict", "evidenced values disagree",
             {"reasons": sorted(reasons & _CONFLICT_REASONS),
              "conflict_fields": [k for k, v in fields.items() if v == "CONFLICT"],
              "resolutions": dg.get("resolutions", [])})

    # ---- as-of -----------------------------------------------------------
    if reasons & _ASOF_REASONS or dg.get("excluded_future_docs") or dg.get("availability_unproven_docs"):
        _add(b, "as_of", "publication time or historical availability could not be established",
             {"excluded_future_docs": dg.get("excluded_future_docs", []),
              "availability_unproven_docs": dg.get("availability_unproven_docs", [])})

    # ---- market rules / event composition -------------------------------
    derived_currency = [e for e in payload.get("evidence") or []
                        if e["field_name"] == "currency" and e["method"] == "DERIVATION"]
    if derived_currency:
        _add(b, "market_rule", "currency came from a bare-symbol US default, not a stated currency",
             {"evidence_ids": [e["evidence_id"] for e in derived_currency]})
    if "CURRENCY_MISMATCH" in reasons:
        _add(b, "market_rule", "currency disagreed with the claim", {"reasons": ["CURRENCY_MISMATCH"]})
    if "EVENT_TYPE_CONFLICT" in reasons or dg.get("event_shapes"):
        _add(b, "market_rule", "event composition outside the supported US cash-dividend shape",
             {"event_flags": dg.get("event_flags", []), "event_shapes": dg.get("event_shapes", []),
              "note": "refusal is the designed behaviour; not a defect by itself"})

    ordered = [s for s in STAGES if s in b]
    status = payload.get("status")
    implicated = _implicated_stages(payload, reasons, fields, missing,
                                    matched_any, wrong_event, corrob_only, probes)
    # The primary cause must have actually produced the verdict. A template-shell
    # homepage that the run walked past is a real observation, but it did not block
    # a case that was refused for event composition, so it stays secondary.
    blocking = [s for s in STAGES if s in b and s in implicated]
    primary = blocking[0] if status != "VERIFIED" and blocking else None
    secondary = [s for s in ordered if s != primary]

    corpus_gap = [{"seq": a["seq"], "url": a["url"]} for a in attempts
                  if a["outcome"] == "NO_SNAPSHOT"]
    return {
        "case_id": payload["case_id"],
        "ticker": payload.get("security", {}).get("ticker"),
        "route": payload.get("route_version"),
        "status": status,
        "reason_codes": payload.get("reason_codes", []),
        "missing_fields": missing,
        "primary_cause": primary,
        "secondary_causes": secondary,
        "causes": b,
        "attempts": len(attempts),
        "attempt_outcomes": dict(outcomes),
        "replay_corpus_gaps": corpus_gap,
        "replay_corpus_gap_note": ("NO_SNAPSHOT means this experiment never warmed that URL; "
                                   "it is not evidence about the live site") if corpus_gap else "",
        "appropriateness": "unlabelled",
        "appropriateness_note": "no human sign-off exists for real cases; a block cannot be "
                                "called correct or incorrect from code alone",
        "probe_version": PROBE_VERSION,
    }


def real_case_ids(root: Path) -> list[str]:
    cases = json.loads((root / "data" / "cases" / "cases.json").read_text())["cases"]
    return [c["case_id"] for c in cases
            if (c.get("ground_truth") or {}).get("label_source")
            in ("machine_attestation", "pending_review")]


def build_taxonomy(root: Path, route: str = "v1-playbook") -> dict:
    rows, absent = [], []
    for cid in real_case_ids(root):
        p = root / "runs" / "measure" / f"{cid}__{route}.json"
        if not p.exists():
            absent.append(cid)
            continue
        payload = json.loads(p.read_text())
        probes = [probe_document(d) for d in payload.get("documents") or [] if d.get("ok")]
        rows.append(classify(payload, probes))
    prim = collections.Counter(r["primary_cause"] or "none_verified" for r in rows)
    any_stage = collections.Counter(s for r in rows for s in r["causes"])
    sig = collections.Counter()
    for r in rows:
        for stage in r["causes"].values():
            for item in stage:
                for d in item.get("docs", []) or []:
                    sig.update(d.get("signals", []))
    return {
        "probe_version": PROBE_VERSION,
        "route": route,
        "real_case_count": len(rows),
        "missing_measure_files": absent,
        "primary_cause_counts": dict(prim),
        "cases_touching_stage": dict(any_stage),
        "content_signal_counts": dict(sig),
        "cases": rows,
        "interpretation_limits": [
            "counts describe where the pipeline stopped, not how often it was wrong",
            "no human labels exist, so precision/recall cannot be computed here",
            "the 23 real cases were all exposed to rule tuning; they are regression, not holdout",
        ],
    }


def render_taxonomy(tax: dict) -> str:
    lines = ["# P0 failure taxonomy - real cases", "",
             f"Route `{tax['route']}` - {tax['real_case_count']} real cases - probe `{tax['probe_version']}`.", "",
            "A BLOCKED verdict is not automatically a defect. Without human sign-off the",
            "appropriateness of every block stays unlabelled.", "",
            "## Primary cause", "", "| Primary cause | Cases |", "|---|---|"]
    for k, v in sorted(tax["primary_cause_counts"].items(), key=lambda x: -x[1]):
        lines.append(f"| {k} | {v} |")
    lines += ["", "## Cases touching each stage (primary or secondary)", "",
              "| Stage | Cases |", "|---|---|"]
    for s in STAGES:
        lines.append(f"| {s} | {tax['cases_touching_stage'].get(s, 0)} |")
    if tax["content_signal_counts"]:
        lines += ["", "## Content signals observed in the immutable snapshots", "",
                  "| Signal | Documents |", "|---|---|"]
        for k, v in sorted(tax["content_signal_counts"].items(), key=lambda x: -x[1]):
            lines.append(f"| {k} | {v} |")
    lines += ["", "## Per case", "", "| Case | Status | Primary | Secondary | Missing fields |",
              "|---|---|---|---|---|"]
    for r in tax["cases"]:
        lines.append(f"| {r['case_id']} | {r['status']} | {r['primary_cause'] or '-'} | "
                     f"{', '.join(r['secondary_causes']) or '-'} | "
                     f"{', '.join(r['missing_fields']) or '-'} |")
    lines += ["", "## Limits", ""]
    lines += [f"- {x}" for x in tax["interpretation_limits"]]
    return "\n".join(lines) + "\n"