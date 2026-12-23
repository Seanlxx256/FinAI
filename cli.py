#!/usr/bin/env python3
"""Command line entry point for the Document-to-Data US-DIST reproduction.

    python3 cli.py cases   --as-of 2026-11-28
    python3 cli.py warm
    python3 cli.py train
    python3 cli.py eval
    python3 cli.py run     --ticker AAPL --route v1-playbook
    python3 cli.py review  --case AAPL-2026-11-12
"""

import argparse
import re
from datetime import datetime, timezone
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from d2d import cases as casemod
from d2d.evaluate import (build_latency_map, compare, make_router,
                          markdown_report, metrics, run_phase)
from d2d.model import to_json
from d2d.net import Fetcher, Recorder, USER_AGENT, now_iso
from urllib.parse import urlsplit
from d2d.playbook import PlaybookStore
from d2d.router import BASELINE, CANDIDATE, Router
from d2d.sources.issuer import load_registry
from d2d.sources.vendor import build_claim

CASES = ROOT / "data" / "cases" / "cases.json"
RUNS = ROOT / "runs"


def cmd_cases(args):
    f = Fetcher(ROOT / "data" / "snapshots", Recorder("cases"), mode=args.mode)
    payload = casemod.build(f, args.as_of, CASES)
    print(f"built {len(payload['cases'])} cases -> {CASES}")
    for row in payload["build_log"]:
        print(" ", row)
    counts = {}
    for c in payload["cases"]:
        counts[c["category"]] = counts.get(c["category"], 0) + 1
    print("categories:", counts)


def cmd_warm(args):
    cs = casemod.load(CASES)
    r = make_router(ROOT, "live")
    print(f"warming snapshots for {len(cs)} cases, both routes, learn=False")
    res = run_phase(cs, r, (BASELINE, CANDIDATE), learn=False,
                    out_dir=RUNS / "warm", tag="warm")
    print(f"warm phase done: {len(res)} runs")


def cmd_train(args):
    if args.reset:
        pbdir = ROOT / "playbooks"
        for p in pbdir.glob("*.json"):
            p.unlink()
        print("playbooks reset")
    cs = [c for c in casemod.load(CASES) if c["split"] == "dev"]
    r = make_router(ROOT, "replay")
    print(f"training playbooks on {len(cs)} dev cases (replay, learn=True)")
    run_phase(cs, r, (CANDIDATE,), learn=True, out_dir=RUNS / "train", tag="train")
    for pb in PlaybookStore(ROOT / "playbooks").all():
        print(f"  {pb.ticker}: source={pb.preferred_source} "
              f"successes={pb.successes} mean_attempts={pb.mean_attempts:.1f} "
              f"issuer_unproductive={pb.issuer_unproductive}")


def cmd_eval(args):
    cs = casemod.load(CASES)
    r = make_router(ROOT, "replay")
    print(f"measuring {len(cs)} cases in replay mode, learn=False")
    res = run_phase(cs, r, (BASELINE, CANDIDATE), learn=False,
                    out_dir=RUNS / "measure", tag="measure")
    base = [x for x in res if x["route_version"] == BASELINE]
    cand = [x for x in res if x["route_version"] == CANDIDATE]
    latency = build_latency_map(RUNS / "warm")

    def split_cmp(name):
        b = [x for x in base if x["split"] == name]
        c = [x for x in cand if x["split"] == name]
        return compare(b, c, latency, seen_hosts)

    from d2d.evaluate import _dev_domains
    seen_hosts = _dev_domains(cand)
    cmp_all = compare(base, cand, latency, seen_hosts)
    cmp_dev = split_cmp("dev")
    cmp_hold = split_cmp("holdout")
    cmp_fresh = split_cmp("fresh")
    protocol = {
        "mode": "replay (identical snapshots for both routes)",
        "warm": "live, both routes, all cases, learn=False",
        "train": "replay, candidate, dev split only, learn=True",
        "measure": "replay, both routes, all cases, learn=False",
        "cases": len(cs),
        "dev_cases": sum(1 for c in cs if c["split"] == "dev"),
        "holdout_cases": sum(1 for c in cs if c["split"] == "holdout"),
    }
    (RUNS / "comparison.json").write_text(to_json(
        {"protocol": protocol, "all": cmp_all, "dev": cmp_dev, "holdout": cmp_hold,
         "fresh": cmp_fresh}))
    abl = None
    ap = RUNS / "ablation.json"
    if ap.exists():
        abl = json.loads(ap.read_text())
    md = markdown_report(cmp_all, cmp_dev, cmp_hold, protocol, cmp_fresh, abl)
    (RUNS / "report.md").write_text(md)
    print(md)
    print(f"\nwrote {RUNS/'report.md'} and {RUNS/'comparison.json'}")


_REVIEW_COLS = ["priority", "case_id", "ticker", "split", "category",
                "system_status", "reason_codes", "current_label",
                "claim_amount", "claim_currency", "claim_ex_date",
                "claim_record_date", "claim_pay_date",
                "human_verdict", "human_note"]


def _review_export():
    """Write a sign-off queue a person can actually work through.

    Two files, because reading and filling are different jobs:
      review_dossier.md -- every claim, every cited URL and the exact quote,
                           so the judgement can be made without running code
      review_queue.csv  -- the same cases with two empty columns to fill in

    Priority is by risk, not by convenience: a VERIFIED output is the only kind
    that can be a false verification, so it goes first; a blocked real payer is
    next, because that is where over-abstention hides.
    """
    import csv
    cs = casemod.load(CASES)
    rows, dossier = [], []
    for c in cs:
        cid = c["case_id"]
        p = RUNS / "measure" / f"{cid}__{CANDIDATE}.json"
        if not p.exists():
            p = RUNS / "measure" / f"{cid}__{BASELINE}.json"
        if not p.exists():
            continue
        r = json.loads(p.read_text())
        gt = r["ground_truth"]
        if gt.get("label_source") == "human_review":
            continue
        # P1/P2 are for REAL events whose truth is independent of us. A
        # constructed case is one we built, so it can be neither a false
        # verification of a real event nor an over-abstention on one. The import
        # side already refuses to relabel constructed cases; putting them in P2
        # would make the queue contradict its own acceptance rule.
        # AMZN-NOPAYOUT is category non_payer but label_source constructed --
        # category alone is not sufficient to call a case real.
        constructed = gt.get("label_source") == "constructed"
        real = r.get("category") in ("normal", "non_payer") and not constructed
        if r["status"] == "VERIFIED":
            prio = 1 if real else 3
        elif real:
            prio = 2
        else:
            prio = 4
        cf = r["claim_fields"]
        rows.append({
            "priority": prio, "case_id": cid,
            "ticker": r["security"].get("ticker", ""),
            "split": r.get("split", ""), "category": r.get("category", ""),
            "system_status": r["status"],
            "reason_codes": ";".join(r["reason_codes"]),
            "current_label": gt.get("label_source", ""),
            "claim_amount": cf.get("distribution_amount", ""),
            "claim_currency": cf.get("currency", ""),
            "claim_ex_date": cf.get("ex_date", ""),
            "claim_record_date": cf.get("record_date", ""),
            "claim_pay_date": cf.get("pay_date", ""),
            "human_verdict": "", "human_note": ""})
        dossier.append((prio, r))

    rows.sort(key=lambda x: (x["priority"], x["case_id"]))
    dossier.sort(key=lambda x: (x[0], x[1]["case_id"]))
    RUNS.mkdir(parents=True, exist_ok=True)
    csv_p = RUNS / "review_queue.csv"
    with csv_p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=_REVIEW_COLS)
        w.writeheader()
        w.writerows(rows)

    L = ["# Human sign-off dossier", "",
         "Fill `human_verdict` (VERIFIED / INDICATIVE / BLOCKED) and `human_note`",
         "in `review_queue.csv`, then run `python3 cli.py review --import runs/review_queue.csv`.",
         "A verdict with an empty note is rejected: the note is the audit trail.",
         "",
         "Priority 1 = system VERIFIED a real event (false-verification risk).",
         "Priority 2 = real event not verified (over-abstention risk).",
         "Priority 3/4 = constructed or scenario cases.",
         "Constructed cases never appear in P1/P2: the import step refuses to",
         "relabel them, so queueing them for sign-off would be a dead end.", ""]
    for prio, r in dossier:
        L += [f"## [P{prio}] {r['case_id']}", "",
              f"- system status: **{r['status']}**  reasons: {', '.join(r['reason_codes']) or 'none'}",
              f"- current label: {r['ground_truth'].get('label_source','')}",
              f"- claim: {r['claim_fields']}", "", "| field | claimed | found | status |",
              "|---|---|---|---|"]
        for f in r["fields"]:
            L.append(f"| {f['field_name']} | {f['claimed']} | {f['found']} | {f['status']} |")
        L += ["", "Evidence:"]
        docs = {d["doc_id"]: d for d in r["documents"]}
        for e in r["evidence"]:
            d = docs.get(e["doc_id"], {})
            L += [f"- **{e['field_name']}** = {e['value']} ({e['method']}, {e['source_type']})",
                  f"  - published: {e['published_at']}",
                  f"  - url: {d.get('url','?')}",
                  f"  - quote: {e['quote'][:400]}"]
        if not r["evidence"]:
            L.append("- (no evidence records)")
        L.append("")
    md_p = RUNS / "review_dossier.md"
    md_p.write_text("\n".join(L), encoding="utf-8")
    by_p = {}
    for x in rows:
        by_p[x["priority"]] = by_p.get(x["priority"], 0) + 1
    print(f"{len(rows)} cases awaiting human sign-off")
    for k in sorted(by_p):
        print(f"  P{k}: {by_p[k]}")
    print(f"\nwrote {csv_p}\nwrote {md_p}")


