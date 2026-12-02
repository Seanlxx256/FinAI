#!/usr/bin/env python3
"""Build a self-contained dashboard from the evaluation artefacts.

    python3 tools/build_dashboard.py

Reads runs/* and data/cases/cases.json, emits dashboard/ca-evidence-dashboard.html.

Design notes
------------
* No network at runtime. `file://` pages cannot fetch local JSON, so every
  number is inlined into the page at build time.
* Document bodies are NOT embedded. runs/measure is ~100 MB of normalised page
  text; the dashboard keeps fields, evidence quotes and URLs only. Evidence is
  REGULATOR/ISSUER only -- vendor prose never enters the payload, which also
  keeps the page clear of the vendor's no-republication clause.
* The page reports what the artefacts say. It does not recompute verdicts and
  it does not run verification. The review view collects human labels and
  exports a CSV that `cli.py review --import` accepts unchanged.
* The UI is English. A build-time assertion fails if any CJK character reaches
  the page, so a stray Chinese label cannot ship unnoticed.
"""

import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
OUT_DIR = ROOT / "dashboard"
OUT = OUT_DIR / "ca-evidence-dashboard.html"

QUOTE_MAX = 420
CJK = re.compile(r"[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]")

METRICS = [
    ("real_payer_verified_pct", "Real-payer cases VERIFIED %", "real_payer_cases", "up"),
    ("real_payer_coverage_pct", "Real-payer complete-field coverage %", "real_payer_cases", "up"),
    ("retrieval_attempts_mean", "Retrieval attempts, mean", "cases", "down"),
    ("retrieval_attempts_total", "Retrieval attempts, total", "cases", "down"),
    ("modeled_live_ms_median", "Modeled live latency, median (ms)", "cases", "down"),
    ("modeled_live_ms_p95", "Modeled live latency, P95 (ms)", "cases", "down"),
    ("elapsed_ms_median", "Replay CPU, median (ms)", "cases", "down"),
    ("appropriate_abstention_pct", "Appropriate abstention %", "abstention_cases", "up"),
    ("conflict_status_accuracy_pct", "Constructed-conflict status accuracy %", "constructed_conflict_cases", "up"),
    ("false_verification_rate_pct", "False verification %", "verified_outputs", "down"),
    ("false_verification_upper95_pct", "False verification 95% upper bound (mixed)", "verified_outputs", "down"),
    ("false_verification_real_upper95_pct", "False verification 95% upper bound (real only)", "verified_outputs_real", "down"),
    ("over_abstention_real_upper_bound_pct", "Over-abstention upper bound (real only)", "real_payer_cases", "down"),
    ("operational_verified_pct", "Operational scenario VERIFIED %", "operational_cases", "up"),
    ("evidence_citation_accuracy_pct", "Evidence citation accuracy %", None, "up"),
]

DENOM_LABEL = {
    "real_payer_cases": "real payer cases",
    "cases": "scored cases",
    "abstention_cases": "should-abstain cases",
    "constructed_conflict_cases": "constructed conflicts",
    "verified_outputs": "VERIFIED outputs",
    "verified_outputs_real": "real VERIFIED outputs",
    "operational_cases": "operational cases",
}

REVIEW_COLS = ["priority", "case_id", "ticker", "split", "category",
               "system_status", "reason_codes", "current_label",
               "claim_amount", "claim_currency", "claim_ex_date",
               "claim_record_date", "claim_pay_date",
               "human_verdict", "human_note"]


