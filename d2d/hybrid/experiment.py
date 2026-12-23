"""R0 / R1 / H1 comparison over one fixed document universe.

All variants run in REPLAY mode against the same immutable snapshots, with
learning disabled so no playbook is written. That makes any difference in verdict
attributable to the acquisition/parse layer or to the AI path, not to the network
and not to memory accumulated during the experiment.

H1 is run with the AI path ENABLED but no provider credentials, which is the true
state of this environment. It therefore measures how often the fallback would
fire and what it costs to integrate, NOT what a model would achieve. Fixture-based
control-logic tests live in tests/test_ai_shadow.py and are reported separately as
simulated. No improvement percentage is claimed for H1.
"""

from __future__ import annotations

import collections
import hashlib
import statistics
import time
from datetime import date
from pathlib import Path

from ..ai.budget import Budget, BudgetConfig
from ..ai.cache import ExtractionCache
from ..ai.client import EnvHttpClient, UnavailableClient
from ..ai.ledger import Ledger
from ..ai.optimizer import OptimizationAgent
from ..ai.shadow import run_shadow
from ..cases import case_to_claim
from ..contract import REQUIRED_FIELDS
from ..coordinator import REVIEW_REQUIRED, coordinate
from ..evaluate import make_router
from ..model import to_json
from ..router import CANDIDATE

VARIANTS = ("R0", "R1", "H1")


def _covered(payload: dict) -> bool:
    have = {e["field_name"] for e in payload["evidence"]}
    return all(f in have for f in REQUIRED_FIELDS)


def _pct(xs, q):
    if not xs:
        return None
    s = sorted(xs)
    k = max(0, min(len(s) - 1, int(round(q * (len(s) - 1)))))
    return s[k]