def _review_import(path: Path):
    """Read a filled queue back in. Only a human verdict becomes human_review."""
    import csv
    if not path.exists():
        raise SystemExit(f"no such file: {path}")
    with path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    valid = {"VERIFIED", "INDICATIVE", "BLOCKED"}
    cs = json.loads(CASES.read_text())
    index = {c["case_id"]: c for c in cs["cases"]}
    applied, skipped = [], []
    for row in rows:
        verdict = (row.get("human_verdict") or "").strip().upper()
        if not verdict:
            continue
        cid = row.get("case_id", "")
        note = (row.get("human_note") or "").strip()
        if verdict not in valid:
            skipped.append((cid, f"verdict {verdict!r} not in {sorted(valid)}"))
            continue
        if not note:
            skipped.append((cid, "empty human_note; a sign-off needs a reason"))
            continue
        c = index.get(cid)
        if c is None:
            skipped.append((cid, "not in cases.json"))
            continue
        if c["ground_truth"].get("label_source") == "constructed":
            # Constructed expectations follow from how the case was built. A
            # human overriding one means the construction is wrong, which is a
            # different fix; do not let it silently become a human label.
            skipped.append((cid, "constructed case; fix the construction instead"))
            continue
        c["ground_truth"] = {"expected_status": verdict,
                             "label_source": "human_review",
                             "reviewed": True, "note": note}
        applied.append((cid, verdict))
    if applied:
        CASES.write_text(json.dumps(cs, indent=2, ensure_ascii=False))
    print(f"applied {len(applied)} human labels")
    for cid, v in applied:
        print(f"  {cid} -> {v}")
    if skipped:
        print(f"\nskipped {len(skipped)}:")
        for cid, why in skipped:
            print(f"  {cid}: {why}")
    if applied:
        print("\nre-run `python3 cli.py eval` to refresh the metrics")


_NUM_RX = re.compile(r"-?\d+(?:\.\d+)?")

# README §0 row label -> (metric key, denominator key or None)
_CONSISTENCY_ROWS = {
    "Real payer cases VERIFIED": ("real_payer_verified_pct", "real_payer_cases"),
    "Real complete-field coverage": ("real_payer_coverage_pct", "real_payer_cases"),
    "Retrieval attempts (mean)": ("retrieval_attempts_mean", "cases"),
    "Retrieval attempts (total)": ("retrieval_attempts_total", "cases"),
    "Modelled live latency (median)": ("modeled_live_ms_median", "cases"),
    "Replay CPU (median)": ("elapsed_ms_median", "cases"),
    "Appropriate abstention": ("appropriate_abstention_pct", "abstention_cases"),
    "Constructed conflict status accuracy": ("conflict_status_accuracy_pct",
                                             "constructed_conflict_cases"),
    "False verification rate": ("false_verification_rate_pct", "verified_outputs"),
    "False verification upper 95% (mixed)": ("false_verification_upper95_pct",
                                             "verified_outputs"),
    "False verification upper 95% (real events only)": ("false_verification_real_upper95_pct",
                                                        "verified_outputs_real"),
    "Over-abstention upper bound (real events)": ("over_abstention_real_upper_bound_pct",
                                                  "real_payer_cases"),
}


def _first_num(cell: str):
    m = _NUM_RX.search(cell.replace(",", ""))
    return float(m.group(0)) if m else None


def cmd_consistency(args):
    """Check README §0 against runs/comparison.json, cell by cell.

    A hand-maintained summary drifts from the generated report the moment
    either changes. This makes the drift a failing command rather than a
    surprise found by a reviewer three rounds later.
    """
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    try:
        sec = readme[readme.index("## 0. Current State"):readme.index("## 1. System boundary")]
    except ValueError:
        raise SystemExit("README has no §0 Current State section")
    cmp_path = RUNS / "comparison.json"
    if not cmp_path.exists():
        raise SystemExit("no runs/comparison.json; run `cli.py eval` first")
    data = json.loads(cmp_path.read_text())
    allm = data["all"]

    problems, checked = [], 0
    seen = set()
    for line in sec.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 4:
            continue
        label = cells[0].replace("**", "").strip()
        if label not in _CONSISTENCY_ROWS:
            continue
        key, dkey = _CONSISTENCY_ROWS[label]
        seen.add(label)
        for route, cell in (("baseline", cells[1]), ("candidate", cells[2])):
            got = _first_num(cell)
            want = allm[route].get(key)
            checked += 1
            if want is None:
                problems.append(f"{label} [{route}]: metric {key} missing from report")
            elif got is None or abs(got - float(want)) > 0.011:
                problems.append(f"{label} [{route}]: README {got} != report {want}")
        if dkey:
            got_d = _first_num(cells[3])
            want_d = allm["candidate"].get(dkey)
            checked += 1
            if want_d is not None and got_d != float(want_d):
                problems.append(f"{label} [denominator]: README {got_d} != report {want_d}")

    for label in _CONSISTENCY_ROWS:
        if label not in seen:
            problems.append(f"{label}: row missing from README §0")

    # Scale claims in the version line.
    n_snap = sum(1 for _ in (ROOT / "data" / "snapshots").glob("*/*.json"))
    m = re.search(r"(\d+)\s+unit tests", sec)
    if m:
        import unittest
        suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
        n_tests = suite.countTestCases()
        checked += 1
        if int(m.group(1)) != n_tests:
            problems.append(f"unit tests: README {m.group(1)} != actual {n_tests}")
    m = re.search(r"(\d+)\s+snapshots", sec)
    if m:
        checked += 1
        if int(m.group(1)) != n_snap:
            problems.append(f"snapshots: README {m.group(1)} != actual {n_snap}")

    out = {"checked_at": now_iso(), "cells_checked": checked,
           "problems": problems, "verdict": "PASS" if not problems else "FAIL"}
    (RUNS / "consistency.json").write_text(to_json(out))
    print(f"checked {checked} claims in README §0 against runs/comparison.json")
    if problems:
        for p in problems:
            print("  MISMATCH", p)
        raise SystemExit(1)
    print("verdict: PASS")