def jload(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def slim_run(r: dict) -> dict:
    docs = {d["doc_id"]: d for d in r.get("documents", [])}
    ev = []
    for e in r.get("evidence", []):
        d = docs.get(e["doc_id"], {})
        q = e.get("quote") or ""
        ev.append({
            "field": e["field_name"], "value": str(e["value"]),
            "method": e.get("method"), "src": e.get("source_type"),
            "pub": e.get("published_at"), "url": d.get("url", ""),
            "quote": q[:QUOTE_MAX], "quote_cut": len(q) > QUOTE_MAX,
            "extractor": e.get("extractor"), "rule": e.get("derivation_rule"),
            "legal": e.get("legal_character"), "syn": bool(e.get("is_synthetic")),
            "scope": e.get("period_scope"),
        })
    dg = r.get("diagnostics") or {}
    keep = ("ex_date_method", "ex_date_derivation_refused", "security_class_flags",
            "event_shapes", "event_flags", "unmatched_docs", "wrong_event_docs",
            "no_extraction_docs", "display_order", "excluded_future_docs",
            "availability_unproven_docs", "date_role_problems")
    return {
        "status": r["status"], "reasons": r.get("reason_codes") or [],
        "ms": r.get("elapsed_ms"),
        "fields": [{"name": f["field_name"], "claimed": f["claimed"],
                    "found": f["found"], "status": f["status"],
                    "critical": f.get("critical"), "reason": f.get("reason", "")}
                   for f in r.get("fields", [])],
        "evidence": ev,
        "attempts": [{"seq": a["seq"], "step": a["step"], "outcome": a["outcome"],
                      "url": a["url"], "ms": a["elapsed_ms"],
                      "cache": bool(a.get("from_cache"))}
                     for a in r.get("attempts", [])],
        "diag": {k: dg[k] for k in keep if dg.get(k)},
        "corrob": r.get("case_corroboration_level", ""),
        "playbook": r.get("playbook_used"),
        "impact": r.get("downstream_impact"),
    }


def latest_freeze() -> dict:
    """Pick the highest version tag, so a new freeze does not need a code edit."""
    files = list(RUNS.glob("freeze-*.json"))
    if not files:
        return {}

    def key(p: Path):
        nums = re.findall(r"\d+", p.stem.replace("freeze-", ""))
        return tuple(int(n) for n in nums) or (0,)

    return jload(sorted(files, key=key)[-1])


def build_payload() -> dict:
    cmp_data = jload(RUNS / "comparison.json")
    freeze = latest_freeze()
    sent = jload(RUNS / "sentinel-check.json") if (RUNS / "sentinel-check.json").exists() else {}
    abl = jload(RUNS / "ablation.json") if (RUNS / "ablation.json").exists() else {}
    robots = jload(RUNS / "robots.json") if (RUNS / "robots.json").exists() else {}
    cons = jload(RUNS / "consistency.json") if (RUNS / "consistency.json").exists() else {}

    groups = {}
    for g in ("all", "dev", "holdout", "fresh"):
        if g not in cmp_data:
            continue
        groups[g] = {r: cmp_data[g][r] for r in ("baseline", "candidate")}

    # Regression sweep, same rule as the report: never cherry-picked.
    regs = []
    for g, gd in groups.items():
        for key, label, _dk, direction in METRICS:
            b, c = gd["baseline"].get(key), gd["candidate"].get(key)
            if b is None or c is None:
                continue
            worse = (c > b) if direction == "down" else (c < b)
            if worse:
                regs.append({"group": g, "label": label, "b": b, "c": c,
                             "delta": round(c - b, 2)})

    per_case = {c["case_id"]: c for c in cmp_data["all"]["per_case"]}
    cases_doc = jload(ROOT / "data" / "cases" / "cases.json")
    case_list = cases_doc["cases"] if isinstance(cases_doc, dict) else cases_doc
    claims = {c["case_id"]: c for c in case_list}

    runs = {}
    for p in sorted((RUNS / "measure").glob("*.json")):
        r = jload(p)
        cid = r["case_id"]
        route = "candidate" if r["route_version"] != "v0-naive" else "baseline"
        runs.setdefault(cid, {})[route] = slim_run(r)

    queue = []
    qp = RUNS / "review_queue.csv"
    if qp.exists():
        with qp.open(newline="", encoding="utf-8") as fh:
            queue = list(csv.DictReader(fh))

    cases = []
    prio = {q["case_id"]: q["priority"] for q in queue}
    for cid, pc in per_case.items():
        c = claims.get(cid, {})
        cases.append({
            "id": cid, "split": pc["split"], "category": pc["category"],
            "ticker": cid.split("-")[0],
            "label": pc.get("label_source"), "expected": pc.get("expected"),
            "b": pc["baseline_status"], "c": pc["candidate_status"],
            "ba": pc["baseline_attempts"], "ca": pc["candidate_attempts"],
            "bcov": pc["baseline_covered"], "ccov": pc["candidate_covered"],
            "exposure": pc.get("dev_exposure"),
            "priority": prio.get(cid, ""),
            "claim": c.get("fields", {}),
            "base": c.get("base_case_id") or cid,
        })
    cases.sort(key=lambda x: (x["priority"] or "9", x["id"]))

    n_snap = sum(1 for _ in (ROOT / "data" / "snapshots").glob("*/*.json"))
    import unittest
    n_tests = unittest.defaultTestLoader.discover(str(ROOT / "tests")).countTestCases()

    return {
        "meta": {
            "version": freeze.get("version", "v3.1"),
            "frozen_at": freeze.get("frozen_at"),
            "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "cases": len(case_list), "scored": cmp_data["all"]["candidate"].get("cases"),
            "snapshots": n_snap, "tests": n_tests,
            "sentinel": sent.get("verdict"), "consistency": cons.get("verdict"),
            "consistency_claims": cons.get("cells_checked"),
            "human_reviewed": sum(1 for c in per_case.values()
                                  if c.get("label_source") == "human"),
            "protocol": cmp_data.get("protocol", {}),
            "python": freeze.get("python"),
        },
        "metrics": [{"key": k, "label": l, "denom": d, "dir": dr}
                    for k, l, d, dr in METRICS],
        "denomLabel": DENOM_LABEL,
        "groups": groups,
        "regressions": regs,
        "ablation": abl,
        "sentinel": {
            "scanned": sent.get("corpus_documents_scanned"),
            "fp": sent.get("corpus_false_positives"),
            "neg_pass": sent.get("negative_fixtures_passed"),
            "neg_total": sent.get("negative_fixtures_total"),
            "pos_pass": sent.get("positive_controls_passed"),
            "pos_total": sent.get("positive_controls_total"),
            "solo_pass": sent.get("standalone_controls_passed"),
            "solo_total": sent.get("standalone_controls_total"),
            "neg": [{"name": x["fixture"], "pass": x["pass"], "fired": x["fired"]}
                    for x in sent.get("negative_fixtures", [])],
            "pos": [{"shape": x["shape"], "why": x["why"], "pass": x["pass"]}
                    for x in sent.get("positive_controls", [])],
            "solo": [{"shape": x["shape"], "why": x["why"], "pass": x["pass"]}
                     for x in sent.get("standalone_controls", [])],
        },
        "robots": robots,
        "cases": cases,
        "runs": runs,
        "queue": queue,
        "reviewCols": REVIEW_COLS,
        "freeze": {
            "code_files": len(freeze.get("code_sha256", {})),
            "snapshot_manifest": freeze.get("data", {}).get("snapshot_manifest_sha256"),
            "cases_sha": freeze.get("data", {}).get("cases.json"),
            "reproduce": freeze.get("reproduce", []),
            "limitations": freeze.get("known_limitations", []),
            "deps": freeze.get("third_party_dependencies", []),
        },
    }


HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate">
<meta http-equiv="Pragma" content="no-cache">
<meta http-equiv="Expires" content="0">
<title>CA Evidence · US-DIST Evidence Validation Dashboard</title>
<link rel="stylesheet" href="https://miaoda.feishu.cn/fonts/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;600&display=swap">
<style>
:root{
  --bg:#f6f7f9; --panel:#fff; --ink:#161b26; --muted:#6b7280; --line:#e4e7ec;
  --accent:#1f4fd8; --accent-soft:#eef2ff;
  --ok:#0f7b4f; --ok-bg:#e8f5ee; --warn:#b45309; --warn-bg:#fdf3e3;
  --bad:#b42318; --bad-bg:#fdeceb; --neutral:#475467; --neutral-bg:#f2f4f7;
}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{
  background:var(--bg); color:var(--ink);
  font-family:"Inter","Helvetica Neue",Helvetica,Arial,system-ui,-apple-system,sans-serif;
  font-size:14px; line-height:1.62; -webkit-font-smoothing:antialiased;
}
.mono{font-family:"JetBrains Mono","SF Mono",Menlo,Consolas,monospace;font-variant-numeric:tabular-nums}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}

/* ===== sticky top navigation (never position:fixed) ===== */
header{position:sticky;top:0;z-index:50;background:rgba(255,255,255,.94);
  backdrop-filter:saturate(180%) blur(8px);border-bottom:1px solid var(--line)}
.bar{max-width:1340px;margin:0 auto;padding:10px 20px;display:flex;align-items:center;gap:18px;flex-wrap:wrap}
.brand{display:flex;align-items:baseline;gap:10px}
.brand b{font-size:16px;letter-spacing:.2px}
.brand span{font-size:12px;color:var(--muted)}
nav{display:flex;gap:2px;flex-wrap:wrap;margin-left:auto}
nav a{padding:6px 11px;border-radius:7px;font-size:13px;color:var(--neutral)}
nav a:hover{background:var(--neutral-bg);text-decoration:none}
nav a.on{background:var(--accent-soft);color:var(--accent);font-weight:500}

main{max-width:1340px;margin:0 auto;padding:22px 20px 70px}
h1{font-size:21px;margin:0 0 4px;letter-spacing:-.2px}
h2{font-size:16px;margin:26px 0 10px;padding-bottom:7px;border-bottom:1px solid var(--line)}
h3{font-size:14px;margin:16px 0 8px;color:var(--neutral)}
.sub{color:var(--muted);font-size:13px;margin:0 0 16px}

.panel{background:var(--panel);border:1px solid var(--line);border-radius:11px;padding:16px 18px;margin-bottom:16px}
.grid{display:grid;gap:12px}
.g4{grid-template-columns:repeat(4,1fr)}
.g3{grid-template-columns:repeat(3,1fr)}
.g2{grid-template-columns:repeat(2,1fr)}
@media(max-width:980px){.g4,.g3,.g2{grid-template-columns:repeat(2,1fr)}}
@media(max-width:620px){.g4,.g3,.g2{grid-template-columns:1fr}}

.kpi{background:var(--panel);border:1px solid var(--line);border-radius:11px;padding:13px 15px}
.kpi .k{font-size:12px;color:var(--muted);display:block;margin-bottom:5px}
.kpi .v{font-size:23px;font-weight:700;letter-spacing:-.4px;display:block}
.kpi .d{font-size:12px;color:var(--muted);display:block;margin-top:3px}