def run_variant(root: Path, cases: list[dict], variant: str, out_dir: Path,
                *, ai_enabled: bool = False, store_parsed: bool = False,
                live_model: bool = False, model_client=None) -> dict:
    router = make_router(root, "replay")
    if variant in ("R1", "H1"):
        router.enable_p1()
    out_dir.mkdir(parents=True, exist_ok=True)
    if store_parsed:
        router.f.parsed_cache_dir = out_dir.parent / "parsed"
    rows = []
    ai_records = []
    optimizer = OptimizationAgent() if ai_enabled else None
    parse_seen: dict[str, dict] = {}
    for c in cases:
        started = time.monotonic()
        ledger = Ledger()
        claim = case_to_claim(c)
        router.f.parse_records = []
        router.f.parse_elapsed_ms = 0.0
        res = router.run(claim, CANDIDATE, learn=False)
        payload = res.to_dict()
        row = {
            "case_id": c["case_id"], "ticker": c["ticker"], "variant": variant,
            "split": c.get("split"), "category": c.get("category"),
            "label_source": (c.get("ground_truth") or {}).get("label_source"),
            "status": payload["status"], "reasons": payload["reason_codes"],
            "covered": _covered(payload),
            "attempts": len(payload["attempts"]),
            "retrieval_attempts": sum(1 for a in payload["attempts"]
                                      if a["outcome"] not in ("SKIPPED_COOLDOWN", "SKIPPED_DEAD_END",
                                                              "SKIPPED_SUFFICIENT",
                                                              "MEMORY_CHECK")),
            "urls": sorted({a["url"] for a in payload["attempts"] if a["url"]}),
            "content_quality": dict(collections.Counter(
                d.get("content_quality") or "unassessed" for d in payload["documents"])),
            "elapsed_ms": payload["elapsed_ms"],
            "fields": {f["field_name"]: f["status"] for f in payload["fields"]},
            "evidence_count": len(payload["evidence"]),
        }
        if ai_enabled:
            client = model_client or (EnvHttpClient.from_env() if live_model else UnavailableClient("offline_mode"))
            budget = Budget(BudgetConfig())
            cache = ExtractionCache(out_dir / "ai_cache")
            ai_started = time.monotonic()
            ambiguity_ids = {item["doc_id"] for item in res.diagnostics.get("competing_dividend_candidates", [])}
            # Stable 10% sample of real ordinary cases, independent of amount.
            event_key = c.get("base_case_id") or claim.case_id
            sample_bucket = int.from_bytes(hashlib.sha256(event_key.encode()).digest()[:8], "big") % 10
            audit_sample = payload["status"] == "VERIFIED" and c.get("category") == "normal" and sample_bucket == 0
            shadow = run_shadow(claim, res.security, res.documents,
                                rule_extractions(res),
                                usage_task="hybrid-eval", usage_task_id=f"{out_dir.parent.name}/{variant}/{claim.case_id}",
                                production_status=payload["status"],
                                client=client, budget=budget, cache=cache,
                                ledger=ledger, enabled=True, priority_ids=ambiguity_ids, audit_sample=audit_sample)
            ai_records.append({"case_id": c["case_id"], **shadow})
            optimizer.observe(c, shadow)
            row["ai_trigger"] = bool(shadow["gap"].get("trigger"))
            row["ai_shadow_status"] = shadow["shadow_status"]
            row["ai_status_changed"] = shadow["status_changed"]
            row["ai_skips"] = shadow["skipped_reasons"]
            row["ai_elapsed_ms"] = round((time.monotonic() - ai_started) * 1000, 3)
            current = coordinate(out_dir / "escalations.sqlite", claim, payload, shadow)
            row["status"] = current["status"]
            row["escalation_ids"] = current["escalation_ids"]
            payload["coordination"] = current
            if current["status"] == REVIEW_REQUIRED:
                payload["status"] = REVIEW_REQUIRED
                payload.update(reason_codes=["RULE_AGENT_DISAGREEMENT"], fields=[], evidence=[],
                               downstream_impact=None)
                row["reasons"] = payload["reason_codes"]
                row["fields"] = {}
        ledger.network(0, sum(1 for a in payload["attempts"] if a["from_cache"]))
        ledger.browser(0)
        ledger.ocr(0)
        row["cost"] = ledger.totals()
        row["rule_elapsed_ms"] = payload["elapsed_ms"]
        row["parse_elapsed_ms"] = round(router.f.parse_elapsed_ms, 3)
        row["end_to_end_ms"] = round((time.monotonic() - started) * 1000, 3)
        rows.append(row)
        for rec in router.f.parse_records:
            parse_seen.setdefault(rec["cache_key"], rec)
        (out_dir / f"{c['case_id']}.json").write_text(to_json(payload))
    if store_parsed and parse_seen:
        # Metadata only: the derived TEXT is not duplicated here. Full parse
        # artefacts are content-addressed by d2d.content.parse.store_parse.
        pd = out_dir / "parsed_manifest.json"
        pd.write_text(to_json({"parser_records": len(parse_seen),
                               "contains_text": False,
                               "records": list(parse_seen.values())}))
    summary = summarise(rows, variant)
    summary["parse_cache"] = {"hits": router.f.parse_cache_hits, "misses": router.f.parse_cache_misses}
    (out_dir / "rows.json").write_text(to_json(rows))
    (out_dir / "summary.json").write_text(to_json(summary))
    if ai_records:
        (out_dir / "ai_shadow.json").write_text(to_json(ai_records))
        summary["ai"] = summarise_ai(ai_records)
        (out_dir / "summary.json").write_text(to_json(summary))
        (out_dir / "optimization_report.json").write_text(to_json(optimizer.report()))
    return {"summary": summary, "rows": rows, "ai": ai_records}


def rule_extractions(res):
    """Rebuild (doc, raws) pairs from the evidence the rule path already produced.

    Shadow only needs to know which fields are already covered; rebuilding from
    evidence keeps it from re-running extraction and keeps the comparison honest.
    """
    from ..extract import RawExtraction
    by_doc = {d.doc_id: d for d in res.documents}
    grouped: dict[str, list] = {}
    for e in res.evidence:
        d = by_doc.get(e.doc_id)
        if d is None:
            continue
        value = date.fromisoformat(e.value) if e.field_name.endswith("_date") and isinstance(e.value, str) else e.value
        grouped.setdefault(e.doc_id, []).append(
            RawExtraction(e.field_name, value, e.raw_value, e.quote,
                          tuple(e.span) if e.span else (0, 0), e.extractor,
                          e.period_scope))
    return [(by_doc[k], v) for k, v in grouped.items()]


