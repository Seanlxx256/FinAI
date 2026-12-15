(function () {
  const D = window.APP_DATA;
  const NOTES_KEY = "finai-ca-notes-v1";
  const EMAIL_KEY = "finai-ca-email-v1";
  const NOTES = loadJSON(NOTES_KEY);
  const EMAIL_PREFS = loadJSON(EMAIL_KEY);
  const state = { region: "", type: "", status: "", conf: "0", channel: "", q: "", sortKey: "ticker", dir: 1, open: new Set(), lastFiltered: [] };
  const $ = (sel) => document.querySelector(sel);
  const esc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const num = (n) => Number(n).toLocaleString("en-US");
  const pct = (n, d = 1) => (Number(n) * 100).toFixed(d) + "%";
  const money = (n) => "$" + Number(n).toFixed(n < 1 ? 3 : 2);
  const STATUS_LABEL = { verified: "Verified", indicative: "Indicative", blocked: "Blocked" };
  const TYPE_LABEL = { CASH_DIVIDEND: "Cash Dividend", STOCK_SPLIT: "Stock Split", MERGER: "Merger", SPIN_OFF: "Spin-off", OTHER_CORPORATE_ACTION: "Other CA" };
  const REGION_LABEL = { US: "United States", CA: "Canada" };
  const MODEL_SHORT = { "gpt-4.1-mini": "4.1-mini", "gpt-6.1-sol": "6.1-sol" };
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
  const rows = D.rows;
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
  fetch("/api/email/config").then((r) => { if (!r.ok) STATIC_MODE = true; }).catch(() => { STATIC_MODE = true; });
  detectHelper();

  /* ---------- meta / KPIs ---------- */
  const pitComposed = ((ND && ND.provenance) || "").toLowerCase().includes("composed");
  $("#run-meta").textContent = "Data generated: " + new Date().toLocaleString("en-US", { hour12: false })
    + " · 40-case US dividend run (R0 baseline) + 20-case US PIT non-dividend (ticker + announcement only) + 20-name Canada cash-dividend pilot"
    + (pitComposed ? " · PIT result composed from R11 full run + R12 deterministic fixes (LLM provider 429; full rerun pending)" : "");
  $("#hero-total").textContent = num(rows.length);
  const heroPass = (S.pass + (ND.pass || 0) + (CA.pass || 0)) + "/" + (S.benchmark_cases + (ND.cases || 0) + (CA.cases || 0));
  $("#hero-pass").textContent = heroPass;
  const combinedCalls = (S.total_calls || 0) + (ND.total_calls || 0) + (CA.total_calls || 0);
  const combinedCost = (S.total_cost_usd || 0) + (ND.total_cost_usd || 0) + (CA.total_cost_usd || 0);
  const kpis = [
    ["Event coverage", num(rows.length), "US dividends (40) + US PIT non-dividend (19) + Canada cash-dividend pilot (20)"],
    ["Dividend benchmark", pct(S.pass / S.benchmark_cases), S.pass + " / " + S.benchmark_cases + " core fields identical"],
    ["Non-dividend (PIT)", ND.cases ? (ND.pass + " / " + ND.cases + " full") : "—",
      ND.cases ? ("PIT " + (ND.pit_pass || 0) + "/" + (ND.pit_cases || 0) + " · family " + (ND.family_ok || 0) + "/" + ND.cases + " · CLEAN " + (ND.clean_pass || 0) + "/" + (ND.clean_cases || 0) + " · overlay " + (ND.overlay_cases || 0) + " · GT look-ahead completion/child fields excluded from PIT") : ""],
    ["Canada cash div", CA.cases ? (CA.pass + " / " + CA.evaluated + (CA.blocked ? " (+" + CA.blocked + " blocked)" : "")) : "—",
      CA.cases ? ("TMX + SEC/Q4; " + CA.cases + " names, " + CA.evidence_coverage + " with evidence") : ""],
    ["Avg confidence", S.avg_confidence + " / 5", "5 = every field from SEC or issuer official source"],
    ["Avg time / case", "Div " + S.avg_duration_s + "s · Non-div " + (ND.avg_duration_s || 0) + "s · CA " + (CA.avg_duration_s || 0) + "s", "Wall clock per case; non-dividend uses SEC cache + parallel fetch"],
    ["Model calls", "Div " + S.avg_calls + " · Non-div " + (ND.avg_calls || 0) + " · CA " + (CA.avg_calls || 0), "Total " + num(combinedCalls) + " calls"],
    ["Total cost (est.)", money(combinedCost), "Div " + money(S.total_cost_usd) + " · Non-div " + money(ND.total_cost_usd || 0) + " · CA " + money(CA.total_cost_usd || 0)],
  ];
  $("#kpis").innerHTML = kpis.map(([label, value, sub]) =>
    `<div class="kpi"><b>${esc(value)}</b><span>${esc(label)}</span><span class="kpi-sub">${esc(sub)}</span></div>`).join("");

  /* ---------- distributions ---------- */
  function countBy(key) { return rows.reduce((m, r) => (m[r[key]] = (m[r[key]] || 0) + 1, m), {}); }
  function bars(el, counts, total, statusMode) {
    const entries = Object.entries(counts).sort((a, b) => b[1] - a[1]);
    el.innerHTML = entries.map(([k, v]) => {
      const label = STATUS_LABEL[k] || TYPE_LABEL[k] || REGION_LABEL[k] || k;
      const cls = statusMode ? `fill ${k}` : "fill";
      return `<div class="bar"><span>${esc(label)}</span>
        <div class="track"><div class="${cls}" style="width:${Math.max(2, (v / total) * 100)}%"></div></div>
        <span class="num">${v}</span></div>`;
    }).join("");
  }
  bars($("#dist-status"), countBy("status"), rows.length, true);
  bars($("#dist-type"), countBy("ca_type"), rows.length, false);
  bars($("#dist-region"), countBy("region"), rows.length, false);
  [...new Set(rows.map(r => r.ca_type))].forEach(t => $("#f-type").insertAdjacentHTML("beforeend", `<option value="${t}">${esc(TYPE_LABEL[t] || t)}</option>`));
  [...new Set(rows.map(r => r.region))].forEach(t => $("#f-region").insertAdjacentHTML("beforeend", `<option value="${t}">${esc(REGION_LABEL[t] || t)}</option>`));

  /* ---------- filtering / sorting ---------- */
  function filtered() {
    const q = state.q.trim().toLowerCase();
    return rows.filter(r => {
      if (state.region && r.region !== state.region) return false;
      if (state.type && r.ca_type !== state.type) return false;
      if (state.status && r.status !== state.status) return false;
      if (Number(r.confidence) < Number(state.conf)) return false;
      if (state.channel === "none") { if (r.evidence.length) return false; }
      else if (state.channel) { if (!r.evidence.some(e => e.channel === state.channel)) return false; }
      if (q) {
        const hay = [r.ticker, r.ca_type, r.note_default, NOTES[r.id] || "", r.status, ...r.evidence.map(e => e.url)].join(" ").toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    }).sort((a, b) => {
      const k = state.sortKey; let va = a[k], vb = b[k];
      if (k === "confidence") { va = a.confidence; vb = b.confidence; }
      if (k === "status") { const order = { verified: 0, indicative: 1, blocked: 2 }; va = order[a.status]; vb = order[b.status]; }
      return (va > vb ? 1 : va < vb ? -1 : 0) * state.dir;
    });
  }

  /* ---------- cells ---------- */
  const CONF_SCALE = {
    5: "Very confident — all core fields from SEC filings / issuer official sources, cross-checked and GT-matched.",
    4: "Confident — official evidence, but one field is missing or only secondarily confirmed.",
    3: "Moderate — official evidence without a GT baseline (pilot) or more than one field still unconfirmed.",
    2: "Low — partial evidence, significant gaps or non-first-party corroboration only.",
    1: "Very low — blocked sources, only fragments of first-party evidence available.",
    0: "No evidence — no first-party source reachable; nothing can be verified.",
  };
  function confCell(r) {
    const parts = r.confidence_parts || {};
    const scale = CONF_SCALE[r.confidence] || "";
    const tip = [`${r.confidence}/5`, scale,
      `Breakdown: completeness ${parts.completeness ?? "-"}/2 · authority ${parts.authority ?? "-"}/2 · consistency ${parts.verification ?? "-"}/1`].join("|");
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
  function mainRow(r) {
    const note = NOTES[r.id] || "";
    return `<tr data-id="${esc(r.id)}">
      <td class="ticker">${esc(r.ticker)}</td>
      <td>${esc(REGION_LABEL[r.region] || r.region)}</td>
      <td>${esc(TYPE_LABEL[r.ca_type] || r.ca_type)}</td>
      <td class="model" title="${esc(r.model || "")}">${esc(modelLabel(r))}</td>
      <td>${r.event_date ? esc(r.event_date) : "—"}<span class="event-sub">${esc(r.event_date_label || "")}</span></td>
      <td class="num">${r.amount ? esc(r.amount) : "—"}${r.gt_match === false && r.gt && (r.gt.amount_per_share || r.gt.cash_consideration || r.gt.new_per_old) ? `<span class="event-sub bad">GT ${esc(r.gt.amount_per_share || r.gt.cash_consideration || r.gt.new_per_old)}</span>` : ""}${r.payment_date ? `<span class="event-sub">Pay ${esc(r.payment_date)}</span>` : ""}</td>
      <td><span class="badge ${r.status}">${esc(STATUS_LABEL[r.status] || r.status)}</span></td>
      <td>${confCell(r)}</td>
      <td><div class="chips">${sourceChips(r)}</div></td>
      <td>${evidenceCell(r)}</td>
      <td>${gtCell(r)}</td>
      <td class="note-cell"><input data-note="${esc(r.id)}" placeholder="Add note…" value="${esc(note)}" class="${note ? "has-note" : ""}"></td>
      <td><button class="expand" data-toggle="${esc(r.id)}" aria-label="Toggle details">${state.open.has(r.id) ? "−" : "+"}</button></td>
    </tr>`;
  }
  const FIELD_NAMES = { amount_per_share: "Amount / share", record_date: "Record date", payment_date: "Payment date",
    announcement_date: "Announcement date", new_per_old: "Split ratio", effective_date: "Effective date",
    completion_date: "Completion date", legal_effective_date: "Legal effective date",
    market_effective_date: "Market effective date", target: "Target company",
    cash_consideration: "Cash consideration", parent_ticker: "Parent ticker", child_ticker: "Child ticker",
    description: "Description" };
  function detailRow(r) {
    const gt = r.gt || {}, agent = r.agent || {};
    let pairs;
    if (Array.isArray(r.field_comparison) && r.field_comparison.length) {
      pairs = r.field_comparison.map(x => ({ f: x.field, g: x.gt, a: x.agent, ok: !!x.ok }));
    } else {
      const fields = ["amount_per_share", "record_date", "payment_date", "announcement_date", "new_per_old",
        "effective_date", "completion_date", "legal_effective_date", "market_effective_date", "target",
        "cash_consideration", "parent_ticker", "child_ticker"];
      pairs = fields.filter(f => gt[f] != null || agent[f] != null).map(f => ({
        f, g: gt[f], a: agent[f],
        ok: gt[f] != null && agent[f] != null && String(gt[f]).toLowerCase() === String(agent[f]).toLowerCase()
      }));
    }
    const fieldRows = pairs.map(({ f, g, a, ok }) => (
      `<tr><td>${esc(FIELD_NAMES[f] || f)}</td><td>${g == null || g === "" ? "—" : esc(g)}</td>` +
      `<td class="${a == null || a === "" ? "bad" : ok ? "ok" : "bad"}">${a == null || a === "" ? "—" : esc(a)}</td></tr>`
    )).join("");
    const uniq = [...new Map(r.evidence.map(e => [e.field + e.url + e.value, e])).values()];
    const evItems = uniq.slice(0, 12).map(e => `<li>
        <div class="meta">${esc(e.field_label)} · ${esc(e.channel)}${e.extractor ? " · " + esc(e.extractor) : ""}${e.form ? " · " + esc(e.form) + " " + esc(e.filed || "") : ""}</div>
        ${e.value ? `<div class="q"><b>${esc(e.value)}</b>${e.quote ? " — " + esc(e.quote) : ""}</div>` : ""}
        <a href="${esc(e.url)}" target="_blank" rel="noopener">${esc(e.url.slice(0, 110))}</a></li>`).join("") ||
      `<li class="muted">No first-party evidence: ${esc(r.note_default || "source unreachable")}</li>`;
    const m = r.metrics || {};
    const hasDocs = m.documents !== undefined;
    const calls = m.calls != null ? m.calls : (m.model_calls || 0);
    const cards = [[`${m.duration_s || 0}s`, "Wall clock"]];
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
    } else if (hasDocs) {
      cards.push(["$0.00", m.llm_skipped ? "LLM skipped (rule-complete)" : "LLM cost"], ["0", "Model calls"]);
    }
    const metrics = cards.length > 1 ? `<h4 class="spaced">Run metrics · cost &amp; time</h4>
        <div class="metric-grid">${cards.map(([v, l]) => `<div><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join("")}</div>` :
      `<h4 class="spaced">Run metrics · cost &amp; time</h4>
        <div class="metric-grid"><div><b>—</b><span>Not recorded for this run</span></div></div>`;
    const modelNote = (r.models && r.models.length) ? `<h4 class="spaced">Model(s) used</h4>
        <table class="mini"><tbody>${r.models.map(u => `<tr><td>${esc(u.model || "")}</td><td>${num(u.calls || 0)} call(s) · ${num(u.input_tokens || 0)}/${num(u.output_tokens || 0)} tok · ${money(u.cost_usd || 0)}</td></tr>`).join("")}</tbody></table>
        ${(r.escalation_reason && r.escalation_reason.length) ? `<div class="trigger-note">Escalated to stronger model: ${esc(r.escalation_reason.join("; "))}</div>` : ""}` : "";
    const parts = r.confidence_parts || {};
    return `<tr class="detail-row" data-detail="${esc(r.id)}"><td colspan="13"><div class="detail">
      <div>
        <h4>Field comparison · GT vs Agent</h4>
        <table class="mini"><thead><tr><th>Field</th><th>GT</th><th>Agent</th></tr></thead><tbody>${fieldRows || `<tr><td colspan="3" class="muted">No field comparison</td></tr>`}</tbody></table>
        <h4 class="spaced">Confidence breakdown</h4>
        <table class="mini"><tbody>
          <tr><td>Completeness</td><td>${parts.completeness ?? "—"} / 2</td></tr>
          <tr><td>Authority</td><td>${parts.authority ?? "—"} / 2</td></tr>
          <tr><td>Consistency</td><td>${parts.verification ?? "—"} / 1</td></tr>
        </tbody></table>
        ${r.note_default ? `<div class="trigger-note">Channel note: ${esc(r.note_default)}</div>` : ""}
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
    const data = filtered();
    state.lastFiltered = data;
    $("#row-count").textContent = "Showing " + data.length + " / " + rows.length;
    $("#empty").hidden = data.length > 0;
    $("#tbody").innerHTML = data.map(r => mainRow(r) + (state.open.has(r.id) ? detailRow(r) : "")).join("");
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
  ["region", "type", "status", "conf", "channel"].forEach(key => {
    $(`#f-${key}`).addEventListener("change", (e) => { state[key] = e.target.value; render(); });
  });
  $("#f-q").addEventListener("input", (e) => { state.q = e.target.value; render(); });
  $("#reset").addEventListener("click", () => {
    state.region = state.type = state.status = state.channel = state.q = ""; state.conf = "0";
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
    if (more) { state.open.add(more.dataset.more); render(); }
  });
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
