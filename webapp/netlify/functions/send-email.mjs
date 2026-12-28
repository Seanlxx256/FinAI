// Netlify function: POST /api/email -> Resend API
// Env: RESEND_API_KEY, RESEND_FROM (e.g. "FinAI CA Evidence <alerts@yourdomain.com>")
export default async (req) => {
  if (req.method !== "POST") return json(405, { error: "method not allowed" });
  const key = process.env.RESEND_API_KEY;
  if (!key) return json(501, { error: "RESEND_API_KEY not configured" });
  let body;
  try { body = await req.json(); } catch { return json(400, { error: "invalid json" }); }
  const to = (body.to || []).filter((x) => /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(x));
  if (!to.length || to.length > 20) return json(400, { error: "invalid recipients" });
  const csv = String(body.csv || "");
  if (!csv || csv.length > 6_000_000) return json(400, { error: "missing csv" });
  const filename = String(body.filename || "ca-evidence.csv").replace(/[^A-Za-z0-9._-]/g, "_");
  const attachments = [{ filename, content: Buffer.from(csv).toString("base64") }];
  let xlsxName = "";
  if (body.xlsx_base64) {
    xlsxName = String(body.xlsx_filename || "ca-evidence.xlsx").replace(/[^A-Za-z0-9._-]/g, "_");
    attachments.push({ filename: xlsxName, content: String(body.xlsx_base64) });
  }
  const payload = {
    from: process.env.RESEND_FROM || "FinAI CA Evidence <onboarding@resend.dev>",
    to,
    subject: String(body.subject || "CA Evidence export").slice(0, 200),
    text: String(body.message || "") + `\n\nRows: ${body.rows || ""}\nAttached: ${filename}` + (xlsxName ? `, ${xlsxName}` : "") + "\n",
    ...(body.html ? { html: String(body.html) } : {}),
    attachments,
  };
  const res = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const out = await res.json().catch(() => ({}));
  if (!res.ok) return json(502, { error: out.message || "resend error" });
  return json(200, { mode: "smtp", to, filename, attachments: [filename, ...(xlsxName ? [xlsxName] : [])], provider: "resend" });
};
function json(code, payload) {
  return new Response(JSON.stringify(payload), { status: code, headers: { "Content-Type": "application/json" } });
}