def summarise(rows: list[dict], variant: str) -> dict:
    real = [r for r in rows if r["label_source"] in ("machine_attestation", "pending_review")]
    n = len(rows)
    rel = sum(1 for r in rows if r["status"] in ("VERIFIED", "INDICATIVE"))
    real_rel = sum(1 for r in real if r["status"] in ("VERIFIED", "INDICATIVE"))
    return {
        "variant": variant,
        "cases": n,
        "release_rate_pct": round(100 * rel / n, 2) if n else None,
        "coverage_pct": round(100 * sum(1 for r in rows if r["covered"]) / n, 2) if n else None,
        "real_cases": len(real),
        "real_release_rate_pct": round(100 * real_rel / len(real), 2) if real else None,
        "real_coverage_pct": round(100 * sum(1 for r in real if r["covered"]) / len(real), 2) if real else None,
        "attempts_mean": round(statistics.mean(r["attempts"] for r in rows), 2) if n else None,
        "attempts_total": sum(r["attempts"] for r in rows),
        "retrieval_attempts_mean": round(statistics.mean(r["retrieval_attempts"] for r in rows), 2) if n else None,
        "retrieval_attempts_total": sum(r["retrieval_attempts"] for r in rows),
        "replay_cpu_ms_median": _pct([r["elapsed_ms"] for r in rows], 0.5),
        "replay_cpu_ms_p95": _pct([r["elapsed_ms"] for r in rows], 0.95),
        "end_to_end_ms_median": _pct([r["end_to_end_ms"] for r in rows], 0.5),
        "end_to_end_ms_p95": _pct([r["end_to_end_ms"] for r in rows], 0.95),
        "parse_ms_median": _pct([r["parse_elapsed_ms"] for r in rows], 0.5),
        "ai_ms_median": _pct([r["ai_elapsed_ms"] for r in rows if "ai_elapsed_ms" in r], 0.5),
        "timing_scope": "end_to_end includes rule, AI, cache and verification; excludes result serialization",
        "status_counts": dict(collections.Counter(r["status"] for r in rows)),
        "metric_caveat": "release rate is NOT accuracy; no human labels exist for real cases",
        "network": "document retrieval is replay; see AI summary for model requests",
        "learning": "disabled; no playbook was written",
    }


def summarise_ai(records: list[dict]) -> dict:
    triggered = [r for r in records if r["gap"].get("trigger")]
    skips = collections.Counter(s for r in records for s in r["skipped_reasons"])
    reasons = collections.Counter(x for r in triggered for x in r["gap"]["reasons"])
    calls = sum(r.get("budget", {}).get("calls", 0) for r in records if r.get("simulated") is False)
    return {
        "cases_considered": len(records),
        "cases_where_fallback_would_fire": len(triggered),
        "trigger_reasons": dict(reasons),
        "skip_reasons": dict(skips),
        "real_model_calls": calls,
        "real_model_available": any(r.get("model_id") not in ("none", None)
                                    and not r.get("simulated") for r in records),
        "simulated": None,
        "verdict_changes": sum(1 for r in records if r["status_changed"]),
        "capability_status": "real model calls recorded; quality requires labels" if calls else "no real model calls made",
        "model_ids": sorted({r.get("model_id", "none") for r in records}),
        "prompt_versions": sorted({r["prompt_version"] for r in records}),
        "schema_versions": sorted({r["schema_version"] for r in records}),
        "must_not_be_read_as": "a measurement of model extraction quality",
    }


def compare(results: dict[str, dict]) -> dict:
    base = {r["case_id"]: r for r in results["R0"]["rows"]}
    diffs = {}
    for variant in ("R1", "H1"):
        if variant not in results:
            continue
        rows = {r["case_id"]: r for r in results[variant]["rows"]}
        changed = []
        behaviour = []
        for cid, r in rows.items():
            b = base.get(cid)
            if not b:
                continue
            if r["status"] != b["status"] or r["covered"] != b["covered"]:
                changed.append({"case_id": cid, "from": b["status"], "to": r["status"],
                                "covered_from": b["covered"], "covered_to": r["covered"],
                                "attempts_from": b["attempts"], "attempts_to": r["attempts"],
                                "label_source": r["label_source"]})
            added = sorted(set(r["urls"]) - set(b["urls"]))
            removed = sorted(set(b["urls"]) - set(r["urls"]))
            if added or removed or r["retrieval_attempts"] != b["retrieval_attempts"]:
                behaviour.append({"case_id": cid, "urls_added": added, "urls_removed": removed,
                                  "retrieval_attempts_from": b["retrieval_attempts"],
                                  "retrieval_attempts_to": r["retrieval_attempts"],
                                  "status_unchanged": r["status"] == b["status"]})
        diffs[variant] = {
            "changed_cases": changed,
            "behaviour_changed_cases": behaviour,
            "improved": [c for c in changed
                         if c["from"] == "BLOCKED" and c["to"] in ("VERIFIED", "INDICATIVE")],
            "regressed": [c for c in changed
                          if c["from"] in ("VERIFIED", "INDICATIVE") and c["to"] == "BLOCKED"],
        }
    return {"variants": {k: v["summary"] for k, v in results.items()}, "diffs": diffs}


