"""Diagnose the live SEC access path for one already-known EDGAR attachment."""
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import time
from urllib.parse import urlsplit

from d2d.model import SourceType
from d2d.net import Fetcher, Recorder, USER_AGENT, now_iso
from d2d.transport import source_opener


def probe(url, output):
    parsed = urlsplit(url)
    match = re.fullmatch(r"/Archives/edgar/data/(\d+)/(\d{18})/([A-Za-z\d_.-]+)", parsed.path)
    if parsed.scheme != "https" or parsed.netloc != "www.sec.gov" or not match or parsed.query or parsed.fragment:
        raise ValueError("expected a full SEC /Archives/edgar/data/CIK/accession/attachment URL")
    cik, accession, _ = match.groups()
    index = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/index.json"
    recorder = Recorder("sec-document-probe")
    fetcher = Fetcher(output / "snapshots", recorder, timeout=8, content_parse=True,
                      allowed_hosts={"www.sec.gov"}, opener=source_opener(restrict_redirects=True))
    started = now_iso()
    t0 = time.monotonic()
    allowed, reason = fetcher.robots.check(url)
    _, sidecar = fetcher.robots._paths("www.sec.gov")
    policy = json.loads(sidecar.read_bytes())
    stages = {"robots": {**policy, "attachment_allowed": allowed, "decision": reason,
                         "elapsed_ms": round(1000 * (time.monotonic() - t0))}}
    for key, target in (("filing_directory", index), ("attachment", url)):
        doc = fetcher.fetch(target, source_type=SourceType.REGULATOR, step=key)
        stages[key] = {**asdict(recorder.attempts[-1]), "sha256": doc.sha256 or None,
                       "content_quality": doc.content_quality or None, "text_chars": len(doc.text or ""),
                       "readable": bool(doc.ok and doc.content_quality == "ok" and doc.text.strip())}
    return {"started_at": started, "model_calls": 0,
            "contact_in_user_agent": bool(re.search(r"[^\s@]+@[^\s@]+", USER_AGENT)),
            "stages": stages}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--out", required=True, type=Path, help="New directory for the receipt and snapshots")
    args = parser.parse_args()
    os.umask(0o077)
    args.out.mkdir(parents=True, exist_ok=False)
    try:
        report = probe(args.url, args.out)
    except ValueError as exc:
        parser.error(str(exc))
    result = json.dumps(report, indent=2) + "\n"
    (args.out / "probe.json").write_text(result)
    print(result, end="")


if __name__ == "__main__":
    main()
