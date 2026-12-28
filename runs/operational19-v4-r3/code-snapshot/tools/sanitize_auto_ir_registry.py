"""Generic cleanup of auto-discovered issuer IR routes (no ticker overrides).

Rules (applied in order):
1. A detected Q4 feed wins; its origin is the IR home.
2. Templated URLs ({{...}}) and unrelated corporate subdomains (ESG, careers,
   connect portals, asset hosts) are rejected. Prefer a reachable news/newsroom
   host observed during discovery, otherwise the corporate homepage.
3. Article / PDF / annual-report / product pages are not IR homes. Prefer a
   reachable news/newsroom host observed during discovery, otherwise the
   corporate homepage.
4. Otherwise keep the discovered IR/news/archive URL (e.g. /press-releases).
5. Failed discovery stays unrouted.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
BAD_HOST = re.compile(r"^(?:sustainability|esg|csr|foundation|connect|careers|jobs|academy|manuals?|dam|assets?|img|cdn|shop|store)\.", re.I)
IR_HOST = re.compile(r"^(?:investor|investors|ir|news|newsroom|pressroom|press|media)\.", re.I)
NEWS_HOST = re.compile(r"^(?:news|newsroom|pressroom|press|media)\.", re.I)
ARTICLE_OR_ASSET = re.compile(
    r"(?:/image/|/getmedia/|/news-details/|/press/release/|/news-release-details/|/product-category/|/annual-report|/financial-information|\.pdf$|\.jpg$|\.png$|\{\{|\}\})", re.I)


def origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}/" if parts.scheme and parts.netloc else ""


def _news_host(entry: dict, homepage: str) -> str:
    hosts = []
    for attempt in entry.get("attempts") or []:
        if attempt.get("ok") and attempt.get("host"):
            hosts.append(attempt["host"])
    hosts += list(entry.get("external_hosts") or [])
    for host in hosts:
        if BAD_HOST.match(host) or not NEWS_HOST.match(host):
            continue
        if any(a.get("host") == host and a.get("ok") for a in entry.get("attempts") or []) or host in (entry.get("external_hosts") or []):
            return f"https://{host}/"
    return ""


def sanitize(entry: dict) -> tuple[str, str]:
    q4 = (entry.get("q4_feed") or {}).get("url") or ""
    if q4:
        return origin(q4), "q4_feed_origin"
    homepage = entry.get("homepage") or ""
    raw = entry.get("ir_home") or ""
    if not raw:
        return "", "no_auto_ir"
    raw_host = urlsplit(raw).netloc
    raw_path = urlsplit(raw).path
    news = _news_host(entry, homepage)
    if BAD_HOST.match(raw_host) or "{{" in raw or "}}" in raw:
        return (news or homepage or origin(raw)), ("news_host_from_attempts" if news else "sanitized_bad_subdomain_or_template")
    if ARTICLE_OR_ASSET.search(raw_path or ""):
        # If discovery saw the real newsroom host, use it (MDT); otherwise fall
        # back to the corporate homepage (TGT/TJX/TXN and similar).
        return (news or homepage or origin(raw)), ("news_host_from_attempts" if news else "sanitized_article_or_asset")
    if raw_path in ("", "/") and not IR_HOST.match(raw_host):
        return (news or homepage or origin(raw)), ("news_host_from_attempts" if news else "sanitized_root_to_homepage")
    return raw, "ir_home"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--auto-sources", type=Path, default=ROOT / "data/watchlists/us-dividend-holdout-20-2026-12-16/auto_sources.json")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "data/watchlists/us-dividend-holdout-20-2026-12-16")
    ap.add_argument("--manifest", type=Path, default=None)
    args = ap.parse_args()
    sources = json.loads(args.auto_sources.read_text(encoding="utf-8"))
    out_dir = args.out_dir
    registry = out_dir / "auto_registry"
    registry.mkdir(parents=True, exist_ok=True)
    manifest = {}
    ir = {}
    for ticker in sorted(sources):
        entry = sources[ticker] or {}
        ir_home, reason = sanitize(entry)
        q4 = entry.get("q4_feed") or {}
        manifest[ticker] = {
            "ir_home": ir_home, "reason": reason,
            "auto_status": entry.get("status"), "auto_platform": entry.get("platform"),
            "q4_feed_count": q4.get("count"), "raw_ir_home": entry.get("ir_home"),
            "homepage": entry.get("homepage"), "cik": entry.get("cik"),
        }
        if ir_home:
            ir[ticker] = {"ir_home": ir_home}
    for p in (registry / "ir_merged.json", registry / "ir.json"):
        p.write_text(json.dumps(ir, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out_dir / "auto_ir.json").write_text(json.dumps(ir, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    manifest_path = args.manifest or (out_dir / "auto_registry_manifest.json")
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    reasons = {}
    for value in manifest.values():
        reasons[value["reason"]] = reasons.get(value["reason"], 0) + 1
    print(f"routes={len(ir)}/{len(manifest)} reasons={reasons}")
    for ticker, value in manifest.items():
        if ticker in {"CAT", "LMT", "MDT", "TGT", "TXN", "UNP"}:
            print(f"  {ticker}: {value['ir_home']}  [{value['reason']}] raw={value['raw_ir_home']}")


if __name__ == "__main__":
    main()
