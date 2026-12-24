"""P0: field-level and event-level human review packets for the real cases.

The machine may assemble the material; it may never sign it. Every verdict column
is emitted EMPTY and no ``human_reviewed`` flag is written anywhere in this module.

Each row carries enough to be checked without re-running anything: the claimed
value, the value the pipeline produced, the verbatim quote, its character span,
the document URL, the immutable snapshot path and the publication date.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .taxonomy import real_case_ids

FIELD_COLUMNS = [
    "case_id", "ticker", "route", "field_name", "critical",
    "claimed_value", "pipeline_value", "field_status",
    "evidence_id", "extractor", "evidence_method", "quote", "span_start", "span_end",
    "doc_url", "doc_id", "snapshot_path", "published_at", "period_scope",
    "is_synthetic", "origin_class",
    # --- human columns: always empty on export ---
    "human_verdict", "human_note", "reviewer", "signed_at",
]

EVENT_COLUMNS = [
    "case_id", "ticker", "route", "pipeline_status", "reason_codes",
    "claim_record_date", "claim_pay_date", "claim_ex_date",
    "doc_id", "doc_url", "doc_form", "doc_published_at",
    "event_relation", "fields_from_this_doc", "quote_sample",
    "human_event_match", "human_note", "reviewer", "signed_at",
]


def _fmt(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return ";".join(str(x) for x in v)
    return str(v)


def build_packets(root: Path, route: str = "v1-playbook") -> dict:
    field_rows: list[dict] = []
    event_rows: list[dict] = []
    dossier: list[str] = ["# P0 human review dossier - real cases", "",
                          "Nothing in this file is a human judgement. Every verdict cell is blank.",
                          "Sign-off must be entered by a person; the machine must not fill it.", ""]
    cases = {c["case_id"]: c for c in
             json.loads((root / "data" / "cases" / "cases.json").read_text())["cases"]}
    missing = []
    for cid in real_case_ids(root):
        p = root / "runs" / "measure" / f"{cid}__{route}.json"
        if not p.exists():
            missing.append(cid)
            continue
        r = json.loads(p.read_text())
        case = cases.get(cid, {})
        claim_fields = r.get("claim_fields") or {}
        ev_by_field: dict[str, list[dict]] = {}
        for e in r.get("evidence") or []:
            ev_by_field.setdefault(e["field_name"], []).append(e)
        docs = {d["doc_id"]: d for d in r.get("documents") or []}

        dossier += [f"## {cid}", "",
                    f"- pipeline status: **{r['status']}** ({', '.join(r.get('reason_codes') or [])})",
                    f"- claim source: {case.get('source_url', '')}",
                    f"- label source: {(case.get('ground_truth') or {}).get('label_source', '')}", ""]

        for f in r.get("fields") or []:
            fn = f["field_name"]
            evs = ev_by_field.get(fn) or [None]
            for e in evs:
                d = docs.get(e["doc_id"], {}) if e else {}
                span = (e or {}).get("span") or [None, None]
                field_rows.append({
                    "case_id": cid, "ticker": r.get("security", {}).get("ticker", ""),
                    "route": route, "field_name": fn, "critical": f.get("critical"),
                    "claimed_value": _fmt(claim_fields.get(fn)),
                    "pipeline_value": _fmt(f.get("found")),
                    "field_status": f.get("status"),
                    "evidence_id": (e or {}).get("evidence_id", ""),
                    "extractor": (e or {}).get("extractor", ""),
                    "evidence_method": (e or {}).get("method", ""),
                    "quote": (e or {}).get("quote", ""),
                    "span_start": span[0], "span_end": span[1],
                    "doc_url": d.get("url", ""), "doc_id": (e or {}).get("doc_id", ""),
                    "snapshot_path": d.get("snapshot_path", ""),
                    "published_at": _fmt(d.get("published_at")),
                    "period_scope": (e or {}).get("period_scope", ""),
                    "is_synthetic": (e or {}).get("is_synthetic", ""),
                    "origin_class": (e or {}).get("origin_class", ""),
                    "human_verdict": "", "human_note": "", "reviewer": "", "signed_at": "",
                })
            if evs == [None]:
                dossier.append(f"- `{fn}`: claim {_fmt(claim_fields.get(fn))} -> "
                               f"**{f.get('status')}**, no evidence located")
            else:
                for e in evs:
                    d = docs.get(e["doc_id"], {})
                    dossier += [f"- `{fn}`: claim {_fmt(claim_fields.get(fn))} -> "
                                f"**{f.get('status')}** value {_fmt(f.get('found'))}",
                                f"  - quote: \"{(e.get('quote') or '')[:400]}\"",
                                f"  - span {e.get('span')} in {d.get('url', '')}",
                                f"  - snapshot `{d.get('snapshot_path', '')}`"]
        dossier.append("")

        dg = r.get("diagnostics") or {}
        wrong = {x.get("doc_id") if isinstance(x, dict) else x
                 for x in (dg.get("wrong_event_docs") or [])}
        unmatched = {x.get("doc_id") if isinstance(x, dict) else x
                     for x in (dg.get("unmatched_docs") or [])}
        produced: dict[str, list[str]] = {}
        for e in r.get("evidence") or []:
            produced.setdefault(e["doc_id"], []).append(e["field_name"])
        for d in r.get("documents") or []:
            if not d.get("ok"):
                continue
            rel = ("rejected_other_event" if d["doc_id"] in wrong else
                   "unmatched" if d["doc_id"] in unmatched else
                   "contributed_evidence" if d["doc_id"] in produced else "no_field_extracted")
            sample = next((e.get("quote", "") for e in r.get("evidence") or []
                           if e["doc_id"] == d["doc_id"]), "")
            event_rows.append({
                "case_id": cid, "ticker": r.get("security", {}).get("ticker", ""),
                "route": route, "pipeline_status": r["status"],
                "reason_codes": _fmt(r.get("reason_codes")),
                "claim_record_date": _fmt(claim_fields.get("record_date")),
                "claim_pay_date": _fmt(claim_fields.get("pay_date")),
                "claim_ex_date": _fmt(claim_fields.get("ex_date")),
                "doc_id": d["doc_id"], "doc_url": d.get("url", ""),
                "doc_form": d.get("form", ""), "doc_published_at": _fmt(d.get("published_at")),
                "event_relation": rel, "fields_from_this_doc": _fmt(produced.get(d["doc_id"], [])),
                "quote_sample": (sample or "")[:300],
                "human_event_match": "", "human_note": "", "reviewer": "", "signed_at": "",
            })
    return {"field_rows": field_rows, "event_rows": event_rows,
            "dossier": "\n".join(dossier) + "\n", "missing_measure_files": missing}


def write_packets(root: Path, out_dir: Path, route: str = "v1-playbook") -> dict:
    pk = build_packets(root, route)
    out_dir.mkdir(parents=True, exist_ok=True)
    fpath = out_dir / "review_fields.csv"
    epath = out_dir / "review_events.csv"
    with fpath.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELD_COLUMNS)
        w.writeheader()
        w.writerows(pk["field_rows"])
    with epath.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=EVENT_COLUMNS)
        w.writeheader()
        w.writerows(pk["event_rows"])
    (out_dir / "review_dossier.md").write_text(pk["dossier"], encoding="utf-8")
    summary = {
        "field_rows": len(pk["field_rows"]),
        "event_rows": len(pk["event_rows"]),
        "cases": len({r["case_id"] for r in pk["field_rows"]}),
        "signed_rows": 0,
        "pending_rows": len(pk["field_rows"]),
        "reviewer_type": "none yet - human sign-off outstanding",
        "machine_attestation_kept_separate": True,
        "constructed_labels_excluded": True,
        "missing_measure_files": pk["missing_measure_files"],
        "dispute_handling": "a second reviewer re-reads the snapshot; unresolved disagreements "
                            "stay unlabelled and are excluded from correctness denominators",
        "import_note": "cli.py review --import today accepts CASE-level sign-off only; "
                       "field-level import is not implemented and these CSVs are not auto-applied",
        "files": ["review_fields.csv", "review_events.csv", "review_dossier.md"],
    }
    (out_dir / "review_queue_summary.json").write_text(json.dumps(summary, indent=2))
    return summary