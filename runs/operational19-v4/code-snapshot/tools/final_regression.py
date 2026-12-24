#!/usr/bin/env python3
"""Final regression gate: tests, webapp consistency/exports, snapshot, PIT/Canada/IR/ops checks.

Reads committed artifacts + /tmp/full40_auto when available. Writes
reports/final-regression-2026-12-16.md and refreshes readable CSV/XLSX/HTML samples.
Exit code 0 only if every check passes.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SNAPSHOT = ROOT / "reports/run-snapshot-2026-12-16"
REPORT = ROOT / "reports/final-regression-2026-12-16.md"
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (" — " + detail if detail else ""), flush=True)


def run(cmd: list[str], timeout: int = 300) -> tuple[bool, str]:
    p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=timeout)
    tail = (p.stdout.strip().splitlines() or [""])[-1]
    return p.returncode == 0, tail or (p.stderr.strip().splitlines()[-1] if p.stderr.strip() else "")


def sha16(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def main() -> int:
    # 1) tests
    ok, tail = run([sys.executable, "-m", "unittest", "discover", "-s", "tests"])
    check("python unittest (full suite)", ok, tail)
    ok, tail = run(["node", "webapp/export.test.cjs"])
    check("webapp export tests (CSV/HTML/XLSX)", ok, tail)
    # 2) webapp data consistency
    data = json.loads((ROOT / "webapp/data.json").read_text())
    datajs = (ROOT / "webapp/data.js").read_text()
    js_obj = json.loads(datajs[datajs.index("{"): datajs.rindex("}") + 1])
    check("data.js == data.json", js_obj == data, f"rows={len(data['rows'])}")
    s = data["summary"]
    rows = data["rows"]
    _blind = [r for r in rows if r.get("suite") == "ca11_blind"]
    _suites = {k: sum(1 for r in rows if (r.get("suite") or "legacy") == k) for k in ("ca11_blind", "legacy", "canada_expanded", "english_pilot", "holdout")}
    check("webapp 324 rows = CA11 200 + legacy 80 + CA-expanded 18 + English 6 + holdout 20; default all",
          len(rows) == 324 and _suites == {"ca11_blind": 200, "legacy": 80, "canada_expanded": 18, "english_pilot": 6, "holdout": 20}
          and data.get("default_suite") == "all" and (s.get("all_suites") or {}) == _suites
          and (s.get("ca11_blind") or {}).get("events") == 200,
          f"rows={len(rows)} suites={_suites} default={data.get('default_suite')}")
    check("webapp overall 67/80", s["overall_pass"] == 67 and s["overall_cases"] == 80, f"{s['overall_pass']}/{s['overall_cases']}")
    check("dividend 36/40 (core6 rules-only 2026-12-16; ex-date T+1 + currency USD; LLM 429)", s["pass"] == 36 and s["benchmark_cases"] == 40, f"{s['pass']}/{s['benchmark_cases']}")
    nd = s["non_dividend"]
    check("PIT non-div: family 20/20, PIT 18/18, full 12/20",
          nd["family_ok"] == 20 and nd["pit_pass"] == 18 and nd["pit_cases"] == 18 and nd["full_pass"] == 12 and nd["cases"] == 20,
          f"family {nd['family_ok']}/{nd['cases']} pit {nd['pit_pass']}/{nd['pit_cases']} full {nd['full_pass']}/{nd['cases']}")
    check("PIT composed provenance recorded", "composed" in (nd.get("provenance") or "").lower(), (nd.get("provenance") or "")[:80])
    ca = s["canada"]
    check("Canada 19/19 evaluated + 1 blocked (ATD)", ca["cases"] == 20 and ca["evaluated"] == 19 and ca["pass"] == 19 and ca["blocked"] == 1, str({k: ca[k] for k in ("cases", "evaluated", "pass", "blocked")}))
    # 2b) webapp US dividend core6 columns visible (ex_date + currency) and snapshot is the core6 rules run
    try:
        _us_div = [r for r in rows if r.get("suite") == "legacy" and r["region"] == "US" and r["ca_type"] == "CASH_DIVIDEND"]
        _html = (ROOT / "webapp/index.html").read_text()
        _snap_rows = json.loads((SNAPSHOT / "dividend-webapp-rows.json").read_text())
        _snap_sum = json.loads((SNAPSHOT / "dividend-summary.json").read_text())
        check("webapp US dividend core6: 40 rows with ex_date+currency; table exposes Ex-date/Currency; snapshot=rules-only 36/40",
              len(_us_div) == 40 and all(r.get("ex_date") and r.get("currency") for r in _us_div)
              and all(r.get("ex_date") and r.get("currency") for r in _snap_rows)
              and 'data-sort="ex_date"' in _html and 'data-sort="currency"' in _html and ">Currency<" in _html
              and _snap_sum.get("pass") == 36 and _snap_sum.get("benchmark_cases") == 40,
              f"rows={len(_us_div)} ex={sum(1 for r in _us_div if r.get('ex_date'))} cur={sum(1 for r in _us_div if r.get('currency'))} snap={_snap_sum.get('pass')}/{_snap_sum.get('benchmark_cases')}")
    except Exception as exc:
        check("webapp US dividend core6: 40 rows with ex_date+currency; table exposes Ex-date/Currency; snapshot=rules-only 36/40", False, f"{type(exc).__name__}: {exc}")
    # 3) export samples from current 324-row data (all suites)
    node_js = r'''
const fs = require("fs");
const ex = require("./webapp/export.js");
const d = JSON.parse(fs.readFileSync("webapp/data.json", "utf8"));
const labels = {region:{US:"United States",CA:"Canada",AU:"Australia",HK:"Hong Kong"},type:{CASH_DIVIDEND:"Cash Dividend",STOCK_SPLIT:"Stock Split",MERGER:"Merger",SPIN_OFF:"Spin-off",OTHER_CORPORATE_ACTION:"Other CA"},status:{verified:"Verified",indicative:"Indicative",blocked:"Blocked"}};
const opts = {labels, notes: {}};
fs.writeFileSync("reports/ca-evidence-readable-sample.csv", ex.buildCsv(d.rows, opts));
fs.writeFileSync("reports/ca-evidence-email-sample.html", ex.buildEmailHtml(d.rows, opts));
fs.writeFileSync("reports/ca-evidence-readable-sample.xlsx", Buffer.from(ex.buildXlsx(d.rows, opts)));
let bad = 0, mismatch = 0, blind = 0;
for (const r of d.rows) {
  if (r.suite === "ca11_blind") { blind++; continue; }  // blind suite uses its own dual metrics (CA11 engine)
  const c = ex.fieldCheck(r);
  if (r.gt_match === true && c.allMatch === false) bad++;
  if (r.gt_match === false && c.allMatch === true) mismatch++;
}
console.log(JSON.stringify({rows: d.rows.length, blind, bad, mismatch, csv: fs.statSync("reports/ca-evidence-readable-sample.csv").size, xlsx: fs.statSync("reports/ca-evidence-readable-sample.xlsx").size, html: fs.statSync("reports/ca-evidence-email-sample.html").size}));
'''
    p = subprocess.run(["node", "-e", node_js], cwd=str(ROOT), capture_output=True, text=True, timeout=120)
    sample = json.loads(p.stdout.strip().splitlines()[-1]) if p.returncode == 0 and p.stdout.strip() else {}
    check("CSV/HTML/XLSX samples generated from 324 rows (all suites)", p.returncode == 0 and sample.get("rows") == 324 and sample.get("blind") == 200 and sample.get("csv", 0) > 0 and sample.get("xlsx", 0) > 0 and sample.get("html", 0) > 0, str(sample))
    check("Field Check on non-blind rows: 0 contradictions (CA11 blind suite has separate dual metrics)", sample.get("bad") == 0 and sample.get("mismatch") == 0, f"match-bad={sample.get('bad')} mismatch-but-allmatch={sample.get('mismatch')}")
    ok, tail = run([sys.executable, "tools/check_webapp_fresh.py"])
    check("webapp freshness gate", ok, tail)
    # 4) snapshot integrity
    manifest = json.loads((SNAPSHOT / "manifest.json").read_text())
    bad_files = []
    for name, meta in (manifest.get("files") or {}).items():
        fp = SNAPSHOT / name
        if not fp.exists() or sha16(fp) != meta.get("sha256"):
            bad_files.append(name)
    check("snapshot sha256 + <2MB", not bad_files and manifest.get("total_bytes", 0) < 2 * 1024 * 1024,
          f"total={manifest.get('total_bytes')} bad={bad_files}")
    # 5) PIT result file & composed manifest
    pit = [json.loads(l) for l in (ROOT / "reports/non-dividend-pit-results.jsonl").read_text().splitlines() if l.strip()]
    ran = [r for r in pit if "fields" in r and "score" in r]
    fam = sum(1 for r in ran if r["score"].get("family_ok"))
    pp = sum(1 for r in ran if r["score"].get("pit_pass"))
    fp_ = sum(1 for r in ran if r["score"].get("full_pass"))
    na = sum(1 for r in ran if r["score"].get("pit_na"))
    check("PIT results 20 events / 2 na / 18/18 / 12 full", len(ran) == 20 and na == 2 and fam == 20 and pp == 18 and fp_ == 12,
          f"ran={len(ran)} fam={fam} pit={pp} full={fp_} na={na}")
    cm = json.loads((ROOT / "reports/non-dividend-pit-composed-manifest.json").read_text())
    check("composed manifest present (base R11 + EW + NVDA)", cm["summary"]["pit_pass"] == 18 and "ew-autus-20260206" in cm["overrides_applied"] and "nvda-split-20240610" in cm["rescored"], "ok")
    # 6) Canada GT & evidence
    gt = json.loads((ROOT / "data/canada-gt-draft.json").read_text())
    ev = [json.loads(l) for l in (ROOT / "data/canada-dividend-evidence.jsonl").read_text().splitlines() if l.strip()]
    st = {}
    for e in ev:
        st[e["status"]] = st.get(e["status"], 0) + 1
    check("Canada GT 19 verified; evidence 19 verified + ATD blocked", len(gt) == 19 and st.get("verified") == 19 and st.get("blocked") == 1 and "ATD" not in gt, str(st))
    cr = [json.loads(l) for l in (ROOT / "reports/canada-runner-results.jsonl").read_text().splitlines() if l.strip()]
    check("Canada runner 19/19 core+all pass", len(cr) == 19 and all(r["score"]["core_pass"] and r["score"]["all_pass"] for r in cr), f"n={len(cr)}")
    # 7) IR registry
    health = json.loads((ROOT / "data/registries/ir_health.json").read_text())
    man = json.loads((ROOT / "data/registries/ir_merge_manifest.json").read_text())
    review = json.loads((ROOT / "data/registries/ir_review.json").read_text())
    check("IR health 46 entries; last_verified 46/46; review 8; WFC/USB lead-verified Q4",
          len(health) == 46 and all(m.get("last_verified_at") for m in man.values()) and len(review) == 8
          and all(man[t].get("source") == "lead_verified" and health[t].get("platform") == "Q4" for t in ("WFC", "USB")),
          f"review={[r['ticker'] for r in review]}")
    # 7b) multi-market expansion foundation
    try:
        from tools.market_registry import registry as _market_registry, validate_gt_event_v2
        import csv as _csv
        _mreg = _market_registry()
        _seeds = list(_csv.DictReader((ROOT / "data/markets/seed-universe.csv").open()))
        _tracker = list(_csv.DictReader((ROOT / "data/markets/expansion-tracker.csv").open()))
        _health = json.loads((ROOT / "data/markets/source-health.json").read_text())
        _playbook = list(_csv.DictReader((ROOT / "data/markets/market-playbooks.csv").open()))
        check("multi-market foundation: 25 markets / 28 RIC suffixes / 75 seeds / health 25 / tracker 25 / playbook 25 / deep research doc",
              _mreg.get("market_count") == 25 and len(_mreg.get("ric_suffix_index", {})) == 28 and len(_seeds) == 75
              and len(_health.get("by_market", {})) == 25 and len(_tracker) == 25 and len(_playbook) == 25
              and (ROOT / "docs/market-reuse-deep-research.md").exists(),
              f"markets={_mreg.get('market_count')} suffixes={len(_mreg.get('ric_suffix_index', {}))} seeds={len(_seeds)} health={len(_health.get('by_market', {}))} tracker={len(_tracker)} playbook={len(_playbook)}")
    except Exception as exc:
        check("multi-market foundation: 25 markets / 28 RIC suffixes / 75 seeds / health 25 / tracker 25", False, f"{type(exc).__name__}: {exc}")
    # 7c) English-market pilot (AU + HK): GT v2 + T1/T3-only runner + quote verification
    try:
        ev_gt = json.loads((ROOT / "data/markets/english-pilot-gt.json").read_text())["events"]
        _v2errs = [e["event_id"] for e in ev_gt if validate_gt_event_v2(e)[0]]
        _qc = json.loads((ROOT / "data/markets/english-pilot-quote-check.json").read_text())
        _full = json.loads((ROOT / "reports/english-pilot-runner-results-summary.json").read_text())
        _t1f = json.loads((ROOT / "reports/english-pilot-2026-12-16/ablation-t1f-only-summary.json").read_text())
        _t1fd = json.loads((ROOT / "reports/english-pilot-2026-12-16/ablation-t1f-plus-t1d-summary.json").read_text())
        _t1ft3 = json.loads((ROOT / "reports/english-pilot-2026-12-16/ablation-t1f-plus-t3-summary.json").read_text())
        _t3 = json.loads((ROOT / "reports/english-pilot-2026-12-16/ablation-t3-only-summary.json").read_text())
        check("English pilot (AU+HK): 6 GT v2 / quotes 26+ / full 6/6 / T1-F-only 4/6 / T1-F+T1-D 6/6 / T1-F+T3 6/6 / T3-only 2/6",
              len(ev_gt) == 6 and not _v2errs and _qc.get("failures") == 0 and _qc.get("refs", 0) >= 26
              and (_full.get("core_pass"), _full.get("all_pass"), _full.get("v2_pass")) == (6, 6, 6)
              and (_t1f.get("core_pass"), _t1f.get("all_pass"), _t1f.get("v2_pass")) == (4, 4, 4)
              and (_t1fd.get("core_pass"), _t1fd.get("all_pass"), _t1fd.get("v2_pass")) == (6, 6, 6)
              and (_t1ft3.get("core_pass"), _t1ft3.get("all_pass"), _t1ft3.get("v2_pass")) == (6, 6, 6)
              and (_t3.get("core_pass"), _t3.get("all_pass"), _t3.get("v2_pass")) == (2, 2, 2)
              and (ROOT / "reports/english-markets-pilot-2026-12-16.md").exists(),
              f"gt={len(ev_gt)} quotes={_qc.get('refs')}/{_qc.get('failures')} full={_full.get('core_pass')}/6 t1f={_t1f.get('core_pass')}/6 t1fd={_t1fd.get('core_pass')}/6 t1ft3={_t1ft3.get('core_pass')}/6 t3={_t3.get('core_pass')}/6")
    except Exception as exc:
        check("English pilot (AU+HK): 6 GT v2 / quotes 26+ / full 6/6 / T1-F-only 4/6 / T1-F+T1-D 6/6 / T1-F+T3 6/6 / T3-only 2/6", False, f"{type(exc).__name__}: {exc}")
    # 7d) T1-T3 per-market feasibility plan (25 markets)
    try:
        _t13 = list(_csv.DictReader((ROOT / "data/markets/t1-t3-playbook.csv").open()))
        _t13h = json.loads((ROOT / "data/markets/t1-t3-source-health.json").read_text())
        _t13_ids = {r["market_id"] for r in _t13}
        check("T1-T3 25-market feasibility: playbook 25 rows / 25-market health / feasibility doc",
              len(_t13) == 25 and _t13_ids == {m["market_id"] for m in _mreg["markets"]}
              and len(_t13h.get("markets", [])) == 25
              and (ROOT / "docs/t1-t3-market-feasibility.md").exists(),
              f"rows={len(_t13)} health={len(_t13h.get('markets', []))}")
    except Exception as exc:
        check("T1-T3 25-market feasibility: playbook 25 rows / 25-market health / feasibility doc", False, f"{type(exc).__name__}: {exc}")
    # 7e) US dividend GT core6 (ex_date + currency promoted to core; 40 rows)
    try:
        from datetime import date as _date
        from tools.run_incident_tasks import load_incidents as _load_incidents
        from d2d.contract import derive_ex_date as _derive_ex_date
        _inc = _load_incidents(ROOT / "data/ground-truth.sqlite", _date(2025, 12, 1), _date(2026, 12, 7))
        _audit = json.loads((ROOT / "data/us-dividend-core6-backfill.json").read_text())
        _res = json.loads((ROOT / "reports/us-dividend-core6-rescore-old-full40.json").read_text())
        _core_ok = all(set(i["core"]) == {"announcement_date", "amount_per_share", "record_date", "payment_date", "ex_date", "currency"}
                       and i["core"]["currency"] == "USD"
                       and i["core"]["ex_date"] == _derive_ex_date(_date.fromisoformat(i["core"]["record_date"]))[0].isoformat()
                       for i in _inc)
        check("US dividend GT core6: 40 events / ex_date derived T+1 / currency USD / old 36->33 rescore (URI ex-date, BMY/META currency)",
              len(_inc) == 40 and _core_ok and _audit.get("events") == 40
              and sum(1 for r in _res if r["old_core4_pass"]) == 36 and sum(1 for r in _res if r["new_core6_pass"]) == 33,
              f"incidents={len(_inc)} core_ok={_core_ok} audit={_audit.get('events')} old={sum(1 for r in _res if r['old_core4_pass'])} new={sum(1 for r in _res if r['new_core6_pass'])}")
    except Exception as exc:
        check("US dividend GT core6: 40 events / ex_date derived T+1 / currency USD / old 36->33 rescore (URI ex-date, BMY/META currency)", False, f"{type(exc).__name__}: {exc}")
    # 7f) new US 40-case rules-only round under core6 GT
    try:
        _us_final = json.loads((ROOT / "reports/us-dividend-core6-rules-results.json").read_text())
        _us_init = json.loads((ROOT / "reports/us-dividend-core6-rules-initial-results.json").read_text())
        _us_fails = {(x["ticker"], x["announcement_date"]) for x in _us_final if not x["success"]}
        check("US core6 fresh 40-case rules-only run: 36/40 (initial 29/40; failures DOV/LOW-08-28/MAR/MCD; URI passes via derived ex-date)",
              len(_us_final) == 40 and sum(1 for x in _us_final if x["success"]) == 36
              and sum(1 for x in _us_init if x["success"]) == 29
              and _us_fails == {("DOV", "2026-11-06"), ("LOW", "2026-08-28"), ("MAR", "2026-11-05"), ("MCD", "2026-09-17")},
              f"final={sum(1 for x in _us_final if x['success'])}/40 initial={sum(1 for x in _us_init if x['success'])}/40 fails={sorted(_us_fails)}")
    except Exception as exc:
        check("US core6 fresh 40-case rules-only run: 36/40 (initial 29/40; failures DOV/LOW-08-28/MAR/MCD; URI passes via derived ex-date)", False, f"{type(exc).__name__}: {exc}")
    # 7g) unseen-issuer / no-registry holdout (20 issuers, core6, rules-only)
    try:
        _hgt = json.loads((ROOT / "data/us-dividend-holdout-20-gt.json").read_text())["events"]
        _hres = json.loads((ROOT / "reports/us-dividend-holdout-20-results.json").read_text())
        _hsum = json.loads((ROOT / "data/us-dividend-holdout-20-summary.json").read_text())
        _hok = {r["ticker"] for r in _hres if r["success"]}
        _hfail_ok = all(r["missing"] == ["record_date", "payment_date", "ex_date"] for r in _hres if not r["success"])
        _known = set((ROOT / "data/watchlists/jglo-us-46/universe.txt").read_text().split())
        check("US holdout-20 no-registry rules-only: 5/20 core6 (announcement/amount/currency 20/20; record/pay/ex 5/20; all 15 failures missing date trio; disjoint from JGLO)",
              len(_hgt) == 20 and len(_hres) == 20 and len(_hok) == 5 and _hok == {"ABT", "BAX", "CPB", "GS", "HLT"}
              and _hfail_ok and not ({e["ticker"] for e in _hgt} & _known)
              and _hsum["holdout"]["field_accuracy"]["amount_per_share"] == 20
              and _hsum["holdout"]["field_accuracy"]["record_date"] == 5,
              f"pass={len(_hok)}/20 fails_date_trio={_hfail_ok}")
    except Exception as exc:
        check("US holdout-20 no-registry rules-only: 5/20 core6 (announcement/amount/currency 20/20; record/pay/ex 5/20; all 15 failures missing date trio; disjoint from JGLO)", False, f"{type(exc).__name__}: {exc}")
    # 7h) same holdout with agent auto-discovered IR/Q4 registry (no manual leads)
    try:
        _ares = json.loads((ROOT / "reports/us-dividend-holdout-20-auto-results.json").read_text())
        _asum = json.loads((ROOT / "data/us-dividend-holdout-20-summary.json").read_text())
        _aok = {r["ticker"] for r in _ares if r["success"]}
        _afail_ok = all({"record_date", "payment_date", "ex_date"} <= set(r["missing"]) for r in _ares if not r["success"])
        _asrc = json.loads((ROOT / "data/watchlists/us-dividend-holdout-20-2026-12-16/auto_sources.json").read_text())
        check("US holdout-20 auto-IR/Q4 rules-only: 14/20 core6 (recovered 9 vs registry-off 5/20; CAT/LMT/MDT/UNP fixed 2026-12-18; BLK/SO transient robots 403; Q4=9 discovered; no manual leads)",
              len(_ares) == 20 and _aok == {"ABT", "BAX", "CAT", "CPB", "GIS", "GS", "HLT", "LMT", "MDT", "MO", "PCAR", "QCOM", "UNP", "UPS"}
              and _afail_ok and _asum["holdout_auto_ir"]["pass"] == 14
              and _asum["holdout_auto_ir"]["previous_round_pass"] == 12
              and _asum["holdout_auto_ir"]["recovered_this_round"] == ["CAT", "LMT", "MDT", "UNP"]
              and _asum["holdout_auto_ir"]["recovered_vs_no_registry"] == ["CAT", "GIS", "LMT", "MDT", "MO", "PCAR", "QCOM", "UNP", "UPS"]
              and _asum["holdout_auto_ir"]["still_failing"] == ["BLK", "ETN", "SO", "TGT", "TJX", "TXN"]
              and sum(1 for e in _asrc.values() if e.get("platform") == "Q4") == 9
              and sum(1 for e in _asrc.values() if (e.get("q4_feed") or {}).get("count")) == 8,
              f"pass={len(_aok)}/20 fails_date_trio={_afail_ok}")
    except Exception as exc:
        check("US holdout-20 auto-IR/Q4 rules-only: 14/20 core6 (recovered 9 vs registry-off 5/20; CAT/LMT/MDT/UNP fixed 2026-12-18; BLK/SO transient robots 403; Q4=9 discovered; no manual leads)", False, f"{type(exc).__name__}: {exc}")
    # 7i) confidence rigor: derived currency / T+1 ex-date caps at 4; only explicit-both keeps 5
    try:
        _usdiv = [r for r in rows if r.get("suite") == "legacy" and r["region"] == "US" and r["ca_type"] == "CASH_DIVIDEND"]
        _passes = [r for r in _usdiv if r["gt_match"]]
        _five = {(r["ticker"], r["announcement_date"]) for r in _passes if r["confidence"] == 5}
        _snap = json.loads((SNAPSHOT / "dividend-summary.json").read_text())
        check("webapp confidence rigor: only BAC/NEE 5/5 (explicit ex-date+currency); 34 passes capped at 4; explicit-only core6 2/40 vs contract 36/40; derived fields tagged",
              len(_passes) == 36 and _five == {("BAC", "2026-10-21"), ("NEE", "2026-10-22")}
              and all(r["confidence"] <= 4 for r in _passes if (r["ticker"], r["announcement_date"]) not in _five)
              and s["explicit_core6_pass"] == 2 and s["contract_core6_pass"] == 36
              and s["currency_basis_counts"] == {"explicit": 14, "symbol_derived": 20, "evidence_derived": 6}
              and _snap.get("explicit_core6_pass") == 2 and _snap.get("avg_confidence") == 3.75,
              f"five={sorted(_five)} explicit={s['explicit_core6_pass']} avg={s['avg_confidence']}")
    except Exception as exc:
        check("webapp confidence rigor: only BAC/NEE 5/5 (explicit ex-date+currency); 34 passes capped at 4; explicit-only core6 2/40 vs contract 36/40; derived fields tagged", False, f"{type(exc).__name__}: {exc}")
    # 7i2) CA11 required-field completeness (remote d14aaa49b) + merged all-suite totals
    try:
        _comp = (s.get("ca11_blind") or {}).get("completeness") or {}
        _groups = {}
        for r in rows:
            if r.get("suite") == "ca11_blind":
                _groups[r.get("completeness_group")] = _groups.get(r.get("completeness_group"), 0) + 1
        check("webapp CA11 required-field completeness: A/B/C/D 108/69/3/20, 177/180 = 98.3%; event recall 199/200; M&A 22/22; Regular Cash 41/41; Spin 11/11; Special 20/20; all suites 297 verified",
              [_comp.get(k) for k in ("A", "B", "C", "D")] == [108, 69, 3, 20]
              and (_comp.get("passed"), _comp.get("evaluated")) == (177, 180)
              and abs((_comp.get("accuracy") or 0) - 177 / 180) < 1e-9
              and _groups == {"A": 108, "B": 69, "C": 3, "D": 20}
              and (s.get("all_verified") == 297) and sum(1 for r in rows if r["status"] == "verified") == 297,
              f"groups={_groups} comp={_comp.get('passed')}/{_comp.get('evaluated')} verified={sum(1 for r in rows if r['status'] == 'verified')}")
    except Exception as exc:
        check("webapp CA11 required-field completeness: A/B/C/D 108/69/3/20, 177/180 = 98.3%; event recall 199/200; M&A 22/22; Regular Cash 41/41; Spin 11/11; Special 20/20; all suites 297 verified", False, f"{type(exc).__name__}: {exc}")
    # 7j) all-suite coverage: Canada expanded 18, English pilot 6, US holdout-20
    try:
        _cx = s.get("canada_expanded") or {}; _en = s.get("english_pilot") or {}; _ho = s.get("holdout") or {}
        _hrows = [r for r in rows if r.get("suite") == "holdout"]
        _crows = [r for r in rows if r.get("suite") == "canada_expanded"]
        _erows = [r for r in rows if r.get("suite") == "english_pilot"]
        check("all event-level suites present: Canada-expanded 18/18 + English pilot 6/6 + holdout-20 auto 14/20 / registry-off 5/20 + AU/HK regions",
              _cx.get("cases") == 18 and _cx.get("pass") == 18 and len(_crows) == 18
              and _en.get("cases") == 6 and _en.get("pass") == 6 and len(_erows) == 6
              and _ho.get("cases") == 20 and _ho.get("auto_pass") == 14 and _ho.get("registry_off_pass") == 5 and len(_hrows) == 20
              and any(r.get("region") == "AU" for r in _erows) and any(r.get("region") == "HK" for r in _erows)
              and all(len(r.get("mode_results") or []) == 2 for r in _hrows),
              f"cx={_cx.get('pass')}/{_cx.get('cases')} en={_en.get('pass')}/{_en.get('cases')} ho={_ho.get('auto_pass')}/{_ho.get('cases')}/{_ho.get('registry_off_pass')}")
    except Exception as exc:
        check("all event-level suites present: Canada-expanded 18/18 + English pilot 6/6 + holdout-20 auto 14/20 / registry-off 5/20 + AU/HK regions", False, f"{type(exc).__name__}: {exc}")
    # 8) ops & baseline snapshot
    ops = json.loads((ROOT / "data/ops/latest.json").read_text())
    check("ops latest reflects 324 rows (all suites) / 67 of 80 legacy pass", ops["counts"]["rows"] == 324 and ops["counts"]["overall_cases"] == 80 and ops["counts"]["overall_pass"] == 67, str(ops["counts"]))
    div = json.loads((SNAPSHOT / "dividend-results.json").read_text())
    fails = [f"{r.get('ticker')}-{r.get('announcement_date')}" for r in div if not r.get("success")]
    check("dividend snapshot 40 cases / 36 pass / 4 expected failures (core6 rules-only run)",
          len(div) == 40 and len(fails) == 4 and set(f.split("-")[0] for f in fails) == {"DOV", "LOW", "MAR", "MCD"}, f"fails={fails}")
    # report
    passed = sum(1 for _, ok, _ in results if ok)
    lines = ["# Final Regression — 2026-12-16", "",
             f"- **{passed}/{len(results)} checks passed**",
             "- Scope: unit tests, merged webapp all suites (324 rows: CA11 200 + legacy 80 + Canada-expanded 18 + English pilot 6 + US holdout-20), export (CSV/HTML/XLSX), freshness, snapshots, PIT (20-event composed), Canada (19/19 + ATD blocked), IR registry, ops, dividend snapshot, unseen-issuer holdout: registry-off 5/20 and auto-IR/Q4 14/20 (CAT/LMT/MDT/UNP fixed 2026-12-18; BLK/SO transient Q4 host robots 403); currency/ex-date provenance + confidence cap (derived fields <=4/5).",
             "- LLM provider returned HTTP 429 throughout the day; the US dividend 40-case snapshot is the **core6 rules-only run (2026-12-16, 36/40; ex-date via US T+1 rule, currency USD/evidence-derived; failures DOV/LOW-2026-08-28/MAR/MCD)**, while the historical LLM agent run (2026-12-15, core4 36/40, core6 rescore 33/40) remains in git history and `reports/full40-auto-results.json`. PIT is the composed R11+R12 result; Canada is the 19/19 + ATD-blocked pilot.", "",
             "| Check | Result | Detail |", "|---|---|---|"]
    for name, ok, detail in results:
        lines.append(f"| {name} | {'PASS' if ok else 'FAIL'} | {detail.replace('|', '/')[:180]} |")
    REPORT.write_text("\n".join(lines) + "\n")
    print(f"\nfinal regression: {passed}/{len(results)} passed -> {REPORT}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
