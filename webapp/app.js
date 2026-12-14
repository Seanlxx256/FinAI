(function () {
  const D = window.APP_DATA;
  const STATE_KEY = "finai-ca-notes-v1";
  const NOTES = loadNotes();
  const state = { region: "", type: "", status: "", conf: "0", channel: "", q: "", sortKey: "ticker", dir: 1, open: new Set() };

  const $ = (sel) => document.querySelector(sel);
  const esc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtNum = (n) => Number(n).toLocaleString("en-US");
  const fmtPct = (n, d = 1) => (Number(n) * 100).toFixed(d) + "%";
  const fmtMoney = (n) => "$" + Number(n).toFixed(n < 1 ? 3 : 2);
  const statusLabel = { verified: "已验证 Verified", indicative: "部分 Indicative", blocked: "阻断 Blocked" };
  const typeLabel = { CASH_DIVIDEND: "Cash Dividend", STOCK_SPLIT: "Stock Split", MERGER: "Merger", SPIN_OFF: "Spin-off", OTHER_CORPORATE_ACTION: "Other CA" };
  const typeCN = { CASH_DIVIDEND: "现金股息", STOCK_SPLIT: "拆股", MERGER: "并购", SPIN_OFF: "分拆", OTHER_CORPORATE_ACTION: "其他 CA" };
  const regionLabel = { US: "美国 US", CA: "加拿大 CA" };

  function loadNotes() { try { return JSON.parse(localStorage.getItem(STATE_KEY) || "{}"); } catch (e) { return {}; } }
  function saveNotes() { localStorage.setItem(STATE_KEY, JSON.stringify(NOTES)); }

  const S = D.summary;
  const rows = D.rows;

  /* ---------- KPI + hero ---------- */
  document.getElementById("run-meta").textContent = "数据生成：" + new Date().toLocaleString("zh-CN", { hour12: false });
  document.getElementById("hero-total").textContent = fmtNum(rows.length);
  document.getElementById("hero-pass").textContent = S.pass + "/" + S.benchmark_cases;
  const kpis = [
    ["事件覆盖率", fmtNum(rows.length), "全部记录（含非股息/加拿大试点）"],
    ["股息基准通过率", fmtPct(S.pass / S.benchmark_cases), S.pass + " / " + S.benchmark_cases + " 全部核心字段一致"],
    ["平均置信度", S.avg_confidence + " / 5", "满分 = 全部字段来自 SEC / 发行人官方"],
    ["平均耗时 / 票", S.avg_duration_s + "s", "墙钟时长（40 题权威跑）"],
    ["平均模型调用", S.avg_calls + " 次", "共 " + fmtNum(S.total_calls) + " 次调用"],
    ["总成本（估算）", fmtMoney(S.total_cost_usd), fmtNum(S.total_tokens) + " tokens · 均价目表"],
  ];
  document.getElementById("kpis").innerHTML = kpis.map(([label, value, sub]) =>
    `<div class="kpi"><b>${esc(value)}</b><span>${esc(label)}</span><span style="text-transform:none;letter-spacing:0;color:#6b6b6b">${esc(sub)}</span></div>`).join("");

  /* ---------- distributions ---------- */
  function bars(el, counts, total, redFirst) {
    const entries = Object.entries(counts).sort((a, b) => b[1] - a[1]);
    el.innerHTML = entries.map(([k, v], i) => {
      const label = k === "verified" ? "已验证" : k === "indicative" ? "部分" : k === "blocked" ? "阻断" : (typeCN[k] || regionLabel[k] || k);
      return `<div class="bar ${(redFirst && i === 0) || k === "blocked" ? "red" : ""}">
        <span>${esc(label)}</span><div class="track"><div class="fill" style="width:${Math.max(2, (v / total) * 100)}%"></div></div><span class="num">${v}</span></div>`;
    }).join("");
  }
  const count = (key) => rows.reduce((m, r) => (m[r[key]] = (m[r[key]] || 0) + 1, m), {});
  bars($("#dist-status"), count("status"), rows.length, true);
  bars($("#dist-type"), count("ca_type"), rows.length, false);
  bars($("#dist-region"), count("region"), rows.length, false);

  /* ---------- filter options ---------- */
  const types = [...new Set(rows.map(r => r.ca_type))];
  const regions = [...new Set(rows.map(r => r.region))];
  types.forEach(t => $("#f-type").insertAdjacentHTML("beforeend", `<option value="${t}">${esc(typeLabel[t] || t)}</option>`));
  regions.forEach(t => $("#f-region").insertAdjacentHTML("beforeend", `<option value="${t}">${esc(regionLabel[t] || t)}</option>`));

  /* ---------- filter + sort ---------- */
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

  function confCell(r) {
    const v = r.confidence;
    const dots = Array.from({ length: 5 }, (_, i) => `<i class="dot ${i < v ? "on" : ""}"></i>`).join("");
    const parts = r.confidence_parts || {};
    const tip = `完整性 ${parts.completeness ?? "-"}/2 · 权威性 ${parts.authority ?? "-"}/2 · 一致性 ${parts.verification ?? "-"}/1`;
    return `<span class="conf ${v <= 2 ? "low" : ""}" title="${esc(tip)}"><span class="dots">${dots}</span><b>${v}</b></span>`;
  }

  function evidenceCell(r, max = 2) {
    const uniq = [...new Map(r.evidence.map(e => [e.url, e])).values()];
    if (!uniq.length) return `<span class="muted">无第一方证据${r.note_default ? "" : ""}</span>`;
    const items = uniq.slice(0, max).map(e => {
      const label = e.channel.includes("SEC") ? "SEC" : e.channel.includes("IR") ? "官方 IR" : e.channel.includes("交易所") ? "交易所" : "链接";
      const path = e.url.replace(/^https?:\/\//, "").slice(0, 48);
      return `<a href="${esc(e.url)}" target="_blank" rel="noopener">${label} · ${esc(path)}</a>`;
    }).join("");
    const more = uniq.length > max ? `<span class="ev-more" data-more="${r.id}">+${uniq.length - max} 条</span>` : "";
    return `<div class="ev-links">${items}${more}</div>`;
  }

  function chipRow(r) {
    const set = new Set(r.evidence.map(e => e.channel));
    if (!set.size) return `<span class="chip t2">blocked</span>`;
    return [...set].map(c => `<span class="chip ${c.includes("SEC") ? "sec" : c.includes("IR") ? "ir" : "t2"}">${esc(c.replace("/", " "))}</span>`).join("");
  }

  function gtCell(r) {
    if (r.gt_match === true) return `<span class="gt yes">✓</span>`;
    if (r.gt_match === false) return `<span class="gt no">✗</span>`;
    return `<span class="muted">—</span>`;
  }

  function mainRow(r) {
    const note = NOTES[r.id] || "";
    const dateSub = r.event_date_label ? `<span class="event-sub">${esc(r.event_date_label)}</span>` : "";
    return `<tr data-id="${esc(r.id)}">
      <td class="ticker">${esc(r.ticker)}</td>
      <td>${esc(regionLabel[r.region] || r.region)}</td>
      <td>${esc(typeLabel[r.ca_type] || r.ca_type)}<span class="event-sub">${esc(typeCN[r.ca_type] || "")}</span></td>
      <td>${r.event_date ? esc(r.event_date) : "—"}${dateSub}</td>
      <td class="num">${r.amount ? esc(r.amount) : "—"}${r.gt_match === false && r.gt && r.gt.amount_per_share ? `<span class="event-sub bad">GT ${esc(r.gt.amount_per_share)}</span>` : ""}${r.payment_date ? `<span class="event-sub">支付 ${esc(r.payment_date)}</span>` : ""}</td>
      <td><span class="badge ${r.status}">${esc(statusLabel[r.status] || r.status)}</span></td>
      <td>${confCell(r)}</td>
      <td><div class="chips">${chipRow(r)}</div></td>
      <td>${evidenceCell(r)}</td>
      <td>${gtCell(r)}</td>
      <td class="note-cell"><input data-note="${esc(r.id)}" placeholder="添加标注…" value="${esc(note)}" class="${note ? "has-note" : ""}"></td>
      <td><button class="expand" data-toggle="${esc(r.id)}" aria-label="展开详情">${state.open.has(r.id) ? "−" : "+"}</button></td>
    </tr>`;
  }

  function detailRow(r) {
    const fields = ["amount_per_share", "record_date", "payment_date", "new_per_old", "effective_date", "completion_date", "legal_effective_date", "market_effective_date"];
    const gt = r.gt || {}, agent = r.agent || {};
    const fieldRows = fields.filter(f => gt[f] != null || agent[f] != null).map(f => {
      const g = gt[f], a = agent[f];
      const ok = g != null && a != null && String(g).toLowerCase() === String(a).toLowerCase();
      return `<tr><td>${esc(f)}</td><td>${g == null ? "—" : esc(g)}</td><td class="${a == null ? "bad" : ok ? "ok" : "bad"}">${a == null ? "—" : esc(a)}</td></tr>`;
    }).join("");
    const uniq = [...new Map(r.evidence.map(e => [e.field + e.url + e.value, e])).values()];
    const evItems = uniq.slice(0, 8).map(e => `<li>
        <div class="meta">${esc(e.field_label)} · ${esc(e.channel)}${e.extractor ? " · " + esc(e.extractor) : ""}</div>
        ${e.value ? `<div class="q"><b>${esc(e.value)}</b>${e.quote ? " — " + esc(e.quote) : ""}</div>` : ""}
        <a href="${esc(e.url)}" target="_blank" rel="noopener">${esc(e.url.slice(0, 110))}</a>
      </li>`).join("") || `<li class="muted">没有第一方证据：${esc(r.note_default || "来源不可达")}</li>`;
    const m = r.metrics || {};
    const metrics = m.calls ? `<div class="metric-grid">
        <div><b>${fmtNum(m.calls)}</b><span>模型调用</span></div>
        <div><b>${fmtNum((m.input_tokens || 0) + (m.output_tokens || 0))}</b><span>tokens</span></div>
        <div><b>${fmtMoney(m.cost_usd || 0)}</b><span>估算成本</span></div>
        <div><b>${m.duration_s || 0}s</b><span>墙钟耗时</span></div>
        <div><b>${((m.model_latency_ms || 0) / 1000).toFixed(1)}s</b><span>模型延迟</span></div>
        <div><b>${m.web_search_calls || 0}</b><span>web search</span></div>
      </div>` : `<div class="metric-grid"><div><b>—</b><span>未记录逐票指标</span></div></div>`;
    const parts = r.confidence_parts || {};
    return `<tr class="detail-row" data-detail="${esc(r.id)}"><td colspan="12"><div class="detail">
      <div>
        <h4>字段对照 · GT vs Agent</h4>
        <table class="mini"><thead><tr><th>字段</th><th>GT</th><th>Agent</th></tr></thead><tbody>${fieldRows || `<tr><td colspan="3" class="muted">无字段对照</td></tr>`}</tbody></table>
        <h4 style="margin-top:18px">置信度构成</h4>
        <table class="mini"><tbody>
          <tr><td>完整性</td><td>${parts.completeness ?? "—"} / 2</td></tr>
          <tr><td>权威性</td><td>${parts.authority ?? "—"} / 2</td></tr>
          <tr><td>一致性</td><td>${parts.verification ?? "—"} / 1</td></tr>
        </tbody></table>
        ${r.note_default ? `<div class="trigger-note">渠道说明：${esc(r.note_default)}</div>` : ""}
        ${metrics}
      </div>
      <div>
        <h4>证据原文 / URL</h4>
        <ul class="evidence-list">${evItems}</ul>
      </div>
    </div></td></tr>`;
  }

  function render() {
    const data = filtered();
    $("#row-count").textContent = "显示 " + data.length + " / " + rows.length;
    $("#empty").hidden = data.length > 0;
    const html = data.map(r => mainRow(r) + (state.open.has(r.id) ? detailRow(r) : "")).join("");
    $("#tbody").innerHTML = html;
  }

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
  document.getElementById("export-notes").addEventListener("click", () => {
    const blob = new Blob([JSON.stringify({ exported_at: new Date().toISOString(), notes: NOTES }, null, 2)], { type: "application/json" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "ca-notes.json"; a.click(); URL.revokeObjectURL(a.href);
  });
  document.addEventListener("click", (ev) => {
    const t = ev.target.closest("[data-toggle]");
    if (t) { const id = t.dataset.toggle; state.open.has(id) ? state.open.delete(id) : state.open.add(id); render(); return; }
    const more = ev.target.closest("[data-more]");
    if (more) { state.open.add(more.dataset.more); render(); }
  });
  document.addEventListener("input", (ev) => {
    const t = ev.target.closest("[data-note]");
    if (!t) return;
    const id = t.dataset.note; const val = t.value;
    if (val.trim()) NOTES[id] = val; else delete NOTES[id];
    saveNotes(); t.classList.toggle("has-note", !!val.trim());
  });

  render();
})();
