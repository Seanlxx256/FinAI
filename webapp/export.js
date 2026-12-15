/* Readable CSV export for the CA Evidence webapp.
 * Pure module (browser global `CAExport` + Node module.exports) so it can be
 * tested without a browser. Layout goals:
 *  - UTF-8 BOM + CRLF so Excel opens it cleanly (including non-ASCII notes)
 *  - one row per CA event, short scannable cells
 *  - per-channel evidence URLs instead of one giant URL blob
 *  - human-readable GT check ("all 3 fields match" or exact mismatches)
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.CAExport = factory();
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  const FIELD_ORDER = [
    ["announcement_date", "announcement", ["announcement_date"]],
    ["amount_per_share", "amount", ["amount_per_share", "distribution_amount", "amount"]],
    ["record_date", "record", ["record_date"]],
    ["payment_date", "pay", ["payment_date", "pay_date"]],
    ["new_per_old", "ratio", ["new_per_old"]],
    ["target", "target", ["target"]],
    ["cash_consideration", "cash", ["cash_consideration"]],
    ["completion_date", "completion", ["completion_date"]],
    ["parent_ticker", "parent", ["parent_ticker"]],
    ["child_ticker", "child", ["child_ticker"]],
    ["description", "description", ["description"]],
    ["effective_date", "effective", ["effective_date"]],
    ["legal_effective_date", "legal effective", ["legal_effective_date"]],
    ["market_effective_date", "market effective", ["market_effective_date"]],
    ["board_approval_date", "board approval", ["board_approval_date"]],
    ["ex_date", "ex-date", ["ex_date"]],
    ["amount_basis", "basis", ["amount_basis"]],
    ["pre_split_amount_per_share", "pre-split amount", ["pre_split_amount_per_share"]],
    ["installment_number", "installment", ["installment_number"]],
  ];
  const FIELD_LABELS = Object.fromEntries(FIELD_ORDER.map(([k, label]) => [k, label]));
  const TEXT_FIELDS = new Set(["target", "cash_consideration", "description"]);
  const CHANNELS = [
    ["SEC/T1", "SEC / T1 URL(s)"],
    ["Issuer IR/T3", "IR / T3 URL(s)"],
    ["Exchange/T2", "Exchange / T2 URL(s)"],
  ];
  const CHANNEL_HEADERS = Object.fromEntries(CHANNELS);

  function escCsv(v) {
    const s = String(v == null ? "" : v);
    return /[",\r\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }

  function norm(v) {
    return String(v == null ? "" : v).trim().replace(/\s+/g, " ").toLowerCase();
  }

  function sameValue(a, b) {
    if (a == null || a === "" || b == null || b === "") return false;
    if (norm(a) === norm(b)) return true;
    const num = /^[\s$]?[-+]?[\d,]+(?:\.\d+)?\s*$/;
    if (num.test(String(a)) && num.test(String(b))) {
      const na = parseFloat(String(a).replace(/[$,\s]/g, ""));
      const nb = parseFloat(String(b).replace(/[$,\s]/g, ""));
      return Number.isFinite(na) && Number.isFinite(nb) && na === nb;
    }
    return false;
  }

  function agentValue(agent, aliases) {
    if (!agent) return undefined;
    for (const key of aliases) {
      if (agent[key] !== undefined && agent[key] !== null && agent[key] !== "") return agent[key];
    }
    return undefined;
  }

  // Returns {text, allMatch, matched, total} for GT-vs-agent comparison.
  function fieldCheck(row) {
    const gt = row.gt || {};
    const agent = row.agent || {};
    const keys = [];
    for (const [key, , aliases] of FIELD_ORDER) {
      if (!(key in gt)) continue;
      // announcement_date is the task anchor in many runs; only compare it when
      // the extractor actually emitted it (avoids noisy "missing" on every row).
      if (key === "announcement_date" && agentValue(agent, aliases) === undefined) continue;
      keys.push([key, aliases]);
    }
    for (const key of Object.keys(gt).sort()) {
      if (!FIELD_LABELS[key] && !keys.some(([k]) => k === key)) keys.push([key, [key]]);
    }
    if (!keys.length) return { text: "—", allMatch: null, matched: 0, total: 0 };
    // Core fields the scorer required (row.missing) are real failures; other GT
    // terms (e.g. optional pre_split_amount_per_share / board_approval_date) are
    // reported as "not captured" without contradicting a PASS result.
    const coreMissing = new Set(row.missing || []);
    const scoredMatch = row.gt_match === true;
    const bad = [];
    const notes = [];
    let matched = 0;
    for (const [key, aliases] of keys) {
      const label = FIELD_LABELS[key] || key.replace(/_/g, " ");
      const av = agentValue(agent, aliases);
      const gv = gt[key];
      if (av === undefined) {
        if (coreMissing.has(key) || !scoredMatch) bad.push(label + "=missing ✗");
        else notes.push("GT not captured: " + label);
        continue;
      }
      // Descriptive values are often abbreviated in the extract ("$3.5 billion"
      // vs "Approximately $3.5 billion, net of cash acquired"); containment is
      // treated as agreement, matching how the non-dividend scorer accepts it.
      const na = norm(av), nv = norm(gv);
      if (sameValue(av, gv) || (TEXT_FIELDS.has(key) && na && nv && (na.includes(nv) || nv.includes(na)))) {
        matched += 1;
        continue;
      }
      if (scoredMatch) notes.push(label + "=" + av + " (GT " + gv + ")");
      else bad.push(label + "=" + av + " (GT " + gv + ") ✗");
    }
    const total = keys.length;
    if (bad.length) {
      const tail = notes.length ? "; notes: " + notes.join("; ") : "";
      return { text: matched + "/" + total + " ✓; " + bad.join("; ") + tail, allMatch: false, matched, total };
    }
    if (notes.length) {
      const uniq = [...new Set(notes)];
      return { text: matched + "/" + total + " matched ✓; " + uniq.join("; "), allMatch: true, matched, total };
    }
    return { text: "all " + total + " field" + (total === 1 ? "" : "s") + " match ✓", allMatch: true, matched, total };
  }

  function uniqueUrls(evidence, channel) {
    const out = [];
    for (const e of evidence || []) {
      if (e && e.url && (e.channel || "") === channel && !out.includes(e.url)) out.push(e.url);
    }
    return out;
  }

  function evidenceColumns(rows) {
    const extras = [];
    for (const r of rows) {
      for (const e of r.evidence || []) {
        const ch = e && e.channel;
        if (!ch || CHANNEL_HEADERS[ch] || extras.includes(ch)) continue;
        extras.push(ch);
      }
    }
    return CHANNELS.concat(extras.map((ch) => [ch, ch + " URL(s)"]));
  }

  function buildCsv(list, opts) {
    opts = opts || {};
    const notes = opts.notes || {};
    const L = opts.labels || {};
    const region = (r) => (L.region && L.region[r.region]) || r.region || "";
    const type = (r) => (L.type && L.type[r.ca_type]) || r.ca_type || "";
    const status = (r) => (L.status && L.status[r.status]) || r.status || "";
    const channels = evidenceColumns(list);
    const headers = [
      "Ticker", "Region", "CA Type", "Model", "Announcement Date", "Event Date", "Event Type",
      "Amount / Ratio", "Payment Date", "Status", "Confidence", "GT Result", "Field Check",
      "Missing Fields", ...channels.map(([, h]) => h), "Evidence Count", "Review Note",
    ];
    const lines = [headers.join(",")];
    for (const r of list) {
      const parts = r.confidence_parts || {};
      const conf = (parts.completeness != null || parts.authority != null || parts.verification != null)
        ? `${r.confidence}/5 (C${parts.completeness ?? "-"}/A${parts.authority ?? "-"}/V${parts.verification ?? "-"})`
        : String(r.confidence ?? "");
      const check = fieldCheck(r);
      const gtResult = r.gt_match === true ? "Match" : r.gt_match === false ? "Mismatch" : "No GT";
      const missing = (r.missing || []).map((f) => FIELD_LABELS[f] || String(f).replace(/_/g, " ")).join("; ") || "—";
      const ecols = channels.map(([ch]) => {
        const urls = uniqueUrls(r.evidence, ch);
        if (urls.length <= 4) return urls.join("\n");
        return urls.slice(0, 4).join("\n") + "\n(+" + (urls.length - 4) + " more)";
      });
      const allUrls = new Set();
      for (const e of r.evidence || []) if (e && e.url) allUrls.add(e.url);
      const review = notes[r.id] || r.note_default || "";
      lines.push([
        r.ticker, region(r), type(r), r.model || "",
        r.announcement_date || "", r.event_date || "", r.event_date_label || "",
        r.amount || "", r.payment_date || "", status(r), conf, gtResult, check.text,
        missing, ...ecols, allUrls.size, review,
      ].map(escCsv).join(","));
    }
    return "\ufeff" + lines.join("\r\n") + "\r\n";
  }

  return { buildCsv, fieldCheck, sameValue };
});