def cmd_freeze(args):
    """Pin a reproducible version: code, data, metrics, and how to replay it."""
    import hashlib

    def sha(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()

    code = {}
    for p in sorted((ROOT / "d2d").rglob("*.py")) + [ROOT / "cli.py"]:
        code[str(p.relative_to(ROOT))] = sha(p)
    tests = {str(p.relative_to(ROOT)): sha(p)
             for p in sorted((ROOT / "tests").glob("*.py"))}
    snaps = sorted((ROOT / "data" / "snapshots").glob("*/*.json"))
    agg = hashlib.sha256()
    for p in snaps:
        agg.update(p.name.encode())
        body = p.with_suffix(".body")
        if body.exists():
            agg.update(json.loads(p.read_text()).get("sha256", "").encode())
    data = {
        "cases.json": sha(CASES),
        "issuers.json": sha(ROOT / "data" / "issuers.json"),
        "snapshot_count": len(snaps),
        "snapshot_manifest_sha256": agg.hexdigest(),
        "playbooks": {p.name: sha(p) for p in sorted((ROOT / "playbooks").glob("*.json"))},
    }
    cmp_data = json.loads((RUNS / "comparison.json").read_text())
    keep = ("real_payer_cases", "real_payer_verified_pct", "real_payer_coverage_pct",
            "cases", "retrieval_attempts_mean", "retrieval_attempts_total",
            "modeled_live_ms_median", "modeled_live_ms_p95", "elapsed_ms_median",
            "appropriate_abstention_pct", "abstention_cases",
            "conflict_status_accuracy_pct", "verified_outputs", "verified_outputs_real",
            "false_verification_real_upper95_pct", "over_abstention_real_upper_bound_pct",
            "human_reviewed_cases", "distinct_base_events", "constructed_share_pct")
    metrics = {g: {r: {k: cmp_data[g][r].get(k) for k in keep}
                   for r in ("baseline", "candidate")}
               for g in ("all", "dev", "holdout", "fresh") if g in cmp_data}
    sent = json.loads((RUNS / "sentinel-check.json").read_text()) \
        if (RUNS / "sentinel-check.json").exists() else {}
    cons = json.loads((RUNS / "consistency.json").read_text()) \
        if (RUNS / "consistency.json").exists() else {}

    manifest = {
        "version": args.tag, "frozen_at": now_iso(),
        "python": sys.version.split()[0],
        "third_party_dependencies": [],
        "code_sha256": code, "tests_sha256": tests, "data": data,
        "metrics": metrics,
        "sentinel_verdict": sent.get("verdict"),
        "consistency_verdict": cons.get("verdict"),
        "reproduce": [
            "python3 cli.py cases --mode replay   # offline, from local snapshots",
            "python3 cli.py train --reset",
            "python3 cli.py eval",
            "python3 cli.py ablate",
            "python3 cli.py sentinel-check",
            "python3 -m unittest discover -s tests -q",
            "python3 cli.py consistency",
        ],
        "known_limitations": [
            "human_reviewed_cases = 0; no independent business sign-off yet",
            "dev/holdout/fresh all touched by rule changes; no pristine split",
            "part of this round's gain is a shared extractor fix, so it lifts "
            "baseline too and is NOT routing improvement",
            "robots.txt access control implemented; data usage rights unconfirmed",
            "one investors.pepsico.com snapshot was fetched while a soft-404 "
            "robots body was misread as allow-all; its acquisition is unconfirmed "
            "even though the gate is now fixed",
            "candidate regresses on tail latency and on fresh-issuer retrieval cost",
        ],
    }
    dest = RUNS / f"freeze-{args.tag}.json"
    dest.write_text(to_json(manifest))
    print(f"froze {args.tag}: {len(code)} code files, {len(snaps)} snapshots")
    print(f"  sentinel={manifest['sentinel_verdict']} consistency={manifest['consistency_verdict']}")
    print(f"wrote {dest}")


def cmd_robots(args):
    """Show the access policy actually in force for every host we touch.

    The vendor source forbids automated access except for crawlers that follow
    robots.txt, so "we follow it" has to be demonstrable, not asserted. This
    writes the policy state and the per-host verdicts to runs/robots.json.
    """
    f = Fetcher(ROOT / "data" / "snapshots", Recorder("robots"), mode="live")
    if args.refresh:
        for host in list(f.robots._state):
            f.robots._refresh(host)
    hosts = sorted({urlsplit(u).netloc for u in _known_hosts()})
    rows = []
    for h in hosts:
        ok, why = f.robots.check(f"https://{h}/")
        rows.append({"host": h, "root_allowed": ok, "reason": why})
    out = {"checked_at": now_iso(), "user_agent": USER_AGENT,
           "policy": f.robots.report(), "hosts": rows,
           "note": "live requests are gated by robots.txt; replay reads only "
                   "local snapshots and makes no request"}
    (RUNS / "robots.json").write_text(to_json(out))
    for r in rows:
        print(f"  {r['host']:28s} {'ALLOW' if r['root_allowed'] else 'DENY ':5s} {r['reason']}")
    print(f"\nwrote {RUNS/'robots.json'}")


def _known_hosts() -> list[str]:
    urls = ["https://www.sec.gov/files/company_tickers.json",
            "https://data.sec.gov/submissions/CIK0000320193.json",
            "https://stockanalysis.com/stocks/aapl/dividend/"]
    reg = ROOT / "data" / "issuers.json"
    if reg.exists():
        for row in json.loads(reg.read_text()).values():
            u = row.get("ir_home") or "" if isinstance(row, dict) else ""
            if u:
                urls.append(u)
    return urls


def cmd_ablate(args):
    """Disable one candidate mechanism at a time, on identical snapshots.

    The candidate bundles several changes. Without this, "which improvement
    paid" is unanswerable and the assignment's single-improvement framing is
    not actually demonstrated.
    """
    from d2d.evaluate import metrics, build_latency_map
    cs = [c for c in casemod.load(CASES) if c["category"] != "operational"]
    lat = build_latency_map(RUNS / "warm")
    out = {}
    variants = [("full", None)] + [(k, k) for k in Router.DEFAULT_FLAGS]
    for name, off in variants:
        r = make_router(ROOT, "replay")
        if off:
            r.flags[off] = False
        res = run_phase(cs, r, (CANDIDATE,), learn=False,
                        out_dir=RUNS / "ablation" / name, tag=name)
        m = metrics(res, lat)
        out[name] = {k: m.get(k) for k in
                     ("real_payer_verified_pct", "real_payer_coverage_pct",
                      "real_payer_cases", "retrieval_attempts_mean",
                      "complete_field_coverage_pct", "over_abstention_real_upper_bound_pct")}
        print(f"{name:20s} REAL VERIFIED {out[name]['real_payer_verified_pct']}%  "
              f"coverage {out[name]['real_payer_coverage_pct']}%  "
              f"attempts {out[name]['retrieval_attempts_mean']}")
    (RUNS / "ablation.json").write_text(to_json(out))
    print(f"\nwrote {RUNS/'ablation.json'}")


def cmd_run(args):
    from urllib.parse import urlsplit
    from d2d.model import SourceType
    from d2d.coordinator import REVIEW_REQUIRED
    from d2d.publication import claim_key, read_current, publish, export_current, retired_sources

    audit_model = getattr(args, "audit_model", False)
    if audit_model and not args.live_model:
        raise ValueError("--audit-model requires --live-model")
    client = getattr(args,"model_client",None)
    if client is None and args.live_model:
        client = _configured_model(args.model_env)
    operational = not args.case or bool(getattr(args,"claim_file",None))
    if not operational and getattr(args, "decisions_db", None):
        raise ValueError("research fixtures use the isolated case-replay journal")
    journal = getattr(args,"decisions_db",None) or RUNS / ("single" if operational else "case-replay") / "escalations.sqlite"
    reg = load_registry(getattr(args,"issuer_registry",None) or ROOT / "data" / "issuers.json")
    if operational:
        f = Fetcher(Path(journal).parent / "snapshots",Recorder("run"),mode=args.mode,allowed_hosts={"stockanalysis.com"})
        f.read_only_fallbacks = (ROOT/"data"/"snapshots",)
    if getattr(args, "claim_file", None):
        incoming = json.loads(args.claim_file.read_text())
        if incoming.get("synthetic") or incoming.get("source_type","VENDOR") != "VENDOR":
            raise ValueError("incoming claims must be vendor records")
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,19}", incoming["ticker"]):
            raise ValueError("invalid vendor ticker")
        if incoming["event_type"] != "CASH_DISTRIBUTION":
            raise ValueError("US claim verification currently supports cash distributions")
        claim = casemod.case_to_claim(incoming)
    elif args.case:
        cs = casemod.load(CASES)
        match = [c for c in cs if c["case_id"] == args.case]
        if not match:
            print("case not found")
            return
        claim = casemod.case_to_claim(match[0])
    else:
        claim, info = build_claim(f, args.ticker, args.as_of)
        if claim is None:
            print("no claim:", info)
            return
    if operational:
        claim.strict_temporal = True
    if (not claim.case_id or Path(claim.case_id).name != claim.case_id
            or claim.case_id in (".", "..")):
        raise ValueError("case ID must be a single filename component")
    if operational:
        issuer_host = urlsplit(reg.get(claim.ticker,{}).get("ir_home","")).netloc
        f.hosts_by_source = {SourceType.REGULATOR:{"www.sec.gov","data.sec.gov"},SourceType.VENDOR:{"stockanalysis.com"},
                             SourceType.ISSUER:{issuer_host} if issuer_host else set(),SourceType.EXCHANGE:{"api.nasdaq.com"}}
        f.allowed_hosts = set().union(*f.hosts_by_source.values())
        r = make_router(ROOT,args.mode,fetcher=f,registry=reg)
        r.enable_p1()
    else:
        r = make_router(ROOT,args.mode)
    key = claim_key(claim)
    previous = read_current(journal, key)
    expected_revision = previous["coordination"]["revision"] if previous else 0
    if operational:
        r.operational_journal = journal
    inputs = {}
    if getattr(args,"monitor_root",None):
        from d2d.us_monitor import captured_documents
        inputs["captured"] = captured_documents(args.monitor_root,claim)
    if getattr(args, "research_documents", None):
        inputs["captured"] = [*inputs.get("captured", ()), *args.research_documents]
    retired = retired_sources(journal, key)
    if retired:
        inputs["retired"] = retired
    res = r.run(claim,args.route,learn=False,**inputs)
    payload = res.to_dict()
    if operational:
        from d2d.implementation import fingerprint
        payload.setdefault("diagnostics",{})["implementation_sha256"] = fingerprint()
    shadow = None
    if client is not None or operational:
        from d2d.ai.shadow import run_shadow
        from d2d.hybrid.experiment import rule_extractions
        priority = [entry["doc_id"] for entry in res.diagnostics.get("competing_dividend_candidates",[])]
        from d2d.review_policy import matches, success_sample
        policies = matches(Path(journal).parent / "review-policy.sqlite",res.documents) if operational else []
        sampling = success_sample(key, res.status.value) if operational else None
        priority.extend(p["doc_id"] for p in policies)
        from d2d.ai.budget import Budget, BudgetConfig
        audit_budget = Budget(BudgetConfig(max_ai_calls=1, max_retries=0, max_requests=1)) if audit_model else None
        audit_targets = ()
        if audit_model and getattr(args, "audit_primary_urls", None):
            targets = [d for d in res.documents if d.url in args.audit_primary_urls and d.ok and d.text
                       and d.content_quality in ("", "ok")]
            if not targets:
                raise ValueError("no readable pinned primary disclosure for this one-call audit")
            audit_targets = tuple(d.doc_id for d in targets)
        shadow = run_shadow(claim, res.security, res.documents, rule_extractions(res),
                            only_model_doc_ids=audit_targets,
                            budget=audit_budget,
                            usage_task=getattr(args, "usage_task", None) or ("monitor-claim" if getattr(args, "monitor_root", None) else "claim-review"),
                            production_status=res.status.value, client=client, priority_ids=priority,
                            enabled=client is not None, audit_sample=audit_model or not operational or sampling["selected"])
        shadow["routing_policies"] = policies
        if operational:
            shadow["success_sample"] = dict(sampling, selected=True, reason="explicit_acceptance_audit") if audit_model else sampling
        shadow["required_review"] = operational and bool(
            audit_model or policies or sampling["selected"] or {"multiple_amounts","competing_dividend_candidates","verifier_event_ambiguity"}
            .intersection(shadow["gap"]["reasons"]))
    review = None
    if getattr(args,"prepare_review",False):
        from d2d.decision_ops import review_packet
        print(to_json(review_packet(previous,payload,claim)))
        return
    if getattr(args, "signed_review", None):
        from d2d.decision_ops import review_packet, signed_review
        review = signed_review(journal, json.loads(args.signed_review.read_text()), payload["documents"])
        if review["recheck_sha256"] != review_packet(previous,payload,claim)["recheck_sha256"]:
            raise ValueError("claim, proposed terms or evidence changed after review")
        if review["claim_key"] != key:
            raise ValueError("reviewed claim differs from the rechecked claim")
    publish(journal, claim, payload, shadow, expected_revision, review=review,
            learn_route=operational and not args.no_learn and args.route == CANDIDATE)
    out = Path(journal).parent / f"{claim.case_id}__{args.route}.json"
    payload = export_current(journal, key, out)
    current = payload["coordination"]
    summary = {"case_id": payload["case_id"], "status": current["status"],
               "claim_key": key, "revision": current["revision"], "route": payload["route_version"],
               "escalation_ids": current["escalation_ids"], "reasons": payload["reason_codes"],
               "attempts": len(payload["attempts"]), "elapsed_ms": payload["elapsed_ms"],
               "network_attempts": sum(1 for a in payload["attempts"] if not a["from_cache"] and
                                       a["outcome"] not in ("SKIPPED_DEAD_END", "SKIPPED_SUFFICIENT")),
               "fields": {f["field_name"]: f["status"] for f in payload["fields"]}}
    print(to_json(summary))
    print("\nATTEMPTS")
    for a in payload["attempts"]:
        print(f"  {a['seq']:2d} {a['step']:24s} {a['outcome']:20s} "
              f"{str(a['http_status']):5s} {a['elapsed_ms']:6d}ms {a['url'][:90]}")
    print("\nEVIDENCE")
    if current["status"] == REVIEW_REQUIRED:
        print("  Evidence for human review: python3 cli.py review-escalations")
    else:
        for e in payload["evidence"]:
            print(f"  {e['field_name']:22s} {str(e['value']):14s} {e['method']:11s} {e['extractor']}")
            print(f"      {e['quote'][:180]}")
    print(f"\nwrote {out}")
    return summary


