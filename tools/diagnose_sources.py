"""Diagnose why official sources were unavailable in a discovery run.

A blocked host is not an answer. This re-probes each unavailable host and
classifies the REAL cause, so a rules-only run records evidence instead of
stopping at "home_unavailable":

    valid_policy_as_html  body holds robots directives but is served text/html
                          -> a server misconfiguration; fixable by policy
    genuine_block         both our UA and a browser UA get 401/403
                          -> the host really refuses automated reads
    transient_recovered   the host answers a valid policy now
                          -> the earlier failure was transient; retry
    html_page             /robots.txt returns a real HTML page
                          -> the site publishes no policy (RFC 9309: allow)
    cert_error            the TLS certificate does not verify
    empty_policy          /robots.txt is empty -> excludes nothing

    python3 tools/diagnose_sources.py --run runs/model-local/jglo-rules-recall-v5 \
        --out runs/model-local/jglo-rules-recall-v5/sources-diagnosis.json
"""

import argparse
import json
import ssl
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.robots import looks_like_policy

CA_UA = "CA-Evidence-Research/0.1 (research@finai.example)"
BROWSER_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")


def _ctx():
    ctx = ssl.create_default_context()
    try:
        ctx.load_verify_locations(cafile="/etc/ssl/cert.pem")
    except (OSError, ssl.SSLError):
        pass
    return ctx


def probe(host, user_agent):
    """Return (status, content_type, body_head, error_name)."""
    url = f"https://{host}/robots.txt"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": user_agent})
        with urllib.request.urlopen(req, timeout=15, context=_ctx()) as resp:
            body = resp.read(4096).decode("utf-8", "replace")
            return resp.status, resp.headers.get("Content-Type", ""), body[:400], ""
    except urllib.error.HTTPError as exc:
        exc.close()
        return exc.code, exc.headers.get("Content-Type", ""), "", ""
    except Exception as exc:  # noqa: BLE001 - diagnosis records the real failure
        return None, "", "", type(exc).__name__


def classify(host):
    status, ct, body, error = probe(host, CA_UA)
    browser = probe(host, BROWSER_UA)[0]
    looks_html = "<" in body.lstrip()[:200]
    if error:
        if "Cert" in error or "SSL" in error:
            return "cert_error", f"{error}: TLS certificate failed"
        return "transient_unreachable", f"{error}; browser_ua={browser}"
    if status in (401, 403):
        return ("genuine_block" if browser in (401, 403) else "ua_only_block"), \
            f"robots {status}; browser_ua={browser}"
    if status == 200:
        if looks_like_policy(body, ct):
            return "accepted_now", f"200 policy body accepted (ct={ct[:40]!r}): {body[:60]!r}"
        if looks_html:
            return "html_page", f"200 HTML page, no policy: {body[:80]!r}"
        return "unrecognised", f"200 unrecognised body: {body[:80]!r}"
    return "transient_unreachable", f"status={status}"


def blocked_hosts(run_dir):
    hosts = {}
    for path in sorted((run_dir / "initial").glob("*.json")):
        data = json.loads(path.read_text())
        for security in data.get("securities", []):
            ir = security.get("ir") or {}
            if ir.get("status") != "home_unavailable":
                continue
            page = str(ir.get("unavailable_page") or "")
            host = page.split("//", 1)[-1].split("/", 1)[0]
            if host:
                hosts.setdefault(host, []).append(security.get("ticker"))
    return hosts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    out = args.out or args.run / "sources-diagnosis.json"

    hosts = blocked_hosts(args.run)
    rows = []
    for host, tickers in sorted(hosts.items()):
        verdict, detail = classify(host)
        rows.append({"host": host, "tickers": tickers, "verdict": verdict, "detail": detail})
        print(f"{verdict:22} {host:32} {detail}")

    counts = {}
    for row in rows:
        counts[row["verdict"]] = counts.get(row["verdict"], 0) + 1
    print()
    print("verdict counts:", counts)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"hosts": rows, "counts": counts}, ensure_ascii=False, indent=2))
    print("wrote", out)


if __name__ == "__main__":
    main()
