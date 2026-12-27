(function () {
  const D = window.APP_DATA;
  const NOTES_KEY = "finai-ca-notes-v1";
  const EMAIL_KEY = "finai-ca-email-v1";
  const NOTES = loadJSON(NOTES_KEY);
  const EMAIL_PREFS = loadJSON(EMAIL_KEY);
  const state = { suite: D.default_suite || "ca11_blind", region: "", type: "", status: "", conf: "0", channel: "", q: "", sortKey: "ticker", dir: 1, open: new Set(), lastFiltered: [] };
  const $ = (sel) => document.querySelector(sel);
  const esc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const num = (n) => Number(n).toLocaleString("en-US");
  const pct = (n, d = 1) => (Number(n) * 100).toFixed(d) + "%";
  const money = (n) => "$" + Number(n).toFixed(n < 1 ? 3 : 2);
  const STATUS_LABEL = { verified: "Verified", indicative: "Indicative", blocked: "Blocked" };
  const TYPE_LABEL = {
    REGULAR_CASH_DIVIDEND: "Regular Cash Div",
    SPECIAL_CASH_DIVIDEND: "Special Cash Div",
    RETURN_OF_CAPITAL: "Return of Capital",
    STOCK_SPLIT_REVERSE: "Stock Split / Rev",
    STOCK_OR_BONUS_DIVIDEND: "Stock / Bonus Div",
    BUYBACK_OR_TENDER: "Buyback / Tender",
    MERGER_AND_ACQUISITION: "Merger & Acq",
    DEMERGER_OR_SPIN_OFF: "Demerger / Spin-off",
    RIGHTS_ISSUE: "Rights Issue",
    DELISTING: "Delisting",
    TRADING_SUSPENSION: "Trading Suspension",
    CASH_DIVIDEND: "Cash Dividend",
    STOCK_SPLIT: "Stock Split",
    MERGER: "Merger",
    SPIN_OFF: "Spin-off",
    OTHER_CORPORATE_ACTION: "Other CA",
  };
  const REGION_LABEL = { US: "United States", CA: "Canada", AU: "Australia", HK: "Hong Kong" };
  const MODEL_SHORT = { "gpt-4.1-mini": "4.1-mini", "gpt-6.1-sol": "6.1-sol", "deepseek-v4.1-flash": "DeepSeek-v4.1-flash" };
  function modelLabel(r) {
    const m = r.model || "";
    if (!m) return "—";
    if (m.includes("+")) return m.split("+").map(x => MODEL_SHORT[x] || x).join(" → ");
    return MODEL_SHORT[m] || m;
  }

  function loadJSON(key) { try { return JSON.parse(localStorage.getItem(key) || "{}"); } catch (e) { return {}; } }
  function saveJSON(key, value) { localStorage.setItem(key, JSON.stringify(value)); }

  const S = D.summary;
  const ND = S.non_dividend || {};
  const CA = S.canada || {};
  const CA11 = S.ca11_blind || {};
  const CX = S.canada_expanded || {};
  const EN = S.english_pilot || {};
  const HO = S.holdout || {};
  const COMPLETENESS = CA11.completeness || {};
  const WORKFLOW = S.workflow_validation || null;
  const DAILY = S.daily_validation || null;
  const GT74 = S.gt74_review || null;
  // Localize legacy summaries for display and export without modifying the source bundle.
  const summaries = new Map([["\u83b7\u6388\u6743\u56de\u8d2d\u989d\u5ea6 $750,000,000", "Authorized share repurchases of up to $750,000,000"], ["\u62ab\u9732\u56de\u8d2d\u8ba1\u5212\u4e8e 2026-01 \u7ec8\u6b62", "The company disclosed that its share repurchase program ended in January 2026."]]);
  const rows = D.rows.map(r => {
    if (!summaries.has(r.amount)) return r;
    return {...r, amount: summaries.get(r.amount),
      gt: {...r.gt, description: summaries.get(r.gt?.description) ?? r.gt?.description},
      field_comparison: r.field_comparison?.map(c => ({...c, gt: summaries.get(c.gt) ?? c.gt}))};
  });
  function sourceQuote(text) {
    if (text !== "UPS\uff08NYSE:UPS\uff09\u4eca\u5929\u5ba3\u5e03\u6240\u6709\u53d1\u884c\u5728\u5916\u7684 A \u80a1\u548c B \u80a1\u914d\u53d1\u6bcf\u80a1 1.64 \u7f8e\u5143\u7684\u5b9a\u671f\u5b63\u80a1\u5229\u3002\u80a1\u5229\u5e94\u4e8e 2026 \u5e74 12 \u6708 3 \u65e5\u652f\u4ed8\u7ed9 2026 \u5e74 11 \u6708 16 \u65e5\u5f53\u5929\u767b\u8bb0\u7684\u80a1\u4e1c\u3002") return esc(text);
    return 'English translation · UPS (NYSE: UPS) announced a regular quarterly dividend of $1.64 per share on all outstanding Class A and Class B shares. The dividend is payable on December 3, 2026, to shareholders of record on November 16, 2026.' +
      '<details><summary>Original disclosure (Chinese)</summary><span lang="zh">' + esc(text) + '</span></details>';
  }
  let STATIC_MODE = false;
  let LOCAL_HELPER = "";
  async function detectHelper() {
    const bases = [""];
    if (!["127.0.0.1", "localhost"].includes(location.hostname)) bases.push("http://127.0.0.1:8899");
    for (const base of bases) {
      try {
        const r = await fetch(base + "/api/email/config", { mode: base ? "cors" : "same-origin" });
        if (!r.ok) continue;
        const cfg = await r.json();
        if (cfg.mailer === "applescript") { LOCAL_HELPER = base; return; }
      } catch (e) { /* helper not running */ }
    }
  }
  if (document.querySelector('meta[name="daily-local"]')) STATIC_MODE = true;
  else fetch("/api/email/config").then((r) => { if (!r.ok) STATIC_MODE = true; }).catch(() => { STATIC_MODE = true; });
  if (!STATIC_MODE) detectHelper();

  /* ---------- suite selector + dynamic KPIs / distributions ---------- */
  const suiteSelect = $("#f-suite");
  const suites = Array.isArray(D.suites) && D.suites.length
    ? D.suites
    : [{ id: "all", label: "All (" + rows.length + ")", count: rows.length }];
  if (suiteSelect) {
    suiteSelect.innerHTML = suites.map(s => `<option value="${esc(s.id)}">${esc(s.label)}</option>`).join("");
    suiteSelect.value = state.suite;
  }

  function activeSuiteRows() {
    if (!state.suite || state.suite === "all") return rows;
    return rows.filter(r => (r.suite || "legacy") === state.suite);
  }

  function countBy(list, key) { return list.reduce((m, r) => (m[r[key]] = (m[r[key]] || 0) + 1, m), {}); }
  function bars(el, counts, total, statusMode) {
    const entries = Object.entries(counts).sort((a, b) => b[1] - a[1]);
    el.innerHTML = entries.map(([k, v]) => {
      const label = STATUS_LABEL[k] || TYPE_LABEL[k] || REGION_LABEL[k] || k;
      const cls = statusMode ? `fill ${k}` : "fill";
      return `<div class="bar"><span>${esc(label)}</span>
        <div class="track"><div class="${cls}" style="width:${Math.max(2, (v / Math.max(total, 1)) * 100)}%"></div></div>
        <span class="num">${v}</span></div>`;
    }).join("");
  }

  function populateFilterOptions(list) {
    const fType = $("#f-type"), fReg = $("#f-region");
    const curType = state.type, curReg = state.region;
    fType.innerHTML = `<option value="">All</option>` + [...new Set(list.map(r => r.ca_type))].sort()
      .map(t => `<option value="${esc(t)}">${esc(TYPE_LABEL[t] || t)}</option>`).join("");
    fReg.innerHTML = `<option value="">All</option>` + [...new Set(list.map(r => r.region))].sort()
      .map(t => `<option value="${esc(t)}">${esc(REGION_LABEL[t] || t)}</option>`).join("");
    if ([...fType.options].some(o => o.value === curType)) fType.value = curType; else { state.type = ""; fType.value = ""; }
    if ([...fReg.options].some(o => o.value === curReg)) fReg.value = curReg; else { state.region = ""; fReg.value = ""; }
  }

  function renderDashboard() {
    const list = activeSuiteRows();
    const gt74Panel = $("#gt74-review");
    if (gt74Panel) {
      gt74Panel.hidden = !GT74 || !["all", "ca11_blind"].includes(state.suite);
      if (GT74) {
        const counts = GT74.counts || {};
        const currentSchema = GT74.schema_version === "ca-gt44-supplement-report-v1";
        const version = GT74.gt_version || GT74.version || "Unspecified";
        const referenceCount = GT74.reference_count ?? counts.new_references ?? "—";
        const targets = GT74.target_roots ?? counts.target_events ?? "—";
        const heading = gt74Panel.querySelector("h2");
        if (heading) heading.textContent = "GT Follow-Up Review · " + targets + " Target Events";
        $("#gt74-summary").textContent = "GT: " + version + " · " + referenceCount + " announcement records. "
          + (currentSchema
            ? targets + " target events; " + (counts.new_nodes || 0) + " new announcement records; " + (counts.pending_required_fields ?? "—") + " pending required fields. "
            : targets + " original incomplete roots: " + (counts.RESOLVED_ORIGINAL_GAPS || 0) + " original gaps resolved; " + (counts.OPEN_REVIEW || 0) + " still open. ")
          + "This is GT maintenance, not agent accuracy. See the full-suite results below for the latest agent test.";
        $("#gt74-rows").innerHTML = (Array.isArray(GT74.rows) ? GT74.rows : []).map(r => {
          const pending = r.gap_outcome === "RESOLVED_ORIGINAL_GAPS" ? [] : (r.pending_required_fields || r.remaining_required || r.original_missing || []);
          const outcome = String(r.result || r.research_status || "Pending").replaceAll("_", " ");
          const reviewed = Array.isArray(r.reviewed_fields) ? r.reviewed_fields : [];
          return `<tr><td>${esc(r.ticker)}</td><td>${esc(r.start || r.anchor_date || "—")}</td><td>${esc(outcome)}</td><td>${esc(reviewed.join(", ") || "—")}</td><td>${esc(pending.join(", ") || "—")}</td><td>${esc(r.evidence_published_date || "Unverified")}</td><td>${r.evidence_url ? `<a href="${esc(r.evidence_url)}" target="_blank" rel="noopener noreferrer">Official evidence</a>` : "Pending"}</td><td>${esc(r.basis || r.stop_reason || "—")}</td></tr>`;
        }).join("");
      }
    }
    const pitComposed = ((ND && ND.provenance) || "").toLowerCase().includes("composed");
    let kpis = [];
    const workflowPanel = $("#workflow-validation");
    if (workflowPanel) {
      workflowPanel.hidden = !(WORKFLOW || DAILY) || !["all", "ca11_blind"].includes(state.suite);
      if (WORKFLOW) {
        const a = WORKFLOW.announcement, f = WORKFLOW.followup;
        $("#workflow-validation-scope").textContent = "GT: " + WORKFLOW.gt_version + " · " + a.total_reference_count
          + " announcement references · " + (a.source_reviewed_count || a.reviewed_evaluable) + " source-reviewed · " + a.reviewed_evaluable + " evaluated · " + (a.source_reviewed_not_run || 0) + " reviewed but not run · " + a.pending_gt_review
          + " pending GT review · " + a.operational_excluded + " operational exclusions. Run mode: " + WORKFLOW.run_mode
          + ". Historical SEC body + officially rendered text replay; model " + (WORKFLOW.model_enabled ? "enabled" : "off") + ". No new full-suite accuracy claim.";
        $("#workflow-announcements").innerHTML = a.rows.map(r => `<tr><td>${esc(r.ticker)}</td><td>${esc(r.announcement_date)}</td><td>${esc(r.completeness_group)}</td><td>${r.value_hits}/${r.value_total}</td><td>${esc(r.coverage_state)}</td><td>${esc(r.run_mode)}</td></tr>`).join("");
        $("#workflow-followup-summary").textContent = "Economic events: " + f.events + ". Initially complete: " + f.initial_complete
          + "/" + f.events + "; complete at window end: " + f.final_complete + "/" + f.events
          + ". Eligible events completed: " + f.eligible_completed + "/" + f.eligible_for_completion
          + ". Follow-up disclosures detected: " + f.followup_detected + "/" + f.followup_expected
          + "; fields recovered: " + f.fields_recovered + "/" + f.fields_expected + ".";
        $("#workflow-followup-summary").textContent += " Reviewed lifecycle cases not run: " + (f.source_reviewed_not_run || 0) + ".";
        $("#workflow-daily").innerHTML = WORKFLOW.daily_checks.map(r => `<tr><td>${esc(r.cutoff)}</td><td>${esc(r.coverage_state)}</td><td>${esc(r.disclosure_result)}</td><td>${r.new_announcements}</td><td>${r.event_updates}</td><td>${r.pending_candidates}</td></tr>`).join("");
      }
      if (DAILY) {
        const d = DAILY;
        if (WORKFLOW) {
          $("#workflow-validation-scope").textContent += " Part 2 uses the live daily shadow queue and " + (d.candidate ? "candidate GT (not frozen)." : "the daily evaluator GT.");
        } else {
          $("#workflow-validation-scope").textContent = "Daily shadow validation · " + (d.candidate ? "candidate GT (not frozen)." : "daily evaluator GT.");
        }
        const notRun = (d.source_reviewed_not_run || []).length;
        $("#workflow-followup-summary").textContent =
          "Live daily shadow queue · " + (d.source_reviewed_events || d.events) + " source-reviewed events · "
          + d.events + " run · " + d.daily_checks + " daily checks · event success " + d.event_success + "/" + d.events
          + " (" + pct(d.event_success_rate || 0) + ") · final required " + d.final_complete + "/" + d.events
          + " (" + pct(d.completion_rate || 0) + ") · eligible completed " + d.eligible_completed + "/" + d.eligible_for_completion
          + " (" + pct(d.eligible_completion_rate || 0) + ") · association " + d.association_confirmed + "/" + d.events
          + " · follow-up detected " + d.followup_detected + "/" + d.followup_expected
          + " · fields observed " + d.fields_observed + "/" + d.fields_expected
          + ", applied " + d.fields_applied + "/" + d.fields_expected
          + " · source coverage " + (Object.entries(d.source_coverage || {}).map(([k, v]) => k + " " + v).join(", ") || "—")
          + (d.candidate ? " · candidate GT (not frozen)" : "")
          + (notRun ? " · " + notRun + " reviewed not run" : "") + ".";
        $("#workflow-daily").innerHTML = (d.rows || []).map(r => {
          const coverage = Object.entries(r.coverage || {}).map(([k, v]) => k + " " + v).join(" · ") || "—";
          return `<tr><td>${esc(r.ticker)}</td><td>${esc(r.start)} → ${esc(r.end)}</td><td>${r.checks}</td>`
            + `<td>${r.initial_complete ? "yes" : "no"}</td><td>${r.final_required_complete ? "yes" : "no"}</td>`
            + `<td>${r.association_confirmed ? "yes" : "no"}</td>`
            + `<td>${r.followup_detected}/${r.followup_expected}</td>`
            + `<td>${r.fields_applied}/${r.fields_expected}</td><td>${esc(r.review_status || "clean")}</td><td>${esc(coverage)}</td></tr>`;
        }).join("");
      }
    }
    if (state.suite === "ca11_blind" && CA11.events) {
      $("#run-meta").textContent = "11-CA archive · "
        + CA11.events + " US events across " + (CA11.action_type_count || 11) + " CA types · model: "
        + (CA11.model || "deepseek-v4.1-flash") + " · GT: " + (CA11.groundtruth || "v2.2-sameday")
        + " · POSTPROCESSED: mixed-time evidence under review · dual field metrics";
      $("#hero-total").textContent = num(CA11.events);
      $("#hero-pass").textContent = COMPLETENESS.accuracy == null ? "N/A" : pct(COMPLETENESS.accuracy);
      if ($("#hero-pass-label")) $("#hero-pass-label").textContent = "ARCHIVED POSTPROCESSED ACCURACY · " + (COMPLETENESS.passed || 0) + "/" + (COMPLETENESS.evaluated || 0);
      kpis = [
        ["Accuracy · Required completeness", COMPLETENESS.accuracy == null ? "N/A" : pct(COMPLETENESS.accuracy), "(A+B)/evaluable = " + (COMPLETENESS.passed || 0) + "/" + (COMPLETENESS.evaluated || 0) + " · D excluded"],
        ["A / B / C / D", ["A", "B", "C", "D"].map(g => COMPLETENESS[g] || 0).join(" / "), "A: all applicable · B: available complete · C: incomplete/wrong · D: not scored"],
        ["Event coverage", num(CA11.events), (CA11.action_type_count || 11) + " US CA families · blind (ticker, announcement_date) only"],
        ["Event recall", pct(CA11.event_recall || 0), (CA11.event_found || 0) + " / " + CA11.events + " detected · " + (CA11.verified || 0) + " verified · " + (CA11.indicative || 0) + " indicative · " + (CA11.blocked || 0) + " missed"],
        ["Value acc (Contract)", pct(CA11.value_accuracy || 0), (CA11.value_hits || 0) + " / " + (CA11.value_total || 0) + " · allows US T+1 ex-date & amount-adjacent '$'"],
        ["Value acc (Explicit)", pct(CA11.strict_explicit_value_accuracy || 0), (CA11.strict_explicit_value_hits || 0) + " / " + (CA11.value_total || 0) + " · direct quotes/ISO/XBRL only · " + (CA11.derived_field_count || 0) + " derived fields"],
        ["Status accuracy", pct(CA11.status_accuracy || 0), (CA11.status_hits || 0) + " / " + (CA11.status_total || 0) + " · fabricated fields: " + (CA11.fabricated_fields || 0)],
        ["Search review queue", num(CA11.review_queue?.count || 0), "C completeness plus A/B confidence LOW; A/B semantic/signoff flags are informational"],
        ["Model & tokens", num(CA11.total_calls || 0) + " calls", (CA11.model || "deepseek-v4.1-flash") + " · " + Math.round((CA11.input_tokens || 0) / 1000) + "K in / " + Math.round((CA11.output_tokens || 0) / 1000) + "K out · avg " + (CA11.avg_duration_s || 0) + "s/task"],
      ];
      if (DAILY && DAILY.events) {
        kpis.push(["Daily shadow success", (DAILY.event_success || 0) + "/" + DAILY.events,
          "final required " + (DAILY.final_complete || 0) + "/" + DAILY.events + " · eligible " + (DAILY.eligible_completed || 0) + "/" + (DAILY.eligible_for_completion || 0)
          + " · association " + (DAILY.association_confirmed || 0) + "/" + DAILY.events
          + " · " + (DAILY.daily_checks || 0) + " daily checks · " + (DAILY.candidate ? "candidate GT (not frozen)" : "daily GT")]);
      }
    } else if (state.suite === "holdout") {
      $("#run-meta").textContent = "US dividend unseen-issuer holdout-20 · rules-only · registry-off (SEC-only) " + (HO.registry_off_pass || 5) + "/" + (HO.cases || 20) + " vs auto-IR/Q4 " + (HO.auto_pass || 14) + "/" + (HO.cases || 20) + " · 0 LLM calls";
      $("#hero-total").textContent = num(HO.cases || 0);
      $("#hero-pass").textContent = (HO.auto_pass || 0) + "/" + (HO.cases || 0);
      if ($("#hero-pass-label")) $("#hero-pass-label").textContent = "AUTO-IR/Q4 PASS · HOLDOUT-20";
      kpis = [
        ["Holdout cases", num(HO.cases || 0), "20 unseen US issuers outside JGLO-46 / prior cohorts; strict same window"],
        ["Auto-IR/Q4 pass", (HO.auto_pass || 0) + " / " + (HO.cases || 0), "IR/Q4 auto-discovered from SEC annual filings, no manual leads · " + (HO.auto_wall_minutes || 16.2) + " min wall"],
        ["Registry-off pass", (HO.registry_off_pass || 0) + " / " + (HO.cases || 0), "SEC-only lower bound · " + (HO.registry_off_wall_minutes || 2.0) + " min wall"],
        ["Field accuracy (auto)", (HO.field_accuracy_auto?.record_date || 0) + "/" + (HO.cases || 0) + " dates", "announcement " + (HO.field_accuracy_auto?.announcement_date || 0) + "/" + (HO.cases || 0) + " · amount " + (HO.field_accuracy_auto?.amount_per_share || 0) + "/" + (HO.cases || 0) + " · currency " + (HO.field_accuracy_auto?.currency || 0) + "/" + (HO.cases || 0)],
        ["Explicit-only core6", (HO.explicit_only_core6 || 0) + " / " + (HO.cases || 0), "both explicit currency + explicit ex-date (derived fields cap confidence at 4/5)"],
        ["Recovered by IR/Q4", num((HO.recovered || []).length), (HO.recovered || []).join(", ") || "—"],
      ];
    } else if (state.suite === "canada_expanded") {
      $("#run-meta").textContent = "Canada expanded 18 · rules-only · T1 SEC 6-K/8-K + T2 TMX cross-check · separate from legacy Canada pilot 20";
      $("#hero-total").textContent = num(CX.cases || 0);
      $("#hero-pass").textContent = (CX.pass || 0) + "/" + (CX.cases || 0);
      if ($("#hero-pass-label")) $("#hero-pass-label").textContent = "CORE+ALL PASS · CANADA EXPANDED";
      kpis = [
        ["Cases", num(CX.cases || 0), "18 additional TSX names (ABX, AEM, BAM, ..., WPM)"],
        ["Core + all pass", (CX.pass || 0) + " / " + (CX.cases || 0), "announcement / amount / ex / record / pay / currency"],
        ["Evidence coverage", (CX.evidence_coverage || 0) + " / " + (CX.cases || 0), "SEC 6-K/8-K + TMX quote"],
        ["Avg confidence", CX.avg_confidence + " / 5", "direct first-party evidence"],
        ["Avg time / case", (CX.avg_duration_s || 0) + "s", "rules-only, calls " + (CX.avg_calls || 0)],
        ["Cost", money(CX.total_cost_usd || 0), "T1/T2 rules-only"],
      ];
    } else if (state.suite === "english_pilot") {
      $("#run-meta").textContent = "English markets pilot (AU 3 + HK 3) · T1+T3 rules-only · tier ablation T1-F-only 4/6, T1-F+T1-D 6/6, T1-F+T3 6/6, T3-only 2/6";
      $("#hero-total").textContent = num(EN.cases || 0);
      $("#hero-pass").textContent = (EN.pass || 0) + "/" + (EN.cases || 0);
      if ($("#hero-pass-label")) $("#hero-pass-label").textContent = "FULL PASS · ENGLISH PILOT";
      const ab = EN.ablation || {};
      kpis = [
        ["Cases", num(EN.cases || 0), "AU 3 + HK 3; bid/ask-level listing events"],
        ["Full pass", (EN.pass || 0) + " / " + (EN.cases || 0), "T1-F + T1-D + T3; quotes 26/26 exact substring"],
        ["T1-F only", (ab["t1f-only"]?.core_pass ?? 4) + " / 6", "SEC/exchange filings only"],
        ["T1-F + T1-D", (ab["t1f-plus-t1d"]?.core_pass ?? 6) + " / 6", "adds ASX official dividends table"],
        ["T1-F + T3", (ab["t1f-plus-t3"]?.core_pass ?? 6) + " / 6", "adds issuer IR lead"],
        ["T3 only", (ab["t3-only"]?.core_pass ?? 2) + " / 6", "issuer IR only"],
      ];
    } else if (state.suite === "legacy") {
      $("#run-meta").textContent = "Legacy suite · US dividend 40 (core6 rules-only) + 20-case US PIT non-dividend + 20-name Canada cash-dividend pilot"
        + (pitComposed ? " · PIT result composed from R11 full run + R12 deterministic fixes" : "");
      $("#hero-total").textContent = num(list.length);
      const heroPass = (S.pass + (ND.pass || 0) + (CA.pass || 0)) + "/" + (S.benchmark_cases + (ND.cases || 0) + (CA.cases || 0));
      $("#hero-pass").textContent = heroPass;
      if ($("#hero-pass-label")) $("#hero-pass-label").textContent = "BENCHMARK PASS · LEGACY";
      const combinedCalls = (S.total_calls || 0) + (ND.total_calls || 0) + (CA.total_calls || 0);
      const combinedCost = (S.total_cost_usd || 0) + (ND.total_cost_usd || 0) + (CA.total_cost_usd || 0);
      kpis = [
        ["Event coverage", num(list.length), "US dividends (40) + US PIT non-dividend (" + (ND.cases || 0) + ") + Canada pilot (" + (CA.cases || 0) + ")"],
        ["Dividend benchmark", pct(S.pass / S.benchmark_cases), S.pass + " / " + S.benchmark_cases + " · all 6 core fields identical"],
        ["Non-dividend (PIT)", ND.cases ? (ND.pass + " / " + ND.cases + " full") : "—",
          ND.cases ? ("PIT " + (ND.pit_pass || 0) + "/" + (ND.pit_cases || 0) + " · family " + (ND.family_ok || 0) + "/" + ND.cases) : ""],
        ["Canada cash div", CA.cases ? (CA.pass + " / " + CA.evaluated + (CA.blocked ? " (+" + CA.blocked + " blocked)" : "")) : "—",
          CA.cases ? ("TMX + SEC/Q4; " + CA.cases + " names, " + CA.evidence_coverage + " with evidence") : ""],
        ["Avg confidence", S.avg_confidence + " / 5", "5 = direct evidence only; derived fields cap at 4/5"],
        ["Calls & est. cost", num(combinedCalls) + " · " + money(combinedCost), "Div " + money(S.total_cost_usd) + " · Non-div " + money(ND.total_cost_usd || 0) + " · CA " + money(CA.total_cost_usd || 0)],
      ];
    } else {
      const verifiedAll = list.filter(r => r.status === "verified").length;
      const flat = Object.values(S.all_suites || {}).reduce((a, b) => a + b, 0);
      $("#run-meta").textContent = "All suites · 11-CA Blind Engine (" + (CA11.events || 0) + ") + Legacy Core6/PIT/Canada (" + (S.all_suites?.legacy || 80) + ") + Canada Expanded (" + (CX.cases || 0) + ") + English Pilot (" + (EN.cases || 0) + ") + US Holdout-20 (" + (HO.cases || 0) + ")";
      $("#hero-total").textContent = num(list.length);
      $("#hero-pass").textContent = verifiedAll + "/" + list.length;
      if ($("#hero-pass-label")) $("#hero-pass-label").textContent = "VERIFIED · ALL SUITES";
      kpis = [
        ["Total events", num(list.length), "CA11 " + (CA11.events || 0) + " · Legacy " + (S.all_suites?.legacy || 80) + " · CA-exp " + (CX.cases || 0) + " · English " + (EN.cases || 0) + " · Holdout " + (HO.cases || 0)],
        ["11-CA Accuracy · (A+B)/Evaluable", COMPLETENESS.accuracy == null ? "N/A" : pct(COMPLETENESS.accuracy), (COMPLETENESS.passed || 0) + " / " + (COMPLETENESS.evaluated || 0) + " · A/B/C/D " + ["A", "B", "C", "D"].map(g => COMPLETENESS[g] || 0).join("/") + " · Value " + pct(CA11.value_accuracy || 0) + " · Status " + pct(CA11.status_accuracy || 0)],
        ["Legacy core 67/80", (S.overall_pass || 0) + "/" + (S.overall_cases || 0), "US div " + (S.pass || 0) + "/" + (S.benchmark_cases || 40) + " · PIT " + (ND.pit_pass || 0) + "/" + (ND.pit_cases || 0) + " · CA " + (CA.pass || 0) + "/" + (CA.evaluated || 0)],
        ["Canada expanded", (CX.pass || 0) + " / " + (CX.cases || 0), "rules-only T1/T2; separate 18-name set"],
        ["English pilot", (EN.pass || 0) + " / " + (EN.cases || 0), "AU+HK; T1-F-only 4/6 · T1-F+T1D 6/6 · T1-F+T3 6/6"],
        ["US holdout-20", "auto " + (HO.auto_pass || 0) + " / " + (HO.cases || 0), "registry-off " + (HO.registry_off_pass || 0) + "/" + (HO.cases || 0) + " · " + num(verifiedAll) + " verified · " + num(list.filter(r => r.status === "indicative").length) + " indicative · " + num(list.filter(r => r.status === "blocked").length) + " blocked"],
      ];
    }
    $("#kpis").innerHTML = kpis.map(([label, value, sub]) =>
      `<div class="kpi"><b>${esc(value)}</b><span>${esc(label)}</span><span class="kpi-sub">${esc(sub)}</span></div>`).join("");
    const panel = $("#completeness-panel");
    if (panel) {
      panel.hidden = !["ca11_blind", "all"].includes(state.suite) || !CA11.completeness;
      const scoreRow = (label, total, c) => `<tr><td>${esc(label)}</td><td>${total}</td>`
        + ["A", "B", "C", "D"].map(g => `<td>${c[g] || 0}</td>`).join("")
        + `<td>${c.accuracy == null ? "N/A" : pct(c.accuracy) + " (" + c.passed + "/" + c.evaluated + ")"}</td></tr>`;
      $("#completeness-body").innerHTML = Object.entries(CA11.by_action_type || {})
        .map(([type, b]) => scoreRow(TYPE_LABEL[type] || type, b.events, b.completeness || {})).join("")
        + scoreRow("Total (D excluded from denominator)", CA11.events, COMPLETENESS);
      $("#completeness-note").textContent = "Full-suite metrics (unaffected by the detail filters below): "
        + (COMPLETENESS.value_and_status_passed || 0) + " events pass both value and status checks; "
        + (COMPLETENESS.complete_with_status_issues || 0) + " A/B events still have fabrication or status issues. Group C: "
        + (COMPLETENESS.event_missing || 0) + " events not detected; "
        + (COMPLETENESS.event_found_fields_incomplete || 0) + " detected events with missing or incorrect required values.";
    }
    bars($("#dist-status"), countBy(list, "status"), list.length, true);
    bars($("#dist-type"), countBy(list, "ca_type"), list.length, false);
    bars($("#dist-region"), countBy(list, "region"), list.length, false);
    populateFilterOptions(list);
  }

  // Render confidence rubric in Method section
  if (D.confidence_rubric && $("#rubric")) {
    $("#rubric").innerHTML = (D.confidence_rubric.parts || []).map(p =>
      `<li><b>${esc(p.name)} (0–${p.max})</b> · ${esc(p.rule)}</li>`).join("");
    if ($("#rubric-note")) $("#rubric-note").textContent = D.confidence_rubric.note || "";
  }
  renderDashboard();

  /* ---------- filtering / sorting ---------- */
  function filtered() {
    const q = state.q.trim().toLowerCase();
    return activeSuiteRows().filter(r => {
      const adjustment = $("#f-adjust").value;
      const fields = r.agent || {};
      if (adjustment && adjustment !== (fields.ex_date || fields.market_effective_date || r.ex_date)) return false;
      if (state.region && r.region !== state.region) return false;
      if (state.type && r.ca_type !== state.type) return false;
      if (state.status && r.status !== state.status) return false;
      if (Number(r.confidence) < Number(state.conf)) return false;
      if (state.channel === "none") { if (r.evidence.length) return false; }
      else if (state.channel) { if (!r.evidence.some(e => e.channel === state.channel)) return false; }
      if (q) {
        const hay = [r.ticker, r.ca_type, r.region, r.suite, r.market_id, r.exchange, r.announcement_date, r.ex_date, r.record_date, r.payment_date, r.amount, r.currency, r.ex_date_basis, r.currency_basis, r.note_default, NOTES[r.id] || "", r.status, ...r.evidence.map(e => e.url)].join(" ").toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    }).sort((a, b) => {
      const k = state.sortKey; let va = a[k], vb = b[k];
      if (k === "ex_date") { va = a.ex_date || a.event_date || ""; vb = b.ex_date || b.event_date || ""; }
      if (k === "amount") {
        const num = (x) => { const m = String(x == null ? "" : x).replace(/,/g, "").match(/-?\d+(?:\.\d+)?/); return m ? Number(m[0]) : -1; };
        va = num(a.amount); vb = num(b.amount);
      }
      if (k === "confidence") { va = a.confidence; vb = b.confidence; }
      if (k === "status") { const order = { verified: 0, indicative: 1, blocked: 2 }; va = order[a.status]; vb = order[b.status]; }
      return (va > vb ? 1 : va < vb ? -1 : 0) * state.dir;
    });
  }

  /* ---------- cells ---------- */
  const CONF_SCALE = {
    5: "Very confident — every scoreable core field is DIRECTLY evidenced (explicit currency code/XBRL unit and explicit ex-date), cross-checked and GT-matched.",
    4: "Confident — all core values present and GT-matched, but at least one value is contract-derived (US T+1 ex-date or USD inferred from bare '$' amount context), or one field is missing.",
    3: "Moderate — derived fields plus gaps, or official evidence without a GT baseline (pilot).",
    2: "Low — partial evidence, significant gaps or non-first-party corroboration only.",
    1: "Very low — blocked sources, only fragments of first-party evidence available.",
    0: "No evidence — no first-party source reachable; nothing can be verified.",
  };
  function confCell(r) {
    const parts = r.confidence_parts || {};
    const scale = CONF_SCALE[r.confidence] || "";
    const derived = [];
    if (r.ex_date_basis && r.ex_date_basis !== "explicit" && r.ex_date_basis !== "missing") derived.push("ex-date=" + r.ex_date_basis);
    if (r.currency_basis && r.currency_basis !== "explicit" && r.currency_basis !== "missing") derived.push("currency=" + r.currency_basis);
    const tip = [`${r.confidence}/5`, scale,
      `Breakdown: completeness ${parts.completeness ?? "-"}/2 · authority ${parts.authority ?? "-"}/2 · consistency ${parts.verification ?? "-"}/1`,
      ...(derived.length ? ["Derived (not direct; caps score at 4): " + derived.join(", ")] : [])].join("|");
    return `<span class="conf ${r.confidence <= 2 ? "low" : ""}" data-tip="${esc(tip)}" tabindex="0"><b class="conf-num">${r.confidence}</b></span>`;
  }
  function sourceChips(r) {
    const set = new Set(r.evidence.map(e => e.channel));
    if (!set.size) return `<span class="chip t2">blocked</span>`;
    return [...set].map(c => `<span class="chip ${c.includes("SEC") ? "sec" : c.includes("IR") ? "ir" : "t2"}">${esc(c)}</span>`).join("");
  }
  function evidenceCell(r, max = 2) {
    const uniq = [...new Map(r.evidence.map(e => [e.url, e])).values()];
    if (!uniq.length) return `<span class="muted">No first-party evidence</span>`;
    const items = uniq.slice(0, max).map(e => {
      const label = e.channel.includes("SEC") ? "SEC" : e.channel.includes("IR") ? "Issuer IR" : e.channel.includes("Exchange") ? "Exchange" : "Link";
      return `<a href="${esc(e.url)}" target="_blank" rel="noopener">${label} · ${esc(e.url.replace(/^https?:\/\//, "").slice(0, 46))}</a>`;
    }).join("");
    const more = uniq.length > max ? `<span class="ev-more" data-more="${r.id}">+${uniq.length - max} more</span>` : "";
    return `<div class="ev-links">${items}${more}</div>`;
  }
  function gtCell(r) {
    if (r.gt_match === true) return `<span class="gt yes">✓</span>`;
    if (r.gt_match === false) return `<span class="gt no">✗</span>`;
    return `<span class="muted">—</span>`;
  }
  function gtMini(r) {
    if (r.gt_match === true) return `<span class="gt yes" title="GT: all core fields match">✓</span>`;
    if (r.gt_match === false) return `<span class="gt no" title="GT: mismatch (see Details)">✗</span>`;
    return `<span class="muted" title="No GT">—</span>`;
  }
  function mainRow(r) {
    const exVal = r.ex_date || r.event_date || "";
    const exLabel = r.ex_date
      ? (r.ex_date_basis === "explicit" ? "Ex-date" : "Ex-date · T+1 derived")
      : (r.event_date_label || "");
    const curDerived = r.currency && r.currency_basis && r.currency_basis !== "explicit" && r.currency_basis !== "missing";
    const curSub = curDerived ? `<span class="event-sub" title="Derived currency: ${esc(r.currency_basis)}; confidence capped at 4">derived</span>` : "";
    const gtAmt = r.gt && (r.gt.amount_per_share || r.gt.cash_consideration || r.gt.new_per_old);
    const amtSub = r.gt_match === false && gtAmt ? `<span class="event-sub bad">GT ${esc(gtAmt)}</span>` : "";
    const exMissing = r.gt_match === false && r.gt && r.gt.ex_date && !r.ex_date ? `<span class="event-sub bad">GT ${esc(r.gt.ex_date)}</span>` : "";
    const curMissing = r.gt_match === false && r.gt && r.gt.currency && !r.currency ? `<span class="event-sub bad">GT ${esc(r.gt.currency)}</span>` : "";
    return `<tr data-id="${esc(r.id)}">
      <td class="ticker">${esc(r.ticker)}</td>
      <td class="market-type"><span class="mk">${esc(REGION_LABEL[r.region] || r.region)}</span><span class="event-sub">${esc(TYPE_LABEL[r.ca_type] || r.ca_type)}</span></td>
      <td class="date-cell">${r.announcement_date ? esc(r.announcement_date) : "—"}</td>
      <td class="date-cell">${exVal ? esc(exVal) : "—"}${exVal && exLabel ? `<span class="event-sub">${esc(exLabel)}</span>` : ""}${exMissing}</td>
      <td class="date-cell">${r.record_date ? esc(r.record_date) : "—"}</td>
      <td class="date-cell">${r.payment_date ? esc(r.payment_date) : "—"}</td>
      <td class="num">${r.amount ? esc(r.amount) : "—"}${amtSub}</td>
      <td>${r.currency ? esc(r.currency) : "—"}${curSub}${curMissing}</td>
      <td><span class="badge ${r.status}">${esc(STATUS_LABEL[r.status] || r.status)}</span> ${gtMini(r)}</td>
      <td>${confCell(r)}</td>
      <td class="details-col"><button class="expand" data-toggle="${esc(r.id)}" aria-label="Toggle details" title="${state.open.has(r.id) ? "Hide" : "Show"} evidence / GT / model / metrics / note">${state.open.has(r.id) ? "−" : "+"}</button></td>
    </tr>`;
  }
  const FIELD_NAMES = {
    amount_per_share: "Amount / share", record_date: "Record date", payment_date: "Payment date",
    announcement_date: "Announcement date", ex_date: "Ex-date", currency: "Currency",
    new_per_old: "Split ratio", split_ratio: "Split ratio", split_direction: "Split direction",
    effective_date: "Effective date", completion_date: "Completion date",
    legal_effective_date: "Legal effective date", market_effective_date: "Market effective date",
    distribution_date: "Distribution date", event_date: "Event date", expiration_date: "Expiration date",
    delisting_date: "Delisting date", suspension_start: "Suspension start", suspension_end: "Suspension end",
    target: "Target company", target_identity: "Target identity", acquirer_identity: "Acquirer identity",
    issuer_identity: "Issuer identity", parent_identity: "Parent identity",
    cash_consideration: "Cash consideration", cash_term: "Cash term", cash_ccy: "Cash currency",
    stock_term: "Stock term", option_election: "Option election",
    receiving_security: "Receiving security", receiving_currency: "Receiving currency",
    event_dates: "Event dates", parent_ticker: "Parent ticker", child_ticker: "Child ticker",
    stock_rate: "Spin-off ratio", child_ccy: "Child currency", child_issuance: "Child issuance",
    buyback_price: "Buyback price", buyback_ratio: "Buyback ratio", authorization_amount: "Authorization amount",
    subscription_price: "Subscription price", subscription_ratio: "Subscription ratio",
    official_capital_return_classification: "ROC tax classification",
    exchange: "Exchange", market: "Market", status: "Status", reason: "Reason",
    description: "Description", board_approval_date: "Board approval date", amount_basis: "Amount basis",
    period_type: "Period type", frequency: "Frequency", event_status: "Event status", announcement_type: "Announcement type",
    announcement_status: "Announcement status", approval_required: "Approval required", approval_date: "Approval date",
    declared_unit: "Declared unit", ex_date_rule: "Ex-date rule", ex_record_exception: "Ex/record exception",
    market_id: "Market", exchange: "Exchange", ric: "RIC",
    pre_split_amount_per_share: "Pre-split amount", installment_number: "Installment", declaration_total_per_share: "Declaration total",
  };
  function detailRow(r) {
    const gt = r.gt || {}, agent = r.agent || {};
    const note = NOTES[r.id] || "";
    let pairs;
    if (Array.isArray(r.field_comparison) && r.field_comparison.length) {
      pairs = r.field_comparison.map(x => ({ f: x.field, g: x.gt, a: x.agent, ok: !!x.ok, basis: x.basis || "" }));
    } else {
      const fields = ["announcement_date", "amount_per_share", "ex_date", "record_date", "payment_date", "currency",
        "new_per_old", "effective_date", "completion_date", "legal_effective_date", "market_effective_date", "target",
        "cash_consideration", "parent_ticker", "child_ticker", "board_approval_date", "amount_basis",
        "pre_split_amount_per_share", "installment_number", "declaration_total_per_share"];
      pairs = fields.filter(f => gt[f] != null || agent[f] != null).map(f => ({
        f, g: gt[f], a: agent[f], basis: "",
        ok: gt[f] != null && agent[f] != null && String(gt[f]).toLowerCase() === String(agent[f]).toLowerCase()
      }));
    }
    const fieldRows = pairs.map(({ f, g, a, ok, basis }) => (
      `<tr><td>${esc(FIELD_NAMES[f] || f)}${basis ? ` <span class="muted">(${esc(basis)})</span>` : ""}</td><td>${g == null || g === "" ? "—" : esc(g)}</td>` +
      `<td class="${a == null || a === "" ? "bad" : ok ? "ok" : "bad"}">${a == null || a === "" ? "—" : esc(a)}</td></tr>`
    )).join("");
    const uniq = [...new Map(r.evidence.map(e => [e.field + e.url + e.value, e])).values()];
    const evItems = uniq.slice(0, 16).map(e => `<li>
        <div class="meta">${esc(e.field_label)} · ${esc(e.channel)}${e.extractor ? " · " + esc(e.extractor) : ""}${e.form ? " · " + esc(e.form) + " " + esc(e.filed || "") : ""}</div>
        ${e.value ? `<div class="q"><b>${esc(e.value)}</b>${e.quote ? " — " + sourceQuote(e.quote) : ""}</div>` : ""}
        ${e.url ? `<a href="${esc(e.url)}" target="_blank" rel="noopener">${esc(e.url.slice(0, 110))}</a>` : `<span class="muted">contract-allowed derivation (no URL)</span>`}</li>`).join("") ||
      `<li class="muted">No first-party evidence: ${esc(r.note_default || "source unreachable")}</li>`;
    const m = r.metrics || {};
    const hasDocs = m.documents !== undefined;
    const calls = m.calls != null ? m.calls : (m.model_calls || 0);
    const cards = [[`${m.duration_s || 0}s`, "Wall clock"]];
    if (r.suite === "ca11_blind") {
      cards.push(
        [r.completeness_group || "—", "Required completeness group"],
        [num(m.documents || 0), "Source documents"],
        [m.discovery || "—", "Discovery channel"],
        [m.router_mode || "—", "Router mode"],
        [m.origin || "—", "Extraction origin"],
        [m.case_state || "—", "Case state"],
      );
      if (r.model) cards.push([MODEL_SHORT[r.model] || r.model, "Model"]);
    } else {
      if (hasDocs) {
        cards.push([num(m.documents || 0), "SEC documents read"], [num(m.requests || 0), "HTTP requests"],
          [`${((m.bytes || 0) / 1e6).toFixed(1)} MB`, "Downloaded"], [num(m.failures || 0), "Fetch failures"]);
      }
      if (calls > 0) {
        cards.push([money(m.cost_usd || 0), "Est. cost"], [num(calls), "Model calls"],
          [`${num(m.input_tokens || 0)} / ${num(m.output_tokens || 0)}`, "Tokens in / out"],
          [`${((m.model_latency_ms || 0) / 1000).toFixed(1)}s`, "Model latency"]);
        if (m.cost_per_call) cards.push([money(m.cost_per_call), "Cost / call"]);
        if (m.latency_share) cards.push([`${Math.round(m.latency_share * 100)}%`, "Latency / wall clock"]);
        if (m.web_search_calls) cards.push([m.web_search_calls, "Web searches"]);
      } else if (hasDocs || r.model === "rules-only" || String(r.model || "").includes("rules")) {
        cards.push(["$0.00", "LLM cost"], ["0", "Model calls"], ["rules-only", "Run mode"]);
      }
    }
    const metrics = cards.length > 1 ? `<h4 class="spaced">Run metrics · ${r.suite === "ca11_blind" ? "pipeline & provenance" : "cost &amp; time"}</h4>
        <div class="metric-grid">${cards.map(([v, l]) => `<div><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join("")}</div>` :
      `<h4 class="spaced">Run metrics · cost &amp; time</h4>
        <div class="metric-grid"><div><b>—</b><span>Not recorded for this run</span></div></div>`;
    const modeTable = Array.isArray(r.mode_results) && r.mode_results.length
      ? `<h4 class="spaced">Evaluation modes · holdout-20</h4>
         <table class="mini"><thead><tr><th>Mode</th><th>Result</th><th>Missing</th><th>Basis</th></tr></thead><tbody>${r.mode_results.map(m => `<tr><td>${esc(m.label || m.mode)}</td><td class="${m.success ? "ok" : "bad"}">${m.success ? "PASS ✓" : "FAIL ✗"}</td><td>${esc((m.missing || []).join(", ") || "—")}</td><td>${esc((m.currency_basis || "—") + " / " + (m.ex_date_basis || "—"))}</td></tr>`).join("")}</tbody></table>`
      : "";
    const tierTable = r.tier_mode
      ? `<h4 class="spaced">Tier ablation · AU+HK pilot</h4>
         <table class="mini"><thead><tr><th>Mode</th><th>Core pass</th><th>n</th></tr></thead><tbody>${Object.entries(r.tier_mode).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v.pass)}</td><td>${esc(v.n)}</td></tr>`).join("")}</tbody></table>`
      : "";
    const modelNote = (r.models && r.models.length) ? `<h4 class="spaced">Model(s) used</h4>
        <table class="mini"><tbody>${r.models.map(u => `<tr><td>${esc(u.model || "")}</td><td>${num(u.calls || 0)} call(s) · ${num(u.input_tokens || 0)}/${num(u.output_tokens || 0)} tok · ${money(u.cost_usd || 0)}</td></tr>`).join("")}</tbody></table>
        ${(r.escalation_reason && r.escalation_reason.length) ? `<div class="trigger-note">Escalated to stronger model: ${esc(r.escalation_reason.join("; "))}</div>` : ""}` : "";
    const parts = r.confidence_parts || {};
    const derivedBases = new Set(["t_plus_1_derived", "symbol_derived", "symbol_derived_amount_context", "evidence_derived", "context_derived"]);
    const hasDerivedCore = derivedBases.has(r.currency_basis) || derivedBases.has(r.ex_date_basis) || r.direct_evidence === false;
    return `<tr class="detail-row" data-detail="${esc(r.id)}"><td colspan="11"><div class="detail">
      <div>
        <h4>Field comparison · GT vs Agent</h4>
        <table class="mini"><thead><tr><th>Field</th><th>GT</th><th>Agent</th></tr></thead><tbody>${fieldRows || `<tr><td colspan="3" class="muted">No field comparison</td></tr>`}</tbody></table>
        <div class="note-edit"><label>Review note <input data-note="${esc(r.id)}" placeholder="Add note…" value="${esc(note)}" class="${note ? "has-note" : ""}"></label>
        <span class="muted">Saved in this browser; included in CSV/Excel/email exports.</span></div>
        <h4 class="spaced">Confidence breakdown</h4>
        <table class="mini"><tbody>
          ${r.confidence_level ? `<tr><td>Business confidence</td><td><b>${esc(r.confidence_level)}</b> · ${r.direct_evidence ? "direct evidence only" : "includes derived fields"}</td></tr>` : ""}
          <tr><td>Completeness</td><td>${parts.completeness ?? "—"} / 2</td></tr>
          <tr><td>Authority (direct evidence only)</td><td>${parts.authority ?? "—"} / 2</td></tr>
          <tr><td>Consistency</td><td>${parts.verification ?? "—"} / 1</td></tr>
          ${r.ex_date_basis && r.ex_date_basis !== "missing" ? `<tr><td>Ex-date basis</td><td>${esc(r.ex_date_basis)}</td></tr>` : ""}
          ${r.currency_basis && r.currency_basis !== "missing" ? `<tr><td>Currency basis</td><td>${esc(r.currency_basis)}</td></tr>` : ""}
        </tbody></table>
        ${hasDerivedCore ? `<div class="trigger-note">Authority capped (non-direct evidence): at least one core field is contract-derived (e.g. US T+1 ex-date or amount-adjacent '$' currency) rather than directly quoted. Business confidence remains ${esc(r.confidence_level || "unchanged")} with direct_evidence=false.</div>` : ""}
        ${r.note_default ? `<div class="trigger-note">Channel note: ${esc(r.note_default)}</div>` : ""}
        ${modeTable}
        ${tierTable}
        ${modelNote}
        ${metrics}
      </div>
      <div>
        <h4>Evidence text / URLs</h4>
        <ul class="evidence-list">${evItems}</ul>
      </div>
    </div></td></tr>`;
  }
  function render() {
    const suiteTotal = activeSuiteRows().length;
    const data = filtered();
    state.lastFiltered = data;
    $("#row-count").textContent = "Showing " + data.length + " / " + suiteTotal;
    $("#empty").hidden = data.length > 0;
    $("#tbody").innerHTML = data.map(r => mainRow(r) + (state.open.has(r.id) ? detailRow(r) : "")).join("");
    if (typeof syncScrollUi === "function") requestAnimationFrame(syncScrollUi);
  }

  /* ---------- CSV ---------- */
  function csvFor(list) {
    // Readable, Excel-friendly CSV (BOM + CRLF, per-channel evidence columns,
    // concise GT field check). Logic lives in export.js so it can be unit-tested.
    return window.CAExport.buildCsv(list, {
      notes: NOTES,
      labels: { region: REGION_LABEL, type: TYPE_LABEL, status: STATUS_LABEL },
    });
  }
  function download(filename, text, type) {
    const blob = new Blob([text], { type: type || "text/plain;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    a.click();
    URL.revokeObjectURL(a.href);
  }
  function stamp() {
    const d = new Date();
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}`;
  }
  $("#export-csv").addEventListener("click", () => {
    const data = state.lastFiltered.length ? state.lastFiltered : filtered();
    download(`ca-evidence-${stamp()}.csv`, csvFor(data), "text/csv;charset=utf-8");
  });
  $("#export-xlsx").addEventListener("click", () => {
    const data = state.lastFiltered.length ? state.lastFiltered : filtered();
    downloadBytes(`ca-evidence-${stamp()}.xlsx`, xlsxFor(data), XLSX_MIME);
  });

  /* ---------- email ---------- */
  function utf8B64(str) {
    const bytes = new TextEncoder().encode(str);
    let bin = "";
    for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    return btoa(bin);
  }
  function wrap76(b64) { return b64.replace(/(.{76})/g, "$1\r\n").trim(); }
  function buildEml({ to, subject, body, filename, csv, html, attachments }) {
    const mix = "----=_FinAI_mix_" + Date.now();
    const alt = "----=_FinAI_alt_" + Date.now();
    // No From header: Exchange rejects "send on behalf of no-reply@localhost"
    // (SendAsDenied). Without From the mail client uses the sender's own account.
    const lines = [
      "To: " + to.join(", "),
      "Subject: =?UTF-8?B?" + utf8B64(subject) + "?=",
      "Date: " + new Date().toUTCString(),
      "MIME-Version: 1.0",
      "X-Unsent: 1",
      'Content-Type: multipart/mixed; boundary="' + mix + '"',
      "",
      "--" + mix,
      'Content-Type: multipart/alternative; boundary="' + alt + '"',
      "",
      "--" + alt,
      "Content-Type: text/plain; charset=UTF-8",
      "Content-Transfer-Encoding: base64",
      "",
      wrap76(utf8B64(body)),
      "",
    ];
    if (html) {
      lines.push("--" + alt, "Content-Type: text/html; charset=UTF-8", "Content-Transfer-Encoding: base64", "", wrap76(utf8B64(html)), "");
    }
    lines.push("--" + alt + "--", "");
    lines.push("--" + mix, 'Content-Type: text/csv; name="' + filename + '"', "Content-Transfer-Encoding: base64", 'Content-Disposition: attachment; filename="' + filename + '"', "", wrap76(utf8B64(csv)), "");
    for (const a of attachments || []) {
      lines.push("--" + mix, "Content-Type: " + a.contentType + '; name="' + a.filename + '"', "Content-Transfer-Encoding: base64", 'Content-Disposition: attachment; filename="' + a.filename + '"', "", wrap76(a.b64), "");
    }
    lines.push("--" + mix + "--", "");
    return lines.join("\r\n");
  }
  const XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
  function xlsxFor(list) {
    return window.CAExport.buildXlsx(list, {
      notes: NOTES,
      labels: { region: REGION_LABEL, type: TYPE_LABEL, status: STATUS_LABEL },
    });
  }
  function downloadBytes(filename, bytes, type) {
    const blob = new Blob([bytes], { type: type || "application/octet-stream" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    a.click();
    URL.revokeObjectURL(a.href);
  }
  function emailAssets(list, message, scopeLabel) {
    const ts = stamp();
    const csvName = `ca-evidence-${ts}.csv`;
    const xlsxName = `ca-evidence-${ts}.xlsx`;
    const csv = csvFor(list);
    const xlsxB64 = window.CAExport.bytesToBase64(xlsxFor(list));
    const html = window.CAExport.buildEmailHtml(list, {
      message, scopeLabel, notes: NOTES,
      labels: { region: REGION_LABEL, type: TYPE_LABEL, status: STATUS_LABEL },
      attachments: [csvName, xlsxName],
    });
    return { csvName, xlsxName, csv, xlsxB64, html };
  }
  const dialog = $("#email-dialog");
  function openEmail() {
    const list = state.lastFiltered.length ? state.lastFiltered : filtered();
    $("#email-summary").textContent = list.length + " rows: the table is rendered directly in the email body (HTML), and both a CSV and a formatted Excel workbook are attached.";
    $("#email-to").value = EMAIL_PREFS.to || "";
    $("#email-subject").value = EMAIL_PREFS.subject || `CA Evidence export — ${new Date().toISOString().slice(0, 10)}`;
    $("#email-body").value = EMAIL_PREFS.body || "Hi,\n\nPlease find the corporate actions evidence table below. A CSV and a formatted Excel workbook are attached for sorting/filtering.\n\nGenerated by FinAI CA Evidence.";
    $("#email-status").textContent = "";
    $("#email-status").className = "muted";
    if (LOCAL_HELPER !== "") {
      $("#email-hint").textContent = "Local Mail.app helper connected: Send opens an editable Mail window with the HTML table in the body plus CSV and Excel attachments — review and press Send there.";
    } else {
      $("#email-hint").textContent = STATIC_MODE
        ? "GitHub Pages mode (no mail server): Send downloads an .eml draft with the HTML table in the body and CSV + Excel attachments — open it in Outlook/Thunderbird and press Send."
        : "Send delivers the HTML table in the email body with CSV + Excel attachments; if SMTP is not configured the server returns an .eml draft.";
    }
    dialog.showModal();
  }
  $("#open-email").addEventListener("click", openEmail);
  $("#email-cancel").addEventListener("click", () => dialog.close());
  $("#email-csv").addEventListener("click", () => {
    const scope = document.querySelector('input[name="scope"]:checked').value;
    const list = scope === "all" ? rows : (state.lastFiltered.length ? state.lastFiltered : filtered());
    const filename = `ca-evidence-${stamp()}.csv`;
    download(filename, csvFor(list), "text/csv;charset=utf-8");
    const status = $("#email-status");
    status.innerHTML = `Downloaded <b>${filename}</b> (${list.length} rows). Compose the email in your mail client and attach this file.`;
    status.className = "ok";
  });
  $("#email-xlsx").addEventListener("click", () => {
    const scope = document.querySelector('input[name="scope"]:checked').value;
    const list = scope === "all" ? rows : (state.lastFiltered.length ? state.lastFiltered : filtered());
    const filename = `ca-evidence-${stamp()}.xlsx`;
    downloadBytes(filename, xlsxFor(list), XLSX_MIME);
    const status = $("#email-status");
    status.innerHTML = `Downloaded <b>${filename}</b> (${list.length} rows).`;
    status.className = "ok";
  });
  $("#email-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const to = $("#email-to").value.split(/[,;\s]+/).filter(Boolean);
    const invalid = to.filter(x => !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(x));
    const status = $("#email-status");
    if (!to.length || invalid.length) { status.textContent = "Please enter valid recipient email addresses."; status.className = "muted error"; return; }
    const scope = document.querySelector('input[name="scope"]:checked').value;
    const list = scope === "all" ? rows : (state.lastFiltered.length ? state.lastFiltered : filtered());
    const scopeLabel = scope === "all" ? "all rows" : "filtered view";
    const subject = $("#email-subject").value || "CA Evidence export";
    const message = $("#email-body").value;
    const { csvName, xlsxName, csv, xlsxB64, html } = emailAssets(list, message, scopeLabel);
    const payload = { to, subject, message, html, csv, filename: csvName, xlsx_base64: xlsxB64, xlsx_filename: xlsxName, rows: list.length };
    localStorage.setItem(EMAIL_KEY, JSON.stringify({ to: $("#email-to").value, subject, body: message }));
    $("#email-send").disabled = true;
    status.textContent = "Sending…"; status.className = "muted";
    await detectHelper();
    if (LOCAL_HELPER !== "") {
      try {
        const res = await fetch(LOCAL_HELPER + "/api/mailapp", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
        const data = await res.json();
        if (res.ok && data.mode === "mailapp") {
          status.innerHTML = `Opened an editable Mail window to ${to.join(", ")} — HTML table in the body, <code>${esc(csvName)}</code> and <code>${esc(xlsxName)}</code> attached. Review it and press <b>Send</b> in Mail.`;
          status.className = "ok";
          $("#email-send").disabled = false;
          return;
        }
      } catch (e) { /* helper went away: fall back */ }
    }
    if (STATIC_MODE) {
      const emlName = `ca-evidence-${stamp()}.eml`;
      const eml = buildEml({ to, subject, body: message, filename: csvName, csv, html,
        attachments: [{ filename: xlsxName, contentType: XLSX_MIME, b64: xlsxB64 }] });
      download(emlName, eml, "message/rfc822");
      status.innerHTML = `Downloaded <b>${emlName}</b> — this is an <b>unsent draft file, nothing has been sent yet</b>. It contains the HTML table in the body plus CSV and Excel attachments; open it in Outlook / Thunderbird and press Send.`;
      status.className = "ok";
      $("#email-send").disabled = false;
      return;
    }
    try {
      const res = await fetch("/api/email", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "send failed");
      if (data.mode === "smtp") {
        status.textContent = `Sent to ${to.join(", ")} (${list.length} rows, HTML table in body, ${csvName} + ${xlsxName} attached).`;
        status.className = "ok";
      } else {
        status.innerHTML = `SMTP is not configured on this server, so an .eml file was generated: <a href="${esc(data.download)}" download>${esc(data.filename || csvName)}</a> — it includes the HTML table and CSV + Excel attachments.`;
        status.className = "ok";
      }
    } catch (err) {
      status.textContent = "Error: " + (err.message || err);
      status.className = "error";
    } finally {
      $("#email-send").disabled = false;
    }
  });

  /* ---------- events ---------- */
  if (suiteSelect) {
    suiteSelect.addEventListener("change", (e) => {
      state.suite = e.target.value;
      state.open.clear();
      renderDashboard();
      render();
    });
  }
  ["region", "type", "status", "conf", "channel"].forEach(key => {
    $(`#f-${key}`).addEventListener("change", (e) => { state[key] = e.target.value; render(); });
  });
  $("#f-adjust").addEventListener("input", () => render());
  $("#f-q").addEventListener("input", (e) => { state.q = e.target.value; render(); });
  $("#reset").addEventListener("click", () => {
    state.region = state.type = state.status = state.channel = state.q = ""; state.conf = "0";
    $("#f-adjust").value = "";
    $("#f-region").value = ""; $("#f-type").value = ""; $("#f-status").value = ""; $("#f-conf").value = "0"; $("#f-channel").value = ""; $("#f-q").value = "";
    render();
  });
  document.querySelectorAll("thead th[data-sort]").forEach(th => th.addEventListener("click", () => {
    const k = th.dataset.sort; state.dir = state.sortKey === k ? -state.dir : 1; state.sortKey = k; render();
  }));
  document.addEventListener("click", (ev) => {
    const t = ev.target.closest("[data-toggle]");
    if (t) { const id = t.dataset.toggle; state.open.has(id) ? state.open.delete(id) : state.open.add(id); render(); return; }
    const more = ev.target.closest("[data-more]");
    if (more) { state.open.add(more.dataset.more); render(); return; }
    // Clicking a main row also expands/collapses details (skip links, inputs, buttons).
    if (ev.target.closest("a, input, button, select, textarea, .detail-row")) return;
    const tr = ev.target.closest("tr[data-id]");
    if (tr) { const id = tr.dataset.id; state.open.has(id) ? state.open.delete(id) : state.open.add(id); render(); }
  });
  // Horizontal navigation without a trackpad: buttons, Shift+wheel, arrow keys.
  const tableWrap = document.querySelector(".table-wrap");
  function syncScrollUi() {
    if (!tableWrap) return;
    const overflow = tableWrap.scrollWidth > tableWrap.clientWidth + 4;
    const l = $("#scroll-left"), r = $("#scroll-right"), hint = $("#table-hint");
    if (l) l.disabled = !overflow || tableWrap.scrollLeft <= 2;
    if (r) r.disabled = !overflow || tableWrap.scrollLeft + tableWrap.clientWidth >= tableWrap.scrollWidth - 2;
    if (hint) hint.textContent = overflow
      ? "Core columns are Announcement · Ex-date · Record · Pay · Amount · Currency. Use ← / → (or Shift + wheel) to see more; Ticker stays pinned."
      : "All core columns fit on screen: Announcement · Ex-date · Record · Pay · Amount · Currency. Expand a row for evidence, GT, model, metrics and notes.";
  }
  if (tableWrap) {
    ["scroll-left", "scroll-right"].forEach((id, i) => {
      const btn = $("#" + id);
      if (btn) btn.addEventListener("click", () => tableWrap.scrollBy({ left: i ? 320 : -320, behavior: "smooth" }));
    });
    tableWrap.addEventListener("scroll", syncScrollUi, { passive: true });
    tableWrap.addEventListener("wheel", (e) => {
      if (e.shiftKey && Math.abs(e.deltaY) > Math.abs(e.deltaX)) { tableWrap.scrollLeft += e.deltaY; e.preventDefault(); }
    }, { passive: false });
    tableWrap.addEventListener("keydown", (e) => {
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        tableWrap.scrollBy({ left: e.key === "ArrowRight" ? 240 : -240, behavior: "smooth" }); e.preventDefault();
      }
    });
    window.addEventListener("resize", syncScrollUi);
  }
  document.addEventListener("input", (ev) => {
    const t = ev.target.closest("[data-note]");
    if (!t) return;
    const id = t.dataset.note, val = t.value;
    if (val.trim()) NOTES[id] = val; else delete NOTES[id];
    saveJSON(NOTES_KEY, NOTES);
    t.classList.toggle("has-note", !!val.trim());
  });

  const tipEl = document.createElement("div");
  tipEl.className = "conf-tip-fixed";
  document.body.appendChild(tipEl);
  function showTip(target) {
    const lines = (target.dataset.tip || "").split("|");
    tipEl.innerHTML = lines.map((line, i) => i === 0 ? `<b>${esc(line)}</b>` : `<div>${esc(line)}</div>`).join("");
    tipEl.style.display = "block";
    const rect = target.getBoundingClientRect();
    const width = Math.min(340, window.innerWidth - 16);
    tipEl.style.width = width + "px";
    const height = tipEl.offsetHeight;
    let top = rect.top - height - 10;
    if (top < 8) top = rect.bottom + 10;
    let left = rect.left + rect.width / 2 - width / 2;
    left = Math.max(8, Math.min(left, window.innerWidth - width - 8));
    tipEl.style.top = top + "px";
    tipEl.style.left = left + "px";
  }
  document.addEventListener("mouseover", (ev) => {
    const c = ev.target.closest("[data-tip]");
    if (c) showTip(c);
  });
  document.addEventListener("mouseout", (ev) => {
    if (ev.target.closest("[data-tip]")) tipEl.style.display = "none";
  });
  document.addEventListener("focusin", (ev) => {
    const c = ev.target.closest("[data-tip]");
    if (c) showTip(c);
  });
  document.addEventListener("focusout", () => { tipEl.style.display = "none"; });

  render();
})();
