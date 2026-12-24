"""PDF text extraction with page provenance.

Two real adapters, no simulation:

* ``pypdf`` when the optional dependency is installed (better font handling);
* a dependency-free fallback that inflates content streams and reads the text
  operators, so the pure-rule core still works with nothing installed.

The fallback does not implement ToUnicode CMaps. When a subset font maps bytes to
glyph ids the result is not readable text, and that is DETECTED and reported as
low fidelity rather than passed off as extracted content.

OCR and page rendering are separate optional capabilities. With no engine present
they are reported ``unavailable``; a scanned page is never described as extracted.
"""

from __future__ import annotations

from pathlib import Path
import re
import sys
import zlib

# pypdf is an optional dependency.  The workspace keeps a git-ignored copy at
# docs/_pypdf so PDF extraction (12(k) orders, OCC memos, ...) works on a
# checkout without a writable Python site-packages directory.
_VENDORED_PYPDF = Path(__file__).resolve().parents[2] / "docs" / "_pypdf"
if _VENDORED_PYPDF.is_dir() and str(_VENDORED_PYPDF) not in sys.path:
    sys.path.insert(0, str(_VENDORED_PYPDF))

_OBJ_RX = re.compile(rb"(\d+)\s+(\d+)\s+obj\b(.*?)\bendobj", re.S)
_STREAM_RX = re.compile(rb"stream\r?\n?(.*?)\r?\n?endstream", re.S)
_TYPE_PAGE_RX = re.compile(rb"/Type\s*/Page\b(?!s)")
_TYPE_PAGES_RX = re.compile(rb"/Type\s*/Pages\b")
_CATALOG_RX = re.compile(rb"/Type\s*/Catalog\b")
_REF_RX = re.compile(rb"(\d+)\s+\d+\s+R")
_KIDS_RX = re.compile(rb"/Kids\s*\[(.*?)\]", re.S)
_CONTENTS_RX = re.compile(rb"/Contents\s*(\[[^\]]*\]|\d+\s+\d+\s+R)", re.S)
_FILTER_RX = re.compile(rb"/Filter\s*(\[[^\]]*\]|/[A-Za-z0-9]+)")

_TEXT_OP_RX = re.compile(
    rb"\((?:\\.|[^\\()])*\)\s*Tj"
    rb"|\[(?:[^\[\]\\]|\\.)*\]\s*TJ"
    rb"|\((?:\\.|[^\\()])*\)\s*['\"]"
    rb"|<([0-9A-Fa-f\s]+)>\s*Tj", re.S)
_STRING_RX = re.compile(rb"\((?:\\.|[^\\()])*\)", re.S)
_HEX_RX = re.compile(rb"<([0-9A-Fa-f\s]+)>")
_LINEBREAK_OP_RX = re.compile(rb"\b(?:Td|TD|ET)\b|T\*")

_ESCAPES = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b",
            b"f": b"\f", b"(": b"(", b")": b")", b"\\": b"\\"}


def ocr_availability() -> dict:
    import os
    import shutil
    import sys
    from pathlib import Path
    out = {"ocr":"unavailable","render":"unavailable","reasons":[],
           "execution":"source-review runs the independent offline reader on request"}
    if sys.platform=="darwin" and shutil.which("swift"):
        out.update(ocr="available",ocr_engine="apple-vision")
    else:
        out["reasons"].append("the configured Apple Vision OCR reader is unavailable")
    roots = [Path(__file__).resolve().parents[2]/"node_modules"]
    roots.extend(Path(p) for p in os.environ.get("NODE_PATH","").split(os.pathsep) if p)
    if shutil.which("node") and any((p/"playwright"/"package.json").is_file() for p in roots):
        out.update(render="available",render_engine="playwright-chromium-offline")
    else:
        out["reasons"].append("offline rendering requires Node.js, Playwright and Chromium")
    return out


def _unescape_pdf_string(body: bytes) -> bytes:
    out = bytearray()
    i = 0
    while i < len(body):
        c = body[i:i + 1]
        if c != b"\\":
            out += c
            i += 1
            continue
        nxt = body[i + 1:i + 2]
        if nxt in _ESCAPES:
            out += _ESCAPES[nxt]
            i += 2
        elif nxt.isdigit():
            j = i + 1
            oct_digits = b""
            while j < len(body) and len(oct_digits) < 3 and body[j:j + 1].isdigit():
                oct_digits += body[j:j + 1]
                j += 1
            try:
                out.append(int(oct_digits, 8) & 0xFF)
            except ValueError:
                pass
            i = j
        elif nxt in (b"\n", b"\r"):
            i += 2
        else:
            out += nxt
            i += 2
    return bytes(out)


