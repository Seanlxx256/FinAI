#!/usr/bin/env python3
"""Static server for the CA evidence webapp + optional email endpoint.

Send email: set SMTP env vars before starting the server
  CA_WEBAPP_SMTP_HOST, CA_WEBAPP_SMTP_PORT (default 587), CA_WEBAPP_SMTP_USER,
  CA_WEBAPP_SMTP_PASSWORD, CA_WEBAPP_SMTP_FROM, CA_WEBAPP_SMTP_SSL=1 (port 465)
Without SMTP config the endpoint writes a ready-to-send .eml file (with the CSV
attachment) under webapp/outbox/ and returns a download link.
"""
from __future__ import annotations

import json
import os
import re
import smtplib
import ssl
import time
import uuid
from email.message import EmailMessage
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTBOX = ROOT / "outbox"
OUTBOX.mkdir(exist_ok=True)
HOST, PORT = "127.0.0.1", int(os.environ.get("CA_WEBAPP_PORT", "8899"))
SMTP_HOST = os.environ.get("CA_WEBAPP_SMTP_HOST", "").strip()
SMTP_PORT = int(os.environ.get("CA_WEBAPP_SMTP_PORT", "587"))
SMTP_USER = os.environ.get("CA_WEBAPP_SMTP_USER", "").strip()
SMTP_PASSWORD = os.environ.get("CA_WEBAPP_SMTP_PASSWORD", "")
SMTP_FROM = (os.environ.get("CA_WEBAPP_SMTP_FROM") or SMTP_USER or "no-reply@localhost").strip()
SMTP_SSL = os.environ.get("CA_WEBAPP_SMTP_SSL", "") in {"1", "true", "yes"}
SMTP_TLS = os.environ.get("CA_WEBAPP_SMTP_TLS", "starttls").strip().lower()
EMAIL_RX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def smtp_ready() -> bool:
    return bool(SMTP_HOST and SMTP_FROM)


def send_via_smtp(message: EmailMessage) -> None:
    context = ssl.create_default_context()
    if SMTP_SSL:
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=30, context=context) as client:
            if SMTP_USER:
                client.login(SMTP_USER, SMTP_PASSWORD)
            client.send_message(message)
    else:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30) as client:
            if SMTP_TLS != "none":
                client.starttls(context=context)
            if SMTP_USER:
                client.login(SMTP_USER, SMTP_PASSWORD)
            client.send_message(message)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    def _json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/email/config":
            return self._json(200, {"smtp_configured": smtp_ready(), "from": SMTP_FROM if smtp_ready() else "",
                                    "fallback": "eml"})
        if self.path == "/api/health":
            return self._json(200, {"ok": True})
        return super().do_GET()

    def do_POST(self):
        if self.path != "/api/email":
            return self._json(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= 8_000_000:
                return self._json(413, {"error": "payload too large"})
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            to = [str(x).strip() for x in (data.get("to") or []) if str(x).strip()]
            if not to or len(to) > 20 or not all(EMAIL_RX.match(x) for x in to):
                return self._json(400, {"error": "invalid recipients"})
            csv_text = str(data.get("csv") or "")
            if not csv_text or len(csv_text) > 6_000_000:
                return self._json(400, {"error": "missing csv"})
            filename = str(data.get("filename") or "ca-evidence.csv")
            filename = re.sub(r"[^A-Za-z0-9._-]", "_", filename)[:80] or "ca-evidence.csv"
            message = EmailMessage()
            message["Subject"] = str(data.get("subject") or "CA Evidence export")[:200]
            message["From"] = SMTP_FROM
            message["To"] = ", ".join(to)
            message.set_content(str(data.get("message") or "") + f"\n\nRows: {data.get('rows', '')}\nFile: {filename}\n")
            message.add_attachment(csv_text.encode("utf-8"), maintype="text", subtype="csv", filename=filename)
            if smtp_ready():
                try:
                    send_via_smtp(message)
                except Exception as exc:
                    return self._json(502, {"error": f"smtp send failed: {exc.__class__.__name__}: {exc}"})
                return self._json(200, {"mode": "smtp", "to": to, "filename": filename})
            OUTBOX.mkdir(exist_ok=True)
            name = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}.eml"
            (OUTBOX / name).write_bytes(message.as_bytes())
            return self._json(200, {"mode": "eml", "filename": name, "download": f"/outbox/{name}"})
        except Exception as exc:
            return self._json(500, {"error": f"{exc.__class__.__name__}: {exc}"})


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"CA evidence webapp on http://{HOST}:{PORT}/  (smtp_configured={smtp_ready()})", flush=True)
    server.serve_forever()