def cmd_decision_ops(args):
    from d2d.decision_ops import dashboard, import_observations, operate, overview, sync_official_versions, sync_reconciliation, ticket_action

    if args.action == "ticket":
        return print(to_json(ticket_action(args.db,json.loads(args.submission.read_text()))))
    if args.action == "import-history":
        return print(to_json(import_observations(args.db,args.directory)))
    if args.action == "dashboard":
        return dashboard(args.db,args.port)
    if args.action == "current":
        return print(to_json(overview(args.db)))
    if args.action == "deliver":
        from d2d.delivery import deliver
        return print(to_json(deliver(args.db,args.sink,args.consumer,args.limit)))
    if args.action == "sync-reconciliation":
        return print(to_json(sync_reconciliation(args.db,args.events_db,args.vendor,args.official)))
    if args.action == "sync-official":
        return print(to_json(sync_official_versions(args.db,args.events_db)))

    print(to_json(operate(args.db, args.action, **{k: getattr(args, k, None)
                  for k in ("key", "consumer", "revision", "digest", "change")})))


def cmd_current_decision(args):
    from d2d.publication import read_current

    current = read_current(args.db, args.claim_key)
    if current is None:
        raise SystemExit("No published decision for this claim key")
    print(to_json(current))


def cmd_review_escalations(args):
    from d2d.coordinator import list_escalations

    print(to_json({"escalations": list_escalations(args.db)}))


def cmd_review(args):
    if args.export:
        return _review_export()
    if args.import_file:
        return _review_import(Path(args.import_file))
    if not args.case:
        raise SystemExit("give --case, or --export, or --import FILE")
    p = RUNS / "measure" / f"{args.case}__{CANDIDATE}.json"
    if not p.exists():
        p = RUNS / "measure" / f"{args.case}__{BASELINE}.json"
    if not p.exists():
        print("no run artifact; run eval first")
        return
    r = json.loads(p.read_text())
    print(f"CASE {r['case_id']}  claim={r['claim_fields']}")
    print(f"system status: {r['status']}  reasons={r['reason_codes']}")
    print(f"current label: {r['ground_truth']}")
    print("\nFIELD VERIFICATION")
    for f in r["fields"]:
        print(f"  {f['field_name']:22s} claimed={str(f['claimed']):14s} "
              f"found={str(f['found']):14s} {f['status']:10s} {f['reason']}")
    print("\nEVIDENCE")
    docs = {d["doc_id"]: d for d in r["documents"]}
    for e in r["evidence"]:
        d = docs.get(e["doc_id"], {})
        print(f"  [{e['field_name']}] {e['method']} via {e['source_type']}")
        print(f"    url: {d.get('url','?')}")
        print(f"    published: {e['published_at']}  quote: {e['quote'][:200]}")
    if args.mark:
        cs = json.loads(CASES.read_text())
        for c in cs["cases"]:
            if c["case_id"] == args.case:
                c["ground_truth"] = {"expected_status": args.mark,
                                     "label_source": "human_review",
                                     "reviewed": True,
                                     "note": args.note or "confirmed against cited evidence"}
        CASES.write_text(json.dumps(cs, indent=2, ensure_ascii=False))
        print(f"\nlabelled {args.case} as {args.mark}")


def _attest_problems(r: dict) -> list[str]:
    """Independent evidence checks. Deliberately route-agnostic."""
    docs = {d["doc_id"]: d for d in r["documents"]}
    problems = []
    if r["status"] != "VERIFIED":
        problems.append(f"status is {r['status']}, not VERIFIED")
    for f in r["fields"]:
        if f["status"] not in ("SUPPORTED", "DERIVED"):
            problems.append(f"{f['field_name']} is {f['status']}")
    if not r["evidence"]:
        problems.append("no evidence")
    for e in r["evidence"]:
        if e["source_type"] not in ("REGULATOR", "ISSUER", "EXCHANGE"):
            problems.append(f"{e['field_name']}: non-authoritative source")
        if not e["quote"] or not e["span"]:
            problems.append(f"{e['field_name']}: citation missing quote/span")
        if e["method"] == "QUOTATION":
            if e["raw_value"] and e["raw_value"] not in e["quote"]:
                problems.append(f"{e['field_name']}: raw token absent from quote")
            if not e["published_at"]:
                problems.append(f"{e['field_name']}: quotation without publication date")
        elif not e["derivation_rule"]:
            problems.append(f"{e['field_name']}: derivation without a stated rule")
    return problems


def cmd_attest(args):
    """Machine attestation against cited evidence -- NOT a manual review.

    Both routes are examined. Attesting only the candidate would select the
    labelled set on candidate success and bias the comparison upward; a case
    the baseline verifies must be equally eligible for a label.
    """
    runs = {}
    for route in (CANDIDATE, BASELINE):
        p = RUNS / "measure" / f"{args.case}__{route}.json"
        if p.exists():
            runs[route] = json.loads(p.read_text())
    if not runs:
        raise SystemExit(f"no run artifact for {args.case}; run `eval` first")

    verdicts = {rt: _attest_problems(r) for rt, r in runs.items()}
    passing = [rt for rt, pb in verdicts.items() if not pb]

    for rt, r in runs.items():
        print(f"[{rt}] status {r['status']}")
        for pb in verdicts[rt]:
            print("   -", pb)
    r = runs[passing[0]] if passing else runs[CANDIDATE if CANDIDATE in runs else BASELINE]
    docs = {d["doc_id"]: d for d in r["documents"]}
    print("\nEVIDENCE")
    for e in r["evidence"]:
        d = docs.get(e["doc_id"], {})
        print(f"  [{e['field_name']}] {e['value']} {e['method']} "
              f"{e['source_type']} published={e['published_at']}")
        print(f"    {d.get('url','?')}")
        print(f"    quote: {e['quote'][:150]}")

    if not passing:
        print("\nATTESTATION REFUSED by every route; case stays pending_review")
        return
    if not args.apply:
        print(f"\nconditions met via {passing}; re-run with --apply "
              f"to write label_source=machine_attestation")
        return

    cs = json.loads(CASES.read_text())
    for c in cs["cases"]:
        if c["case_id"] == args.case:
            c["ground_truth"] = {
                "expected_status": "VERIFIED",
                "label_source": "machine_attestation",
                "reviewed": True,
                "note": ("machine attestation against cited authoritative evidence; "
                         "NOT a human review"),
                "attestation": {
                    "attested_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "attesting_routes": passing,
                    "routes_examined": sorted(runs),
                    "evidence_ids": [e["evidence_id"] for e in r["evidence"]],
                    "checks_passed": [c2["check_id"] for c2 in
                                      (r.get("diagnostics") or {}).get("checks", [])
                                      if c2["result"] == "PASS"],
                },
            }
    CASES.write_text(json.dumps(cs, indent=2, ensure_ascii=False))
    print(f"\nattested {args.case} as machine_attestation via {passing} "
          f"(excluded from manual-review metric)")


def cmd_sentinel_check(args):
    """Guard the hand-written shape patterns against silent weakening."""
    from d2d.sentinel_check import run_check, render
    res = run_check(ROOT, scan_corpus=not args.quick)
    print(render(res))
    dest = RUNS / "sentinel-check.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(res, indent=2, ensure_ascii=False))
    print(f"\nwrote {dest}")
    if res["verdict"] != "PASS":
        raise SystemExit(1)


def cmd_corroborate(args):
    """Spend one extra issuer visit to test whether a second doc is independent."""
    from d2d.corroborate import probe
    from d2d.evaluate import make_router
    from d2d.cases import case_to_claim, load
    path = RUNS / "measure" / f"{args.case}__{args.route}.json"
    if not path.exists():
        raise SystemExit(f"no run artifact at {path}; run `eval` first")
    r = json.loads(path.read_text())
    cases = load(ROOT / "data" / "cases" / "cases.json")
    c = next((x for x in cases if x["case_id"] == args.case), None)
    if not c:
        raise SystemExit(f"unknown case {args.case}")
    router = make_router(ROOT, args.mode)
    claim = case_to_claim(c)
    sec = router._resolve(claim.ticker)
    out = probe(ROOT, claim, sec, r, router.f)
    print(json.dumps(out, indent=2, ensure_ascii=False))
    dest = RUNS / "corroboration" / f"{args.case}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(f"\nwrote {dest}")


