(function () {
  "use strict";
  const DATA = window.CA_DAILY_DATA || {history: [], snapshots: {}};
  const $ = (sel) => document.querySelector(sel);
  const esc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const fmt = (v) => {
    if (v == null) return "—";
    if (typeof v === "object") return JSON.stringify(v);
    const s = String(v);
    return s.length > 180 ? s.slice(0, 177) + "…" : s;
  };
  const statusLabel = (s) => ({READY: "Ready", REVIEW: "Review", AWAITING_SIGNOFF: "Awaiting signoff", UNKNOWN: "Unknown"}[s] || s || "—");
  const changeLabel = (s) => ({NEW: "New", UPDATED: "Updated", UNCHANGED: "Unchanged"}[s] || s || "—");
  const CONF_ORDER = {HIGH: 3, MEDIUM: 2, LOW: 1};

  let snap = null;
  let currentDate = null;
  let selected = new Set();

  const history = (DATA.history || []).slice().sort((a, b) => String(b.us_session_date).localeCompare(String(a.us_session_date)));
  const dateSel = $("#d-date");
  if (!history.length) {
    dateSel.innerHTML = '<option value="">No daily session yet</option>';
  } else {
    dateSel.innerHTML = history.map((h) => `<option value="${esc(h.us_session_date)}">${esc(h.us_session_date)} · ${esc(h.status)} · ${esc((h.summary || {}).events || 0)} events</option>`).join("");
  }

  function pickDate() {
    const q = new URLSearchParams(window.location.search).get("date");
    currentDate = (q && DATA.snapshots && DATA.snapshots[q]) ? q : (DATA.latest_session || (history[0] || {}).us_session_date || "");
    if (dateSel) dateSel.value = currentDate;
  }

  function keyFields(e) {
    const f = e.fields || {};
    const wanted = [
      ["amount_per_share", "Amount"], ["distribution_amount", "Amount"], ["cash_term", "Cash term"],
      ["buyback_price", "Buyback price"], ["buyback_ratio", "Buyback ratio"], ["split_ratio", "Ratio"],
      ["stock_rate", "Stock rate"], ["subscription_price", "Sub price"], ["exchange_ratio", "Exchange ratio"],
      ["record_date", "Record"], ["ex_date", "Ex"], ["payment_date", "Pay"], ["effective_date", "Effective"],
      ["event_dates", "Event dates"], ["completion_date", "Completion"], ["target_identity", "Target"],
      ["acquirer_identity", "Acquirer"], ["status", "Status"]
    ];
    const used = new Set();
    const out = [];
    for (const [k, label] of wanted) {
      if (used.has(label) || f[k] == null || f[k] === "") continue;
      used.add(label);
      out.push(`${label}: ${fmt(f[k])}`);
      if (out.length >= 4) break;
    }
    return out;
  }

  function upcomingChips(e) {
    const up = e.upcoming || [];
    if (!up.length) return "—";
    return '<div class="upcoming">' + up.slice(0, 4).map((u) => `<span class="chip">${esc(u.field)} ${esc(u.date)}</span>`).join("") + "</div>";
  }

  function detailHtml(e) {
    const f = e.fields || {}, st = e.field_status || {}, q = e.quotes || {}, src = e.sources || [];
    const rows = Object.keys(f).sort().map((k) => {
      const quote = q[k] ? `<span class="quote">“${esc(fmt(q[k]))}”</span>` : "";
      return `<tr><td>${esc(k)}</td><td><b>${esc(fmt(f[k]))}</b> ${quote}</td><td>${esc(st[k] || "")}</td></tr>`;
    }).join("");
    const srcHtml = src.length ? src.map((s) => `<li><a href="${esc(s.url || "#")}" target="_blank" rel="noopener">${esc(s.url || "source")}</a><span class="event-sub">${esc(s.form || "")} ${esc(s.filed || "")} ${esc((s.sha256 || "").slice(0, 12))}</span></li>`).join("") : '<li class="muted">No source URL recorded</li>';
    return `<div class="detail-box"><div><h4>Fields &amp; evidence quotes</h4><table class="kv">${rows}</table></div><div><h4>Sources</h4><ul class="src-list">${srcHtml}</ul><h4 style="margin-top:16px">Upcoming dates</h4>${upcomingChips(e)}<h4 style="margin-top:16px">State</h4><div class="muted">state: ${esc(e.case_state || "—")} · change: ${esc(e.change || "—")} · first seen: ${esc(e.first_seen || "—")}</div>${e.issues && e.issues.length ? `<h4 style="margin-top:16px">Issues</h4><div class="muted">${esc(JSON.stringify(e.issues))}</div>` : ""}</div></div>`;
  }

  function filterEvents(events) {
    const ticker = ($("#d-f-ticker").value || "").trim().toUpperCase();
    const type = $("#d-f-type").value, status = $("#d-f-status").value, change = $("#d-f-change").value;
    return events.filter((e) => {
      if (ticker && !String(e.ticker || "").toUpperCase().includes(ticker)) return false;
      if (type && e.action_type !== type) return false;
      if (status && e.status !== status) return false;
      if (change && e.change !== change) return false;
      return true;
    });
  }

  function renderRows() {
    if (!snap) return;
    const events = snap.events || [];
    const rows = filterEvents(events);
    $("#d-row-count").textContent = `${rows.length} / ${events.length} events`;
    $("#d-empty").hidden = rows.length > 0;
    $("#d-rows").innerHTML = rows.map((e, i) => {
      const k = `${e.event_key || i}`;
      const isOpen = selected.has(k);
      const conf = e.confidence || "—";
      return `<tr data-expand="${esc(k)}"><td class="ticker">${esc(e.ticker)}</td><td>${esc(e.action_type)}</td><td>${esc(e.announcement_date || "—")}<span class="event-sub">observed ${esc(e.observed_session || "—")}</span></td><td>${keyFields(e).map((x) => `<span class="chip" style="margin:2px">${esc(x)}</span>`).join(" ")}</td><td><span class="badge" style="border-color:${conf === "HIGH" ? "#0f7a3d" : conf === "MEDIUM" ? "#111" : "#e60000"}">${esc(conf)}</span></td><td><span class="status-pill ${esc(e.status)}">${esc(statusLabel(e.status))}</span></td><td><span class="change-pill ${esc(e.change)}">${esc(changeLabel(e.change))}</span></td><td><button class="btn ghost" type="button" data-toggle="${esc(k)}">${isOpen ? "Hide" : "Inspect"}</button></td></tr>${isOpen ? `<tr class="detail-row"><td colspan="8">${detailHtml(e)}</td></tr>` : ""}`;
    }).join("");
    document.querySelectorAll("[data-toggle]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const k = btn.getAttribute("data-toggle");
        if (selected.has(k)) selected.delete(k); else selected.add(k);
        renderRows();
      });
    });
    document.querySelectorAll("tr[data-expand]").forEach((tr) => {
      tr.addEventListener("click", (ev) => {
        if (ev.target.closest("button")) return;
        const k = tr.getAttribute("data-expand");
        if (selected.has(k)) selected.delete(k); else selected.add(k);
        renderRows();
      });
    });
  }

  function renderUpcoming() {
    if (!snap) return;
    const rows = [];
    (snap.events || []).forEach((e) => (e.upcoming || []).forEach((u) => rows.push({ticker: e.ticker, action_type: e.action_type, ...u})));
    rows.sort((a, b) => String(a.date).localeCompare(String(b.date)) || String(a.ticker).localeCompare(String(b.ticker)));
    $("#d-upcoming-empty").hidden = rows.length > 0;
    $("#d-upcoming").innerHTML = rows.map((r) => `<tr><td class="ticker">${esc(r.ticker)}</td><td>${esc(r.action_type)}</td><td>${esc(r.field)}</td><td>${esc(r.date)}</td><td class="num">${esc(r.days_from_session)}</td></tr>`).join("");
  }

  function renderCoverage() {
    if (!snap) return;
    const s = snap.summary || {};
    const per = snap.per_ticker || [];
    const completed = per.filter((x) => x.status === "COMPLETED").length;
    const failed = per.filter((x) => x.status !== "COMPLETED");
    $("#d-coverage").innerHTML = [
      ["pool tickers", s.pool != null ? s.pool : "—"],
      ["attempted", s.attempted != null ? s.attempted : per.length],
      ["completed", completed],
      ["failed / timeout", failed.length],
      ["raw predictions", s.raw_predictions != null ? s.raw_predictions : "—"],
      ["suppressed low-evidence", s.suppressed_events != null ? s.suppressed_events : "—"]
    ].map(([k, v]) => `<div><b>${esc(v)}</b><span class="muted">${esc(k)}</span></div>`).join("");
    const list = per.map((x) => `${x.ticker}: ${x.status}${x.error ? " — " + x.error.slice(0, 80) : ""}`).join("\n");
    $("#d-tickers").textContent = list || "No per-ticker data.";
  }

  function render() {
    pickDate();
    snap = (DATA.snapshots || {})[currentDate] || null;
    if (!snap) {
      $("#d-hero-date").textContent = "—";
      $("#d-hero-events").textContent = "—";
      $("#d-status").textContent = "NO DATA";
      $("#d-status").className = "daily-status SAMPLE";
      $("#d-basket").textContent = DATA.basket_id || "us-daily-watch-v1";
      $("#d-basket-foot").textContent = DATA.basket_id || "us-daily-watch-v1";
      $("#d-generated").textContent = "";
      $("#d-note").textContent = (DATA.note || "") + " No daily snapshot has been built yet.";
      $("#d-kpis").innerHTML = "";
      $("#d-rows").innerHTML = "";
      $("#d-empty").hidden = false;
      $("#d-empty").textContent = "No daily snapshot yet. Run tools/run_ca_daily_batch.py and rebuild webapp/daily_data.js.";
      $("#d-upcoming-empty").hidden = false;
      $("#d-upcoming").innerHTML = "";
      $("#d-coverage").innerHTML = "";
      $("#d-tickers").textContent = "";
      return;
    }
    const s = snap.summary || {};
    $("#d-hero-date").textContent = snap.us_session_date || "—";
    $("#d-hero-events").textContent = s.events != null ? s.events : (snap.events || []).length;
    const st = $("#d-status");
    st.textContent = snap.status || "—";
    st.className = "daily-status " + (snap.status || "SAMPLE");
    $("#d-basket").textContent = `${snap.basket_id || DATA.basket_id || ""} · ${s.pool != null ? s.pool : "?"} tickers`;
    $("#d-basket-foot").textContent = `${snap.basket_id || DATA.basket_id || ""} · ${s.pool != null ? s.pool : "?"} US tickers`;
    $("#d-generated").textContent = snap.generated_at ? `generated ${snap.generated_at}` : "";
    const note = (DATA.note || "") + (snap.coverage_note ? " " + snap.coverage_note : "");
    $("#d-note").textContent = note;
    const kpis = [
      ["attempted", `${s.attempted != null ? s.attempted : "—"}${s.pool ? " / " + s.pool : ""}`, "tickers"],
      ["completed", s.completed != null ? s.completed : "—", "workers"],
      ["events", s.events != null ? s.events : (snap.events || []).length, "observed"],
      ["new", s.new_events != null ? s.new_events : "—", "new since prior"],
      ["updated", s.updated_events != null ? s.updated_events : "—", "updated"],
      ["review", (snap.events || []).filter((e) => e.status !== "READY").length, "needs review/signoff"]
    ];
    $("#d-kpis").innerHTML = kpis.map(([k, b, sub]) => `<div class="kpi"><b>${esc(b)}</b><span>${esc(k)} · ${esc(sub)}</span></div>`).join("");
    const events = snap.events || [];
    const types = Array.from(new Set(events.map((e) => e.action_type))).sort();
    const states = Array.from(new Set(events.map((e) => e.status))).sort();
    const changes = Array.from(new Set(events.map((e) => e.change))).sort();
    const fill = (sel, vals) => { const el = $(sel); const cur = el.value; el.innerHTML = '<option value="">All</option>' + vals.map((v) => `<option value="${esc(v)}">${esc(v)}</option>`).join(""); el.value = vals.includes(cur) ? cur : ""; };
    fill("#d-f-type", types); fill("#d-f-status", states); fill("#d-f-change", changes);
    renderRows(); renderUpcoming(); renderCoverage();
  }

  ["d-f-ticker", "d-f-type", "d-f-status", "d-f-change"].forEach((id) => {
    const el = $("#" + id); if (el) el.addEventListener("input", renderRows);
  });
  $("#d-reset").addEventListener("click", () => {
    ["d-f-ticker", "d-f-type", "d-f-status", "d-f-change"].forEach((id) => { $("#" + id).value = ""; });
    renderRows();
  });
  dateSel.addEventListener("change", () => {
    currentDate = dateSel.value;
    selected = new Set();
    render();
    const u = new URL(window.location.href); u.searchParams.set("date", currentDate || ""); window.history.replaceState({}, "", u);
  });
  render();
})();
