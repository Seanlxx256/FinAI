"""Archive official original documents using the project's source fetchers.

The resulting receipt records the requested URL, the preserved bytes' SHA-256,
capture metadata, parser status, and access gaps. A reference run keeps the
candidate database out of the collection path. A candidate-database run may
update document pointers once the original bytes have been preserved.
"""

import argparse
from dataclasses import asdict
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from tempfile import mkdtemp
from urllib.parse import urldefrag, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d import snapshots
from d2d.content.parse import parse_document
from d2d.ground_truth_db import connect
from d2d.model import SourceType
from d2d.net import Fetcher, Recorder, SourceAccessBatch, USER_AGENT, normalize_url
from d2d.research_tools import issuer_fetcher_factories
from d2d.us_discovery import live_sec_fetcher

DB = ROOT / "data/ground-truth.sqlite"
SEC_HOSTS = {"www.sec.gov", "data.sec.gov"}
EXCHANGE_HOSTS = {"infomemo.theocc.com"}


def official_url(value):
    """Accept only public-HTTPS-shaped references supplied by the reviewer."""
    if not isinstance(value, str) or any(ord(char) < 32 for char in value) or "\\" in value:
        raise ValueError("invalid reference URL")
    url = normalize_url(urldefrag(value).url)
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.netloc != parts.hostname or not parts.hostname
            or not re.fullmatch(r"[a-z0-9]+(?:[.-][a-z0-9]+)*\.[a-z]{2,}", parts.hostname)
            or parts.hostname.endswith((".local", ".internal", ".localhost"))):
        raise ValueError("reference needs a public HTTPS publisher origin")
    return url


def reference_documents(payload):
    """Deduplicate transport URLs, preserving PDF page locators and review groups."""
    targets = {}
    for group in ("events", "supplementary_fields_for_pinned_events", "retrospective_windows", "excluded_candidates"):
        for row in payload.get(group, ()):
            refs = row.get("field_sources") or [row]
            for ref in refs:
                cite = ref["official_url"]
                url = official_url(cite)
                references = targets.setdefault(url, [])
                references.append({"scope": group, "record": row.get("event_id") or row["ticker"],
                                   "citation_url": cite, "locator": ref.get("locator"),
                                   "fields": ref.get("fields", []),
                                   **({"publisher_referral": official_url(ref["publisher_referral"])}
                                      if ref.get("publisher_referral") else {})})
    return targets


def candidate_documents(db, tickers):
    sql = """SELECT d.id, d.url, e.id AS event_id
             FROM events e JOIN securities s ON s.id=e.security_id
             JOIN documents d ON d.id=(
                 SELECT h.id FROM documents h
                 WHERE h.id=('doc:' || e.id) OR instr(h.id, ('doc:' || e.id || ':v'))=1
                 ORDER BY CASE WHEN h.id=('doc:' || e.id) THEN 1
                               ELSE CAST(substr(h.id, length('doc:' || e.id || ':v') + 1) AS INTEGER) END DESC
                 LIMIT 1)
             WHERE e.family='CASH_DIVIDEND'"""
    if tickers:
        sql += " AND s.ticker IN (" + ",".join("?" for _ in tickers) + ")"
    targets = {}
    for row in db.execute(sql, tickers):
        targets.setdefault(official_url(row["url"]), []).append(
            {"scope": "candidate_document", "record": row["event_id"], "document_id": row["id"]})
    return targets


def cache_versions(cache, url):
    base = snapshots.url_base(cache, url)
    sidecar = base.with_suffix(".json")
    version_root = base.parent / "versions" / base.name
    for path in (sidecar, *sorted(version_root.glob("*.json"))):
        if path.is_file():
            try:
                meta = json.loads(path.read_bytes())
                yield meta["sha256"]
            except (OSError, ValueError, KeyError, TypeError):
                continue


def read_version(cache, url, sha):
    """Validate original bytes and distinguish readable text from an archived PDF."""
    raw, meta, _ = snapshots.pinned_pair(cache, url, sha, recover_immutable=True)
    if meta.get("http_status") != 200 or not datetime.fromisoformat(meta["fetched_at"]).tzinfo:
        raise ValueError("snapshot lacks successful transport metadata")
    parsed = parse_document(raw, url=url, content_type=meta.get("content_type", ""),
                            content_encoding=meta.get("content_encoding", ""), http_status=200,
                            legacy_sidecar="content_encoding" not in meta)
    if parsed["quality"]["usable"] and parsed["text"].strip():
        return raw, meta, parsed, "readable_original"
    # An intact downloaded PDF can be retained even on a machine without a
    # suitable PDF text adapter. Its business fields remain unapproved.
    if parsed["format"] == "pdf" and raw.startswith(b"%PDF-") and b"%%EOF" in raw[-4096:]:
        return raw, meta, parsed, "archived_pdf_pending_text"
    raise ValueError("snapshot is not a readable disclosure or an intact PDF: " + parsed["quality_status"])