def cmd_trace(args):
    """Task 1 walkthrough: the five things the assignment asks you to trace."""
    path = RUNS / "measure" / f"{args.case}__{args.route}.json"
    if not path.exists():
        raise SystemExit(f"no run artifact at {path}; run `eval` first")
    r = json.loads(path.read_text())
    docs = {d["doc_id"]: d for d in r["documents"]}
    L = []
    A = L.append

    A(f"# Task 1 walkthrough: {r['case_id']}")
    A("")
    A(f"Route `{r['route_version']}` · final status **{r['status']}** · "
      f"split `{r['split']}` · category `{r['category']}`")
    A("")

    A("## 1. Original Input & Claim")
    prov = r.get("claim_provenance") or {}
    A(f"- Security: {r['security']['ticker']} / CIK {r['security']['cik']} "
      f"({r['security']['resolution_note']})")
    A(f"- as-of: {prov.get('as_of_date') or r.get('as_of_date','')}")
    A(f"- Claim source: {prov.get('source_url','')} ({prov.get('source_type','')}, "
      f"role {prov.get('role','')})")
    if prov.get("vendor_sha256"):
        A(f"- Claim snapshot sha256: `{prov['vendor_sha256']}`")
    if prov.get("perturbed_from"):
        A(f"- **Constructed perturbation**: `{prov['perturbation']}` applied to {prov['perturbed_from']}; "
          f"the verbatim row below describes the base case, not this variant")
    A("")
    A("| Field | Claimed |")
    A("|---|---|")
    for k, v in r["claim_fields"].items():
        A(f"| {k} | {v} |")
    if prov.get("verbatim_row"):
        A("")
        A("Vendor verbatim row: `" + json.dumps(prov["verbatim_row"], ensure_ascii=False) + "`")
    A("")

    A("## 2. Route & Retrieved Documents")
    A(f"{len(r['attempts'])} retrieval attempts, {len(r['documents'])} documents retrieved.")
    A("")
    A("| # | Step | Outcome | URL |")
    A("|---|---|---|---|")
    for i, a in enumerate(r["attempts"], 1):
        A(f"| {i} | {a['step']} | {a['outcome']} | {a['url'] or '—'} |")
    A("")

    A("## 3. Supporting Evidence")
    A("| Field | Value | Method | Source | Extractor | Quotation |")
    A("|---|---|---|---|---|---|")
    for e in r["evidence"]:
        q = (e["quote"] or "").replace("|", "\\|")
        if len(q) > 110:
            q = q[:110] + "…"
        A(f"| {e['field_name']} | {e['value']} | {e['method']} | {e['source_type']} "
          f"| {e['extractor']} | {q} |")
    A("")
    for e in r["evidence"]:
        d = docs.get(e["doc_id"], {})
        A(f"- `{e['field_name']}` → {d.get('url','?')} "
          f"(span {e['span']}, published_at {e['published_at']})")
    A("")

    A("## 4. Validation Checks")
    A("| Layer | Check | Result | Detail |")
    A("|---|---|---|---|")
    for c in (r.get("diagnostics") or {}).get("checks", []):
        det = (c["detail"] or "").replace("|", "\\|")
        A(f"| {c['layer']} | {c['check_id']} | {c['result']} | {det} |")
    dg = r.get("diagnostics") or {}
    for key, title in (("excluded_future_docs", "Excluded: published after the as-of date"),
                       ("unmatched_docs", "Excluded: event identity unmatched"),
                       ("date_role_problems", "Date-role problems")):
        if dg.get(key):
            A("")
            A(f"{title}: `{json.dumps(dg[key], ensure_ascii=False)}`")
    A("")

    A("## 5. Final Output")
    A(f"Status **{r['status']}**, reason codes: {', '.join(r['reason_codes'])}")
    A("")
    A("| Field | Claimed | Found | Status | AF-critical |")
    A("|---|---|---|---|---|")
    for f in r["fields"]:
        A(f"| {f['field_name']} | {f['claimed']} | {f['found']} | {f['status']} "
          f"| {'yes' if f['critical'] else 'no'} |")
    imp = r.get("downstream_impact")
    A("")
    if imp and not imp.get("error"):
        A("### Illustrative cash dividend impact (assumed price 100)")
        A(f"- AF (from the claimed amount): {imp['af_claimed']}")
        A(f"- AF (from the evidenced amount): {imp['af_evidenced']}")
        A(f"- **Relative holdings error: {imp['relative_holdings_error_pct']}%**")
    else:
        A("Downstream impact: the claimed and evidenced amounts agree, or are not comparable; no AF deviation.")
    A("")
    gt = r["ground_truth"]
    A(f"Ground truth: expected {gt['expected_status']}, label source `{gt['label_source']}`"
      f"({'labelled' if gt.get('reviewed') else 'not reviewed'})")

    out = RUNS / "traces" / f"{r['case_id']}__{r['route_version']}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n")
    print(f"wrote {out}")


def cmd_hybrid_baseline(args):
    """P0: pin the engineering baseline before touching acquisition or parsing.

    Writes only under runs/hybrid/<run_id>/baseline/. The offline checks run in a
    throwaway checkout, so runs/, playbooks/ and data/ stay untouched.
    """
    from d2d.hybrid import baseline as bl
    from d2d.hybrid import taxonomy as tx
    from d2d.hybrid import review as rv
    from d2d.hybrid import protocol as pr

    run_id = args.run_id
    out = RUNS / "hybrid" / run_id / "baseline"
    out.mkdir(parents=True, exist_ok=True)

    man = bl.build_manifest(ROOT, run_id)
    print(f"baseline run {run_id}")
    print(f"  HEAD {man['git']['head_commit']}  worktree_clean={man['git']['worktree_clean']}")
    print(f"  corpus {man['snapshots']['snapshot_count']} snapshots")

    man["commands"] = bl.run_checks(ROOT, out)
    for c in man["commands"]:
        print(f"  {c['name']}: exit {c['exit_code']}")

    tax = tx.build_taxonomy(ROOT)
    bl.write_json(out / "failures.json", tax)
    (out / "failures.md").write_text(tx.render_taxonomy(tax), encoding="utf-8")
    print(f"  taxonomy: {tax['real_case_count']} real cases, "
          f"primary causes {tax['primary_cause_counts']}")

    rv_summary = rv.write_packets(ROOT, out)
    print(f"  review packets: {rv_summary['field_rows']} field rows / "
          f"{rv_summary['event_rows']} event rows, 0 signed")

    proto = pr.write_protocol(ROOT, out)
    print(f"  protocol {proto['protocol_version']} frozen")

    man["finished_at"] = bl._now()
    man["parser_version"] = tx.PROBE_VERSION
    man["artifacts"] = sorted(p.name for p in out.iterdir() if p.name != "manifest.json")
    man["labeling_status"]["review_queue"] = rv_summary
    man["protocol"] = proto
    man["checks_all_passed"] = all(c["exit_code"] == 0 for c in man["commands"])
    bl.write_json(out / "manifest.json", man)
    print(f"wrote {out}")
    if not man["checks_all_passed"]:
        raise SystemExit(1)


def cmd_hybrid_eval(args):
    """Document replay; model networking requires --live-model explicitly."""
    import json as _json
    from d2d.hybrid import experiment as ex
    from d2d.hybrid import baseline as bl

    live_model = getattr(args, "live_model", False)
    model_client = _configured_model(args.model_env) if live_model else None
    run_id = args.run_id
    out = RUNS / "hybrid" / run_id
    if (out / "manifest.json").exists():
        raise SystemExit("run_id already has results; choose a new run_id to preserve evidence")
    out.mkdir(parents=True, exist_ok=True)
    cases = json.loads(CASES.read_text())["cases"]
    if args.limit:
        cases = cases[:args.limit]
    variants = tuple(v.strip() for v in args.variants.split(",") if v.strip())
    man = bl.build_manifest(ROOT, run_id, phase="P1+P2 comparison")
    from d2d.content import PARSER_VERSION
    from d2d.ai import PROMPT_VERSION, SCHEMA_VERSION
    man["parser_version"] = PARSER_VERSION
    man["feature_flags"] = {"R0": "frozen candidate, P1 off, AI off",
                            "R1": "P1 on, AI off",
                            "H1": "P1 on, AI shadow enabled; model network " + ("explicitly allowed" if live_model else "disabled")}
    man["prompt_version"] = PROMPT_VERSION if "H1" in variants else None
    man["schema_version"] = SCHEMA_VERSION if "H1" in variants else None
    if "H1" in variants:
        profile = model_client.profile if model_client else None
        man["sampling_parameters"] = {"request_profile": profile, "max_output_tokens": 700,
                                       "transport": model_client.transport if model_client else None,
                                       "temperature": 0 if profile == "chat" else None}
    man["budget_config"] = {"max_ai_calls": 2, "max_input_tokens": 6000,
                            "max_output_tokens": 2000, "max_wall_time_s": 30.0}
    results = {}
    for v in variants:
        t0 = datetime.now(timezone.utc).isoformat(timespec="seconds")
        res = ex.run_variant(ROOT, cases, v, out / v,
                             ai_enabled=(v == "H1"), store_parsed=(v != "R0"),
                             live_model=live_model, model_client=model_client)
        results[v] = res
        s = res["summary"]
        print(f"{v}: cases {s['cases']}  release {s['release_rate_pct']}%  "
              f"coverage {s['coverage_pct']}%  real release {s['real_release_rate_pct']}%  "
              f"attempts mean {s['attempts_mean']}")
        man["commands"].append({"variant": v, "started_at": t0,
                                "argv": ["python3", "cli.py", "hybrid-eval", "--run-id", run_id,
                                         "--variants", ",".join(variants)] + (["--live-model"] if live_model else [])
                                        + (["--model-env", str(args.model_env)] if live_model and args.model_env else [])
                                        + (["--limit", str(args.limit)] if args.limit else []),
                                "network": bool(res["summary"].get("ai", {}).get("real_model_calls", 0)),
                                "document_network": False, "model_network_allowed": live_model,
                                "learning": False})
        if v == "H1":
            man["model_id"] = res["summary"]["ai"]["model_ids"]
    if "R0" in results:
        cmp = ex.compare(results)
        bl.write_json(out / "comparison.json", cmp)
        (out / "comparison.md").write_text(ex.render_comparison(cmp), encoding="utf-8")
        for v, d in cmp["diffs"].items():
            print(f"{v} vs R0: changed {len(d['changed_cases'])}, "
                  f"improved {len(d['improved'])}, regressed {len(d['regressed'])}")
        man["artifacts"] = ["comparison.json", "comparison.md"] + [f"{v}/summary.json" for v in variants]
    man["finished_at"] = bl._now()
    man["labeling_status"]["note"] = ("no human sign-off; release rates are not accuracy and "
                                      "no correctness claim is made")
    if "H1" in results:
        man["artifacts"].append("H1/optimization_report.json")
    bl.write_json(out / "manifest.json", man)
    print(f"wrote {out}")


