"""Render a JavaScript-built page in a real browser and return its DOM.

Static fetch + parse cannot read a client-side dividend table: the served HTML
is an empty shell and the rows arrive from a later API call. A headless Chrome
with a virtual time budget runs the page long enough for that table to appear,
which turns "no dividend text" into a readable document.

No third-party browser automation dependency is required: the installed Chrome
binary is driven directly. When no browser is present the call reports
``unavailable`` instead of pretending it rendered.

    python3 -m d2d.content.render --url https://example.com/dividends
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
    shutil.which("chrome") or "",
)
DEFAULT_VIRTUAL_TIME_MS = 8000


def chrome_path() -> str | None:
    override = os.environ.get("CA_EVIDENCE_CHROME")
    if override and Path(override).exists():
        return override
    for candidate in _CANDIDATES:
        if candidate and Path(candidate).exists():
            return candidate
    return None


def render_html(url: str, *, timeout: float = 40.0,
                virtual_time_ms: int = DEFAULT_VIRTUAL_TIME_MS) -> tuple[str, str]:
    """Return (dom, note). dom is empty when no browser is available or on error."""
    chrome = chrome_path()
    if chrome is None:
        return "", "unavailable: no chrome binary"
    with tempfile.TemporaryDirectory(prefix="ca-render-") as profile:
        command = [
            chrome, "--headless=new", "--disable-gpu", "--no-sandbox",
            "--hide-scrollbars", "--disable-extensions",
            "--disable-background-networking",
            # A plain headless run advertises navigator.webdriver=true and a
            # bare Chrome UA; both are the first thing a WAF checks.
            "--disable-blink-features=AutomationControlled",
            "--user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            f"--user-data-dir={profile}",
            f"--virtual-time-budget={virtual_time_ms}",
            "--dump-dom", url,
        ]
        try:
            result = subprocess.run(command, capture_output=True, text=True,
                                    timeout=timeout)
        except (subprocess.TimeoutExpired, OSError) as exc:
            return "", f"error: {type(exc).__name__}"
    body = result.stdout or ""
    if len(body) < 500:
        return "", "empty: rendered DOM was too small"
    return body, f"rendered {len(body)} bytes via headless chrome"


def main():
    import argparse
    import sys
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--virtual-time-ms", type=int, default=DEFAULT_VIRTUAL_TIME_MS)
    args = parser.parse_args()
    dom, note = render_html(args.url, virtual_time_ms=args.virtual_time_ms)
    print(note, file=sys.stderr)
    if dom:
        sys.stdout.write(dom)


if __name__ == "__main__":
    main()