def archive(cache, url, version):
    raw, meta, parsed, status = version
    # Keep only capture metadata necessary for replay.
    clean = {key: meta[key] for key in ("url", "sha256", "fetched_at", "http_status",
                                          "content_type", "content_encoding", "bytes") if key in meta}
    path = snapshots.preserve(snapshots.url_base(cache, url), raw, clean)
    pinned = json.loads(path.with_suffix(".json").read_bytes())
    return {"status": status, "sha256": meta["sha256"], "bytes": len(raw),
            "captured_at": pinned["fetched_at"], "content_type": pinned.get("content_type"),
            "format": parsed["format"], "parser_version": parsed["parser_version"],
            "quality": parsed["quality_status"], "http_status": meta["http_status"],
            "archive_path": str(path.relative_to(cache.parent)), "text_chars": len(parsed["text"])}


def cached_original(caches, url):
    deferred = None
    seen = set()
    for cache in caches:
        for sha in cache_versions(cache, url):
            key = cache, sha
            if key in seen:
                continue
            seen.add(key)
            try:
                version = read_version(cache, url, sha)
            except (OSError, ValueError, KeyError, TypeError):
                continue
            if version[-1] == "readable_original":
                return cache, version
            if deferred is None:
                deferred = cache, version
    return deferred


def live_original(url, cache, fetcher, source_type):
    document = fetcher.fetch(url, source_type=source_type, step="archive_original_document")
    final_url = url
    # The normal Fetcher reports same-origin redirects as leads; each hop still
    # goes through its own URL-level robots and access checks.
    if document.http_status in (301, 302, 303, 307, 308):
        marker = " same-origin location "
        if marker in document.error:
            redirect = official_url(document.error.split(marker, 1)[1])
            if urlsplit(redirect).netloc == urlsplit(url).netloc:
                final_url = redirect
                document = fetcher.fetch(final_url, source_type=source_type, step="archive_same_origin_redirect")
    if document.ok and document.sha256:
        try:
            result = archive(cache, final_url, read_version(cache, final_url, document.sha256))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            result = {"status": "unusable_document", "http_status": document.http_status, "reason": str(exc)}
    else:
        result = {"status": "access_gap", "http_status": document.http_status, "reason": document.error}
    return {"acquisition": "live_project_fetcher", "original_url": final_url, **result}


def collect(targets, out, caches, *, replay_only=False):
    out.mkdir(parents=True, exist_ok=True)
    cache = out / "snapshots"
    cache.mkdir(exist_ok=True)
    recorder = Recorder("ground-truth-originals-v2")
    access = SourceAccessBatch()
    _, issuer_for = issuer_fetcher_factories(lambda **kw: Fetcher(cache, recorder, access_batch=access, **kw))
    sec = live_sec_fetcher(cache, recorder, access_batch=access)
    contact_ready = bool(re.search(r"\b[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", USER_AGENT))
    rows = []
    for url, references in sorted(targets.items()):
        host = urlsplit(url).hostname
        hit = cached_original([cache, *caches], url)
        if hit:
            origin, original = hit
            result = {"acquisition": "snapshot_reuse", "original_url": url, "reused_cache": str(origin),
                      **archive(cache, url, original)}
        elif replay_only:
            result = {"status": "access_gap", "reason": "no_known_snapshot"}
        elif host in SEC_HOSTS and not contact_ready:
            result = {"status": "access_gap", "reason": "sec_project_contact_required"}
        else:
            source_type = (SourceType.REGULATOR if host in SEC_HOSTS else
                           SourceType.EXCHANGE if host in EXCHANGE_HOSTS else SourceType.ISSUER)
            result = live_original(url, cache, sec if host in SEC_HOSTS else issuer_for(host), source_type)
        row = {"requested_url": url, "citations": references, **result}
        rows.append(row)
        print(json.dumps({"url": url, "status": row["status"], "reason": row.get("reason"),
                          "sha256": row.get("sha256"), "acquisition": row.get("acquisition")}), flush=True)
    return {"schema": 1, "sec_contact_configured": contact_ready, "model_calls": 0, "documents": rows,
            "source_attempts": [asdict(item) for item in recorder.attempts], "shared_access": access.report()}