def cmd_optimize_shadow(args):
    from d2d.ai.optimizer import OptimizationAgent

    cases = {case["case_id"]: case for case in json.loads(CASES.read_text())["cases"]}
    records = json.loads(args.trace.read_text())
    agent = OptimizationAgent()
    seen = set()
    for record in records:
        case_id = record["case_id"]
        if case_id not in cases or case_id in seen:
            raise SystemExit(f"Unknown or duplicate case in trace: {case_id}")
        seen.add(case_id)
        agent.observe(cases[case_id], record)
    print(to_json(agent.report()))


def cmd_us_dividends(args):
    from d2d import us_review, us_store

    try:
        with us_store.connect(args.db) as db:
            us_review.setup(db)
            if args.action == "import":
                result = us_store.import_batch(db, json.loads(args.batch.read_text(encoding="utf-8")))
            elif args.action == "reconcile":
                result = us_store.reconcile(db, args.vendor, args.official, as_of=args.as_of)
            elif args.action == "status":
                result = us_store.sync_status(db)
            elif args.action == "event-history":
                result = us_store.event_history(db, args.source, args.event, as_of=args.as_of)
            elif args.action == "revision-conflicts":
                result = us_store.revision_conflicts(db)
            elif args.action == "queue-discovery":
                result = us_review.enqueue_discovery(db, json.loads(args.report.read_text(encoding="utf-8")))
            elif args.action == "review-candidates":
                result = us_review.list_candidates(db, pending_only=not args.all)
            elif args.action == "review-pilot":
                result = us_review.pilot_report(db, args.run_id)
            elif args.action == "evaluate-pilot":
                from d2d.us_pilot_eval import evaluate_pilot
                if args.compare_legacy and not args.live_model:
                    raise ValueError("--compare-legacy requires --live-model")
                registry = load_registry(ROOT / "data" / "issuers.json")
                result = evaluate_pilot(db, args.run_id, args.cache, issuer_registry=registry,
                                        client=_configured_model(args.model_env) if args.live_model else None,
                                        max_documents=args.max_documents, compare_legacy=args.compare_legacy,
                                        exclude_sha256=args.exclude_sha256)
            elif args.action == "review-document":
                result = us_review.read_document(db, args.candidate, args.cache,
                                                 offset=args.offset, limit=args.limit)
            elif args.action == "sign-discovery":
                result = us_review.sign_discovery(db, json.loads(args.signoff.read_text(encoding="utf-8")), args.cache)
            else:
                result = us_store.purge_expired_bodies(db, apply=args.apply)
                if args.audit_cache:
                    result["filesystem_inventory"] = us_store.cache_retention_audit(db,args.audit_cache,args.audit_parsed)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit(f"US dividend store: {exc}") from exc
    if args.action == "evaluate-pilot":
        _report_model_run("evaluate-pilot", result, live=args.live_model)
    else:
        print(to_json(result))


def _configured_model(path):
    from d2d.ai.config import configure

    client, report = configure(path)
    if client is None:
        print(to_json(report), file=sys.stderr)
        raise SystemExit("model configuration is not ready; run model-check")
    return client


def _report_model_run(command, report, *, live):
    if live:
        directory = RUNS / "model-local"
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=directory, prefix=f".{command}-{timestamp}-",
                suffix=".json", delete=False,
            ) as stream:
                temporary = Path(stream.name)
                stream.write(to_json(report) + "\n")
            path = directory / temporary.name[1:]
            temporary.replace(path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        print(f"Saved report: {path}", file=sys.stderr)
    print(to_json(report))


def cmd_model_check(args):
    from d2d.ai.config import configure, smoke_test

    client, report = configure(args.model_env)
    if client is None:
        _report_model_run("model-check", report, live=args.live)
        raise SystemExit(2)
    if args.live:
        probe = smoke_test(client)
        report.update(network_requests=probe["network_requests"], smoke_test=probe)
    _report_model_run("model-check", report, live=args.live)
    if args.live and probe["status"] != "passed":
        raise SystemExit(1)


def cmd_model_usage(args):
    from zoneinfo import ZoneInfoNotFoundError
    from d2d.ai.usage import db_path, report
    try:
        result = report(args.db or db_path(), group=args.group, day=args.day, ticker=args.ticker,
                        task=args.task, task_id=args.task_id, operation=args.operation, event_id=args.event,
                        timezone_name=args.timezone, limit=args.limit)
    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise SystemExit(f"model-usage: {exc}") from exc
    print(to_json(result))


def cmd_sec_shadow_smoke(args):
    from d2d.ai.config import configure
    from d2d.us_sec_smoke import run_sec_smoke

    client = None
    report = {}
    if args.live_model:
        client, configuration = configure(args.model_env)
        report["model_configuration"] = configuration
        if client is None:
            _report_model_run("sec-shadow-smoke", report, live=True)
            raise SystemExit(2)
    try:
        report.update(run_sec_smoke(ROOT, client))
    except (OSError, ValueError, KeyError) as exc:
        if args.live_model:
            report.update(status="smoke_error", detail=str(exc))
            _report_model_run("sec-shadow-smoke", report, live=True)
        raise SystemExit(f"SEC shadow smoke: {exc}") from exc
    _report_model_run("sec-shadow-smoke", report, live=args.live_model)


def cmd_discover_us_dividends(args):
    from datetime import date
    from d2d.sources.issuer import load_registry
    from d2d.us_discovery import discover, live_sec_fetcher

    recorder = Recorder("us-official-discovery")
    if args.live_sec:
        if args.cache is None or args.cache.resolve().is_relative_to((ROOT / "data").resolve()):
            raise SystemExit("--live-sec requires a separate --cache outside the frozen data tree")
        if args.issuer_registry:
            raise SystemExit("issuer discovery uses approved replay snapshots; run it without --live-sec")
        fetcher = live_sec_fetcher(args.cache, recorder)
    else:
        fetcher = Fetcher(args.cache or ROOT / "data" / "snapshots", recorder, mode="replay", content_parse=True)
    try:
        report = discover(fetcher, args.ticker, date.fromisoformat(args.start), date.fromisoformat(args.end),
                          issuer_registry=load_registry(args.issuer_registry) if args.issuer_registry else None,
                          max_filings=args.max_filings, max_docs=args.max_docs, max_ir_links=args.max_ir_links)
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit(f"US official discovery: {exc}") from exc
    print(to_json(report))


def cmd_monitor(args):
    from d2d.us_monitor import command
    from types import SimpleNamespace
    from contextlib import redirect_stdout
    from io import StringIO

    model = None
    if args.live_model or getattr(args,"local_model",None):
        from d2d.ai.shared_client import SharedClient
        from d2d.ai.local_client import LocalResearchClient
        if args.live_model and getattr(args,"local_model",None): raise ValueError("choose a single model transport")
        transport=LocalResearchClient(args.local_model) if getattr(args,"local_model",None) else _configured_model(args.model_env)
        model = SharedClient(args.root / "model-ledger.sqlite",transport,
                             args.total_model_calls,args.total_model_tokens)

    def investigate(path, journal):
        with redirect_stdout(StringIO()):
            return cmd_run(SimpleNamespace(claim_file=path, decisions_db=journal, monitor_root=args.root, case=None,
                                           issuer_registry=args.issuer_registry,
                                           live_model=bool(model), model_client=model, mode="live", no_learn=False, route=CANDIDATE))
    def prepare(path,journal):
        with redirect_stdout(StringIO()) as output:
            cmd_run(SimpleNamespace(claim_file=path,decisions_db=journal,monitor_root=args.root,case=None,
                                    issuer_registry=args.issuer_registry,
                                    live_model=False,mode="replay",no_learn=True,route=CANDIDATE,prepare_review=True))
        return json.loads(output.getvalue())

    command(args, model, investigate, prepare)


def cmd_us_batch(args):
    import sqlite3
    from d2d import us_batch

    try:
        work = None
        model = _configured_model(args.model_env) if getattr(args, "live_model", False) else None
        if args.action == "init":
            tickers = args.ticker + (args.universe.read_text().split() if args.universe else [])
            us_batch.initialize(args.db, tickers, args.start, args.end,
                                args.cache or [ROOT / "data" / "snapshots"],
                                manifests=[json.loads(path.read_text()) for path in args.discovery],
                                issuer_registry=args.issuer_registry, cohort=args.cohort, simulate_model=args.simulate_model,
                                live_model_id=model.model_id if model else None)
        elif args.action == "run":
            work = us_batch.run(args.db, max_jobs=args.max_jobs, max_seconds=args.max_seconds,
                               total_model_calls=args.total_model_calls,
                               total_model_tokens=args.total_model_tokens,
                               retry_snapshots=args.retry_snapshots, model_client=model)
        result = us_batch.report(args.db)
        if work is not None:
            result["work_slice"] = work
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
        raise SystemExit(f"US dividend batch: {exc}") from exc
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.db.parent,
                                     prefix=f"{args.db.name}.{args.action}-{stamp}-",
                                     suffix=".json", delete=False) as file:
        file.write(to_json(result) + "\n")
    report_path = Path(file.name)
    print(to_json({"report": str(report_path.resolve()), "summary": result["summary"], "work_slice": work}))


