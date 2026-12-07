"""Archive the exact bytes of the allowlisted Stage 1 webpages."""

import argparse
import hashlib
import json
import urllib.request
from urllib.error import HTTPError, URLError
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parent
CASE_FILE = ROOT / "cases/us-dist.json"
SNAPSHOTS = ROOT / "data/snapshots"
HOSTS = {
    "www.apple.com", "news.microsoft.com", "www.microsoft.com", "www.sec.gov", "data.sec.gov",
    "investor.nvidia.com", "nvidianews.nvidia.com", "ir.lucidmotors.com", "www.geaerospace.com", "www.gevernova.com",
    "newsroom.cisco.com", "investor.cisco.com", "www.mainstcapital.com", "www.nasdaqtrader.com",
}
MAX_BYTES = 8 * 1024 * 1024


def require_official_url(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc not in HOSTS:
        raise ValueError(f"URL is outside the official-source allowlist: {url}")


class OfficialRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        require_official_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(contact, case_file=CASE_FILE, missing_only=False):
    cases = json.loads(case_file.read_text(encoding="utf-8"))
    SNAPSHOTS.mkdir(parents=True, exist_ok=True)
    opener = urllib.request.build_opener(OfficialRedirect())
    visited = set()
    for case in cases:
        for doc in case["documents"]:
            url = doc["url"]
            if doc["role"] in visited:
                continue
            visited.add(doc["role"])
            if missing_only and (SNAPSHOTS / f"{doc['role']}.json").is_file():
                continue
            require_official_url(url)
            headers = {"User-Agent": f"CA D2D research {contact}", "Accept": "text/html, application/json"}
            request = urllib.request.Request(url, headers=headers)
            attempt = {"url": url, "retrieved_at": datetime.now(timezone.utc).isoformat()}
            try:
                response = opener.open(request, timeout=20)
            except (HTTPError, URLError, TimeoutError) as error:
                attempt.update(http_status=getattr(error, "code", None), error=str(error))
                (SNAPSHOTS / f"{doc['role']}.attempt.json").write_text(
                    json.dumps(attempt, indent=2) + "\n", encoding="utf-8"
                )
                print(doc["role"], error, flush=True)
                continue
            with response:
                final_url = response.geturl()
                require_official_url(final_url)
                content_type = response.headers.get_content_type()
                if response.status != 200 or content_type not in {"text/html", "application/json"}:
                    raise ValueError(f"Unsupported response: {response.status} {final_url}")
                body = response.read(MAX_BYTES + 1)
                if len(body) > MAX_BYTES:
                    raise ValueError(f"Response exceeds limit: {final_url}")
                metadata = {
                    "url": url,
                    "final_url": final_url,
                    "retrieved_at": datetime.now(timezone.utc).isoformat(),
                    "http_status": response.status,
                    "charset": response.headers.get_content_charset("utf-8"),
                    "content_type": content_type,
                    "sha256": hashlib.sha256(body).hexdigest(),
                }
            suffix = "json" if content_type == "application/json" else "html"
            snapshot = SNAPSHOTS / f"{metadata['sha256']}.{suffix}"
            if not snapshot.exists():
                staging = snapshot.with_suffix(".tmp")
                staging.write_bytes(body)
                staging.replace(snapshot)
            manifest = SNAPSHOTS / f"{doc['role']}.json"
            staging = manifest.with_suffix(".tmp")
            staging.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
            staging.replace(manifest)
            print(doc["role"], len(body), metadata["sha256"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contact", required=True, help="Operator contact for the source User-Agent")
    parser.add_argument("--cases", type=Path, default=CASE_FILE, help="Research-case manifest")
    parser.add_argument("--missing-only", action="store_true", help="Keep already archived snapshots")
    args = parser.parse_args()
    fetch(args.contact, args.cases, args.missing_only)
