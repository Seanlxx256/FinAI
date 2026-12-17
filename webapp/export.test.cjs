const assert = require("node:assert");
const { buildCsv, fieldCheck } = require("./export.js");

const labels = {
  region: { US: "United States", CA: "Canada" },
  type: { CASH_DIVIDEND: "Cash Dividend", STOCK_SPLIT: "Stock Split", MERGER: "Merger", SPIN_OFF: "Spin-off", OTHER_CORPORATE_ACTION: "Other CA" },
  status: { verified: "Verified", indicative: "Indicative", blocked: "Blocked" },
};
const rows = [
  {
    id: "div:AAPL:2026-11-02", ticker: "AAPL", region: "US", ca_type: "CASH_DIVIDEND", model: "gpt-6.1-sol",
    announcement_date: "2026-11-02", event_date: "2026-11-12", event_date_label: "Record date",
    amount: "0.27", payment_date: "2026-11-16", status: "verified", confidence: 5,
    confidence_parts: { completeness: 2, authority: 2, verification: 1 }, gt_match: true,
    ex_date: "2026-11-12", record_date: "2026-11-12", currency: "USD",
    gt: { announcement_date: "2026-11-02", amount_per_share: "0.27", record_date: "2026-11-12", payment_date: "2026-11-16", ex_date: "2026-11-12", currency: "USD" },
    agent: { announcement_date: "2026-11-02", amount_per_share: "0.27", record_date: "2026-11-12", payment_date: "2026-11-16", ex_date: "2026-11-12", currency: "USD" },
    missing: [],
    evidence: [
      { url: "https://www.sec.gov/a.htm", channel: "SEC/T1" },
      { url: "https://www.sec.gov/b.htm", channel: "SEC/T1" },
      { url: "https://investor.example.com/pr", channel: "Issuer IR/T3" },
      { url: "", channel: "Derived/T1 rule", field: "currency", value: "USD" },
    ],
    note_default: "",
  },
  {
    id: "div:ABBV:2026-09-10", ticker: "ABBV", region: "US", ca_type: "CASH_DIVIDEND", model: "gpt-6.1-sol",
    announcement_date: "2026-09-10", event_date: "2026-10-15", event_date_label: "Record date",
    amount: "1.82", payment_date: "2027-02-16", status: "verified", confidence: 5,
    confidence_parts: { completeness: 2, authority: 2, verification: 1 }, gt_match: false,
    gt: { announcement_date: "2026-09-10", amount_per_share: "1.73", record_date: "2026-10-15", payment_date: "2026-11-16" },
    agent: { amount_per_share: "1.82", record_date: "2027-01-15", payment_date: "2027-02-16" },
    missing: ["record_date", "payment_date"],
    evidence: [{ url: "https://www.sec.gov/c.htm", channel: "SEC/T1" }],
    note_default: "test note",
  },
];

const csv = buildCsv(rows, { labels, notes: {} });
assert.ok(csv.startsWith("\ufeffTicker,Region,CA Type,Model,"), "BOM + header");
assert.ok(csv.includes("\r\n"), "CRLF line endings");
const lines = csv.slice(1).trimEnd().split("\r\n");
assert.equal(lines.length, 3, "header + 2 rows");
const header = lines[0].split(",");
assert.ok(header.includes("Ex-date") && header.includes("Record Date") && header.includes("Currency"), "core6 columns exported");
assert.ok(header.includes("Field Check") && header.includes("SEC / T1 URL(s)") && header.includes("IR / T3 URL(s)"));
assert.ok(header.includes("Derived/T1 rule URL(s)"), "derived currency/ex-date rule column exported");
assert.ok(header.includes("Evidence Count") && header.includes("Review Note"));
const row1 = lines[1];
assert.ok(row1.includes("all 6 fields match ✓"), "readable GT match summary: " + row1);
assert.ok(row1.includes("https://www.sec.gov/a.htm\nhttps://www.sec.gov/b.htm"), "multi URL per channel newline");
assert.ok(row1.includes('"Verified"') || row1.includes("Verified"));
const row2 = lines[2];
assert.ok(row2.includes("0/3 ✓; amount=1.82 (GT 1.73) ✗"), "mismatch shown with GT: " + row2);
assert.ok(row2.includes("test note"), "note_default fallback");
assert.equal(fieldCheck(rows[0]).allMatch, true);
assert.ok(fieldCheck(rows[0]).text.includes("all 6 fields match"), fieldCheck(rows[0]).text);
assert.equal(fieldCheck(rows[1]).allMatch, false);
// every row has the same number of fields (accounting for quoted newlines handled by simple check on row1 only)
console.log("export tests OK | lines:", lines.length, "| header cols:", header.length);

// ---- HTML email body + XLSX workbook ----
const { buildEmailHtml, buildXlsx, bytesToBase64 } = require("./export.js");
const html = buildEmailHtml(rows, {
  message: "Hello <team> & friends", labels, notes: {}, scopeLabel: "filtered view",
  attachments: ["ca-evidence.csv", "ca-evidence.xlsx"],
});
assert.ok(html.startsWith("<!DOCTYPE html>"));
assert.ok(html.includes("<table") && html.includes("<th>Field Check</th>") && html.includes("<th>Evidence</th>"));
assert.ok(html.includes("Hello &lt;team&gt; &amp; friends"), "message HTML-escaped");
assert.ok(html.includes("ca-evidence.xlsx") && html.includes("https://www.sec.gov/a.htm"));
assert.ok(html.includes("all 6 fields match ✓") && html.includes("amount=1.82 (GT 1.73) ✗"));
const xbytes = buildXlsx(rows, { labels, notes: {} });
assert.equal(String.fromCharCode(xbytes[0], xbytes[1]), "PK", "xlsx is a zip");
const b64 = bytesToBase64(xbytes);
assert.ok(b64.length > 100 && Buffer.from(b64, "base64").equals(Buffer.from(xbytes)));
const txt = Buffer.from(xbytes).toString("latin1");
assert.ok(txt.includes("xl/worksheets/sheet1.xml") && txt.includes("xl/styles.xml"));
console.log("email html + xlsx tests OK | html:", html.length, "| xlsx:", xbytes.length);