def live_probe(root: Path, urls: list[str], out_dir: Path) -> dict:
    """A bounded LIVE capability probe, isolated from the frozen corpus.

    Snapshots are written under runs/hybrid/<run_id>/live/, never into
    data/snapshots, so the replay corpus and every frozen result stay identical.
    robots.txt, rate limiting and the circuit breaker are enforced by the same
    Fetcher the pipeline uses; there is no bypass path here.
    """
    from ..extract import extract_from_document
    from ..net import Fetcher, Recorder
    from ..model import SourceType

    out_dir.mkdir(parents=True, exist_ok=True)
    cache = out_dir / "snapshots"
    rows = []
    for variant in ("R0", "R1"):
        f = Fetcher(cache, Recorder(variant), mode="live",
                    content_parse=(variant == "R1"))
        for url in urls:
            doc = f.fetch(url, source_type=SourceType.ISSUER, step="live_probe")
            ex = extract_from_document(doc, None) if doc.ok else []
            rows.append({
                "variant": variant, "url": url, "ok": doc.ok,
                "http_status": doc.http_status, "error": doc.error,
                "bytes": len(doc.text), "content_quality": doc.content_quality,
                "parser_version": doc.parser_version,
                "encoding": doc.encoding, "pages": len(doc.page_spans),
                "fields_extracted": sorted({e.field_name for e in ex}),
                "sample_quote": (ex[0].quote[:200] if ex else ""),
            })
    return {"network": True, "isolation": "snapshots written under the run directory only",
            "requests_per_variant": len(urls), "rows": rows}


def render_comparison(cmp: dict) -> str:
    lines = ["# R0 / R1 / H1 comparison", "",
             "Same replay corpus, same frozen playbooks, learning disabled.", "",
             "| Variant | Cases | Release % | Coverage % | Real release % | Attempts mean | Rule median ms | Rule P95 ms | End to end median ms | End to end P95 ms |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for k, s in cmp["variants"].items():
        lines.append(f"| {k} | {s['cases']} | {s['release_rate_pct']} | {s['coverage_pct']} | "
                     f"{s['real_release_rate_pct']} | {s['attempts_mean']} | "
                     f"{s['replay_cpu_ms_median']} | {s['replay_cpu_ms_p95']} | "
                     f"{s.get('end_to_end_ms_median')} | {s.get('end_to_end_ms_p95')} |")
    lines += ["", "Release rate is not accuracy. No human labels exist for the real cases.", ""]
    for variant, d in cmp["diffs"].items():
        lines += [f"## {variant} vs R0", "",
                  f"- verdict or coverage changed: {len(d['changed_cases'])}",
                  f"- BLOCKED -> released: {len(d['improved'])}",
                  f"- released -> BLOCKED: {len(d['regressed'])}",
                  f"- retrieval behaviour changed (URLs or attempt count): "
                  f"{len(d['behaviour_changed_cases'])}", ""]
        if d["behaviour_changed_cases"]:
            lines += ["| Case | Attempts | URLs added | URLs removed | Status unchanged |",
                      "|---|---|---|---|---|"]
            for c in d["behaviour_changed_cases"][:40]:
                lines.append(f"| {c['case_id']} | {c['retrieval_attempts_from']} -> "
                             f"{c['retrieval_attempts_to']} | {len(c['urls_added'])} | "
                             f"{len(c['urls_removed'])} | {c['status_unchanged']} |")
            lines.append("")
        if d["changed_cases"]:
            lines += ["| Case | From | To | Covered | Attempts | Label |", "|---|---|---|---|---|---|"]
            for c in d["changed_cases"]:
                lines.append(f"| {c['case_id']} | {c['from']} | {c['to']} | "
                             f"{c['covered_from']} -> {c['covered_to']} | "
                             f"{c['attempts_from']} -> {c['attempts_to']} | {c['label_source']} |")
            lines.append("")
    for k, s in cmp["variants"].items():
        if "ai" in s:
            a = s["ai"]
            lines += [f"## {k} AI path", "",
                      f"- cases where the fallback would fire: {a['cases_where_fallback_would_fire']}"
                      f" / {a['cases_considered']}",
                      f"- real model calls: {a['real_model_calls']}",
                      f"- capability status: {a['capability_status']}",
                      f"- trigger reasons: {a['trigger_reasons']}",
                      f"- skip reasons: {a['skip_reasons']}", "",
                      "This is integration evidence, not a measurement of model quality.", ""]
    return "\n".join(lines) + "\n"
