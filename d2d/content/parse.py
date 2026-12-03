"""Parse dispatcher: one versioned artefact per immutable snapshot.

Raw bytes are never modified. The parse result is written to a SEPARATE tree,
``data/parsed/<parser_version>/...``, keyed by the content hash, so re-parsing with
a new parser version cannot overwrite an older reading and a reviewer can diff
them. Legacy snapshot sidecars carry no Content-Encoding field; that is recorded
as an explicit limitation rather than assumed to be identity.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
import importlib.metadata
import os
import tempfile

from ..textutil import html_to_text
from . import EVIDENCE_TEXT_VERSION, PARSER_VERSION
from .official_article import analyze as analyze_article, VERSION as ARTICLE_VERSION
from .decode import decode_text, inflate
from .pdf import extract_pdf, ocr_availability
from .quality import classify, sniff_format
from .tables import extract_tables


def parse_cache_key(raw: bytes, meta: dict) -> str:
    try:
        adapter = importlib.metadata.version("pypdf")
    except importlib.metadata.PackageNotFoundError:
        adapter = "builtin"
    context = {k: meta.get(k) for k in ("content_type", "content_encoding", "http_status")}
    from .quality import QUALITY_VERSION
    context.update(article_version=ARTICLE_VERSION,source_url=meta.get('url',''),raw_hash=hashlib.sha256(raw).hexdigest(), parser=PARSER_VERSION, quality=QUALITY_VERSION,
                   pdf_adapter=adapter, legacy="content_encoding" not in meta)
    return hashlib.sha256(json.dumps(context, sort_keys=True).encode()).hexdigest()


def write_parse_cache(dest: Path, parsed: dict) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=dest.parent,
                                     delete=False) as f:
        json.dump(parsed, f, ensure_ascii=False)
        name = f.name
    os.replace(name, dest)


def parse_document(raw: bytes, *, url: str = "", content_type: str = "",
                   content_encoding: str = "", http_status: int | None = None,
                   legacy_sidecar: bool = False) -> dict:
    notes: list[str] = []
    compression_error = False
    try:
        body, transport_encoding, transport_notes = inflate(raw, content_encoding)
        notes.extend(transport_notes)
        if raw.startswith(b"\x1f\x8b") and transport_encoding == "none":
            compression_error = True
    except ValueError as exc:
        body, transport_encoding = b"", "rejected"
        notes.append(str(exc))
        compression_error = True
    fmt = sniff_format(body, content_type)
    if legacy_sidecar:
        notes.append("legacy sidecar: Content-Encoding was not recorded at fetch time")
    pages: list[dict] = []
    tables: list[dict] = []
    pdf_info: dict = {}
    decoded: dict = {}

    if fmt in ("pdf", "image", "zip"):
        text = ""
        if fmt == "pdf":
            pdf_info = extract_pdf(body)
            text = pdf_info.get("text", "")
            pages = pdf_info.get("pages", [])
            notes.extend(pdf_info.get("notes", []))
        else:
            notes.append(f"{fmt} body: no text parser for this format")
        decoded = {"encoding": None, "encoding_basis": "binary",
                   "content_encoding_applied": "none", "decoded_strictly": None,
                   "replacement_chars": 0, "replacement_ratio": 0.0,
                   "raw_bytes": len(raw), "decoded_bytes": len(raw), "notes": []}
    else:
        decoded = decode_text(body, content_type)
        notes.extend(decoded.get("notes", []))
        body = decoded["text"]
        if fmt == "html":
            text = html_to_text(body)
            tables = extract_tables(body, text)
        elif fmt == "json":
            text = body
        else:
            text = re.sub(r"[ \t]+", " ", body).strip()

    decoded["content_encoding_applied"] = transport_encoding
    if compression_error:
        text, pages, tables = "", [], []
    quality = classify(raw=raw, text=text, content_type=content_type,
                       http_status=http_status, decoded=decoded, format_hint=fmt)
    if compression_error:
        quality.update(quality_status="parse_failed", usable=False, reasons=notes)
    projected=False
    if fmt=="html" and quality["quality_status"]=="template_shell" and not compression_error:
        scoped,_=analyze_article(body,url)
        if scoped:
            fragment,scoped_text=scoped
            checked=classify(raw=fragment.encode(),text=scoped_text,content_type="text/html",http_status=http_status,
                             decoded={**decoded,"text":fragment},format_hint="html")
            if checked["quality_status"]=="ok":
                text=scoped_text; tables=extract_tables(fragment,text); quality=checked;projected=True
                notes.append("Single publisher article body extracted from templated surrounding navigation")
    return {
        "parser_version": ARTICLE_VERSION if projected else PARSER_VERSION,
        "evidence_text_version": ARTICLE_VERSION if projected else EVIDENCE_TEXT_VERSION,
        "url": url,
        "content_hash": hashlib.sha256(raw).hexdigest(),
        "content_type": content_type,
        "format": fmt,
        "encoding": decoded.get("encoding"),
        "encoding_basis": decoded.get("encoding_basis"),
        "content_encoding_applied": decoded.get("content_encoding_applied"),
        "http_status": http_status,
        "quality_status": quality["quality_status"],
        "quality": quality,
        "text": text,
        "text_chars": len(text),
        "pages": pages,
        "tables": tables,
        "pdf": {k: v for k, v in pdf_info.items() if k not in ("text", "pages")},
        "capabilities": ocr_availability(),
        "notes": notes,
        "raw_bytes": len(raw),
    }


def parse_snapshot(root: Path, body_path: Path) -> dict:
    """Parse an existing snapshot without touching it."""
    raw = body_path.read_bytes()
    meta_p = body_path.with_suffix(".json")
    meta = {}
    legacy = True
    if meta_p.exists():
        try:
            meta = json.loads(meta_p.read_text())
            legacy = "content_encoding" not in meta
        except (OSError, json.JSONDecodeError):
            meta = {}
    return parse_document(
        raw, url=meta.get("url", ""), content_type=meta.get("content_type", ""),
        content_encoding=meta.get("content_encoding", ""),
        http_status=meta.get("http_status"), legacy_sidecar=legacy)


def store_parse(root: Path, parsed: dict) -> Path:
    """Write the derived artefact under data/parsed/, never under snapshots/."""
    h = parsed["content_hash"]
    dest = root / "data" / "parsed" / parsed["parser_version"] / h[:2] / f"{h}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(parsed, ensure_ascii=False, indent=2))
    return dest
