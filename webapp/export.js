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
    ["currency", "currency", ["currency"]],
    ["record_date", "record", ["record_date"]],
    ["payment_date", "pay", ["payment_date", "pay_date"]],
    ["ex_date", "ex-date", ["ex_date"]],
    ["issuer_identity", "issuer", ["issuer_identity"]],
    ["split_ratio", "split ratio", ["split_ratio", "new_per_old"]],
    ["split_direction", "direction", ["split_direction", "direction"]],
    ["new_per_old", "ratio", ["new_per_old"]],
    ["target_identity", "target", ["target_identity", "target"]],
    ["acquirer_identity", "acquirer", ["acquirer_identity"]],
    ["target", "target", ["target"]],
    ["cash_term", "cash term", ["cash_term", "cash_consideration"]],
    ["cash_ccy", "cash ccy", ["cash_ccy"]],
    ["stock_term", "stock term", ["stock_term"]],
    ["option_election", "option election", ["option_election"]],
    ["receiving_security", "receiving security", ["receiving_security"]],
    ["receiving_currency", "receiving ccy", ["receiving_currency"]],
    ["event_dates", "event dates", ["event_dates"]],
    ["cash_consideration", "cash", ["cash_consideration"]],
    ["completion_date", "completion", ["completion_date"]],
    ["parent_identity", "parent", ["parent_identity", "parent_ticker"]],
    ["parent_ticker", "parent", ["parent_ticker"]],
    ["child_ticker", "child", ["child_ticker"]],
    ["stock_rate", "spin-off ratio", ["stock_rate"]],
    ["child_ccy", "child ccy", ["child_ccy"]],
    ["child_issuance", "child issuance", ["child_issuance"]],
    ["buyback_price", "buyback price", ["buyback_price"]],
    ["buyback_ratio", "buyback ratio", ["buyback_ratio"]],
    ["event_date", "event date", ["event_date"]],
    ["subscription_price", "sub price", ["subscription_price"]],
    ["subscription_ratio", "sub ratio", ["subscription_ratio"]],
    ["official_capital_return_classification", "ROC class", ["official_capital_return_classification"]],
    ["description", "description", ["description"]],
    ["effective_date", "effective", ["effective_date"]],
    ["legal_effective_date", "legal effective", ["legal_effective_date"]],
    ["market_effective_date", "market effective", ["market_effective_date"]],
    ["board_approval_date", "board approval", ["board_approval_date"]],
    ["amount_basis", "basis", ["amount_basis"]],
    ["pre_split_amount_per_share", "pre-split amount", ["pre_split_amount_per_share"]],
    ["installment_number", "installment", ["installment_number"]],
  ];
  const FIELD_LABELS = Object.fromEntries(FIELD_ORDER.map(([k, label]) => [k, label]));
  const TEXT_FIELDS = new Set(["target", "target_identity", "acquirer_identity", "issuer_identity", "parent_identity", "cash_consideration", "cash_term", "stock_term", "receiving_security", "description", "official_capital_return_classification"]);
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
      "Ticker", "Region", "CA Type", "Model", "Announcement Date", "Ex-date", "Record Date", "Event Date", "Event Type",
      "Amount / Ratio", "Currency", "Payment Date", "Status", "Confidence", "GT Result", "Field Check",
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
        r.announcement_date || "", r.ex_date || "", r.record_date || "", r.event_date || "", r.event_date_label || "",
        r.amount || "", r.currency || "", r.payment_date || "", status(r), conf, gtResult, check.text,
        missing, ...ecols, allUrls.size, review,
      ].map(escCsv).join(","));
    }
    return "\ufeff" + lines.join("\r\n") + "\r\n";
  }


  /* ---------- HTML email body ---------- */
  function escHtml(v) {
    return String(v == null ? "" : v).replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function safeUrl(u) {
    const s = String(u || "");
    return /^https?:\/\//i.test(s) ? s : "#";
  }
  function evidenceLinks(row) {
    const parts = [];
    const seen = new Set();
    const short = { "SEC/T1": "SEC", "Issuer IR/T3": "IR", "Exchange/T2": "EX" };
    for (const e of row.evidence || []) {
      const ch = e && e.channel;
      if (!ch || !e.url || seen.has(ch)) continue;
      seen.add(ch);
      const n = (row.evidence || []).filter((x) => x && x.channel === ch && x.url).length;
      const label = (short[ch] || ch) + (n > 1 ? "×" + n : "");
      parts.push('<a href="' + escHtml(safeUrl(e.url)) + '" style="color:#b00020;text-decoration:none">' + escHtml(label) + "</a>");
    }
    return parts.join(" · ") || "—";
  }
  function buildEmailHtml(rows, opts) {
    opts = opts || {};
    const notes = opts.notes || {};
    const L = opts.labels || {};
    const label = (map, v, fallback) => (map && map[v]) || (fallback || v) || "";
    const hasNote = rows.some((r) => notes[r.id] || r.note_default);
    const cols = ["Ticker", "Region", "CA Type", "Ann Date", "Ex-date", "Record", "Pay", "Event", "Amount / Ratio", "Currency", "Status", "GT", "Field Check", "Evidence", "Model"];
    if (hasNote) cols.push("Note");
    let html = '<!DOCTYPE html><html><head><meta charset="utf-8"><style>'
      + "body{margin:0;padding:16px;background:#f4f4f4;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif;color:#111}"
      + ".card{max-width:1180px;margin:0 auto;background:#fff;padding:18px 20px;border-top:4px solid #e60000}"
      + ".msg{font-size:13px;line-height:1.55;white-space:pre-wrap;margin-bottom:10px}"
      + ".meta{font-size:12px;color:#555;margin:8px 0 12px}"
      + "table{width:100%;border-collapse:collapse}"
      + "th{background:#e60000;color:#fff;font-size:10px;font-weight:600;text-align:left;padding:6px;border-bottom:2px solid #b00000;vertical-align:bottom}"
      + "td{font-size:11px;line-height:1.35;padding:5px 6px;border-bottom:1px solid #e8e8e8;vertical-align:top}"
      + "tr.alt td{background:#fafafa}.nowrap{white-space:nowrap}.muted{color:#666;font-size:9.5px}"
      + ".match{color:#0a7a33;font-weight:600}.mismatch{color:#b00020;font-weight:600}.nogt{color:#666;font-weight:600}"
      + ".verified{color:#0a7a33;font-weight:600}.blocked{color:#b00020;font-weight:600}.indicative{color:#a05a00;font-weight:600}"
      + "a{color:#b00020;text-decoration:none}.note{max-width:170px;color:#444}.foot{font-size:10.5px;color:#888;margin-top:6px}"
      + "</style></head><body><div class=\"card\">";
    if (opts.message) html += '<div class="msg">' + escHtml(opts.message) + "</div>";
    html += '<div class="meta"><b>' + rows.length + "</b> corporate-action rows · " + escHtml(opts.scopeLabel || "filtered view")
      + " · generated " + escHtml(opts.generatedAt || new Date().toISOString().slice(0, 16).replace("T", " ") + " UTC")
      + " · full evidence quotes in the webapp detail view</div>";
    html += '<table role="presentation" cellpadding="0" cellspacing="0"><thead><tr>' + cols.map((c) => "<th>" + escHtml(c) + "</th>").join("") + "</tr></thead><tbody>";
    rows.forEach((r, idx) => {
      const parts = r.confidence_parts || {};
      const conf = r.confidence != null ? (r.confidence + "/5" + (parts.completeness != null ? " (C" + parts.completeness + "/A" + parts.authority + "/V" + parts.verification + ")" : "")) : "";
      const gt = r.gt_match === true ? ["Match", "match"] : r.gt_match === false ? ["Mismatch", "mismatch"] : ["No GT", "nogt"];
      const stCls = r.status === "verified" ? "verified" : r.status === "blocked" ? "blocked" : "indicative";
      const note = notes[r.id] || r.note_default || "";
      html += '<tr' + (idx % 2 ? ' class="alt"' : "") + ">"
        + '<td class="nowrap"><b>' + escHtml(r.ticker) + "</b></td>"
        + '<td class="nowrap">' + escHtml(label(L.region, r.region, r.region)) + "</td>"
        + '<td class="nowrap">' + escHtml(label(L.type, r.ca_type, r.ca_type)) + "</td>"
        + '<td class="nowrap">' + escHtml(r.announcement_date || "") + "</td>"
        + '<td class="nowrap">' + escHtml(r.ex_date || "—") + "</td>"
        + '<td class="nowrap">' + escHtml(r.record_date || "—") + "</td>"
        + '<td class="nowrap">' + escHtml(r.payment_date || "—") + "</td>"
        + '<td class="nowrap">' + escHtml(r.event_date || "") + (r.event_date_label ? '<div class="muted">' + escHtml(r.event_date_label) + "</div>" : "") + "</td>"
        + "<td><b>" + escHtml(r.amount || "—") + "</b></td>"
        + '<td class="nowrap">' + escHtml(r.currency || "—") + "</td>"
        + '<td class="nowrap"><span class="' + stCls + '">' + escHtml(label(L.status, r.status, r.status)) + "</span>" + (conf ? '<div class="muted">conf ' + escHtml(conf) + "</div>" : "") + "</td>"
        + '<td class="nowrap"><span class="' + gt[1] + '">' + gt[0] + "</span></td>"
        + "<td>" + escHtml(fieldCheck(r).text) + "</td>"
        + '<td class="nowrap">' + evidenceLinks(r) + "</td>"
        + '<td class="nowrap">' + escHtml(r.model || "") + "</td>"
        + (hasNote ? '<td class="note">' + (escHtml(note) || "—") + "</td>" : "")
        + "</tr>";
    });
    html += "</tbody></table>";
    const atts = opts.attachments || [];
    if (atts.length) html += '<div class="meta" style="margin-top:12px;font-size:11px">Attached: ' + atts.map((a) => "<b>" + escHtml(a) + "</b>").join(" · ") + "</div>";
    html += '<div class="foot">Generated by FinAI CA Evidence · first-party sources only (SEC/T1, Issuer IR/T3, Exchange/T2) · HTML table in this message; attached Excel workbook has fixed column widths, wrapped text, frozen header and filters.</div>';
    html += "</div></body></html>";
    return html;
  }

  /* ---------- XLSX (formatted Excel workbook, no external library) ---------- */
  const CRC_TABLE = (() => {
    const t = new Uint32Array(256);
    for (let n = 0; n < 256; n++) {
      let c = n;
      for (let k = 0; k < 8; k++) c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
      t[n] = c >>> 0;
    }
    return t;
  })();
  function crc32(bytes) {
    let c = 0xffffffff;
    for (let i = 0; i < bytes.length; i++) c = CRC_TABLE[(c ^ bytes[i]) & 0xff] ^ (c >>> 8);
    return (c ^ 0xffffffff) >>> 0;
  }
  function zipStore(entries) {
    const enc = new TextEncoder();
    const chunks = [];
    const central = [];
    let offset = 0;
    const now = new Date();
    const dosTime = ((now.getHours() << 11) | (now.getMinutes() << 5) | (now.getSeconds() >> 1)) & 0xffff;
    const dosDate = (((now.getFullYear() - 1980) << 9) | ((now.getMonth() + 1) << 5) | now.getDate()) & 0xffff;
    for (const { name, data } of entries) {
      const nameB = enc.encode(name);
      const bytes = data instanceof Uint8Array ? data : enc.encode(String(data));
      const crc = crc32(bytes);
      const local = new Uint8Array(30 + nameB.length);
      const lv = new DataView(local.buffer);
      lv.setUint32(0, 0x04034b50, true); lv.setUint16(4, 20, true); lv.setUint16(6, 0x0800, true);
      lv.setUint16(8, 0, true); lv.setUint16(10, dosTime, true); lv.setUint16(12, dosDate, true);
      lv.setUint32(14, crc, true); lv.setUint32(18, bytes.length, true); lv.setUint32(22, bytes.length, true);
      lv.setUint16(26, nameB.length, true); lv.setUint16(28, 0, true);
      local.set(nameB, 30);
      chunks.push(local, bytes);
      const cd = new Uint8Array(46 + nameB.length);
      const cv = new DataView(cd.buffer);
      cv.setUint32(0, 0x02014b50, true); cv.setUint16(4, 20, true); cv.setUint16(6, 20, true);
      cv.setUint16(8, 0x0800, true); cv.setUint16(10, 0, true); cv.setUint16(12, dosTime, true); cv.setUint16(14, dosDate, true);
      cv.setUint32(16, crc, true); cv.setUint32(20, bytes.length, true); cv.setUint32(24, bytes.length, true);
      cv.setUint16(28, nameB.length, true); cv.setUint16(30, 0, true); cv.setUint16(32, 0, true);
      cv.setUint16(34, 0, true); cv.setUint16(36, 0, true); cv.setUint32(38, 0, true); cv.setUint32(42, offset, true);
      cd.set(nameB, 46);
      central.push(cd);
      offset += local.length + bytes.length;
    }
    const cdSize = central.reduce((a, b) => a + b.length, 0);
    const eocd = new Uint8Array(22);
    const ev = new DataView(eocd.buffer);
    ev.setUint32(0, 0x06054b50, true); ev.setUint16(4, 0, true); ev.setUint16(6, 0, true);
    ev.setUint16(8, entries.length, true); ev.setUint16(10, entries.length, true);
    ev.setUint32(12, cdSize, true); ev.setUint32(16, offset, true); ev.setUint16(20, 0, true);
    const total = offset + cdSize + 22;
    const out = new Uint8Array(total);
    let pos = 0;
    for (const c of chunks) { out.set(c, pos); pos += c.length; }
    for (const c of central) { out.set(c, pos); pos += c.length; }
    out.set(eocd, pos);
    return out;
  }
  function xmlEsc(v) {
    return String(v == null ? "" : v).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, " ");
  }
  function colName(i) {
    let s = "";
    i += 1;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  }
  function xlsxMatrix(rows, opts) {
    opts = opts || {};
    const notes = opts.notes || {};
    const L = opts.labels || {};
    const label = (map, v, fallback) => (map && map[v]) || (fallback || v) || "";
    const headers = ["Ticker", "Region", "CA Type", "Model", "Announcement Date", "Ex-date", "Record Date", "Event Date", "Event Type",
      "Amount / Ratio", "Currency", "Payment Date", "Status", "Confidence", "GT Result", "Field Check", "Missing Fields",
      "SEC / T1 URL(s)", "IR / T3 URL(s)", "Exchange / T2 URL(s)", "Evidence Count", "Review Note"];
    const matrix = [headers];
    for (const r of rows) {
      const parts = r.confidence_parts || {};
      const conf = (parts.completeness != null || parts.authority != null || parts.verification != null)
        ? `${r.confidence}/5 (C${parts.completeness ?? "-"}/A${parts.authority ?? "-"}/V${parts.verification ?? "-"})`
        : String(r.confidence ?? "");
      const missing = (r.missing || []).map((f) => FIELD_LABELS[f] || String(f).replace(/_/g, " ")).join("; ") || "—";
      const urlCell = (ch) => {
        const urls = uniqueUrls(r.evidence, ch);
        return urls.length <= 4 ? urls.join("\n") : urls.slice(0, 4).join("\n") + "\n(+" + (urls.length - 4) + " more)";
      };
      const allUrls = new Set();
      for (const e of r.evidence || []) if (e && e.url) allUrls.add(e.url);
      matrix.push([
        r.ticker, label(L.region, r.region, r.region), label(L.type, r.ca_type, r.ca_type), r.model || "",
        r.announcement_date || "", r.ex_date || "", r.record_date || "", r.event_date || "", r.event_date_label || "", r.amount || "",
        r.currency || "", r.payment_date || "", label(L.status, r.status, r.status), conf,
        r.gt_match === true ? "Match" : r.gt_match === false ? "Mismatch" : "No GT",
        fieldCheck(r).text, missing, urlCell("SEC/T1"), urlCell("Issuer IR/T3"), urlCell("Exchange/T2"),
        String(allUrls.size), notes[r.id] || r.note_default || "",
      ]);
    }
    return matrix;
  }
  const XLSX_WIDTHS = [9, 13, 15, 17, 13, 11, 11, 12, 14, 12, 10, 12, 11, 16, 10, 52, 15, 52, 42, 36, 8, 32];
  function buildXlsx(rows, opts) {
    const matrix = xlsxMatrix(rows, opts);
    const ncol = matrix[0].length;
    const cols = XLSX_WIDTHS.slice(0, ncol).map((w, i) => `<col min="${i + 1}" max="${i + 1}" width="${w}" customWidth="1"/>`).join("");
    const sheetRows = matrix.map((row, ri) => {
      const cells = row.map((v, ci) => {
        if (v === "" || v == null) return "";
        const ref = colName(ci) + (ri + 1);
        return `<c r="${ref}" t="inlineStr" s="${ri === 0 ? 1 : 0}"><is><t xml:space="preserve">${xmlEsc(v)}</t></is></c>`;
      }).join("");
      return `<row r="${ri + 1}"${ri === 0 ? ' ht="24" customHeight="1"' : ""}>${cells}</row>`;
    }).join("");
    const lastCol = colName(ncol - 1);
    const dim = `A1:${lastCol}${matrix.length}`;
    const sheet = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
      + '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
      + `<dimension ref="${dim}"/>`
      + '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
      + '<sheetFormatPr defaultRowHeight="15"/>'
      + `<cols>${cols}</cols>`
      + `<sheetData>${sheetRows}</sheetData>`
      + `<autoFilter ref="${dim}"/>`
      + "</worksheet>";
    const contentTypes = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
      + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
      + '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
      + '<Default Extension="xml" ContentType="application/xml"/>'
      + '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
      + '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
      + '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
      + "</Types>";
    const rels = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
      + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
      + '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
      + "</Relationships>";
    const workbook = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
      + '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
      + '<sheets><sheet name="CA Evidence" sheetId="1" r:id="rId1"/></sheets></workbook>';
    const wbRels = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
      + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
      + '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
      + '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
      + "</Relationships>";
    const styles = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
      + '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
      + '<fonts count="2"><font><sz val="10"/><name val="Calibri"/></font><font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>'
      + '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
      + '<fill><patternFill patternType="solid"><fgColor rgb="FFE60000"/><bgColor indexed="64"/></patternFill></fill></fills>'
      + '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
      + '<border><left style="thin"><color rgb="FFE5E5E5"/></left><right style="thin"><color rgb="FFE5E5E5"/></right><top style="thin"><color rgb="FFE5E5E5"/></top><bottom style="thin"><color rgb="FFE5E5E5"/></bottom><diagonal/></border></borders>'
      + '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
      + '<cellXfs count="2">'
      + '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>'
      + '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>'
      + '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>';
    const enc = new TextEncoder();
    return zipStore([
      { name: "[Content_Types].xml", data: enc.encode(contentTypes) },
      { name: "_rels/.rels", data: enc.encode(rels) },
      { name: "xl/workbook.xml", data: enc.encode(workbook) },
      { name: "xl/_rels/workbook.xml.rels", data: enc.encode(wbRels) },
      { name: "xl/styles.xml", data: enc.encode(styles) },
      { name: "xl/worksheets/sheet1.xml", data: enc.encode(sheet) },
    ]);
  }
  function bytesToBase64(bytes) {
    let bin = "";
    for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    return btoa(bin);
  }

  return { buildCsv, buildEmailHtml, buildXlsx, bytesToBase64, fieldCheck, sameValue };
});
