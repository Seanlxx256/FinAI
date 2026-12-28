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
  const FIELD_STATUS = {
    PRESENT: ["Present", "present"],
    DERIVED: ["Derived", "derived"],
    NOT_DISCLOSED_AT_ANNOUNCEMENT: ["Not disclosed", "neutral"],
    NOT_APPLICABLE: ["Not applicable", "neutral"],
    UNRESOLVED: ["Missing", "missing"],
    MISSING: ["Missing", "missing"],
    UNKNOWN: ["Unknown", "neutral"],
  };
  const ISSUE_LABEL = {
    context_review_incomplete: "Context review incomplete",
    publication_quality_review_required: "Review required",
    terms_incomplete: "Terms incomplete",
  };
  const FIELD_ORDER = ["Ex-date", "Effective date", "Record date", "Payment date", "Completion date", "Distribution date", "Event date", "Delisting date", "Suspension start"];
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
    const seen = new Set();
    const chips = [];
    for (const u of up) {
      const label = reminderLabel(u.field);
      const key = `${label}|${u.date}`;
      if (seen.has(key)) continue;
      seen.add(key);
      chips.push(`<span class="chip">${esc(label)} ${esc(u.date)}</span>`);
      if (chips.length >= 6) break;
    }
    return '<div class="upcoming">' + chips.join("") + "</div>";
  }

  function fieldStatus(value) {
    const key = String(value || "").toUpperCase();
    if (FIELD_STATUS[key]) return FIELD_STATUS[key];
    if (key.includes("NOT_DISCLOSED")) return ["Not disclosed", "neutral"];
    if (key.includes("NOT_APPLICABLE")) return ["Not applicable", "neutral"];
    if (key.includes("DERIVED")) return ["Derived", "derived"];
    if (key.includes("PRESENT")) return ["Present", "present"];
    if (key.includes("UNRESOLVED") || key.includes("MISSING")) return ["Missing", "missing"];
    return [labelFor(value || ""), "neutral"];
  }
  function displayValue(v) {
    if (v == null) return "—";
    if (Array.isArray(v)) return v.map((x) => (typeof x === "object" ? fmt(x) : String(x))).join(", ");
    if (typeof v === "object") {
      if (v.name || v.ticker) return [v.name, v.ticker ? `(${v.ticker})` : ""].filter(Boolean).join(" ");
      const parts = Object.entries(v)
        .filter(([, val]) => val != null && val !== "")
        .map(([k, val]) => `${labelFor(k)}: ${typeof val === "object" ? fmt(val) : val}`);
      return parts.length ? parts.join(" · ") : "—";
    }
    return fmt(v);
  }
  function issueLabel(value) {
    const key = String(value || "");
    return ISSUE_LABEL[key] || key.replaceAll("_", " ").toLowerCase().replace(/^./, (c) => c.toUpperCase());
  }
  function eventAdjustment(e) {
    const f = e.fields || {};
    return str(f.ex_date) || str(f.market_effective_date)
      || (e.action_type === "STOCK_SPLIT_REVERSE" ? str(f.effective_date) : "") || "";
  }
  function eventReview(e, day = e.observed_session || currentDate) {
    const required = DATA.required_fields?.[e.action_type] || [];
    const missing = required.filter((k) => {
      const st = e.field_status?.[k];
      if (st === "NOT_APPLICABLE") return false;
      const v = e.fields?.[k];
      return v == null || !String(v).trim() || /^(UNRESOLVED|UNKNOWN|MISSING|NOT_DISCLOSED|CONFLICT)/.test(st || "")
        || /^\[(NOT_|UNRESOLVED|UNKNOWN|MISSING)/.test(String(v)) || (typeof v === "object" && !Object.keys(v).length);
    });
    if (!required.length) missing.push("required fields unknown");
    if (e.changes?.length) missing.push("conflicting values: " + e.changes.join(", "));
    if (!eventAdjustment(e)) missing.push("ex-date / effective date");
    if (!e.sources?.some((s) => /^https?:\/\//.test(s.url))) missing.push("source");
    const key = "daily-review-v1:" + JSON.stringify([DATA.basket_id, day, e.event_key, e.fields, e.field_status, e.sources, e.issues, e.status, e.changes, e.carried]);
    let decision;
    try { decision = JSON.parse(localStorage.getItem(key)); } catch { decision = null; }
    const checked = !missing.length && decision?.checked === true;
    return {event: e, day, required, missing, key, decision, checked};
  }
  function reviewState(e) {
    const review = eventReview(e);
    if (review.checked) return "REVIEWED";
    if (e.status === "READY") return "READY";
    return "REVIEW";
  }
  function reviewBadge(e, review) {
    if (review?.checked) return `<span class="badge verified" title="Manually reviewed in this browser">Reviewed</span>`;
    if (e.status === "READY") return `<span class="badge verified">Ready</span>`;
    const title = review?.missing?.length ? "Missing required details" : "Needs manual review";
    return `<span class="badge indicative" title="${esc(title)}">Review</span>`;
  }
  function reviewPanelHtml(e, review, key) {
    if (!review) return "";
    if (e.status === "READY" && !review.checked && !review.missing.length) return "";
    if (review.checked) {
      const decision = review.decision || {};
      const parts = [decision.by, decision.at, decision.note].filter(Boolean).map(esc).join(" · ");
      return `<div class="review-panel is-reviewed">
        <div class="review-panel-head"><h4>Review</h4><span class="badge verified">Reviewed</span><span class="review-hint">Signed off locally in this browser</span></div>
        <div class="review-done"><span>${parts}</span><button class="btn ghost" type="button" data-reopen="${esc(key)}">Reopen</button></div>
      </div>`;
    }
    const tone = review.missing.length ? "is-blocked" : "";
    const badge = review.missing.length
      ? '<span class="badge blocked">Missing details</span>'
      : '<span class="badge indicative">Needs review</span>';
    const missing = review.missing.length
      ? `<div class="review-missing">Missing: ${esc(review.missing.map(labelFor).join(" · "))}</div>` : "";
    const checks = review.required.map((field) => {
      const [statusText, statusTone] = fieldStatus((e.field_status || {})[field]);
      return `<label class="review-check"><input type="checkbox" required><span><b>${esc(labelFor(field))}</b> ${esc(displayValue((e.fields || {})[field]))} <em class="${statusTone}">${esc(statusText)}</em></span></label>`;
    }).join("");
    return `<div class="review-panel ${tone}">
      <div class="review-panel-head"><h4>Review</h4>${badge}<span class="review-hint">Check the required fields, add your name and a note, then mark reviewed.</span></div>
      ${missing}
      <form data-review="${esc(key)}">
        <div class="review-checks">${checks}</div>
        <div class="review-fields">
          <label>Reviewer<input name="reviewer" required maxlength="80" pattern=".*\\S.*"></label>
          <label>Notes<input name="note" required maxlength="500" pattern=".*\\S.*"></label>
          <button class="btn" type="submit" ${review.missing.length ? "disabled" : ""}>Mark reviewed</button>
          <span role="status"></span>
        </div>
      </form>
    </div>`;
  }
  function detailHtml(e, review = null, key = null) {
    const f = e.fields || {}, st = e.field_status || {}, q = e.quotes || {}, src = (e.sources || []).filter(s => /^https?:\/\//i.test(s.url));
    const seen = new Set();
    const rows = Object.keys(f).sort().map((k) => {
      const [statusText, statusTone] = fieldStatus(st[k]);
      const dedupeKey = `${labelFor(k)}|${JSON.stringify(f[k])}`;
      if (seen.has(dedupeKey)) return "";
      seen.add(dedupeKey);
      const quote = q[k] ? `<span class="quote">“${esc(fmt(q[k]))}”</span>` : "";
      const carried = e.carried?.[k] ? `<span class="field-note">from ${esc(e.carried[k])}</span>` : "";
      const changed = e.changes?.includes(k) ? `<span class="field-note alert">revised — check history</span>` : "";
      return `<tr><td>${esc(labelFor(k))}</td><td><b class="field-value ${statusTone}">${esc(displayValue(f[k]))}</b>${quote}${carried}${changed}</td><td class="field-status-cell"><span class="field-status ${statusTone}">${esc(statusText)}</span></td></tr>`;
    }).join("");
    const srcHtml = src.length ? src.map((s) => `<li><a href="${esc(s.url || "#")}" target="_blank" rel="noopener">${esc(s.url || "source")}</a><span class="event-sub">${esc(s.form || "")}${s.filed ? " · " + esc(s.filed) : ""}${s.sha256 ? " · " + esc(String(s.sha256).slice(0, 12)) : ""}</span></li>`).join("") : '<li class="muted">No source URL recorded</li>';
    const issueHtml = e.issues && e.issues.length
      ? `<div class="issue-list">${e.issues.map((i) => `<span class="issue-item">${esc(issueLabel(i))}</span>`).join("")}</div>`
      : '<span class="muted">None</span>';
    const stateHtml = `<div class="state-grid">
      <div><span>Observed</span><b>${esc(e.observed_session || "—")}</b></div>
      <div><span>First seen</span><b>${esc(e.first_seen || "—")}</b></div>
      <div><span>Change</span><b>${esc(e.change || "—")}</b></div>
      <div><span>Status</span><b>${esc(labelFor(e.status || ""))}</b></div>
    </div>`;
    return `${review ? reviewPanelHtml(e, review, key) : ""}<div class="detail-box"><div><h4>Fields &amp; evidence quotes</h4>${e.quality_note ? `<p class="alert">${esc(e.quality_note)}</p>` : ""}<table class="kv">${rows}</table></div><div><h4>Sources</h4>${e.dataset ? `<p>Dataset: ${esc(e.dataset)} · ${esc(labelFor(e.time_basis))} · version ${esc(e.version)} · review required</p>` : ""}<ul class="src-list">${srcHtml}</ul><h4 style="margin-top:18px">Upcoming dates</h4>${upcomingChips(e)}<h4 style="margin-top:18px">Details</h4>${stateHtml}<h4 style="margin-top:18px">Issues</h4>${issueHtml}</div></div>`;
  }

  function eventRowHtml(e, key, isOpen, review, opts = {}) {
    const f = e.fields || {};
    const ev = eventDate(e);
    const amount = amountTerm(e);
    const rec = dateStr(f.record_date);
    const pay = payDate(e);
    const type = labelFor(e.action_type);
    const badge = review ? reviewBadge(e, review) : statusBadge(e);
    const typeExtra = opts.typeSub ? `<span class="event-sub">${esc(opts.typeSub)}</span>` : "";
    const detail = isOpen ? `<tr class="detail-row"><td colspan="11">${detailHtml(e, opts.reviewInDetail ? review : null, opts.reviewInDetail ? key : null)}</td></tr>` : "";
    return `<tr data-expand="${esc(key)}"><td class="ticker">${esc(e.ticker)}</td><td>${esc(type)}${typeExtra}</td><td class="date-cell">${dateStr(e.announcement_date) ? esc(dateStr(e.announcement_date)) : "—"}</td><td class="date-cell">${ev.date ? esc(ev.date) : "—"}${ev.date && ev.label ? `<span class="event-sub">${esc(ev.label)}</span>` : ""}</td><td class="date-cell">${rec ? esc(rec) : "—"}</td><td class="date-cell">${pay ? esc(pay) : "—"}</td><td class="num">${amount ? esc(amount) : "—"}</td><td>${esc(currencyOf(e))}</td><td>${badge}</td><td>${confidenceCell(e)}</td><td class="details-col"><button class="expand" type="button" data-toggle="${esc(key)}" aria-label="Toggle details" title="${isOpen ? "Hide" : "Show"} fields, evidence and sources">${isOpen ? "−" : "+"}</button></td></tr>${detail}`;
  }

  function wireRowToggles(container, rerender) {
    container.querySelectorAll("[data-toggle]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const k = btn.getAttribute("data-toggle");
        if (selected.has(k)) selected.delete(k); else selected.add(k);
        rerender();
      });
    });
    container.querySelectorAll("tr[data-expand]").forEach((tr) => {
      tr.addEventListener("click", (ev) => {
        if (ev.target.closest("button,input,form,a,label")) return;
        const k = tr.getAttribute("data-expand");
        if (selected.has(k)) selected.delete(k); else selected.add(k);
        rerender();
      });
    });
  }

  function filterEvents(events) {
    const ticker = ($("#d-f-ticker").value || "").trim().toUpperCase();
    const type = $("#d-f-type").value, status = $("#d-f-status").value;
    return events.filter((e) => {
      if (ticker && !String(e.ticker || "").toUpperCase().includes(ticker)) return false;
      if (type && e.action_type !== type) return false;
      if (status && reviewState(e) !== status) return false;
      return true;
    });
  }

  function reviewStats(events) {
    let reviewed = 0, pending = 0, ready = 0;
    for (const e of events) {
      const r = eventReview(e);
      if (r.checked) reviewed++;
      else if (e.status === "READY" && !r.missing.length) ready++;
      else pending++;
    }
    return {reviewed, pending, ready};
  }
  function updateReviewSummary(events) {
    const {reviewed, pending, ready} = reviewStats(events);
    const el = $("#d-review-summary");
    if (el) el.textContent = events.length
      ? `${reviewed} of ${events.length} reviewed · ${pending} pending${ready ? ` · ${ready} ready` : ""}`
      : "";
    const btn = $("#d-export-reviewed");
    if (btn) btn.disabled = !reviewed;
  }
  function keyForEvent(e, events) {
    return `${e.event_key || "event"}-${events.indexOf(e)}`;
  }
  function wireReviewForms(container, events, onDone) {
    container.querySelectorAll("form[data-review]").forEach((form) => {
      form.onsubmit = (ev) => {
        ev.preventDefault();
        const event = events.find((e) => keyForEvent(e, events) === form.getAttribute("data-review"));
        if (!event) return;
        const review = eventReview(event);
        if (review.missing.length || !form.reportValidity()) return;
        const data = new FormData(form);
        const entry = {by: String(data.get("reviewer") || "").trim(), note: String(data.get("note") || "").trim(), checked: true, at: new Date().toISOString()};
        if (!entry.by || !entry.note) return;
        try { localStorage.setItem(review.key, JSON.stringify(entry)); }
        catch { const status = form.querySelector('[role="status"]'); if (status) status.textContent = "Browser storage unavailable. Decision not saved."; return; }
        onDone();
      };
    });
    container.querySelectorAll("[data-reopen]").forEach((btn) => {
      btn.onclick = (ev) => {
        ev.stopPropagation();
        const event = events.find((e) => keyForEvent(e, events) === btn.getAttribute("data-reopen"));
        if (!event) return;
        const review = eventReview(event);
        try { localStorage.setItem(review.key, JSON.stringify({...review.decision, checked: false, at: new Date().toISOString()})); } catch { return; }
        onDone();
      };
    });
  }
  function refreshAfterReview() {
    renderRows();
    renderSummary(snap);
    renderPool();
  }
  function exportReviewed() {
    if (!snap) return;
    const events = snap.events || [];
    const rows = events.map((e) => ({e, r: eventReview(e)})).filter((x) => x.r.checked).map(({e, r}) => ({
      ticker: e.ticker, action_type: e.action_type, announcement_date: e.announcement_date || null,
      adjustment_date: eventAdjustment(e) || null, observed: r.day, observation: e, local_review: r.decision,
    }));
    if (!rows.length) return;
    const a = document.createElement("a");
    a.download = "reviewed-" + currentDate + ".json";
    a.href = URL.createObjectURL(new Blob([JSON.stringify({as_of: currentDate, rows}, null, 2)], {type: "application/json"}));
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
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
      const k = keyForEvent(e, events);
      const review = eventReview(e);
      return eventRowHtml(e, k, selected.has(k), review, {reviewInDetail: true});
    }).join("");
    const container = $("#d-rows");
    wireRowToggles(container, renderRows);
    wireReviewForms(container, events, refreshAfterReview);
    updateReviewSummary(events);
  }

  let calendar;
  function reminderLabel(field) {
    const names = {
      ex_date: "Ex-date", effective_date: "Effective date", market_effective_date: "Effective date",
      record_date: "Record date", payment_date: "Payment date", pay_date: "Payment date",
      completion_date: "Completion date", distribution_date: "Distribution date", event_date: "Event date",
      delisting_effective_date: "Delisting date", last_trading_date: "Last trading date",
      suspension_start_at: "Suspension start", expiration_date: "Expiration date",
    };
    return names[field] || labelFor(field);
  }
  function reminderLabels(fields) {
    const labels = [...new Set(fields.map(reminderLabel))];
    labels.sort((a, b) => {
      const ia = FIELD_ORDER.indexOf(a), ib = FIELD_ORDER.indexOf(b);
      return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.localeCompare(b);
    });
    return labels;
  }
  function reminderDateParts(date) {
    const d = new Date(date + "T00:00:00Z");
    if (Number.isNaN(d.getTime())) return {day: date, month: ""};
    return {
      day: d.toLocaleDateString("en-GB", {day: "2-digit", timeZone: "UTC"}),
      month: d.toLocaleDateString("en-GB", {month: "short", year: "numeric", timeZone: "UTC"}).toUpperCase(),
    };
  }
  function inDaysLabel(days) {
    return days === 1 ? "in 1 day" : `in ${days} days`;
  }
  function renderUpcoming() {
    const {rows, sessions} = calendar;
    const types = [...new Set(rows.map(r => r.event.action_type))].sort();
    const type = $("#lf-type"), last = type.value;
    type.innerHTML = '<option value="">All</option>' + types.map(t => `<option value="${esc(t)}">${esc(labelFor(t))}</option>`).join("");
    type.value = types.includes(last) ? last : "";
    const date = $("#lf-date").value, ticker = $("#lf-ticker").value.trim().toUpperCase();
    const days = $("#lf-days").value;
    const visible = rows.filter(r => r.days > 0 && (date ? date === r.date : days === "all" || r.days <= Number(days))
      && r.event.ticker.toUpperCase().includes(ticker) && (!type.value || type.value === r.event.action_type));
    $("#lf-days").disabled = !!date;
    $("#lf-coverage").textContent = sessions.length
      ? `As of ${currentDate} · ${countLabel(sessions.length, "session")} collected`
      : "No sessions collected yet.";
    const groups = new Map();
    for (const r of visible) {
      const gk = `${r.date}|${r.event.ticker}|${r.event.action_type}`;
      if (!groups.has(gk)) groups.set(gk, {date: r.date, days: r.days, event: r.event, fields: []});
      groups.get(gk).fields.push(r.field);
    }
    const byDate = new Map();
    for (const g of groups.values()) {
      if (!byDate.has(g.date)) byDate.set(g.date, {date: g.date, days: g.days, items: []});
      byDate.get(g.date).items.push(g);
    }
    const dayGroups = [...byDate.values()].sort((a, b) => a.date.localeCompare(b.date));
    for (const d of dayGroups) d.items.sort((a, b) => a.event.ticker.localeCompare(b.event.ticker) || labelFor(a.event.action_type).localeCompare(labelFor(b.event.action_type)));
    $("#lf-summary").textContent = groups.size
      ? `${countLabel(groups.size, "reminder")} · ${countLabel(dayGroups.length, "date")}`
      : "";
    $("#d-upcoming-empty").hidden = groups.size > 0;
    $("#d-upcoming").innerHTML = dayGroups.map((d) => {
      const {day, month} = reminderDateParts(d.date);
      const items = d.items.map((g) => {
        const labels = reminderLabels(g.fields);
        const amount = amountTerm(g.event);
        const ccy = currencyOf(g.event);
        const term = amount ? `${amount}${ccy && ccy !== "—" ? " " + ccy : ""}` : "";
        return `<div class="reminder-item"><div class="reminder-main"><b class="ticker">${esc(g.event.ticker)}</b><span class="reminder-type">${esc(labelFor(g.event.action_type))}</span>${term ? `<span class="reminder-term">${esc(term)}</span>` : ""}</div><div class="reminder-meta">${esc(labels.join(" · "))}</div></div>`;
      }).join("");
      return `<div class="reminder-day"><div class="reminder-date"><b>${esc(day)}</b><span>${esc(month)}</span><small>${esc(inDaysLabel(d.days))}</small></div><div class="reminder-items">${items}</div></div>`;
    }).join("");
  }

  function historyHtml(r) {
    return r.versions.length < 2 ? "" : `<details><summary>Observations · ${r.versions.length}</summary>` +
      r.versions.map(v=>`<h3>${esc(v.day)}</h3>${detailHtml(v.event)}`).join("") + "</details>";
  }

  function renderPool() {
    if (!calendar) return;
    const baseRoster = DATA.snapshots?.[calendar.sessions.at(-1)]?.per_ticker ||
      DATA.snapshots?.[DATA.latest_session]?.per_ticker || [];
    const roster = [...new Set([...baseRoster.map(r=>r.ticker), ...calendar.records.map(r=>r.event.ticker)])].sort();
    const q = ($("#pool-q").value || "").trim().toUpperCase();
    const filter = $("#pool-filter").value;
    const byTicker = new Map();
    for (const r of calendar.records) {
      if (!byTicker.has(r.event.ticker)) byTicker.set(r.event.ticker, []);
      byTicker.get(r.event.ticker).push(r);
    }
    const rank = {HIGH: 3, MEDIUM: 2, LOW: 1};
    const pool = roster.map((ticker) => {
      const records = (byTicker.get(ticker) || []).slice().sort((a, b) =>
        String(b.day || "").localeCompare(String(a.day || "")) ||
        (rank[b.event.confidence] || 0) - (rank[a.event.confidence] || 0) ||
        String(a.event.event_key || "").localeCompare(String(b.event.event_key || "")));
      return {ticker, records, latest: records[0] || null};
    }).filter((r) => r.ticker.includes(q) && (!filter || (filter === "event") === !!r.latest));
    pool.sort((a, b) => {
      if (filter === "none") return a.ticker.localeCompare(b.ticker);
      if (!!a.latest !== !!b.latest) return a.latest ? -1 : 1;
      if (a.latest && b.latest) {
        const byDay = String(b.latest.day || "").localeCompare(String(a.latest.day || ""));
        if (byDay) return byDay;
      }
      return a.ticker.localeCompare(b.ticker);
    });
    const withEvents = pool.filter((r) => r.latest).length;
    $("#pool-count").textContent = roster.length
      ? `${pool.length} / ${roster.length} stocks · ${withEvents} with a detected CA`
      : "No complete pool coverage through this date.";
    $("#pool-empty").hidden = pool.length > 0;
    const rows = [];
    for (const {ticker, records, latest} of pool) {
      if (!latest) {
        rows.push(`<tr><td class="ticker">${esc(ticker)}</td><td class="muted">No CA detected</td><td class="date-cell">—</td><td class="date-cell">—</td><td class="date-cell">—</td><td class="date-cell">—</td><td class="num">—</td><td>—</td><td><span class="muted">—</span></td><td>—</td><td></td></tr>`);
        continue;
      }
      const e = latest.event;
      const key = `pool:${ticker}`;
      const review = eventReview(e);
      rows.push(eventRowHtml(e, key, selected.has(key), review, {
        reviewInDetail: false,
        typeSub: records.length > 1 ? `latest of ${records.length} events` : "",
      }));
    }
    const tbody = $("#pool-rows");
    tbody.innerHTML = rows.join("");
    wireRowToggles(tbody, renderPool);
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
    const stats = reviewStats(events);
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
    } else if (!stats.pending) {
      result = stats.reviewed
        ? {label: "Reviewed", sub: `${stats.reviewed} ${stats.reviewed === 1 ? "event" : "events"} reviewed`, tone: "ok"}
        : {label: "Ready", sub: `${eventCount} ${eventCount === 1 ? "event" : "events"} ready`, tone: "ok"};
    } else {
      result = {
        label: "Review required",
        sub: stats.reviewed
          ? `${stats.pending} pending · ${stats.reviewed} reviewed`
          : `${stats.pending} ${stats.pending === 1 ? "event" : "events"} pending review`,
        tone: "alert",
      };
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
    renderPool();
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
      $("#d-review-summary").textContent = "";
      $("#d-export-reviewed").disabled = true;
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
    const states = ["REVIEW", "REVIEWED", "READY"];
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
  document.querySelectorAll('.daily-nav a[href^="#"]').forEach((link) => {
    link.addEventListener("click", () => {
      document.querySelectorAll('.daily-nav a[href^="#"]').forEach((x) => x.classList.remove("active"));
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
    $("#lf-days").value = "45";
    if ($("#lf-candidates")) $("#lf-candidates").checked = true;
    renderUpcoming();
  };
  for (const sel of ["#pool-q","#pool-filter"]) $(sel).oninput = renderPool;
  $("#lf-candidates").onchange = render;
  const exportButton = $("#d-export-reviewed");
  if (exportButton) exportButton.addEventListener("click", exportReviewed);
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