def verify_receipt(path):
    """Read the pinned bytes for every claimed capture without HTTP access."""
    receipt = json.loads(path.read_bytes())
    counts = {"originals_verified": 0, "readable_originals": 0,
              "pdf_originals_pending_text": 0, "access_gaps": 0}
    seen = set()
    for row in receipt["documents"]:
        url = official_url(row["requested_url"])
        if url in seen:
            raise ValueError(f"duplicate receipt URL: {url}")
        seen.add(url)
        if row["status"] in {"access_gap", "unusable_document"}:
            counts["access_gaps"] += 1
            continue
        if row["status"] not in {"readable_original", "archived_pdf_pending_text"}:
            raise ValueError(f"unknown receipt status: {row['status']}")
        final = official_url(row["original_url"])
        if urlsplit(final).netloc != urlsplit(url).netloc:
            raise ValueError(f"unexpected cross-origin capture: {url}")
        cache = path.parent / "snapshots"
        version = snapshots.version_base(snapshots.url_base(cache, final), row["sha256"])
        if str(version.with_suffix(".body").relative_to(path.parent)) != row["archive_path"]:
            raise ValueError(f"incorrect immutable archive path: {url}")
        archived_bytes = version.with_suffix(".body").read_bytes()
        archived_meta = json.loads(version.with_suffix(".json").read_bytes())
        if (hashlib.sha256(archived_bytes).hexdigest() != row["sha256"]
                or archived_meta.get("url") != final or archived_meta.get("sha256") != row["sha256"]):
            raise ValueError(f"corrupt or substituted immutable snapshot: {url}")
        _, _, _, status = read_version(cache, final, row["sha256"])
        if len(archived_bytes) != row["bytes"] or archived_meta["fetched_at"] != row["captured_at"]:
            raise ValueError(f"capture metadata differs: {url}")
        counts["originals_verified"] += 1
        key = "readable_originals" if status == "readable_original" else "pdf_originals_pending_text"
        counts[key] += 1
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--reference", type=Path)
    scope.add_argument("--db", type=Path)
    scope.add_argument("--verify-receipt", type=Path)
    parser.add_argument("--ticker", action="append", default=[])
    parser.add_argument("--out", type=Path)
    parser.add_argument("--sec-only", action="store_true", help="retry only SEC references")
    parser.add_argument("--cache", action="append", type=Path, default=[])
    parser.add_argument("--cache-tree", action="append", type=Path, default=[])
    parser.add_argument("--replay-only", action="store_true")
    args = parser.parse_args()
    if args.verify_receipt:
        print(json.dumps(verify_receipt(args.verify_receipt.resolve()), indent=2))
        return
    if args.reference and not args.out:
        parser.error("--reference requires --out")
    if args.reference and args.ticker:
        parser.error("--ticker applies to candidate database collection only")
    os.umask(0o077)
    if args.out is None:
        out_root = ROOT / "runs" / "model-local"
        out_root.mkdir(parents=True, exist_ok=True)
        args.out = Path(mkdtemp(prefix="ground-truth-originals.", dir=out_root))
    db = connect(args.db or DB) if not args.reference else None
    try:
        reference = args.reference.read_bytes() if args.reference else None
        targets = (reference_documents(json.loads(reference)) if reference is not None
                   else candidate_documents(db, args.ticker))
        if args.sec_only:
            targets = {url: items for url, items in targets.items() if urlsplit(url).netloc in SEC_HOSTS}
        caches = dict.fromkeys(path.resolve() for path in
                               [*args.cache, *(p for tree in args.cache_tree for p in tree.rglob("snapshots") if p.is_dir())])
        receipt = collect(targets, args.out, list(caches), replay_only=args.replay_only)
        if reference is not None:
            receipt["reference_sha256"] = hashlib.sha256(reference).hexdigest()
        snapshots.atomic_write(args.out / "capture.json", (json.dumps(receipt, indent=2) + "\n").encode())
        print(json.dumps(verify_receipt(args.out / "capture.json"), indent=2))
        if db is not None:
            with db:
                for row in receipt["documents"]:
                    if row["status"] == "readable_original" and row["requested_url"] == row["original_url"]:
                        for ref in row["citations"]:
                            db.execute("""UPDATE documents SET sha256=?, captured_at=?
                                          WHERE id=? AND url=? AND sha256 IS NULL""",
                                       (row["sha256"], row["captured_at"], ref["document_id"], row["requested_url"]))
    finally:
        if db is not None:
            db.close()


if __name__ == "__main__":
    main()