def main():
    ap = argparse.ArgumentParser(description="CA Evidence | Corporate Actions Research and Verification")
    sub = ap.add_subparsers(dest="cmd", required=True)

    from d2d.history import bind_cli
    bind_cli(sub)
    from d2d.us_t1 import bind_cli as bind_t1_report
    bind_t1_report(sub.add_parser("us-t1",help="report US dividend announcements, dates and revisions from the official store"))
    from d2d.us_event_export import bind_cli as bind_event_export
    bind_event_export(sub.add_parser("us-event-export", help="export signed, conflict-free US dividend event versions"))

    p = sub.add_parser("cases"); p.add_argument("--as-of", default="2026-11-28")
    p.add_argument("--mode", default="live"); p.set_defaults(fn=cmd_cases)

    p = sub.add_parser("warm"); p.set_defaults(fn=cmd_warm)

    p = sub.add_parser("train"); p.add_argument("--reset", action="store_true")
    p.set_defaults(fn=cmd_train)

    p = sub.add_parser("eval"); p.set_defaults(fn=cmd_eval)

    p = sub.add_parser("run")
    p.add_argument("--decisions-db", type=Path, help="operational claim journal")
    p.add_argument("--claim-file", type=Path, help="vendor record in case JSON format")
    p.add_argument("--monitor-root",type=Path,help="include hash-checked issuer captures from this monitor")
    p.add_argument("--prepare-review", action="store_true", help="emit the exact recheck packet for a frozen claim")
    p.add_argument("--signed-review", type=Path, help="enrolled local reviewer decision on this recheck")
    p.add_argument("--ticker", default="AAPL"); p.add_argument("--case")
    p.add_argument("--as-of", default="2026-11-28")
    p.add_argument("--route", default=CANDIDATE, choices=[BASELINE, CANDIDATE])
    p.add_argument("--mode", default="live", choices=["live", "replay"])
    p.add_argument("--no-learn", action="store_true")
    p.add_argument("--issuer-registry",type=Path,help="approved US issuer IR homes for this operational claim")
    p.add_argument("--live-model", action="store_true", help="run bounded AI review before releasing the claim result")
    p.add_argument("--model-env", type=Path, help="private CA Evidence model settings file")
    p.add_argument("--audit-model", action="store_true", help="require a bounded real-model audit on an eligible disclosure (one call, no retries)")
    p.set_defaults(fn=cmd_run)

    from d2d.decision_assurance import command as assurance_command
    p = sub.add_parser("decision-assurance", help="freeze and independently score operational claim revisions")
    p.add_argument("--journal", type=Path, required=True)
    p.add_argument("--scope", type=Path, required=True)
    actions = p.add_subparsers(dest="action",required=True)
    freeze = actions.add_parser("freeze")
    freeze.add_argument("--registry",type=Path,required=True)
    freeze.add_argument("--identity-cache",type=Path,default=ROOT/"data"/"snapshots",
                        help="use the pinned SEC ticker map to establish independent issuer identity")
    freeze.add_argument("--limit",type=int,default=200)
    signed = actions.add_parser("sign")
    signed.add_argument("--reference",type=Path,required=True)
    signed.add_argument("--answer",type=Path,required=True)
    signed.add_argument("--cache",type=Path,action="append",required=True)
    actions.add_parser("score").add_argument("--reference",type=Path,required=True)
    p.set_defaults(fn=assurance_command)
    p = sub.add_parser("decision-ops", help="inspect versions, handle source changes and acknowledge delivery")
    p.add_argument("--db", type=Path, default=RUNS / "single" / "escalations.sqlite")
    ops = p.add_subparsers(dest="action", required=True)
    ops.add_parser("ticket").add_argument("submission",type=Path)
    ops.add_parser("import-history").add_argument("--directory", type=Path, required=True)
    ops.add_parser("current")
    ops.add_parser("dashboard").add_argument("--port", type=int, default=8765)
    ops.add_parser("sync-official").add_argument("--events-db", type=Path, required=True)
    recon = ops.add_parser("sync-reconciliation")
    for flag in ("vendor","official"):
        recon.add_argument("--"+flag,required=True)
    recon.add_argument("--events-db",type=Path,required=True)
    ops.add_parser("history").add_argument("--claim-key", dest="key", required=True)
    ops.add_parser("changes").add_argument("--consumer", required=True)
    delivery = ops.add_parser("deliver", help="copy exact revisions to a separate SQLite consumer and acknowledge")
    delivery.add_argument("--consumer", required=True)
    delivery.add_argument("--sink", type=Path, required=True)
    delivery.add_argument("--limit", type=int, default=100)
    ack = ops.add_parser("ack")
    ack.add_argument("--consumer", required=True)
    ack.add_argument("--claim-key", dest="key", required=True)
    ack.add_argument("--revision", type=int, required=True)
    ops.add_parser("impact").add_argument("--sha256", dest="digest", required=True)
    correction = ops.add_parser("source-change")
    correction.add_argument("--sha256", dest="digest", required=True)
    correction.add_argument("--change-id", dest="change", required=True)
    p.set_defaults(fn=cmd_decision_ops)
    p = sub.add_parser("current-decision", help="read the latest committed single-claim decision")
    p.add_argument("--claim-key", required=True)
    p.add_argument("--db", type=Path, default=RUNS / "single" / "escalations.sqlite")
    p.set_defaults(fn=cmd_current_decision)
    p = sub.add_parser("review-escalations", help="list claims held for evidence review")
    p.add_argument("--db", type=Path, default=RUNS / "single" / "escalations.sqlite")
    p.set_defaults(fn=cmd_review_escalations)

    p = sub.add_parser("attest")
    p.add_argument("--case", required=True)
    p.add_argument("--apply", action="store_true")
    p.set_defaults(fn=cmd_attest)

    p = sub.add_parser("sentinel-check")
    p.add_argument("--quick", action="store_true",
                   help="skip the 474-snapshot corpus scan; fixtures only")
    p.set_defaults(fn=cmd_sentinel_check)

    p = sub.add_parser("ablate")
    p.set_defaults(fn=cmd_ablate)

    p = sub.add_parser("consistency")
    p.set_defaults(fn=cmd_consistency)

    p = sub.add_parser("freeze")
    p.add_argument("--tag", default="v3.1")
    p.set_defaults(fn=cmd_freeze)

    p = sub.add_parser("robots")
    p.add_argument("--refresh", action="store_true")
    p.set_defaults(fn=cmd_robots)

    p = sub.add_parser("corroborate")
    p.add_argument("--case", required=True)
    p.add_argument("--route", default=CANDIDATE, choices=[BASELINE, CANDIDATE])
    p.add_argument("--mode", default="replay", choices=["replay", "live"])
    p.set_defaults(fn=cmd_corroborate)

    p = sub.add_parser("trace")
    p.add_argument("--case", required=True)
    p.add_argument("--route", default=CANDIDATE, choices=[BASELINE, CANDIDATE])
    p.set_defaults(fn=cmd_trace)

    p = sub.add_parser("review")
    p.add_argument("--case")
    p.add_argument("--mark", choices=["VERIFIED", "INDICATIVE", "BLOCKED"])
    p.add_argument("--note")
    p.add_argument("--export", action="store_true")
    p.add_argument("--import", dest="import_file")
    p.set_defaults(fn=cmd_review)

    p = sub.add_parser("hybrid-baseline",
                       help="P0 baseline manifest, failure taxonomy, review packets, protocol")
    p.add_argument("--run-id", default="r0")
    p.set_defaults(fn=cmd_hybrid_baseline)

    p = sub.add_parser("hybrid-eval",
                       help="R0/R1/H1 document replay, offline unless --live-model is given")
    p.add_argument("--run-id", default="r0")
    p.add_argument("--variants", default="R0,R1,H1")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--live-model", action="store_true", help="explicitly allow provider requests for H1 shadow")
    p.add_argument("--model-env", type=Path, help="private CA Evidence model settings file")
    p.set_defaults(fn=cmd_hybrid_eval)

    p = sub.add_parser("model-check", help="validate local model settings; optionally send one smoke request")
    p.add_argument("--model-env", type=Path, help="private CA Evidence model settings file")
    p.add_argument("--live", action="store_true", help="send one neutral JSON probe to the model")
    p.set_defaults(fn=cmd_model_check)

    p = sub.add_parser("model-usage", help="inspect LLM attempts, cache hits, tokens and estimated USD")
    p.add_argument("--db", type=Path, help="usage database (default: project-wide local ledger)")
    p.add_argument("--group", choices=("day", "ticker", "day-ticker", "events"), default="day")
    p.add_argument("--day", help="local calendar date in YYYY-MM-DD format")
    p.add_argument("--timezone", default="Asia/Shanghai", help="IANA timezone for day boundaries")
    p.add_argument("--ticker", help="filter by associated ticker")
    p.add_argument("--task", help="filter by task type")
    p.add_argument("--task-id", help="filter by case, batch or experiment identifier")
    p.add_argument("--event", help="filter by a usage event ID, including a cache origin or prior attempt")
    p.add_argument("--operation", help="show a linked retry sequence")
    p.add_argument("--limit", type=int, default=100, help="maximum detail rows, newest first")
    p.set_defaults(fn=cmd_model_usage)

    p = sub.add_parser("sec-shadow-smoke", help="try bounded shadow extraction on two public SEC snapshots")
    p.add_argument("--model-env", type=Path, help="private CA Evidence model settings file")
    p.add_argument("--live-model", action="store_true", help="send SEC document excerpts to the configured model")
    p.set_defaults(fn=cmd_sec_shadow_smoke)

    p = sub.add_parser("optimize-shadow", help="replay rule candidates against a saved AI shadow trace")
    p.add_argument("trace", type=Path)
    p.set_defaults(fn=cmd_optimize_shadow)

    p = sub.add_parser("us-dividends", help="import and reconcile versioned US dividend event feeds")
    p.add_argument("--db", required=True, type=Path)
    actions = p.add_subparsers(dest="action", required=True)
    actions.add_parser("import", help="import one authorized feed batch").add_argument("batch", type=Path)
    reconcile = actions.add_parser("reconcile", help="compare a vendor and official feed")
    reconcile.add_argument("--vendor", required=True)
    reconcile.add_argument("--official", required=True)
    reconcile.add_argument("--as-of", help="ISO timestamp with timezone for point-in-time reconciliation")
    purge = actions.add_parser("purge-expired", help="preview raw document expiration")
    purge.add_argument("--apply", action="store_true")
    purge.add_argument("--audit-cache",type=Path,action="append",default=[],help="locate expired URL and version copies")
    purge.add_argument("--audit-parsed",type=Path,action="append",default=[],help="also locate current-parser artifacts")
    actions.add_parser("status", help="show committed feed cursors and last successful import")
    action = actions.add_parser("event-history", help="list disclosures, versions and conflicts for one official event")
    action.add_argument("--source", required=True)
    action.add_argument("--event", required=True)
    action.add_argument("--as-of", help="ISO timestamp with timezone")
    actions.add_parser("revision-conflicts", help="list revisions held for review")
    actions.add_parser("queue-discovery", help="enqueue official disclosure candidates").add_argument("report", type=Path)
    actions.add_parser("review-candidates", help="list pending or signed discovery candidates").add_argument("--all", action="store_true")
    actions.add_parser("review-pilot", help="show pilot coverage, review priority and signed evaluation data").add_argument("run_id")
    evaluate = actions.add_parser("evaluate-pilot", help="score extraction against signed pilot evidence")
    evaluate.add_argument("run_id")
    evaluate.add_argument("--cache", type=Path, default=ROOT / "data" / "snapshots")
    evaluate.add_argument("--max-documents", type=int, default=20)
    evaluate.add_argument("--live-model", action="store_true", help="explicitly allow model calls for signed documents")
    evaluate.add_argument("--model-env", type=Path, help="private CA Evidence model settings file")
    evaluate.add_argument("--compare-legacy", action="store_true",
                          help="add one legacy-schema call per signed document; requires --live-model")
    evaluate.add_argument("--exclude-sha256", action="append", default=[], metavar="SHA256",
                          help="exclude a tuning snapshot by digest; repeat for multiple digests")
    review_document = actions.add_parser("review-document", help="read pinned candidate evidence and source offsets")
    review_document.add_argument("candidate")
    review_document.add_argument("--cache", type=Path, default=ROOT / "data" / "snapshots")
    review_document.add_argument("--offset", type=int, default=0)
    review_document.add_argument("--limit", type=int, default=8000)
    sign = actions.add_parser("sign-discovery", help="commit reviewer decisions and approved official events")
    sign.add_argument("signoff", type=Path)
    sign.add_argument("--cache", type=Path, default=ROOT / "data" / "snapshots")
    p.set_defaults(fn=cmd_us_dividends)

    p = sub.add_parser("discover-us-dividends", help="find official disclosure candidates independently of claims")
    p.add_argument("--ticker", action="append", required=True)
    p.add_argument("--start", required=True)
    p.add_argument("--end", required=True)
    p.add_argument("--cache", type=Path, help="snapshot directory; required and isolated for live SEC")
    p.add_argument("--live-sec", action="store_true")
    p.add_argument("--issuer-registry", type=Path, help="approved issuer homepages to examine in the local snapshot cache")
    p.add_argument("--max-filings", type=int, default=10)
    p.add_argument("--max-docs", type=int, default=3)
    p.add_argument("--max-ir-links", type=int, default=5)
    p.set_defaults(fn=cmd_discover_us_dividends)

    from d2d.experience import command as experience_command, release_command
    p = sub.add_parser("experience-candidates",help="identify repeated pinned field reads on calibration documents")
    p.add_argument("--trace",type=Path,required=True)
    p.add_argument("--cache",type=Path,action="append",required=True)
    p.add_argument("--minimum",type=int,default=2)
    p.add_argument("--out",type=Path,help="persist proposals with provenance")
    p.set_defaults(fn=experience_command)
    p = sub.add_parser("experience-release", help="publish a reviewed and holdout-tested pattern release")
    p.add_argument("--proposals", type=Path, required=True)
    p.add_argument("--approval", type=Path, required=True)
    p.add_argument("--holdout", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(fn=release_command)
    from d2d.review_policy import transition
    p = sub.add_parser("review-policy",help="propose, activate or retire a scoped AI review rule")
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("action",choices=["propose","activate","retire"])
    p.add_argument("submission",type=Path)
    p.set_defaults(fn=lambda a: print(to_json(transition(a.db,a.action,json.loads(a.submission.read_text())))))

    from d2d.us_refill import command as refill_command
    from d2d.source_review import command as source_review
    p = sub.add_parser("source-review", help="read one pinned PDF page or HTML snapshot offline for human review")
    p.add_argument("kind", choices=("ocr","render"))
    p.add_argument("--cache", required=True, type=Path)
    p.add_argument("--url", required=True)
    p.add_argument("--sha256", required=True)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--page", type=int, default=1)
    p.set_defaults(fn=source_review)
    p = sub.add_parser("us-refill", help="plan or collect missing official URLs from audited batches")
    p.add_argument("--render-report",type=Path,action="append",default=[],
                   help="consider same-issuer article hints from a matching archived shell")
    p.add_argument("--previous-capture", type=Path, action="append", default=[],
                   help="carry earlier reservations and stopped hosts into this collection")
    p.add_argument("--batch", type=Path, action="append", required=True)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--output", type=Path)
    p.add_argument("--max-targets", type=int, default=12)
    p.add_argument("--per-host", type=int, default=2)
    p.add_argument("--seconds", type=int, default=120, help="time slice for starting new source lookups")
    p.set_defaults(fn=refill_command)

    from d2d.forward_coverage import command as coverage_command
    p = sub.add_parser("us-coverage", help="sign independent window answers and score disclosure discovery")
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--cohort",type=Path,default=ROOT/"implementation_handoff/us_forward_discovery/cohort.json")
    actions = p.add_subparsers(dest="action",required=True)
    sign = actions.add_parser("sign")
    sign.add_argument("--issuer-registry",type=Path)
    sign.add_argument("--answer",type=Path,required=True)
    sign.add_argument("--cache",type=Path,required=True,action="append")
    packets = actions.add_parser("packets", help="prepare unsigned source inventories without machine labels")
    packets.add_argument("--issuer-registry",type=Path)
    packets.add_argument("--cache",type=Path,action="append",required=True)
    packets.add_argument("--output",type=Path,required=True)
    score = actions.add_parser("score")
    score.add_argument("--batch",type=Path,action="append",required=True)
    p.set_defaults(fn=coverage_command)

    from d2d.us_monitor import inspect_queue
    p = sub.add_parser("monitor-queue",help="inspect monitoring progress or retry an exhausted window")
    p.add_argument("--root",type=Path,required=True)
    ops = p.add_subparsers(dest="action",required=True)
    ops.add_parser("status")
    ops.add_parser("health", help="bounded operational metrics for the active watchlist")
    retry = ops.add_parser("retry")
    for key in ("ticker","day","reason"):
        retry.add_argument("--"+key,required=True)
    p.set_defaults(fn=lambda a: print(to_json(inspect_queue(a))))
    from datetime import date
    p = sub.add_parser("us-monitor", help="poll completed US disclosure windows and queue official candidates")
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--decisions-db", type=Path, help="synchronize signed corrections to the operational journal")
    p.add_argument("--universe", type=Path, required=True)
    p.add_argument("--start", type=date.fromisoformat, required=True)
    p.add_argument("--through", type=date.fromisoformat)
    p.add_argument("--max-jobs", type=int, default=10)
    p.add_argument("--cohort", type=Path, help="registered issuer CIKs for independent SEC lookup")
    p.add_argument("--reconcile",nargs=2,metavar=("VENDOR_ID","OFFICIAL_ID"),help="registered sources to reconcile each cycle")
    p.add_argument("--vendor-inbox", type=Path, help="trusted directory of normalized vendor claim JSON")
    p.add_argument("--local-model", help="installed loopback Ollama model tag for monitoring")
    p.add_argument("--search-index",choices=("issuer","gdelt"),default="issuer")
    p.add_argument("--web-search",choices=("off","openai"),default="off",help="opt in to bounded OpenAI web discovery")
    p.add_argument("--research-policy", choices=("baseline","rules","agent"), default="agent")
    p.add_argument("--interval", type=int, help="seconds between work slices; omit for a single slice")
    p.add_argument("--issuer-registry", type=Path, help="issuer homepages approved for same-host polling")
    p.add_argument("--live-model", action="store_true")
    p.add_argument("--model-env", type=Path)
    p.add_argument("--total-model-calls", type=int, default=0)
    p.add_argument("--total-model-tokens", type=int, default=0)
    p.set_defaults(fn=cmd_monitor)
    p = sub.add_parser("us-batch", help="resume an offline US dividend research batch")
    p.add_argument("--db", type=Path, required=True)
    actions = p.add_subparsers(dest="action", required=True)
    init = actions.add_parser("init")
    init.add_argument("--ticker", action="append", default=[])
    init.add_argument("--universe", type=Path, help="whitespace-separated tickers")
    init.add_argument("--start", required=True)
    init.add_argument("--end", required=True)
    init.add_argument("--cache", type=Path, action="append", help="repeat for additional pinned snapshot roots")
    init.add_argument("--discovery", type=Path, action="append", default=[], help="same-window replay manifest")
    init.add_argument("--issuer-registry", type=Path)
    init.add_argument("--cohort", type=Path, help="bind a preregistered US window and issuer CIKs to this batch")
    model_mode = init.add_mutually_exclusive_group()
    model_mode.add_argument("--simulate-model", action="store_true")
    model_mode.add_argument("--live-model", action="store_true")
    init.add_argument("--model-env", type=Path)
    run = actions.add_parser("run")
    run.add_argument("--max-jobs", type=int, default=30)
    run.add_argument("--max-seconds", type=float, default=30)
    run.add_argument("--total-model-calls", type=int)
    run.add_argument("--total-model-tokens", type=int)
    run.add_argument("--live-model", action="store_true")
    run.add_argument("--model-env", type=Path)
    run.add_argument("--retry-snapshots", action="store_true")
    actions.add_parser("report")
    p.set_defaults(fn=cmd_us_batch)

    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