def _decode_stream(obj_body: bytes) -> tuple[bytes, list[str]]:
    notes: list[str] = []
    m = _STREAM_RX.search(obj_body)
    if not m:
        return b"", ["object has no stream"]
    data = m.group(1)
    header = obj_body[:m.start()]
    filt = _FILTER_RX.search(header)
    filters = []
    if filt:
        filters = re.findall(rb"/([A-Za-z0-9]+)", filt.group(1))
    for f in filters:
        name = f.decode("ascii", "replace")
        if name == "FlateDecode":
            try:
                data = zlib.decompress(data)
            except zlib.error:
                try:
                    data = zlib.decompressobj().decompress(data)
                except zlib.error as exc:
                    notes.append(f"FlateDecode failed: {exc}")
                    return b"", notes
        elif name == "ASCIIHexDecode":
            hexed = re.sub(rb"[^0-9A-Fa-f]", b"", data)
            if len(hexed) % 2:
                hexed += b"0"
            data = bytes.fromhex(hexed.decode())
        elif name in ("DCTDecode", "JPXDecode", "CCITTFaxDecode", "JBIG2Decode"):
            notes.append(f"{name} is image data; text extraction not applicable")
            return b"", notes
        else:
            notes.append(f"unsupported filter {name}")
            return b"", notes
    if b"/DecodeParms" in header and b"/Predictor" in header:
        notes.append("predictor parameters present; fallback decoder does not apply them")
    return data, notes


def _strings_from_content(content: bytes) -> str:
    parts: list[str] = []
    pos = 0
    for m in _TEXT_OP_RX.finditer(content):
        segment = content[pos:m.start()]
        if _LINEBREAK_OP_RX.search(segment):
            parts.append("\n")
        op = m.group(0)
        if op.rstrip().endswith(b"TJ"):
            for s in _STRING_RX.findall(op):
                parts.append(_unescape_pdf_string(s[1:-1]).decode("cp1252", "replace"))
            for h in _HEX_RX.findall(op):
                parts.append(bytes.fromhex(re.sub(rb"\s", b"", h).decode()).decode("cp1252", "replace"))
        else:
            sm = _STRING_RX.search(op)
            if sm:
                parts.append(_unescape_pdf_string(sm.group(0)[1:-1]).decode("cp1252", "replace"))
            else:
                hm = _HEX_RX.search(op)
                if hm:
                    raw = bytes.fromhex(re.sub(rb"\s", b"", hm.group(1)).decode())
                    parts.append(raw.decode("utf-16-be", "replace") if len(raw) % 2 == 0
                                 else raw.decode("cp1252", "replace"))
        pos = m.end()
    return "".join(parts)


def _page_order(objects: dict[int, bytes]) -> tuple[list[int], str]:
    """Walk /Root -> /Pages -> /Kids. Fall back to object order, and say so."""
    root_pages = None
    for num, body in objects.items():
        if _CATALOG_RX.search(body):
            m = re.search(rb"/Pages\s+(\d+)\s+\d+\s+R", body)
            if m:
                root_pages = int(m.group(1))
                break
    if root_pages is not None:
        order: list[int] = []
        seen: set[int] = set()

        def walk(num: int) -> None:
            if num in seen or num not in objects:
                return
            seen.add(num)
            body = objects[num]
            if _TYPE_PAGE_RX.search(body):
                order.append(num)
                return
            kids = _KIDS_RX.search(body)
            if kids:
                for ref in _REF_RX.findall(kids.group(1)):
                    walk(int(ref))
        walk(root_pages)
        if order:
            return order, "page-tree"
    nums = [n for n, b in objects.items() if _TYPE_PAGE_RX.search(b)]
    return sorted(nums), "object-number-fallback"


def _fidelity(text: str) -> tuple[str, float]:
    if not text.strip():
        return "empty", 0.0
    printable = sum(1 for c in text if c.isprintable() or c.isspace())
    ratio = printable / len(text)
    letters = sum(1 for c in text if c.isalpha())
    letter_ratio = letters / max(len(text), 1)
    if ratio < 0.9 or letter_ratio < 0.35:
        return "low-glyph-mapping-suspected", round(ratio, 4)
    return "basic", round(ratio, 4)


