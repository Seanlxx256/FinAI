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

from ..textutil import html_to_text
from . import PARSER_VERSION
from .decode import decode_text
from .pdf import extract_pdf, ocr_availability
from .quality import classify, sniff_format
from .tables import extract_tables


def parse_document(raw: bytes, *, url: str = "", content_type: str = "",
                   content_encoding: str = "", http_status: int | None = None,
                   legacy_sidecar: bool = False) -> dict:
    fmt = sniff_format(raw, content_type)
    notes: list[str] = []
    if legacy_sidecar:
        notes.append("legacy sidecar: Content-Encoding was not recorded at fetch time")
    pages: list[dict] = []
    tables: list[dict] = []
    pdf_info: dict = {}
    decoded: dict = {}

    if fmt in ("pdf", "image", "zip"):
        text = ""
        if fmt == "pdf":
            pdf_info = extract_pdf(raw)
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
        decoded = decode_text(raw, content_type, content_encoding)
        notes.extend(decoded.get("notes", []))
        body = decoded["text"]
        if fmt == "html":
            text = html_to_text(body)
            tables = extract_tables(body, text)
        elif fmt == "json":
            text = body
        else:
            text = re.sub(r"[ \t]+", " ", body).strip()

    quality = classify(raw=raw, text=text, content_type=content_type,
                       http_status=http_status, decoded=decoded, format_hint=fmt)
    return {
        "parser_version": PARSER_VERSION,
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