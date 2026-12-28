"use strict";

// Retain all contemporaneous legs, replacing a key's previous version as a unit.
function dailyCalendar(snapshots, asOf, basket, imported = [], includeCandidates = false) {
  const ledger = new Map(), history = new Map(), sessions = [];
  const timeline = Object.entries(snapshots).filter(([day,s]) =>
    day <= asOf && (!basket || s.basket_id === basket) && s.status === "COMPLETE")
    .map(([day,snap]) => ({day,snap,full:true}));
  const byDay = new Map();
  for (const e of imported) {
    const day = e.observed_session;
    if (day > asOf) continue;
    if (!byDay.has(day)) byDay.set(day, new Map());
    const existing = byDay.get(day).get(e.event_key);
    if (!existing || (e.version || 0) >= (existing.version || 0)) byDay.get(day).set(e.event_key, e);
  }
  for (const [day,group] of byDay) timeline.push({day,snap:{events:[...group.values()]},full:false});
  timeline.sort((a,b) => a.day.localeCompare(b.day) || Number(a.full)-Number(b.full));
  for (const {day,snap,full} of timeline) {
    if (full) sessions.push(day);
    const batch = new Map();
    for (const event of snap.events || []) {
      if ((event.calendar_excluded || event.publication_review_required) && !includeCandidates) continue;
      if (event.observed_session > asOf || event.announcement_date > asOf) continue;
      const key = event.event_key || [event.ticker, event.action_type, event.announcement_date || day].join("|");
      if (!batch.has(key)) batch.set(key, new Map());
      const fields = event.fields || {};
      const signature = JSON.stringify(Object.keys(fields).sort().map(k => [k, fields[k]]));
      batch.get(key).set(signature, {event, day});
    }
    for (const [key, group] of batch) {
      const prior = ledger.get(key);
      const versions = history.get(key) || [];
      for (const r of group.values()) {
        versions.push({event:r.event, day});
        r.versions = versions;
      }
      history.set(key, versions);
      // Carry only absent terms on unambiguous matches. An explicit null,
      // changed field status or a cancellation supersedes the earlier term.
      if (prior?.size === 1 && group.size === 1) {
        const old = [...prior.values()][0].event;
        const r = [...group.values()][0], next = r.event;
        if (!cancelled(old) && !cancelled(next)) {
          const merged = {...next, fields:{...next.fields}, quotes:{...next.quotes},
            field_status:{...next.field_status}, carried:{}, changes:[]};
          for (const [k,v] of Object.entries(old.fields || {})) {
            const alias = {pay_date:"payment_date",payment_date:"pay_date",amount_per_share:"distribution_amount",distribution_amount:"amount_per_share"}[k];
            if (alias && Object.hasOwn(merged.fields, alias) && !Object.hasOwn(merged.fields, k)) {
              if (v != null && JSON.stringify(merged.fields[alias]) !== JSON.stringify(v)) merged.changes.push(alias);
              continue;
            }
            if (Object.hasOwn(merged.fields,k)) {
              if (v != null && JSON.stringify(merged.fields[k]) !== JSON.stringify(v))
                merged.changes.push(k);
              continue;
            }
            if (Object.hasOwn(merged.field_status,k) || ["status","event_status"].includes(k)) continue;
            merged.fields[k] = v;
            merged.field_status[k] = old.field_status?.[k];
            merged.quotes[k] = old.quotes?.[k];
            merged.carried[k] = old.carried?.[k] || [...prior.values()][0].day;
          }
          merged.changes = [...new Set([...(old.changes || []), ...merged.changes])];
          if (Object.keys(merged.carried).length) {
            const sources = [...(next.sources || []), ...(old.sources || [])];
            merged.sources = [...new Map(sources.map(s=>[JSON.stringify(s),s])).values()];
          }
          r.event = merged;
        }
      }
      ledger.set(key, group);
    }
  }
  function cancelled(event) {
    return [event.status, event.case_state, event.fields?.status, event.fields?.event_status]
      .some(s => /^(cancelled|canceled|withdrawn|rescinded|terminated)$/i.test(String(s).trim()));
  }
  const rows = [], records = [];
  let undated = 0;
  for (const group of ledger.values()) {
    for (const {event, day, versions} of group.values()) {
      const f = event.fields || {};
      if (cancelled(event)) continue;
      const dates = new Map();
      function visit(obj, inDates = false) {
        for (const [key, value] of Object.entries(obj)) {
          if (/^(announcement|announced|filing|publication|observed|as_of)/.test(key)) continue;
          if (value && typeof value === "object") {
            if (inDates || key === "event_dates") visit(value, true);
            continue;
          }
          if (!inDates && !/(^date$|_date$|_at$|^payable$)/.test(key)) continue;
          if (typeof value !== "string" || !/^\d{4}-\d\d-\d\d(?:$|T)/.test(value)) continue;
          const date = value.slice(0, 10);
          if (!Number.isFinite(Date.parse(date)) || new Date(date).toISOString().slice(0,10) !== date) continue;
          const field = key === "pay_date" ? "payment_date" : key;
          dates.set(field + date, {date, field});
        }
      }
      visit(f);
      if (typeof f.event_dates === "string") {
        for (const m of f.event_dates.matchAll(/([a-z_]+_date)\s*[=:]\s*(\d{4}-\d{2}-\d{2})/gi)) {
          visit({[m[1].toLowerCase()]:m[2]});
        }
      }
      const adjustment = f.ex_date || f.market_effective_date ||
        (event.action_type === "STOCK_SPLIT_REVERSE" ? f.effective_date : null);
      const scheduled = [...dates.values()].some(x => x.date >= asOf);
      records.push({event, day, versions, scheduled, adjustment: [...dates.values()].some(x => x.date === adjustment) ? adjustment : ""});
      if (!dates.size) undated++;
      for (const {date, field} of dates.values()) {
        if (date < asOf) continue;
        rows.push({date, field, day, event, days: (Date.parse(date) - Date.parse(asOf)) / 86400000});
      }
    }
  }
  rows.sort((a,b) => a.date.localeCompare(b.date) || a.event.ticker.localeCompare(b.event.ticker));
  return {rows, sessions, undated, records};
}
if (typeof module !== "undefined") module.exports = dailyCalendar;