def _font_mapping_evidence(objects: dict[int, bytes]) -> dict:
    """Can the builtin decoder actually map bytes to characters?

    A subset font with Identity-H encoding stores GLYPH IDS, not characters.
    Those bytes are perfectly printable ASCII, so a printable-ratio check calls
    them fine -- observed on a real 53-page PDF where the fallback produced
    confident nonsense. Without a ToUnicode CMap the mapping is unknowable, and
    the honest answer is to refuse the text rather than emit it.
    """
    fonts = [b for b in objects.values() if re.search(rb"/Type\s*/Font\b", b)]
    if not fonts:
        return {"fonts": 0, "tounicode": 0, "identity_h": 0, "decodable": False,
                "reason": "no font resources located"}
    tou = sum(1 for b in fonts if b"/ToUnicode" in b)
    ident = sum(1 for b in fonts if re.search(rb"/Identity-H|/Subtype\s*/Type0", b))
    simple = sum(1 for b in fonts
                 if re.search(rb"/Encoding\s*/(WinAnsiEncoding|MacRomanEncoding|StandardEncoding)", b))
    decodable = tou > 0 and ident == 0 or (ident == 0 and simple > 0)
    return {"fonts": len(fonts), "tounicode": tou, "identity_h": ident,
            "simple_encoding": simple, "decodable": bool(decodable),
            "reason": ("no ToUnicode CMap for a subset/Type0 font; byte values are glyph ids"
                       if not decodable else "standard encoding or ToUnicode present")}


def _looks_like_prose(text: str) -> bool:
    """Cheap second guard: real prose is mostly letters and spaces."""
    if len(text.strip()) < 40:
        return True
    core = sum(1 for c in text if c.isalpha() or c == " ")
    return core / len(text) >= 0.72


def extract_pdf(raw: bytes) -> dict:
    """Returns text plus per-page character spans into that text."""
    notes: list[str] = []
    pages: list[dict] = []
    adapter = ""
    page_texts: list[str] = []

    try:
        import io
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        for p in reader.pages:
            page_texts.append(p.extract_text() or "")
        adapter = "pypdf"
        fidelity = "library"
        if not any(t.strip() for t in page_texts):
            notes.append("no text layer found; a scanned page needs OCR")
    except ImportError:
        adapter = "builtin"
        objects = {int(m.group(1)): m.group(3) for m in _OBJ_RX.finditer(raw)}
        order, basis = _page_order(objects)
        notes.append(f"page order basis: {basis}")
        for num in order:
            body = objects[num]
            cm = _CONTENTS_RX.search(body)
            chunks: list[bytes] = []
            if cm:
                refs = _REF_RX.findall(cm.group(1))
                for ref in refs:
                    obj = objects.get(int(ref), b"")
                    data, sn = _decode_stream(obj)
                    notes.extend(sn)
                    chunks.append(data)
            content = b"\n".join(chunks)
            page_texts.append(_strings_from_content(content))
        fidelity, score = _fidelity("".join(page_texts))
        notes.append(f"printable ratio {score}")
        mapping = _font_mapping_evidence(objects)
        notes.append("font mapping: " + mapping["reason"])
        if not mapping["decodable"]:
            fidelity = "unreliable-no-tounicode"
        elif not _looks_like_prose("".join(page_texts)):
            fidelity = "low-glyph-mapping-suspected"
            notes.append("character distribution is not prose-like")
        if fidelity in ("unreliable-no-tounicode", "low-glyph-mapping-suspected"):
            notes.append("builtin decoder refused this text; install pypdf for a real reading")
    except Exception as exc:  # malformed PDF must not break the rule path
        return {"adapter": "none", "text": "", "pages": [], "page_count": 0,
                "fidelity": "failed", "notes": [f"{type(exc).__name__}: {exc}"],
                "capabilities": ocr_availability()}

    pieces: list[str] = []
    cursor = 0
    for i, t in enumerate(page_texts, start=1):
        norm = re.sub(r"\s+", " ", t).strip()
        if not norm:
            pages.append({"page": i, "char_start": cursor, "char_end": cursor, "chars": 0})
            continue
        if pieces:
            cursor += 1
        start = cursor
        pieces.append(norm)
        cursor += len(norm)
        pages.append({"page": i, "char_start": start, "char_end": cursor, "chars": len(norm)})
    text = " ".join(pieces)
    caps = ocr_availability()
    rejected = 0
    if fidelity in ("unreliable-no-tounicode", "low-glyph-mapping-suspected"):
        # Refuse rather than emit confident nonsense. The character count is kept
        # so a reviewer can see that bytes were read and deliberately discarded.
        rejected = len(text)
        text = ""
        pages = [{"page": p["page"], "char_start": 0, "char_end": 0, "chars": 0}
                 for p in pages]
    if not text.strip():
        notes.append("text extraction produced nothing usable; OCR status: " + caps["ocr"])
    return {"adapter": adapter, "text": text, "pages": pages,
            "page_count": len(page_texts), "fidelity": fidelity,
            "rejected_text_chars": rejected,
            "notes": notes, "capabilities": caps}


def page_for_span(pages: list[dict], start: int, end: int) -> list[int]:
    return [p["page"] for p in pages
            if p["chars"] and not (end <= p["char_start"] or start >= p["char_end"])]
