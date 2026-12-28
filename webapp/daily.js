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
  const STATUS_TONE = {READY: "verified", REVIEW: "indicative", AWAITING_SIGNOFF: "indicative", UNKNOWN: "blocked"};
  const CONF_TIP = {
    HIGH: "High confidence|All applicable required fields are present with direct evidence.|Still requires the normal review / signoff state.",
    MEDIUM: "Medium confidence|Some applicable required fields are missing or derived.|See expanded fields and evidence before signoff.",
    LOW: "Low confidence|Most applicable required fields are missing or unresolved.|See expanded fields and evidence before signoff.",
  };
  function labelFor(key) {
    if (!key) return "—";
    const names = {ex_date:"Ex-date", pay_date:"Payment date", issuer_identity:"Issuer",
      stock_rate:"Share distribution ratio", cash_ccy:"Cash currency", child_ccy:"Child company currency",
      STOCK_SPLIT_REVERSE:"Stock split or reverse split", MERGER_AND_ACQUISITION:"Merger or acquisition",
      STOCK_OR_BONUS_DIVIDEND:"Stock or bonus dividend", DEMERGER_OR_SPIN_OFF:"Demerger or spin-off"};
    return names[key] || String(key).replaceAll("_", " ").toLowerCase().replace(/^./, c=>c.toUpperCase());
  }
  const countLabel = (n, noun) => n + " " + noun + (n === 1 ? "" : "s");

  let imported = [];
  let snap = null;
  const ARCHIVE = DATA.archive || {datasets:[],records:[],checks:[]};
  function archiveSelection() {
    const scope = $("#data-scope").value;
    const allowed = new Set(ARCHIVE.datasets.filter(d =>
      scope === "all" || scope === "daily" && d.id === "legacy_daily" ||
      scope === "lifecycle" && d.kind === "lifecycle_validation").map(d=>d.id));
    return ARCHIVE.records.filter(r=>allowed.has(r.dataset));
  }
  function renderArchive() {
    const available = imported.filter(r=>r.observed_session <= currentDate);
    $("#archive-summary").textContent = `${ARCHIVE.datasets.length} archived datasets · ${new Set(ARCHIVE.records.map(r=>r.ticker)).size} unique tickers · ${ARCHIVE.records.length} saved event versions. Selected scope: ${available.length} versions through ${currentDate}. Full-pool coverage remains ${calendar.sessions.length} session(s).`;
    $("#archive-coverage").innerHTML = ARCHIVE.datasets.map(d=>`<tr><td>${esc(d.label)}<span class="event-sub">${esc(d.path)}</span></td><td>${esc(labelFor(d.kind))}</td><td>${esc(d.tickers.join(", "))}</td><td>${d.events}</td><td>${d.versions}</td><td>${d.checks}</td><td>${esc(d.cutoffs.join(", "))}</td></tr>`).join("");
    $("#archive-checks").innerHTML = ARCHIVE.checks.filter(c=>c.cutoff <= currentDate).map(c=>
      `<tr><td>${esc(c.dataset)}</td><td>${esc(c.ticker || (c.tickers || []).join(", "))}</td><td>${esc(c.window_start || c.cutoff)}</td><td>${esc(c.cutoff)}</td><td>${esc(c.coverage)}</td></tr>`).join("");
    $("#archive-records").innerHTML = calendar.records.filter(r=>r.event.legacy).map(r=>
      `<details class="review-item"><summary><b>${esc(r.event.ticker)}</b><span>${esc(labelFor(r.event.action_type))}</span><span>${esc(r.day)} · ${esc(r.event.dataset)}</span></summary>${detailHtml(r.event)}${historyHtml(r)}</details>`).join("") || "No imported observations in this scope through the query date.";
  }
  let currentDate = null;
  let selected = new Set();

  const history = (DATA.history || []).slice().sort((a, b) => String(b.us_session_date).localeCompare(String(a.us_session_date)));
  const dateSel = $("#d-date");
  const requestedScope = new URLSearchParams(location.search).get("scope");
  if (["daily","production","lifecycle","all"].includes(requestedScope)) $("#data-scope").value = requestedScope;
  if (!history.length) {
    dateSel.innerHTML = '<option value="">No sessions</option>';
  } else {
    dateSel.innerHTML = history.map((h) => `<option value="${esc(h.us_session_date)}">${esc(h.us_session_date)}</option>`).join("");
  }

  const validDay = d => /^\d{4}-\d{2}-\d{2}$/.test(d) && Number.isFinite(Date.parse(d)) && new Date(d).toISOString().slice(0,10) === d;
  function pickDate() {
    const q = new URLSearchParams(window.location.search).get("date");
    currentDate = validDay(q) ? q : (DATA.latest_session || (history[0] || {}).us_session_date || "");
    if (dateSel) dateSel.value = currentDate;
  }
  function syncDateOptions() {
    const dates = [...new Set([...(currentDate ? [currentDate] : []), ...history.map((h) => h.us_session_date)])]
      .filter(Boolean).sort().reverse();
    dateSel.innerHTML = dates.length
      ? dates.map((d) => `<option value="${esc(d)}">${esc(d)}</option>`).join("")
      : '<option value="">No sessions</option>';
    dateSel.value = dates.includes(currentDate) ? currentDate : "";
  }

  const str = (v) => (v == null || typeof v === "object") ? "" : String(v).trim();
  const dateStr = (v) => {
    const s = str(v);
    return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(0, 10) : "";
  };
  function eventDate(e) {
    const f = e.fields || {};
    const ed = (f.event_dates && typeof f.event_dates === "object") ? f.event_dates : {};
    const tries = [
      [f.ex_date, "Ex-date"], [f.effective_date, "Effective date"], [f.market_effective_date, "Effective date"],
      [f.completion_date, "Completion date"], [f.delisting_effective_date, "Effective date"],
      [f.last_trading_date, "Last trading date"], [f.halt_start_at, "Suspension start"],
      [f.event_date, "Event date"], [f.distribution_date, "Distribution date"],
      [f.expiration_date, "Expiration date"], [f.record_date, "Record date"],
      [ed.completion_date, "Completion date"], [ed.record_date, "Record date"], [ed.ex_date, "Ex-date"]
    ];
    for (const [v, label] of tries) {
      const d = dateStr(v);
      if (d) return {date: d, label};
    }
    return {date: "", label: ""};
  }
  function payDate(e) {
    const f = e.fields || {};
    return dateStr(f.payment_date) || dateStr(f.pay_date);
  }
  function currencyOf(e) {
    const f = e.fields || {};
    return str(f.currency) || str(f.cash_ccy) || str(f.receiving_currency) || str(f.child_ccy) || "—";
  }
  function compactAmount(value, currency) {
    const raw = str(value);
    if (!raw) return "";
    const n = Number(raw.replace(/[^0-9.-]/g, ""));
    if (!Number.isFinite(n) || !/[0-9]/.test(raw)) return raw;
    const ccy = str(currency).toUpperCase();
    const sym = ccy && ccy !== "USD" ? ccy + " " : "$";
    const abs = Math.abs(n);
    if (abs >= 1e9) return sym + (n / 1e9).toFixed(2) + "B";
    if (abs >= 1e6) return sym + (n / 1e6).toFixed(1) + "M";
    if (abs >= 1e3) return sym + (n / 1e3).toFixed(1) + "K";
    return sym + n;
  }
  function priceRange(v) {
    if (!v) return "";
    if (typeof v === "object") return [v.min, v.max].filter(x => x != null).map(x => Number(x).toFixed(2)).join("–");
    const m = String(v).match(/([0-9]+(?:\.[0-9]+)?).*?([0-9]+(?:\.[0-9]+)?)/);
    return m ? `${Number(m[1]).toFixed(2)}–${Number(m[2]).toFixed(2)}` : "";
  }
  function amountTerm(e) {
    const f = e.fields || {}, t = e.action_type, ccy = currencyOf(e);
    const cleanMoney = (v) => str(v).replace(/^\$/, "").replace(/,/g, "");
    const append = (base, extra) => base && extra ? `${base} (${extra})` : (base || extra || "");
    if (t === "DELISTING" || t === "TRADING_SUSPENSION") {
      const vol = f.voluntary === true ? "voluntary" : f.voluntary === false ? "involuntary" : "";
      return append(str(f.exchange) || str(f.affected_exchange), vol);
    }
    if (t === "STOCK_SPLIT_REVERSE") {
      const ratio = str(f.new_per_old) || str(f.split_ratio);
      const dir = str(f.direction) || str(f.split_direction);
      return append(ratio, ratio && dir && !ratio.toLowerCase().includes(dir.toLowerCase()) ? dir : "");
    }
    if (t === "STOCK_OR_BONUS_DIVIDEND") {
      return str(f.split_ratio) || str(f.stock_rate) || str(f.direction) || str(f.split_direction) || "";
    }
    if (t === "DEMERGER_OR_SPIN_OFF") {
      return str(f.stock_rate) || str(f.exchange_ratio) || "";
    }
    if (t === "BUYBACK_OR_TENDER") {
      const auth = f.authorization_amount != null && f.authorization_amount !== "" ? compactAmount(f.authorization_amount, ccy) : "";
      if (auth) return auth;
      const price = cleanMoney(f.buyback_price);
      if (price) return "$" + price;
      const range = priceRange(f.price_range);
      return range ? "$" + range : "";
    }
    if (t === "RIGHTS_ISSUE") {
      const price = cleanMoney(f.subscription_price);
      const ratio = str(f.subscription_ratio);
      if (price && ratio) return `${price} (${ratio})`;
      return price || ratio || "";
    }
    if (t === "MERGER_AND_ACQUISITION") {
      return cleanMoney(f.cash_per_share) || cleanMoney(f.cash_term) || str(f.stock_term) || str(f.exchange_ratio) || "";
    }
    return cleanMoney(f.amount_per_share) || cleanMoney(f.distribution_amount) || cleanMoney(f.cash_per_share)
      || cleanMoney(f.cash_term) || cleanMoney(f.amount) || "";
  }
  function statusBadge(e) {
    const s = e.status || "UNKNOWN";
    return `<span class="badge ${STATUS_TONE[s] || "indicative"}">${esc(statusLabel(s))}</span>`;
  }
  function confidenceCell(e) {
    const level = str(e.confidence).toUpperCase() || "—";
    const tip = CONF_TIP[level] || `${level} confidence|Confidence level from required-field completeness and evidence.`;
    return `<span class="conf${level === "LOW" ? " low" : ""}" data-tip="${esc(tip)}" tabindex="0"><b class="conf-num">${esc(level)}</b></span>`;
  }

  function upcomingChips(e) {
    const up = e.upcoming || [];
    if (!up.length) return "—";
    return '<div class="upcoming">' + up.slice(0, 4).map((u) => `<span class="chip">${esc(labelFor(u.field))} ${esc(u.date)}</span>`).join("") + "</div>";
  }

  function detailHtml(e) {
    const f = e.fields || {}, st = e.field_status || {}, q = e.quotes || {}, src = (e.sources || []).filter(s => /^https?:\/\//i.test(s.url));
    const rows = Object.keys(f).sort().map((k) => {
      const quote = q[k] ? `<span class="quote">“${esc(fmt(q[k]))}”</span>` : "";
      const carried = e.carried?.[k] ? ` · from ${esc(e.carried[k])}` : "";
      const changed = e.changes?.includes(k) ? " · revised, check history" : "";
      return `<tr><td>${esc(labelFor(k))}${carried}${changed}</td><td><b>${esc(fmt(f[k]))}</b> ${quote}</td><td>${esc(labelFor(st[k] || ""))}</td></tr>`;
    }).join("");
    const srcHtml = src.length ? src.map((s) => `<li><a href="${esc(s.url || "#")}" target="_blank" rel="noopener">${esc(s.url || "source")}</a><span class="event-sub">${esc(s.form || "")} ${esc(s.filed || "")} ${esc((s.sha256 || "").slice(0, 12))}</span></li>`).join("") : '<li class="muted">No source URL recorded</li>';
    return `<div class="detail-box"><div><h4>Fields &amp; evidence quotes</h4>${e.quality_note ? `<p class="alert">${esc(e.quality_note)}</p>` : ""}<table class="kv">${rows}</table></div><div><h4>Sources</h4>${e.dataset ? `<p>Dataset: ${esc(e.dataset)} · ${esc(labelFor(e.time_basis))} · version ${esc(e.version)} · review required</p>` : ""}<ul class="src-list">${srcHtml}</ul><h4 style="margin-top:16px">Upcoming dates</h4>${upcomingChips(e)}<h4 style="margin-top:16px">State</h4><div class="muted">state: ${esc(e.case_state || "—")} · change: ${esc(e.change || "—")} · observed: ${esc(e.observed_session || "—")} · first seen: ${esc(e.first_seen || "—")}</div>${e.issues && e.issues.length ? `<h4 style="margin-top:16px">Issues</h4><div class="muted">${esc(JSON.stringify(e.issues))}</div>` : ""}</div></div>`;
  }

  function filterEvents(events) {
    const ticker = ($("#d-f-ticker").value || "").trim().toUpperCase();
    const type = $("#d-f-type").value, status = $("#d-f-status").value;
    return events.filter((e) => {
      if (ticker && !String(e.ticker || "").toUpperCase().includes(ticker)) return false;
      if (type && e.action_type !== type) return false;
      if (status && e.status !== status) return false;
      return true;
    });
  }

  function renderRows() {
    if (!snap) return;
    const events = snap.events || [];
    const rows = filterEvents(events);
    $("#d-row-count").textContent = rows.length === events.length
      ? `${events.length} ${events.length === 1 ? "event" : "events"}`
      : `${rows.length} of ${events.length} events`;
    $("#d-empty").hidden = rows.length > 0;
    $("#d-empty").textContent = events.length ? "No events match the current filters." : "No events detected in this session.";
    $("#d-rows").innerHTML = rows.map((e) => {
      const k = `${e.event_key || "event"}-${events.indexOf(e)}`;
      const isOpen = selected.has(k);
      const f = e.fields || {};
      const ev = eventDate(e);
      const amount = amountTerm(e);
      const type = labelFor(e.action_type);
      const rec = dateStr(f.record_date);
      const pay = payDate(e);
      return `<tr data-expand="${esc(k)}"><td class="ticker">${esc(e.ticker)}</td><td>${esc(type)}</td><td class="date-cell">${dateStr(e.announcement_date) ? esc(dateStr(e.announcement_date)) : "—"}</td><td class="date-cell">${ev.date ? esc(ev.date) : "—"}${ev.date && ev.label ? `<span class="event-sub">${esc(ev.label)}</span>` : ""}</td><td class="date-cell">${rec ? esc(rec) : "—"}</td><td class="date-cell">${pay ? esc(pay) : "—"}</td><td class="num">${amount ? esc(amount) : "—"}</td><td>${esc(currencyOf(e))}</td><td>${statusBadge(e)}</td><td>${confidenceCell(e)}</td><td class="details-col"><button class="expand" type="button" data-toggle="${esc(k)}" aria-label="Toggle details" title="${isOpen ? "Hide" : "Show"} fields, evidence and sources">${isOpen ? "−" : "+"}</button></td></tr>${isOpen ? `<tr class="detail-row"><td colspan="11">${detailHtml(e)}</td></tr>` : ""}`;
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

  let calendar;
  function renderUpcoming() {
    const {rows, sessions, undated} = calendar;
    const types = [...new Set(rows.map(r => r.event.action_type))].sort();
    const type = $("#lf-type"), last = type.value;
    type.innerHTML = '<option value="">All</option>' + types.map(t => `<option value="${esc(t)}">${esc(labelFor(t))}</option>`).join("");
    type.value = types.includes(last) ? last : "";
    const date = $("#lf-date").value, ticker = $("#lf-ticker").value.trim().toUpperCase();
    const days = $("#lf-days").value;
    const visible = rows.filter(r => (date ? date === r.date : days === "all" || r.days < Number(days))
      && r.event.ticker.toUpperCase().includes(ticker) && (!type.value || type.value === r.event.action_type));
    $("#lf-days").disabled = !!date;
    $("#lf-coverage").textContent = sessions.length
      ? `As of ${currentDate} · ${countLabel(sessions.length, "session")} collected`
      : "No sessions collected yet.";
    $("#lf-summary").textContent = `${countLabel(new Set(visible.map(r => r.event)).size, "event")} · ${countLabel(visible.length, "date")}`;
    $("#d-upcoming-empty").hidden = visible.length > 0;
    $("#d-upcoming").innerHTML = visible.map(({event:e, date, days, day, field}) =>
      `<tr><td><b>${esc(date)}</b></td><td>+${days}</td><td class="ticker">${esc(e.ticker)}</td><td>${esc(labelFor(e.action_type))}</td><td>${esc(labelFor(field))}</td><td><a href="?date=${esc(day)}&amp;scope=${esc($("#data-scope").value)}">${esc(day)}</a></td><td>${esc(statusLabel(e.status))}</td></tr>`).join("");
  }

  function reviewInfo(record) {
    const {event:e, day, adjustment} = record;
    const required = DATA.required_fields?.[e.action_type] || [];
    const missing = required.filter(k => {
      const st = e.field_status?.[k];
      if (st === "NOT_APPLICABLE") return false;
      const v = e.fields?.[k];
      return v == null || !String(v).trim() || /^(UNRESOLVED|UNKNOWN|MISSING|NOT_DISCLOSED|CONFLICT)/.test(st || "")
        || /^\[(NOT_|UNRESOLVED|UNKNOWN|MISSING)/.test(String(v)) || (typeof v === "object" && !Object.keys(v).length);
    });
    if (!required.length) missing.push("required fields unknown");
    if (e.legacy) missing.push("archived record");
    if (e.publication_review_required) missing.push("needs review");
    if (e.changes?.length) missing.push("conflicting values: " + e.changes.join(", "));
    if (!adjustment) missing.push("ex-date / effective date");
    if (!e.sources?.some(s => /^https?:\/\//.test(s.url))) missing.push("source");
    const key = "daily-review-v1:" + JSON.stringify([DATA.basket_id, day, e.event_key, e.fields, e.field_status, e.sources, e.issues, e.status, e.changes, e.carried]);
    let decision;
    try { decision = JSON.parse(localStorage.getItem(key)); } catch { decision = null; }
    const checked = !missing.length && decision?.checked === true;
    return {...record, required, missing, key, decision, checked};
  }

  function historyHtml(r) {
    return r.versions.length < 2 ? "" : `<details><summary>Observations · ${r.versions.length}</summary>` +
      r.versions.map(v=>`<h3>${esc(v.day)}</h3>${detailHtml(v.event)}`).join("") + "</details>";
  }

  function renderDesk() {
    const date = $("#desk-day").value, ticker = $("#desk-ticker").value.trim().toUpperCase();
    const state = $("#desk-state").value;
    const scope = $("#desk-scope") ? $("#desk-scope").value : "current";
    const records = calendar.records.filter(r => scope === "all" || r.day === currentDate).map(reviewInfo);
    const visible = records.filter(r => (!date || r.adjustment === date) && r.event.ticker.includes(ticker)
      && (!state || (state === "verified" ? r.checked : state === "blocked" ? r.missing.length : !r.checked)))
      .sort((a,b) => (a.adjustment || "z").localeCompare(b.adjustment || "z"));
    const approved = visible.filter(r=>r.checked);
    const pending = records.filter(r=>!r.checked);
    $("#desk-count").textContent = `${visible.length} ${visible.length === 1 ? "event" : "events"} shown · ${approved.length} reviewed · ${pending.length} pending`;
    $("#desk-list").innerHTML = visible.length ? visible.map((r,i) => {
      const {event:e, missing, checked, decision, adjustment} = r;
      const label = checked ? "Reviewed"
        : missing.length === 1 && missing[0] === "needs review" ? "Needs review"
        : missing.length ? "Missing: " + missing.map(labelFor).join(", ")
        : "Ready to review";
      return `<details class="review-item"><summary><b>${esc(e.ticker)}</b><strong>${esc(adjustment || "Undated")}</strong>
        <span>${esc(labelFor(e.action_type))}</span><span class="${checked ? "" : "alert"}">${esc(label)}</span></summary>
        ${detailHtml(e)}${historyHtml(r)}
        ${decision ? `<p>Last review · ${esc(decision.by)} · ${esc(decision.at)} · ${esc(decision.note)}</p>` : ""}
        <form data-review="${i}">
          ${!checked ? r.required.map(k=>`<label><input type="checkbox" required> ${esc(labelFor(k))} · ${esc(fmt(e.fields?.[k]))} (${esc(labelFor(e.field_status?.[k] || "unknown"))})</label>`).join("") : ""}
          <label>Reviewer <input name="reviewer" required maxlength="80" pattern=".*\\S.*"></label>
          <label>Notes <input name="note" required maxlength="500" pattern=".*\\S.*"></label>
          <button class="btn ghost" ${missing.length ? "disabled" : ""}>${checked ? "Reopen" : "Mark reviewed"}</button>
          <span role="status"></span>
        </form></details>`;
    }).join("") : `<div class="empty">No events to review${scope === "current" ? " in this session" : ""}.</div>`;
    document.querySelectorAll("form[data-review]").forEach(form => {
      form.onsubmit = ev => {
        ev.preventDefault();
        const r = visible[Number(form.dataset.review)];
        if (r.missing.length || !form.reportValidity()) return;
        const data = new FormData(form);
        const entry = {by:data.get("reviewer").trim(), note:data.get("note").trim(), checked:!r.checked, at:new Date().toISOString()};
        if (!entry.by || !entry.note) return;
        try { localStorage.setItem(r.key, JSON.stringify(entry)); }
        catch { form.querySelector('[role="status"]').textContent = "Browser storage unavailable. Decision not saved."; return; }
        renderDesk();
      };
    });
    $("#desk-save").disabled = !approved.length;
    $("#desk-save").onclick = () => {
      const rows = approved.map(reviewInfo).filter(r=>r.checked).map(r=>({
        adjustment_date:r.adjustment, observed:r.day, observation:r.event, local_review:r.decision
      }));
      if (!rows.length) return renderDesk();
      const a = document.createElement("a");
      a.download = "reviewed-" + currentDate + ".json";
      a.href = URL.createObjectURL(new Blob([JSON.stringify({as_of:currentDate, rows},null,2)],{type:"application/json"}));
      a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    };
  }

  function renderPool() {
    const baseRoster = DATA.snapshots?.[calendar.sessions.at(-1)]?.per_ticker ||
      DATA.snapshots?.[DATA.latest_session]?.per_ticker || [];
    const roster = [...new Set([...baseRoster.map(r=>r.ticker), ...calendar.records.map(r=>r.event.ticker)])].map(ticker=>({ticker}));
    const q = $("#pool-q").value.trim().toUpperCase(), filter = $("#pool-filter").value;
    const pool = roster.map(({ticker}) => {
      const items = calendar.records.filter(r => r.event.ticker === ticker);
      const dates = calendar.rows.filter(r=>r.event.ticker === ticker);
      return {ticker, items, dates};
    }).filter(r => r.ticker.includes(q) && (!filter || (filter === "future") === !!r.dates.length));
    pool.sort((a,b) => (a.dates[0]?.date || "z").localeCompare(b.dates[0]?.date || "z") || a.ticker.localeCompare(b.ticker));
    $("#pool-count").textContent = roster.length ? `${pool.length} / ${roster.length} tickers · ${pool.filter(r=>r.dates.length).length} with upcoming dates in view` : "No complete pool coverage through this date.";
    $("#pool-list").innerHTML = pool.map(({ticker,items,dates}) => `<details class="review-item"><summary><b>${esc(ticker)}</b>
      <span>${dates.length ? esc(dates[0].date + " · " + labelFor(dates[0].event.action_type) + " · " + labelFor(dates[0].field)) : "No known schedule"}</span>
      <span class="muted">${countLabel(items.length, "observation")} · ${countLabel(dates.length, "milestone")}</span></summary>
      ${items.map(r=>`<h3>${esc(r.day)} · ${esc(labelFor(r.event.action_type))}</h3>${detailHtml(r.event)}${historyHtml(r)}`).join("") || "No retained events in collected sessions."}</details>`).join("");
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
      ["web search unavailable", snap.model?.web_search ? per.filter(x => x.web_search_available === false).length || (per.some(x=>x.web_search_available == null) ? "Unknown" : 0) : "Off"],
      ["raw predictions", s.raw_predictions != null ? s.raw_predictions : "—"],
      ["suppressed low-evidence", s.suppressed_events != null ? s.suppressed_events : "—"]
    ].map(([k, v]) => `<div><b>${esc(v)}</b><span class="muted">${esc(k)}</span></div>`).join("");
    const list = per.map((x) => `${x.ticker}: ${x.status}${x.error ? " — " + x.error.slice(0, 80) : ""}`).join("\n");
    $("#d-tickers").textContent = list || "No per-ticker data.";
  }

  const RUN_STATUS = {COMPLETE: "Complete", PARTIAL: "Partial", FAILED: "Failed", SAMPLE: "Sample"};
  function renderSummary(snap) {
    const eventsCard = $("#d-summary-events-card");
    const resultCard = $("#d-summary-result-card");
    eventsCard.classList.remove("alert", "ok");
    resultCard.classList.remove("alert", "ok");
    $("#d-summary-status").textContent = "No data";
    $("#d-summary-basket").textContent = history.map((h) => (h.summary || {}).pool).find((v) => v != null) ?? "—";
    $("#d-summary-events").textContent = "—";
    $("#d-summary-events-sub").textContent = "No snapshot";
    $("#d-summary-result").textContent = "No data";
    $("#d-summary-result-sub").textContent = "";
    if (!snap) return;
    const s = snap.summary || {};
    const events = snap.events || [];
    const eventCount = s.events != null ? s.events : events.length;
    const reviewCount = events.filter((e) => e.status !== "READY").length;
    const pool = s.pool != null ? s.pool : (snap.per_ticker || []).length;
    const status = snap.status || "";
    const attempted = s.attempted != null ? s.attempted : pool;
    const completed = s.completed != null ? s.completed : pool;
    const failed = s.failed != null ? s.failed : Math.max(0, attempted - completed);
    let result;
    if (status && status !== "COMPLETE") {
      result = {label: "Incomplete", sub: failed ? `${failed} ${failed === 1 ? "stock" : "stocks"} not processed` : "Run not complete", tone: "alert"};
    } else if (!eventCount) {
      result = {label: "No events", sub: "Nothing to review", tone: "ok"};
    } else if (!reviewCount) {
      result = {label: "Ready", sub: `${eventCount} ${eventCount === 1 ? "event" : "events"} ready`, tone: "ok"};
    } else {
      result = {label: "Review required", sub: `${reviewCount} ${reviewCount === 1 ? "event" : "events"} pending review`, tone: "alert"};
    }
    $("#d-summary-status").textContent = RUN_STATUS[status] || status || "—";
    $("#d-summary-basket").textContent = pool != null ? pool : "—";
    $("#d-summary-events").textContent = eventCount;
    $("#d-summary-events-sub").textContent = "in this session";
    if (eventCount > 0) eventsCard.classList.add("alert");
    $("#d-summary-result").textContent = result.label;
    $("#d-summary-result-sub").textContent = result.sub;
    if (result.tone) resultCard.classList.add(result.tone);
  }

  function render() {
    syncDateOptions();
    $("#d-query").value = currentDate || "";
    imported = archiveSelection();
    const snapshots = $("#data-scope").value === "lifecycle" ? {} : DATA.snapshots || {};
    calendar = dailyCalendar(snapshots, currentDate, DATA.basket_id, imported, $("#lf-candidates").checked);
    renderArchive();
    renderUpcoming();
    renderDesk(); renderPool();
    snap = (DATA.snapshots || {})[currentDate] || null;
    renderSummary(snap);
    if (!snap) {
      $("#d-status").textContent = "NO DATA";
      $("#d-status").className = "daily-status SAMPLE";
      $("#d-basket").textContent = DATA.basket_id || "us-daily-watch-v1";
      const fallbackPool = history.map((h) => (h.summary || {}).pool).find((v) => v != null);
      $("#d-basket-foot").textContent = fallbackPool != null ? `${fallbackPool} US stocks` : (DATA.basket_id || "us-daily-watch-v1");
      $("#d-generated").textContent = "";
      $("#d-note").textContent = (DATA.note || "") + " No snapshot for this date. Missing coverage does not mean zero announcements.";
      $("#d-rows").innerHTML = "";
      $("#d-empty").hidden = false;
      $("#d-empty").textContent = currentDate ? `No data for ${currentDate}.` : "Choose a date.";
      $("#d-row-count").textContent = "No data";
      $("#d-coverage").innerHTML = "";
      $("#d-tickers").textContent = "";
      return;
    }
    const s = snap.summary || {};
    const st = $("#d-status");
    st.textContent = snap.status || "—";
    st.className = "daily-status " + (snap.status || "SAMPLE");
    $("#d-basket").textContent = `${snap.basket_id || DATA.basket_id || ""} · ${s.pool != null ? s.pool : "?"} tickers`;
    $("#d-basket-foot").textContent = s.pool != null ? `${s.pool} US stocks` : (snap.basket_id || DATA.basket_id || "");
    $("#d-generated").textContent = snap.generated_at ? `generated ${snap.generated_at}` : "";
    const note = (DATA.note || "") + (snap.quality_note ? " Quality review: " + snap.quality_note : "");
    $("#d-note").textContent = note;
    const events = snap.events || [];
    const types = Array.from(new Set(events.map((e) => e.action_type))).sort();
    const states = Array.from(new Set(events.map((e) => e.status))).sort();
    const fill = (sel, vals) => { const el = $(sel); const cur = el.value; el.innerHTML = '<option value="">All</option>' + vals.map((v) => `<option value="${esc(v)}">${esc(labelFor(v))}</option>`).join(""); el.value = vals.includes(cur) ? cur : ""; };
    fill("#d-f-type", types); fill("#d-f-status", states);
    $("#d-empty").textContent = events.length ? "No events match the current filters." : "No events detected in this session.";
    renderRows(); renderCoverage();
  }

  ["d-f-ticker", "d-f-type", "d-f-status"].forEach((id) => {
    const el = $("#" + id); if (el) el.addEventListener("input", renderRows);
  });
  $("#d-reset").addEventListener("click", () => {
    ["d-f-ticker", "d-f-type", "d-f-status"].forEach((id) => { $("#" + id).value = ""; });
    renderRows();
  });
  document.querySelectorAll(".daily-nav a").forEach((link) => {
    link.addEventListener("click", () => {
      document.querySelectorAll(".daily-nav a").forEach((x) => x.classList.remove("active"));
      link.classList.add("active");
    });
  });
  function navigate(day) {
    if (!validDay(day)) return;
    currentDate = day;
    $("#d-preview").innerHTML = "";
    $("#d-progress").textContent = "";
    dateSel.value = day;
    selected.clear();
    render();
    const url = new URL(location.href);
    url.searchParams.set("date", day);
    window.history.replaceState({}, "", url);
  }
  dateSel.addEventListener("change", () => navigate(dateSel.value));
  $("#d-query").addEventListener("input", e => { if (validDay(e.target.value)) navigate(e.target.value); });
  $("#d-latest").onclick = () => navigate(DATA.latest_session);
  for (const id of ["#lf-ticker","#lf-days","#lf-type","#lf-date"]) $(id).oninput = renderUpcoming;
  $("#lf-reset").onclick = () => {
    for (const id of ["#lf-ticker","#lf-type","#lf-date"]) $(id).value = "";
    $("#lf-days").value = "all";
    renderUpcoming();
  };
  for (const sel of ["#desk-day", "#desk-ticker", "#desk-state", "#desk-scope"]) $(sel).oninput = renderDesk;
  for (const sel of ["#pool-q","#pool-filter"]) $(sel).oninput = renderPool;
  $("#desk-clear").onclick = () => {
    for (const sel of ["#desk-day", "#desk-ticker", "#desk-state"]) $(sel).value = "";
    if ($("#desk-scope")) $("#desk-scope").value = "current";
    renderDesk();
  };
  $("#lf-candidates").onchange = render;
  $("#data-scope").onchange = () => {
    const url = new URL(location.href);
    url.searchParams.set("scope", $("#data-scope").value);
    window.history.replaceState({}, "", url);
    render();
  };

  // Wide tables need horizontal controls that are visible before the reader
  // reaches the bottom scrollbar. Add a compact toolbar above every table and
  // keep the native bottom scrollbar; Shift+wheel and arrow keys also work.
  function wireTableScroll() {
    document.querySelectorAll(".table-wrap").forEach((wrap) => {
      if (wrap.dataset.scrollWired) return;
      wrap.dataset.scrollWired = "1";
      wrap.tabIndex = 0;
      wrap.setAttribute("role", "region");
      wrap.setAttribute("aria-label", "Scrollable table. Use the arrow buttons, Shift + wheel, or left/right arrow keys to see hidden columns; the ticker column stays pinned.");
      const bar = document.createElement("div");
      bar.className = "daily-scroll-tools";
      bar.hidden = true;
      bar.innerHTML = '<span class="muted">More columns: use the arrow buttons, Shift + wheel, or ← → keys. Ticker stays pinned.</span><span class="scroll-tools"><button class="btn ghost" type="button" data-table-scroll="left" aria-label="Scroll table left" title="Scroll table left">←</button><button class="btn ghost" type="button" data-table-scroll="right" aria-label="Scroll table right" title="Scroll table right">→</button></span>';
      wrap.parentNode.insertBefore(bar, wrap);
      const left = bar.querySelector('[data-table-scroll="left"]');
      const right = bar.querySelector('[data-table-scroll="right"]');
      const step = () => Math.max(240, Math.round(wrap.clientWidth * 0.7));
      const update = () => {
        const overflow = wrap.scrollWidth > wrap.clientWidth + 4;
        bar.hidden = !overflow;
        if (!overflow) return;
        left.disabled = wrap.scrollLeft <= 2;
        right.disabled = wrap.scrollLeft + wrap.clientWidth >= wrap.scrollWidth - 2;
      };
      left.addEventListener("click", () => wrap.scrollBy({ left: -step(), behavior: "smooth" }));
      right.addEventListener("click", () => wrap.scrollBy({ left: step(), behavior: "smooth" }));
      wrap.addEventListener("scroll", update, { passive: true });
      wrap.addEventListener("wheel", (event) => {
        if (event.shiftKey && Math.abs(event.deltaY) > Math.abs(event.deltaX)) {
          wrap.scrollLeft += event.deltaY;
          event.preventDefault();
        }
      }, { passive: false });
      wrap.addEventListener("keydown", (event) => {
        if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
          wrap.scrollBy({ left: event.key === "ArrowRight" ? step() : -step(), behavior: "smooth" });
          event.preventDefault();
        }
      });
      if (window.ResizeObserver) new ResizeObserver(update).observe(wrap);
      if (window.MutationObserver) new MutationObserver(update).observe(wrap, { childList: true, subtree: true });
      window.addEventListener("resize", update);
      update();
    });
  }
  // Same fixed confidence tooltip as the benchmark overview table.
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
  pickDate();
  render();
  wireTableScroll();

  // Only the optional loopback service can start a model-backed collection.
  if (location.hostname === "127.0.0.1" && document.querySelector('meta[name="daily-local"]')) {
    const button = $("#d-fetch"), progress = $("#d-progress");
    $("#d-run").hidden = false;
    button.onclick = async () => {
      const day = currentDate;
      const ticker = $("#d-single").value.trim().toUpperCase();
      $("#d-preview").innerHTML = "";
      if (!validDay(day) || !confirm(`Run ${ticker || "all tickers"} for ${day}? Uses model and web-search credits. No publishing.`)) return;
      button.disabled = true;
      progress.textContent = `Collecting ${day}… Keep the local service running.`;
      try {
        const response = await fetch("/collect", {method:"POST", headers:{"X-Daily-Request":"1","X-Daily-Ticker":ticker}, body:day});
        if (!response.ok) throw new Error(await response.text());
        if (ticker) {
          const preview = await response.json();
          progress.textContent = `Sample only · ${ticker} · ${day} · ${countLabel(preview.events.length, "event")}. Web search available: ${preview.per_ticker[0].web_search_available ? "yes" : "no"}. No pool changes.`;
          $("#d-preview").innerHTML = preview.events.map(e => `<h3>${esc(labelFor(e.action_type))}</h3>${detailHtml(e)}`).join("");
          button.disabled = false;
        } else location.assign("?date=" + day);
      } catch (err) {
        progress.textContent = err.message;
        button.disabled = false;
      }
    };
  }
})();
