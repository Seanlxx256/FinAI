"""Local Daily Watch UI. Only explicit, same-origin POSTs start a full session."""
import argparse
import os
import subprocess
import sys
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from mimetypes import guess_type
from pathlib import Path
from urllib.parse import urlsplit

from run_ca_daily_batch import ROOT, DEFAULT_POOL, latest_us_session


class DailyHandler(BaseHTTPRequestHandler):
    def reply(self, status, data, mime="text/plain"):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        name = urlsplit(self.path).path.removeprefix("/") or "daily.html"
        if name == "favicon.ico":
            return self.reply(204, b"")
        if name == "api/email/config":
            return self.reply(501, b"Email is disabled on the query server.")
        if name not in {"daily.html", "daily.js", "daily_calendar.js", "daily_data.js", "styles.css",
                        "index.html", "export.js", "app.js", "data.js", "data.json"}:
            return self.send_error(404)
        path = ROOT / "webapp" / name
        if not path.is_file():
            return self.send_error(404)
        data = path.read_bytes()
        if name in ("daily.html", "index.html"):
            data = data.replace(b"<head>", b'<head><meta name="daily-local" content="1">', 1)
        self.reply(200, data, guess_type(name)[0] or "application/octet-stream")

    def do_POST(self):
        host = f"127.0.0.1:{self.server.server_port}"
        if (self.path != "/collect" or self.headers.get("Host") != host
                or self.headers.get("Origin") != "http://" + host
                or self.headers.get("X-Daily-Request") != "1"):
            return self.send_error(403)
        try:
            if self.headers.get("Content-Length") != "10":
                raise ValueError
            day = self.rfile.read(10).decode("ascii")
            parsed = date.fromisoformat(day)
            if parsed.isoformat() != day or parsed > latest_us_session():
                raise ValueError
        except ValueError:
            return self.reply(400, b"Choose a date through the latest completed US session.")
        ticker = self.headers.get("X-Daily-Ticker", "").upper()
        if ticker and ticker not in DEFAULT_POOL.read_text(encoding="utf-8").split():
            return self.reply(400, b"Ticker is outside the watchlist.")
        env = self.server.model_env
        if not env.is_file() and not all(os.getenv("CA_EVIDENCE_MODEL_" + k) for k in ("ID","ENDPOINT","API_KEY")):
            return self.reply(400, b"Configure model credentials or start the server with --model-env PATH.")
        extra = []
        if ticker:
            run_root = ROOT / "runs" / "ca-daily" / "queries" / ticker
            extra = ["--tickers", ticker, "--run-root", str(run_root), "--no-webapp"]
        result = subprocess.run([sys.executable, str(ROOT / "tools/run_ca_daily_batch.py"),
                                 "--as-of", day, "--model-env", str(env), "--force", *extra], cwd=ROOT)
        if result.returncode:
            return self.reply(409, b"Collection busy, incomplete or failed. Check the local console and run logs.")
        if ticker:
            preview = run_root / "runs" / day / "preview.json"
            return self.reply(200, preview.read_bytes(), "application/json")
        self.reply(200, b"OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--model-env", type=Path, default=ROOT / ".env.ca-evidence")
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), DailyHandler) as server:
        server.model_env = args.model_env.resolve()
        print(f"http://127.0.0.1:{server.server_port}/daily.html", flush=True)
        server.serve_forever()