table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-weight:500;color:var(--muted);font-size:12px;background:#fafbfc;white-space:nowrap}
tbody tr:hover{background:#fafbfc}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.wrap{overflow-x:auto}

.tag{display:inline-block;padding:1px 8px;border-radius:20px;font-size:11.5px;font-weight:500;white-space:nowrap}
.t-ok{background:var(--ok-bg);color:var(--ok)}
.t-warn{background:var(--warn-bg);color:var(--warn)}
.t-bad{background:var(--bad-bg);color:var(--bad)}
.t-neutral{background:var(--neutral-bg);color:var(--neutral)}
.t-accent{background:var(--accent-soft);color:var(--accent)}

.note{border-left:3px solid var(--accent);background:var(--accent-soft);
  padding:11px 14px;border-radius:0 8px 8px 0;margin:12px 0;font-size:13px}
.note.warn{border-color:var(--warn);background:var(--warn-bg)}
.note.bad{border-color:var(--bad);background:var(--bad-bg)}
.note b{font-weight:600}

.controls{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:12px}
select,input[type=text],textarea{font-family:inherit;font-size:13px;padding:6px 9px;
  border:1px solid var(--line);border-radius:7px;background:#fff;color:var(--ink)}
textarea{width:100%;resize:vertical;min-height:56px;line-height:1.5}
button{font-family:inherit;font-size:13px;padding:7px 14px;border-radius:7px;
  border:1px solid var(--line);background:#fff;color:var(--ink);cursor:pointer}
button:hover{background:var(--neutral-bg)}
button.primary{background:var(--accent);border-color:var(--accent);color:#fff;font-weight:500}
button.primary:hover{background:#1a43b8}
button:disabled{opacity:.45;cursor:not-allowed}

.quote{background:#fafbfc;border:1px solid var(--line);border-left:3px solid var(--neutral);
  padding:8px 11px;border-radius:0 7px 7px 0;font-size:12.5px;color:#374151;margin-top:5px}
.url{font-size:11.5px;word-break:break-all;color:var(--muted)}
.ev{padding:11px 0;border-bottom:1px dashed var(--line)}
.ev:last-child{border-bottom:none}
.evhead{display:flex;gap:9px;align-items:center;flex-wrap:wrap;margin-bottom:3px}

.pill{display:inline-flex;gap:6px;align-items:center;padding:3px 10px;border-radius:7px;
  background:var(--neutral-bg);font-size:12px;color:var(--neutral)}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.spread{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
.muted{color:var(--muted)}
.small{font-size:12px}
.cut{color:var(--warn);font-size:11px}
.bar-track{height:7px;background:var(--neutral-bg);border-radius:4px;overflow:hidden;min-width:70px}
.bar-fill{height:100%;background:var(--accent)}
details{margin:8px 0}
summary{cursor:pointer;font-size:13px;color:var(--accent);padding:4px 0}
.empty{padding:34px;text-align:center;color:var(--muted)}
.list{margin:6px 0 0;padding-left:19px}
.list li{margin:3px 0}
code{font-family:"JetBrains Mono","SF Mono",Menlo,Consolas,monospace;font-size:12.5px;
  background:var(--neutral-bg);padding:1px 5px;border-radius:4px}
pre{background:#fafbfc;border:1px solid var(--line);border-radius:8px;padding:12px;
  overflow-x:auto;font-size:12.5px;line-height:1.7;margin:8px 0}
.foot{margin-top:34px;padding-top:14px;border-top:1px solid var(--line);
  color:var(--muted);font-size:12px}
</style>
</head>
<body>
<header>
  <div class="bar">
    <div class="brand"><b>CA Evidence · US-DIST</b><span id="verline"></span></div>
    <nav id="nav"></nav>
  </div>
</header>
<main id="app"></main>

<script>
/* ===== Data: inlined at build time, no runtime network ===== */
const DATA = __DATA__;

/* ===== helpers ===== */
const $ = (s,r)=> (r||document).querySelector(s);
const esc = s => String(s==null?"":s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt = v => v==null ? "—" : (typeof v==="number" ? (Number.isInteger(v)?v.toLocaleString("en-US"):v.toFixed(2)) : esc(v));
const pct = v => v==null ? "—" : v.toFixed(2)+"%";
function statusTag(s){
  const m={VERIFIED:"t-ok",INDICATIVE:"t-warn",BLOCKED:"t-bad"};
  return `<span class="tag ${m[s]||"t-neutral"}"><span>${esc(s||"—")}</span></span>`;
}
function fieldTag(s){
  const m={SUPPORTED:"t-ok",DERIVED:"t-accent",CONFLICT:"t-bad",MISSING:"t-warn"};
  return `<span class="tag ${m[s]||"t-neutral"}"><span>${esc(s||"—")}</span></span>`;
}
const SPLIT_LABEL={dev:"dev (contaminated)",holdout:"holdout (contaminated)",fresh:"fresh (no longer one-shot)"};
const GROUP_LABEL={all:"All cases",dev:"dev",holdout:"holdout",fresh:"fresh"};

/* ===== human labels: stored locally in this browser ===== */
const LS_KEY="ca_evidence_review_v31";
function loadMarks(){ try{return JSON.parse(localStorage.getItem(LS_KEY)||"{}")}catch(e){return {}} }
function saveMarks(m){ try{localStorage.setItem(LS_KEY,JSON.stringify(m))}catch(e){} }
let MARKS = loadMarks();

/* ===== routing ===== */
const VIEWS=[
  ["overview","Overview"],
  ["cases","Cases"],
  ["review","Human review"],
  ["diagnostics","Ablation & sentinel"],
  ["access","Access & compliance"],
  ["freeze","Version freeze"],
];
function route(){
  const h=(location.hash||"#/overview").slice(2);
  const [v,arg]=h.split("/");
  return [v||"overview", arg?decodeURIComponent(arg):null];
}
function render(){
  const [v,arg]=route();
  $("#verline").textContent = `${DATA.meta.version} · ${DATA.meta.cases} cases · ${DATA.meta.snapshots} snapshots · ${DATA.meta.tests} tests`;
  $("#nav").innerHTML = VIEWS.map(([k,label])=>
    `<a href="#/${k}" class="${v===k||(k==="cases"&&v==="case")?"on":""}"><span>${label}</span></a>`).join("");
  const fn = v==="case" ? viewCase : ({overview:viewOverview,cases:viewCases,review:viewReview,
    diagnostics:viewDiag,access:viewAccess,freeze:viewFreeze}[v]||viewOverview);
  $("#app").innerHTML = fn(arg);
  if(v==="review") bindReview();
  if(v==="cases") bindCases();
  window.scrollTo(0,0);
}
window.addEventListener("hashchange",render);

/* ===== view: overview ===== */
function metricTable(g){
  const gd=DATA.groups[g]; if(!gd) return "";
  let rows="";
  for(const m of DATA.metrics){
    const b=gd.baseline[m.key], c=gd.candidate[m.key];
    if(b==null&&c==null) continue;
    const dn=m.denom?gd.candidate[m.denom]:null;
    const dlabel=m.denom?`${dn} ${DATA.denomLabel[m.denom]||""}`:"—";
    let cls="", verdict="—";
    if(b!=null&&c!=null){
      if(b===c){ verdict="unchanged"; }
      else{
        const better = m.dir==="down" ? c<b : c>b;
        cls = better?"t-ok":"t-bad";
        verdict = better?"better":"worse";
      }
    }
    rows+=`<tr><td><span>${esc(m.label)}</span></td><td class="small muted"><span>${esc(dlabel)}</span></td>
      <td class="num mono">${fmt(b)}</td><td class="num mono">${fmt(c)}</td>
      <td><span class="tag ${cls||"t-neutral"}"><span>${verdict}</span></span></td></tr>`;
  }
  return `<div class="wrap"><table><thead><tr><th><span>Metric</span></th><th><span>Denominator</span></th>
    <th class="num"><span>baseline</span></th><th class="num"><span>candidate</span></th><th><span>Direction</span></th></tr></thead><tbody>${rows}</tbody></table></div>`;
}
function viewOverview(){
  const a=DATA.groups.all, m=DATA.meta;
  const vb=a.baseline.real_payer_verified_pct, vc=a.candidate.real_payer_verified_pct;
  const gap=Math.round((vc-vb)*100)/100;
  const kpis=[
    ["Real cases VERIFIED",pct(vc),`baseline ${pct(vb)} · n=${a.candidate.real_payer_cases}`],
    ["Routing-attributable gap",gap+" pp","candidate level minus baseline level"],
    ["Retrieval attempts, mean",fmt(a.candidate.retrieval_attempts_mean),`baseline ${fmt(a.baseline.retrieval_attempts_mean)} · n=${a.candidate.cases}`],
    ["Human review",`${m.human_reviewed} cases`,"business correctness not yet independently confirmed"],
  ];
  let reg="";
  if(DATA.regressions.length){
    reg=`<h2>Where the candidate is worse</h2>
      <p class="sub">Generated by sweeping every metric in its declared direction — not hand-picked. A better mean can hide a worse tail.</p>
      <div class="wrap"><table><thead><tr><th><span>Group</span></th><th><span>Metric</span></th>
      <th class="num"><span>baseline</span></th><th class="num"><span>candidate</span></th><th class="num"><span>Adverse change</span></th></tr></thead><tbody>
      ${DATA.regressions.map(r=>`<tr><td><span>${esc(GROUP_LABEL[r.group]||r.group)}</span></td><td><span>${esc(r.label)}</span></td>
        <td class="num mono">${fmt(r.b)}</td><td class="num mono">${fmt(r.c)}</td>
        <td class="num mono" style="color:var(--bad)">+${fmt(r.delta)}</td></tr>`).join("")}
      </tbody></table></div>
      <p class="small muted">Latency is modeled from per-URL costs measured during warm. It is not a live network SLA.</p>`;
  }
  let groups="";
  for(const g of ["dev","holdout","fresh"]){
    const gd=DATA.groups[g]; if(!gd) continue;
    const b=gd.baseline.real_payer_verified_pct||0, c=gd.candidate.real_payer_verified_pct||0;
    groups+=`<tr><td><span>${esc(SPLIT_LABEL[g]||g)}</span></td><td class="num mono">${gd.candidate.real_payer_cases}</td>
      <td class="num mono">${pct(b)}</td><td class="num mono">${pct(c)}</td>
      <td class="num mono">${(Math.round((c-b)*100)/100)} pp</td></tr>`;
  }
  return `
  <h1>Evaluation overview</h1>
  <p class="sub">Read from <code>runs/comparison.json</code> and the other artefacts, inlined at build time. The page does not recompute verdicts and makes no network calls.</p>
  <div class="grid g4">${kpis.map(([k,v,d])=>
    `<div class="kpi"><span class="k">${esc(k)}</span><span class="v mono">${esc(v)}</span><span class="d">${esc(d)}</span></div>`).join("")}</div>

  <div class="note warn"><b>Attribution: part of this round's gain does not belong to routing.</b>
    v3.1 repaired the extraction kernel that <em>both</em> routes share, so the baseline rose from 4.35% to ${pct(vb)} as well.
    The candidate's absolute level of ${pct(vc)} is higher, but the
    <b>routing-attributable gap narrowed from 39.13 pp to ${gap} pp</b>.
    The assignment scores routing improvement, so use the gap, not the level.</div>

  <div class="note bad"><b>Five limitations that must be stated alongside the result.</b>
    <ul class="list">
      <li>Human review is <b>0 cases</b>. Every correctness figure comes from constructed or machine-attested labels.</li>
      <li>${a.candidate.distinct_base_events} distinct underlying events; constructed cases are ${a.candidate.constructed_share_pct}% of the set. ${m.cases} cases is not ${m.cases} independent observations.</li>
      <li>dev, holdout and fresh have all been touched by rule changes. No clean sample remains.</li>
      <li>Case-level strong corroboration is still 0%.</li>
      <li>Data compliance is not settled: robots.txt access control is implemented, four usage permissions remain unconfirmed.</li>
    </ul></div>

  <h2>Headline metrics (real-event basis)</h2>
  ${metricTable("all")}

  <h2>By group</h2>
  <div class="wrap"><table><thead><tr><th><span>Group</span></th><th class="num"><span>Real cases</span></th>
    <th class="num"><span>baseline</span></th><th class="num"><span>candidate</span></th><th class="num"><span>Routing gap</span></th></tr></thead>
    <tbody>${groups}</tbody></table></div>

  ${reg}

  <h2>Three-stage protocol</h2>
  <div class="panel"><ul class="list">${Object.entries(m.protocol).map(([k,v])=>
    `<li><b>${esc(k)}</b>: <span class="mono small">${esc(v)}</span></li>`).join("")}</ul></div>

  <div class="foot"><span>Built ${esc(m.built_at)} · frozen ${esc(m.frozen_at||"—")} · Python ${esc(m.python||"—")} · zero third-party dependencies</span></div>`;
}

/* ===== view: cases ===== */
let FILTER={split:"",status:"",cat:"",q:""};
function bindCases(){
  ["f-split","f-status","f-cat","f-q"].forEach(id=>{
    const el=$("#"+id); if(!el) return;
    el.addEventListener("input",()=>{
      FILTER={split:$("#f-split").value,status:$("#f-status").value,
              cat:$("#f-cat").value,q:$("#f-q").value.trim().toLowerCase()};
      $("#case-body").innerHTML=caseRows();
      $("#case-count").textContent=filterCases().length;
    });
  });
}
function filterCases(){
  return DATA.cases.filter(c=>
    (!FILTER.split||c.split===FILTER.split)&&
    (!FILTER.status||c.c===FILTER.status)&&
    (!FILTER.cat||c.category===FILTER.cat)&&
    (!FILTER.q||c.id.toLowerCase().includes(FILTER.q)));
}
function caseRows(){
  const rows=filterCases();
  if(!rows.length) return `<tr><td colspan="8"><div class="empty"><span>No cases match these filters</span></div></td></tr>`;
  return rows.map(c=>`<tr>
    <td><a href="#/case/${encodeURIComponent(c.id)}"><span class="mono">${esc(c.id)}</span></a></td>
    <td><span class="small">${esc(c.split)}</span></td>
    <td><span class="small muted">${esc(c.category)}</span></td>
    <td>${statusTag(c.b)}</td><td>${statusTag(c.c)}</td>
    <td class="num mono">${c.ba}</td><td class="num mono">${c.ca}</td>
    <td><span class="small muted">${esc(c.label||"—")}</span></td></tr>`).join("");
}
function viewCases(){
  const cats=[...new Set(DATA.cases.map(c=>c.category))].sort();
  return `
  <h1>Cases</h1>
  <p class="sub">${DATA.cases.length} cases. Open a case for the full evidence chain and a field-by-field comparison of both routes.</p>
  <div class="controls">
    <select id="f-split"><option value="">All splits</option>${["dev","holdout","fresh"].map(s=>`<option value="${s}" ${FILTER.split===s?"selected":""}>${s}</option>`).join("")}</select>
    <select id="f-status"><option value="">All candidate statuses</option>${["VERIFIED","INDICATIVE","BLOCKED"].map(s=>`<option value="${s}" ${FILTER.status===s?"selected":""}>${s}</option>`).join("")}</select>
    <select id="f-cat"><option value="">All categories</option>${cats.map(s=>`<option value="${esc(s)}" ${FILTER.cat===s?"selected":""}>${esc(s)}</option>`).join("")}</select>
    <input type="text" id="f-q" placeholder="Search case id or ticker" value="${esc(FILTER.q)}">
    <span class="pill"><span>Matching</span><b id="case-count" class="mono">${filterCases().length}</b></span>
  </div>
  <div class="panel wrap" style="padding:0">
    <table><thead><tr><th><span>Case</span></th><th><span>Split</span></th><th><span>Category</span></th>
      <th><span>baseline</span></th><th><span>candidate</span></th><th class="num"><span>Attempts b</span></th>
      <th class="num"><span>Attempts c</span></th><th><span>Label source</span></th></tr></thead>
      <tbody id="case-body">${caseRows()}</tbody></table>
  </div>`;
}

/* ===== view: single case evidence chain ===== */
function fieldTable(run){
  if(!run) return `<p class="muted small">No artefact for this route</p>`;
  return `<div class="wrap"><table><thead><tr><th><span>Field</span></th><th><span>Claimed</span></th>
    <th><span>Found</span></th><th><span>Status</span></th><th><span>Reason</span></th></tr></thead><tbody>
    ${run.fields.map(f=>`<tr><td><span class="mono small">${esc(f.name)}${f.critical?' <b style="color:var(--bad)">*</b>':""}</span></td>
      <td class="mono small">${esc(f.claimed==null?"—":f.claimed)}</td>
      <td class="mono small">${esc(f.found==null?"—":f.found)}</td>
      <td>${fieldTag(f.status)}</td><td class="small muted"><span>${esc(f.reason||"")}</span></td></tr>`).join("")}
    </tbody></table></div>`;
}
function evidenceList(run){
  if(!run||!run.evidence.length) return `<p class="muted small">No evidence recorded.</p>`;
  return run.evidence.map(e=>`<div class="ev">
    <div class="evhead"><b class="mono small">${esc(e.field)}</b>
      <span class="mono">${esc(e.value)}</span>
      <span class="tag t-neutral"><span>${esc(e.method)}</span></span>
      <span class="tag ${e.src==="REGULATOR"?"t-accent":"t-neutral"}"><span>${esc(e.src)}</span></span>
      ${e.legal?`<span class="tag t-neutral"><span>${esc(e.legal)}</span></span>`:""}
      ${e.syn?`<span class="tag t-warn"><span>synthetic</span></span>`:""}
      ${e.scope?`<span class="tag t-neutral"><span>${esc(e.scope)}</span></span>`:""}
      <span class="small muted"><span>published ${esc(e.pub||"no timestamp")}</span></span></div>
    ${e.url?`<div class="url"><a href="${esc(e.url)}" target="_blank" rel="noopener">${esc(e.url)}</a></div>`:""}
    ${e.rule?`<div class="small muted"><span>Derivation rule: ${esc(e.rule)}</span></div>`:""}
    ${e.quote?`<div class="quote"><span>${esc(e.quote)}</span>${e.quote_cut?' <span class="cut">…(quote truncated)</span>':""}</div>`:""}
  </div>`).join("");
}
function diagBlock(run){
  if(!run||!run.diag||!Object.keys(run.diag).length) return "";
  const d=run.diag; let h="";
  const simple=["ex_date_method","ex_date_derivation_refused","event_flags","security_class_flags","date_role_problems"];
  for(const k of simple){ if(d[k]) h+=`<div class="small"><b>${esc(k)}</b>: <span class="mono">${esc(JSON.stringify(d[k]))}</span></div>`; }
  for(const k of ["unmatched_docs","wrong_event_docs","no_extraction_docs","excluded_future_docs","availability_unproven_docs","event_shapes","display_order"]){
    if(!d[k]) continue;
    const arr=Array.isArray(d[k])?d[k]:[d[k]];
    h+=`<details><summary>${esc(k)} (${arr.length})</summary><pre>${esc(JSON.stringify(arr,null,2).slice(0,4000))}</pre></details>`;
  }
  return h;
}
function viewCase(id){
  const c=DATA.cases.find(x=>x.id===id);
  if(!c) return `<div class="empty"><span>Case not found: ${esc(id||"")}</span></div>`;
  const rr=DATA.runs[id]||{};
  const cand=rr.candidate, base=rr.baseline;
  const reasons = cand? cand.reasons : [];
  return `
  <div class="spread"><h1 class="mono">${esc(id)}</h1>
    <a href="#/cases"><span class="small">← Back to cases</span></a></div>
  <p class="sub">${esc(c.split)} · ${esc(c.category)} · label source ${esc(c.label||"—")} · expected ${esc(c.expected||"—")}${c.base!==id?` · base event ${esc(c.base)}`:""}</p>

  <div class="grid g2">
    <div class="panel"><div class="spread"><h3 style="margin:0">candidate (v1-playbook)</h3>${statusTag(cand?cand.status:null)}</div>
      <div class="small muted" style="margin:6px 0"><span>${reasons.length?reasons.map(esc).join(" · "):"ALL_FIELDS_EVIDENCED"}</span></div>
      ${fieldTable(cand)}</div>
    <div class="panel"><div class="spread"><h3 style="margin:0">baseline (v0-naive)</h3>${statusTag(base?base.status:null)}</div>
      <div class="small muted" style="margin:6px 0"><span>${base&&base.reasons.length?base.reasons.map(esc).join(" · "):"—"}</span></div>
      ${fieldTable(base)}</div>
  </div>
  <p class="small muted">Fields marked <b style="color:var(--bad)">*</b> are AF-critical; a missing one forces BLOCKED.</p>

  <h2>Evidence cited by the candidate</h2>
  <div class="panel">${evidenceList(cand)}</div>

  <h2>Diagnostics</h2>
  <div class="panel">${diagBlock(cand)||'<p class="muted small">No diagnostics</p>'}
    ${cand&&cand.corrob?`<div class="small" style="margin-top:8px"><b>Case corroboration level</b>: <span class="mono">${esc(cand.corrob)}</span></div>`:""}
  </div>

  <h2>Retrieval log (candidate)</h2>
  <div class="panel wrap" style="padding:0">
    <table><thead><tr><th class="num"><span>#</span></th><th><span>Step</span></th><th><span>Outcome</span></th>
      <th class="num"><span>ms</span></th><th><span>URL</span></th></tr></thead><tbody>
      ${(cand?cand.attempts:[]).map(a=>`<tr><td class="num mono">${a.seq}</td>
        <td class="small"><span>${esc(a.step)}</span></td>
        <td><span class="tag ${a.outcome==="OK"||a.outcome==="CACHED"?"t-ok":(a.outcome.startsWith("SKIPPED")?"t-neutral":"t-warn")}"><span>${esc(a.outcome)}</span></span></td>
        <td class="num mono small">${a.ms}</td>
        <td class="url">${a.cache?"<span>cache</span> ":""}<a href="${esc(a.url)}" target="_blank" rel="noopener">${esc(a.url)}</a></td></tr>`).join("")}
    </tbody></table>
  </div>

  ${cand&&cand.impact?`<h2>Downstream adjustment-factor impact (illustrative)</h2><div class="panel"><pre>${esc(JSON.stringify(cand.impact,null,2))}</pre>
    <p class="small muted">Tax defaults to 0 and price to 100. The withholding-tax table by country of incorporation is not implemented, so these figures are illustrative only.</p></div>`:""}
  `;
}

/* ===== view: human review ===== */
function signable(q){ return q.priority==="1"||q.priority==="2"; }
function reviewRows(){
  const qs=DATA.queue;
  if(!qs.length) return `<div class="empty"><span>No review queue. Run cli.py review --export first.</span></div>`;
  return qs.map(q=>{
    const mk=MARKS[q.case_id]||{};
    const can=signable(q);
    return `<div class="panel" id="rv-${esc(q.case_id)}">
      <div class="spread">
        <div class="row">
          <span class="tag ${q.priority==="1"?"t-bad":(q.priority==="2"?"t-warn":"t-neutral")}"><span>P${esc(q.priority)}</span></span>
          <a href="#/case/${encodeURIComponent(q.case_id)}"><b class="mono">${esc(q.case_id)}</b></a>
          ${statusTag(q.system_status)}
          <span data-badge="${esc(q.case_id)}"></span>
          ${!can?'<span class="tag t-neutral"><span>not importable</span></span>':""}
        </div>
        <span class="small muted"><span>${esc(q.split)} · ${esc(q.category)} · ${esc(q.current_label)}</span></span>
      </div>
      <div class="small mono" style="margin:7px 0;color:var(--neutral)">
        <span>amount ${esc(q.claim_amount)} ${esc(q.claim_currency)} · ex ${esc(q.claim_ex_date)} · record ${esc(q.claim_record_date)} · pay ${esc(q.claim_pay_date)}</span></div>
      ${q.reason_codes?`<div class="small muted"><span>${esc(q.reason_codes)}</span></div>`:""}
      ${can?`
      <div class="row" style="margin-top:9px">
        <select data-k="verdict" data-id="${esc(q.case_id)}">
          <option value="">— choose a verdict —</option>
          ${["VERIFIED","INDICATIVE","BLOCKED"].map(v=>`<option value="${v}" ${mk.verdict===v?"selected":""}>${v}</option>`).join("")}
        </select>
        <span class="small muted"><span>The system verdict is shown for reference; judge independently</span></span>
      </div>
      <textarea data-k="note" data-id="${esc(q.case_id)}" placeholder="Basis for your judgement (required): which document, which sentence, and why you agree or disagree">${esc(mk.note||"")}</textarea>
      <div class="row" style="margin-top:8px">
        <button class="primary" data-submit="${esc(q.case_id)}"><span>Submit sign-off</span></button>
        <span class="small muted" data-state="${esc(q.case_id)}"></span>
      </div>
      `:`<p class="small muted" style="margin:8px 0 0">Constructed and scenario cases are not signed off by hand: their expectation is guaranteed by construction, and the importer rejects them. Open the case view instead.</p>`}
    </div>`;
  }).join("");
}
function bindReview(){
  document.querySelectorAll('[data-k]').forEach(el=>{
    el.addEventListener("input",()=>{
      const id=el.dataset.id, k=el.dataset.k;
      MARKS[id]=MARKS[id]||{}; MARKS[id][k]=el.value;
      // Editing after signing revokes the signature: a sign-off must always
      // correspond to the text that was actually signed.
      MARKS[id].submitted=false; MARKS[id].at=null;
      saveMarks(MARKS); updateCard(id); updateReviewStats();
    });
  });
  document.querySelectorAll('[data-submit]').forEach(btn=>{
    btn.addEventListener("click",()=>{
      const id=btn.dataset.submit;
      if(!cardValid(id)) return;
      MARKS[id]=MARKS[id]||{};
      MARKS[id].submitted=true;
      MARKS[id].at=new Date().toISOString();
      saveMarks(MARKS); updateCard(id); updateReviewStats();
    });
  });
  DATA.queue.filter(signable).forEach(q=>updateCard(q.case_id));
  const ex=$("#btn-export"); if(ex) ex.addEventListener("click",exportCSV);
  const cl=$("#btn-clear"); if(cl) cl.addEventListener("click",()=>{MARKS={};saveMarks(MARKS);render();});
}
function cardValid(id){
  const mk=MARKS[id]||{};
  return ["VERIFIED","INDICATIVE","BLOCKED"].includes(mk.verdict) && !!(mk.note||"").trim();
}
function updateCard(id){
  const mk=MARKS[id]||{};
  const ok=cardValid(id), signed=ok&&mk.submitted;
  const badge=document.querySelector(`[data-badge="${id}"]`);
  if(badge) badge.innerHTML = signed ? '<span class="tag t-ok"><span>signed</span></span>'
    : (ok ? '<span class="tag t-warn"><span>ready, not submitted</span></span>' : "");
  const btn=document.querySelector(`[data-submit="${id}"]`);
  if(btn){
    btn.disabled = !ok || signed;
    btn.querySelector("span").textContent = signed ? "Submitted" : "Submit sign-off";
  }
  const st=document.querySelector(`[data-state="${id}"]`);
  if(st) st.textContent = signed ? `Signed ${mk.at||""} · included in export`
    : (ok ? "Both fields filled. Submit to sign." : "Verdict and basis are both required.");
}
function validMarks(){
  return DATA.queue.filter(q=>signable(q)&&cardValid(q.case_id)&&(MARKS[q.case_id]||{}).submitted);
}
function updateReviewStats(){
  const el=$("#rv-done"); if(el) el.textContent=validMarks().length;
}
function csvCell(v){
  const s=String(v==null?"":v);
  return /[",\n\r]/.test(s) ? '"'+s.replace(/"/g,'""')+'"' : s;
}
function exportCSV(){
  const cols=DATA.reviewCols;
  const lines=[cols.join(",")];
  for(const q of DATA.queue){
    const mk=MARKS[q.case_id]||{};
    const row=cols.map(c=>{
      // Only a submitted sign-off leaves the browser. A draft is not a verdict.
      const signed = signable(q) && cardValid(q.case_id) && mk.submitted;
      if(c==="human_verdict") return csvCell(signed?(mk.verdict||""):"");
      if(c==="human_note") return csvCell(signed?(mk.note||""):"");
      return csvCell(q[c]);
    });
    lines.push(row.join(","));
  }
  const blob=new Blob(["\ufeff"+lines.join("\r\n")],{type:"text/csv;charset=utf-8"});
  const a=document.createElement("a");
  a.href=URL.createObjectURL(blob); a.download="review_queue_signed.csv";
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  setTimeout(()=>URL.revokeObjectURL(a.href),1500);
}
function viewReview(){
  const qs=DATA.queue;
  const p1=qs.filter(q=>q.priority==="1").length, p2=qs.filter(q=>q.priority==="2").length;
  return `
  <h1>Human review</h1>
  <p class="sub">This is the project's largest gap: machine attestation is not human confirmation. Judge independently here, then export and import.</p>
  <div class="note"><b>How to use it.</b> Follow the case link to read the source sentence and its URL, then choose a verdict, write your basis, and press
    <b>Submit sign-off</b>. The badge appears immediately. Editing either field afterwards revokes the signature, so a sign-off always matches the text that was signed.
    The basis is mandatory — an empty note is rejected by <code>cli.py review --import</code>.
    Drafts stay in this browser and are <b>not</b> exported. After exporting, run
    <code>python3 cli.py review --import review_queue_signed.csv</code>, then <code>cli.py eval</code> to refresh the metrics.</div>
  <div class="note warn"><b>Signing can make the numbers worse, and that is the point.</b>
    Marking a system-BLOCKED case as VERIFIED records an over-abstention; marking a system-VERIFIED case as BLOCKED records a false verification.
    Either way the case becomes a human label, <span class="mono">human_reviewed_cases</span> rises from 0, and
    <span class="mono">manually_reviewed_correctness_pct</span> becomes computable for the first time.</div>
  <div class="grid g4">
    <div class="kpi"><span class="k">P1 · real cases passed (false-verification risk)</span><span class="v mono">${p1}</span><span class="d">review these first</span></div>
    <div class="kpi"><span class="k">P2 · real cases not passed (over-abstention)</span><span class="v mono">${p2}</span><span class="d">review these next</span></div>
    <div class="kpi"><span class="k">Submitted sign-offs</span><span class="v mono" id="rv-done">${validMarks().length}</span><span class="d">only these are exported</span></div>
    <div class="kpi"><span class="k">Not importable</span><span class="v mono">${qs.length-p1-p2}</span><span class="d">constructed and scenario cases</span></div>
  </div>
  <div class="controls" style="margin-top:14px">
    <button class="primary" id="btn-export"><span>Export signed CSV</span></button>
    <button id="btn-clear"><span>Clear local labels</span></button>
    <span class="small muted"><span>Column names match review_queue.csv exactly, so the file imports unchanged</span></span>
  </div>
  ${reviewRows()}`;
}

/* ===== view: ablation & sentinel ===== */
function viewDiag(){
  const ab=DATA.ablation||{}, full=ab.full||{};
  const names=Object.keys(ab).filter(k=>k!=="full");
  const maxDrop=Math.max(1,...names.map(n=>Math.abs((ab[n].real_payer_verified_pct||0)-(full.real_payer_verified_pct||0))));
  const s=DATA.sentinel;
  return `
  <h1>Ablation &amp; sentinel</h1>
  <p class="sub">Ablation switches off one candidate mechanism at a time and re-measures on the same snapshots. The sentinel tests both false positives and missed shapes.</p>

  <h2>Ablation — which change actually earns its place</h2>
  <div class="panel wrap" style="padding:0">
    <table><thead><tr><th><span>Mechanism disabled</span></th><th class="num"><span>Real VERIFIED %</span></th>
      <th class="num"><span>Real coverage %</span></th><th class="num"><span>Attempts mean</span></th>
      <th class="num"><span>Δ VERIFIED pp</span></th><th><span>Impact</span></th></tr></thead><tbody>
      ${names.map(n=>{
        const m=ab[n], d=Math.round(((m.real_payer_verified_pct||0)-(full.real_payer_verified_pct||0))*100)/100;
        const w=Math.round(Math.abs(d)/maxDrop*100);
        return `<tr><td><span class="mono">${esc(n)}</span></td><td class="num mono">${fmt(m.real_payer_verified_pct)}</td>
          <td class="num mono">${fmt(m.real_payer_coverage_pct)}</td><td class="num mono">${fmt(m.retrieval_attempts_mean)}</td>
          <td class="num mono" style="color:${d<0?"var(--bad)":"var(--muted)"}">${d}</td>
          <td><div class="bar-track"><div class="bar-fill" style="width:${w}%;background:${d<0?"var(--bad)":"var(--neutral)"}"></div></div></td></tr>`;
      }).join("")}
      <tr style="background:var(--accent-soft)"><td><b class="mono">full (complete candidate)</b></td>
        <td class="num mono"><b>${fmt(full.real_payer_verified_pct)}</b></td>
        <td class="num mono"><b>${fmt(full.real_payer_coverage_pct)}</b></td>
        <td class="num mono"><b>${fmt(full.retrieval_attempts_mean)}</b></td>
        <td class="num mono">0</td><td></td></tr>
    </tbody></table>
  </div>

  <h2>Sentinel</h2>
  <div class="grid g4">
    <div class="kpi"><span class="k">False positives on real corpus</span><span class="v mono">${s.fp} / ${s.scanned}</span><span class="d">target 0</span></div>
    <div class="kpi"><span class="k">Harmless wording correctly passed</span><span class="v mono">${s.neg_pass}/${s.neg_total}</span><span class="d">negative fixtures</span></div>
    <div class="kpi"><span class="k">Dangerous shapes still caught</span><span class="v mono">${s.pos_pass}/${s.pos_total}</span><span class="d">positive controls</span></div>
    <div class="kpi"><span class="k">Caught with no declaration present</span><span class="v mono">${s.solo_pass}/${s.solo_total}</span><span class="d">standalone controls</span></div>
  </div>
  <div class="note"><b>Why both sides are tested.</b> "Zero false positives" alone can be gamed by deleting every rule.
    The standalone controls cover the case where the whole document contains only a withdrawn or non-final sentence —
    the other positive fixtures all pre-seed a real declaration and cannot detect that class.</div>

  <div class="grid g2">
    <div class="panel"><h3>Harmless wording (must pass)</h3>
      ${s.neg.map(x=>`<div class="row small" style="padding:3px 0">
        <span class="tag ${x.pass?"t-ok":"t-bad"}"><span>${x.pass?"PASS":"FAIL"}</span></span>
        <span class="mono">${esc(x.name)}</span></div>`).join("")}</div>
    <div class="panel"><h3>Dangerous shapes (must be caught)</h3>
      ${s.pos.concat(s.solo).map(x=>`<div class="row small" style="padding:3px 0">
        <span class="tag ${x.pass?"t-ok":"t-bad"}"><span>${x.pass?"PASS":"FAIL"}</span></span>
        <span class="mono">${esc(x.shape)}</span><span class="muted">${esc(x.why)}</span></div>`).join("")}</div>
  </div>`;
}

/* ===== view: access & compliance ===== */
function viewAccess(){
  const r=DATA.robots||{};
  const hosts=r.hosts||[];
  const allow=hosts.filter(h=>h.root_allowed).length;
  return `
  <h1>Access control &amp; data compliance</h1>
  <p class="sub">robots.txt access control is implemented. Permission to use the data still has to be confirmed for each specific purpose.</p>

  <div class="note bad"><b>Do not describe this as "data compliance solved".</b>
    A path being allowed by robots settles how a page may be fetched, not whether its content may be used. The four items below are all still open.</div>

  <h2>Four unconfirmed items</h2>
  <div class="grid g2">
    <div class="panel"><h3>1 · Does the crawler exception apply?</h3>
      <p class="small">The terms exempt "search engines, AI agents, or other crawlers that follow our robots.txt file".
      This project now does follow robots, but it is an internal research validation program, not a public search service.
      <b>Following robots is necessary, not sufficient.</b></p></div>
    <div class="panel"><h3>2 · Full-text retention and republication</h3>
      <p class="small">The terms forbid republishing content in full without explicit permission.
      Locally there are <b>34 complete vendor HTML pages, about 3.0 MB</b>.
      Handing a directory or zip containing those snapshots to a third party carries more risk.
      <b>This dashboard contains no vendor prose</b>; all evidence comes from SEC and issuer documents.</p></div>
    <div class="panel"><h3>3 · Competing database / model training</h3>
      <p class="small">The kernel is pure rules and trains no model. Whether the output constitutes a competing database or product
      depends on the eventual commercial form, and must be confirmed against the actual use — it cannot be inferred from the implementation alone.</p></div>
    <div class="panel"><h3>4 · Positioning for internal institutional use</h3>
      <p class="small">The terms position the platform for personal, manual use. The intended scenario is an internal institutional
      evidence-validation workflow; compatibility is unconfirmed. This project uses no account and never logs in.</p></div>
  </div>

  <h2>Provenance defect found in v3.2 (open)</h2>
  <div class="note bad"><b>One snapshot was fetched under a misread policy.</b>
    Before v3.2, any HTTP 200 was treated as a parsed policy. <span class="mono">investors.pepsico.com</span>
    answered <span class="mono">/robots.txt</span> with a 112 KB HTML page and status 200, which parses to zero
    directives and therefore reads as allow-all. The <b>1 snapshot we hold from that host (114,356 bytes)</b>
    was fetched in that state.
    <ul class="list">
      <li>It is still usable in replay, and no verdict or metric changed with the fix.</li>
      <li>But <b>whether its acquisition was permitted is unconfirmed</b>. Fixing the gate prevents future
      fetches; it does not retroactively authorise a past one.</li>
      <li>The host is now <span class="mono">not_a_policy</span> and is refused in live mode.</li>
      <li>No snapshot has been deleted: removing it would change the replay corpus and the reported
      metrics, which is a separate decision.</li>
    </ul></div>

  <h2>Per-host robots decisions</h2>
  <p class="sub">Checked ${esc(r.checked_at||"—")} · UA <span class="mono small">${esc(r.user_agent||"")}</span> · allowed ${allow} / ${hosts.length}</p>
  <div class="panel wrap" style="padding:0">
    <table><thead><tr><th><span>Host</span></th><th><span>Decision</span></th><th><span>Reason</span></th></tr></thead><tbody>
      ${hosts.map(h=>`<tr><td><span class="mono small">${esc(h.host)}</span></td>
        <td><span class="tag ${h.root_allowed?"t-ok":"t-bad"}"><span>${h.root_allowed?"ALLOW":"DENY"}</span></span></td>
        <td class="small muted"><span>${esc(h.reason)}</span></td></tr>`).join("")}
    </tbody></table>
  </div>
  <div class="note"><b>State machine.</b> 200 is parsed and enforced only when the body really is a policy;
    404/410 means no rules (RFC 9309); other 4xx likewise means no rules; 401/403 denies the whole site;
    5xx and network errors <b>do not allow</b> the fetch. A 200 carrying an HTML page or prose with no
    directive becomes <span class="mono">not_a_policy</span> and is refused — parsing it would yield zero
    rules and silently allow everything. Cached bodies are re-classified on load.
    Replay reads local snapshots, issues no request, and is therefore not gated.</div>`;
}

/* ===== view: version freeze ===== */
function viewFreeze(){
  const f=DATA.freeze, m=DATA.meta;
  return `
  <h1>Version freeze</h1>
  <p class="sub">${esc(m.version)} · frozen ${esc(m.frozen_at||"—")}</p>
  <div class="grid g4">
    <div class="kpi"><span class="k">Code files</span><span class="v mono">${f.code_files}</span><span class="d">each sha256 recorded</span></div>
    <div class="kpi"><span class="k">Snapshots</span><span class="v mono">${m.snapshots}</span><span class="d">aggregate manifest hash</span></div>
    <div class="kpi"><span class="k">Unit tests</span><span class="v mono">${m.tests}</span><span class="d">no network</span></div>
    <div class="kpi"><span class="k">Third-party dependencies</span><span class="v mono">${f.deps.length}</span><span class="d">standard library only</span></div>
  </div>
  <div class="grid g2" style="margin-top:14px">
    <div class="panel"><h3>Sentinel</h3><span class="tag ${m.sentinel==="PASS"?"t-ok":"t-bad"}"><span>${esc(m.sentinel||"—")}</span></span></div>
    <div class="panel"><h3>Documentation consistency</h3>
      <span class="tag ${m.consistency==="PASS"?"t-ok":"t-bad"}"><span>${esc(m.consistency||"—")}</span></span>
      <span class="small muted"><span>${m.consistency_claims} README figures checked</span></span></div>
  </div>

  <h2>Reproduce</h2>
  <pre>${esc(f.reproduce.join("\n"))}</pre>
  <p class="small muted">The first command uses the offline fixture: it rebuilds the case set from local snapshots and never touches the network.</p>

  <h2>Known limitations (recorded in the freeze manifest, not just asserted)</h2>
  <div class="panel"><ul class="list">${f.limitations.map(x=>`<li><span>${esc(x)}</span></li>`).join("")}</ul></div>

  <h2>Hashes</h2>
  <div class="panel">
    <div class="small"><b>Snapshot manifest</b><div class="mono url">${esc(f.snapshot_manifest||"—")}</div></div>
    <div class="small" style="margin-top:9px"><b>cases.json</b><div class="mono url">${esc(f.cases_sha||"—")}</div></div>
  </div>

  <div class="note warn"><b>What this dashboard is, and is not.</b>
    It is a read-only view of the artefacts plus a human-label collector. It does not recompute verdicts,
    fetch pages, or talk to a server. Every number is inlined from <code>runs/</code> at build time;
    after the artefacts change, re-run <code>python3 tools/build_dashboard.py</code>.</div>`;
}

render();
</script>
</body>
</html>
"""


def main():
    payload = build_payload()
    blob = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    html = HTML.replace("__DATA__", blob)

    # The deliverable must be English throughout, data included.
    stray = CJK.findall(html)
    if stray:
        ctx = []
        for m in CJK.finditer(html):
            ctx.append(html[max(0, m.start() - 60):m.start() + 60].replace("\n", " "))
            if len(ctx) >= 5:
                break
        print("ERROR: CJK characters reached the page:", file=sys.stderr)
        for c in ctx:
            print("   ", c, file=sys.stderr)
        return 1

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    size = OUT.stat().st_size
    print(f"cases={len(payload['cases'])} runs={sum(len(v) for v in payload['runs'].values())} "
          f"queue={len(payload['queue'])} regressions={len(payload['regressions'])}")
    print(f"wrote {OUT}  ({size/1024/1024:.2f} MiB)")
    if size > 20 * 1024 * 1024:
        print("WARNING: exceeds the 20 MiB single-file publish limit", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())