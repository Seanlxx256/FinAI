"""Staged decoding: transport compression first, character encoding second.

The old fetcher did ``raw.decode("utf-8", "replace")`` in one step. Two distinct
failures were indistinguishable afterwards: a gzip body that was never inflated
looks like mojibake, and so does a genuinely cp1252 page. Both then produced an
empty field set, which the pipeline reported as "no evidence".

Each stage here reports what it did. Nothing is silently guessed: a charset that
was inferred rather than declared is labelled as inferred.
"""

from __future__ import annotations

import codecs
import re
import zlib

# Byte-order marks, longest first so UTF-32LE is not read as UTF-16LE.
_BOMS = (
    (codecs.BOM_UTF32_LE, "utf-32-le"), (codecs.BOM_UTF32_BE, "utf-32-be"),
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF16_LE, "utf-16-le"), (codecs.BOM_UTF16_BE, "utf-16-be"),
)

_CHARSET_PARAM = re.compile(r"charset\s*=\s*\"?([\w.:-]+)", re.I)
_META_CHARSET = re.compile(rb"<meta[^>]+charset\s*=\s*[\"']?\s*([\w.:-]+)", re.I)
_XML_ENCODING = re.compile(rb"<\?xml[^>]+encoding\s*=\s*[\"']([\w.:-]+)", re.I)

# Fallbacks tried in order when nothing is declared and UTF-8 is not valid.
# cp1252 before latin-1 because Windows smart quotes live in the 0x80-0x9F band
# that latin-1 maps to control characters.
_FALLBACKS = ("cp1252", "iso-8859-15", "latin-1")


def inflate(raw: bytes, content_encoding: str = "", *, max_bytes: int = 32_000_000) -> tuple[bytes, str, list[str]]:
    """Undo transport compression. Returns (bytes, encoding_applied, notes).

    Magic bytes are trusted over the header: servers do send gzip bodies with no
    Content-Encoding, and the previous code then handed compressed bytes straight
    to the text decoder.
    """
    notes: list[str] = []
    def unpack(wbits):
        decoder = zlib.decompressobj(wbits)
        out = decoder.decompress(raw, max_bytes + 1)
        if len(out) > max_bytes or decoder.unconsumed_tail:
            raise ValueError("decompressed content exceeds size limit")
        if not decoder.eof:
            raise zlib.error("truncated compressed content")
        return out
    declared = (content_encoding or "").strip().lower()
    if not raw:
        return raw, "none", notes
    if raw[:2] == b"\x1f\x8b":
        try:
            out = unpack(16 + zlib.MAX_WBITS)
            if declared not in ("", "gzip"):
                notes.append(f"header said {declared!r} but body is gzip")
            return out, "gzip", notes
        except zlib.error as exc:
            notes.append(f"gzip magic present but inflate failed: {exc}")
            return raw, "none", notes
    if raw[:2] in (b"\x78\x9c", b"\x78\x01", b"\x78\xda", b"\x78\x5e"):
        try:
            out = unpack(zlib.MAX_WBITS)
            if declared not in ("", "deflate", "zlib"):
                notes.append(f"header said {declared!r} but body is zlib")
            return out, "deflate", notes
        except zlib.error as exc:
            notes.append(f"zlib magic present but inflate failed: {exc}")
            return raw, "none", notes
    if declared in ("gzip", "deflate", "br"):
        # Header claims compression but the body carries no recognised magic.
        # Try raw deflate once; otherwise keep the bytes and say so.
        try:
            return unpack(-zlib.MAX_WBITS), "deflate-raw", notes
        except zlib.error:
            notes.append(f"Content-Encoding {declared!r} declared but body is not compressed")
    return raw, "none", notes


def snapshot_markup(doc):
    """Read the same stored entity used for text extraction, including compression and charset."""
    from pathlib import Path
    if not doc.snapshot_path:
        return ""
    try:
        raw = Path(doc.snapshot_path).read_bytes()
    except OSError:
        return ""
    data, _, _ = inflate(raw)
    if data.startswith(b"%PDF-"):
        return ""
    return decode_text(data)["text"]


def _norm_charset(name: str) -> str:
    n = name.strip().lower().replace("_", "-")
    aliases = {"utf8": "utf-8", "utf-8mb4": "utf-8", "iso8859-1": "iso-8859-1",
               "latin1": "latin-1", "windows-1252": "cp1252", "cp-1252": "cp1252",
               "shift-jis": "shift_jis", "sjis": "shift_jis", "euc-jp": "euc_jp",
               "gb2312": "gbk", "gb-2312": "gbk"}
    return aliases.get(n, n)


def detect_charset(raw: bytes, content_type: str = "") -> tuple[str, str, list[str]]:
    """Returns (charset, basis, notes). basis is declared / bom / sniffed / fallback."""
    notes: list[str] = []
    for bom, name in _BOMS:
        if raw.startswith(bom):
            return name, "bom", notes
    m = _CHARSET_PARAM.search(content_type or "")
    if m:
        name = _norm_charset(m.group(1))
        try:
            raw.decode(name)
            return name, "declared", notes
        except (LookupError, UnicodeDecodeError) as exc:
            notes.append(f"declared charset {name!r} unusable: {type(exc).__name__}")
    head = raw[:4096]
    m = _META_CHARSET.search(head) or _XML_ENCODING.search(head)
    if m:
        name = _norm_charset(m.group(1).decode("ascii", "replace"))
        try:
            raw.decode(name)
            return name, "declared", notes
        except (LookupError, UnicodeDecodeError) as exc:
            notes.append(f"meta charset {name!r} unusable: {type(exc).__name__}")
    try:
        raw.decode("utf-8")
        return "utf-8", "sniffed", notes
    except UnicodeDecodeError:
        pass
    for name in _FALLBACKS:
        try:
            raw.decode(name)
            notes.append(f"no usable declaration; {name} decodes every byte")
            return name, "fallback", notes
        except (LookupError, UnicodeDecodeError):
            continue
    notes.append("no charset decoded cleanly; utf-8 with replacement")
    return "utf-8", "fallback", notes


def decode_text(raw: bytes, content_type: str = "", content_encoding: str = "") -> dict:
    """Full staged decode with an auditable record of every decision."""
    body, enc_applied, notes = inflate(raw, content_encoding)
    charset, basis, cnotes = detect_charset(body, content_type)
    notes.extend(cnotes)
    try:
        text = body.decode(charset)
        strict = True
    except (LookupError, UnicodeDecodeError):
        text = body.decode("utf-8", "replace")
        charset, basis, strict = "utf-8", "replacement", False
        notes.append("final decode used replacement characters")
    bad = text.count("\ufffd")
    return {
        "text": text,
        "encoding": charset,
        "encoding_basis": basis,
        "content_encoding_applied": enc_applied,
        "decoded_strictly": strict,
        "replacement_chars": bad,
        "replacement_ratio": round(bad / max(len(text), 1), 6),
        "decoded_bytes": len(body),
        "raw_bytes": len(raw),
        "notes": notes,
    }
