"""Portable SHA-256 comparisons for text checkouts with LF or CRLF newlines.

Several frozen GT manifests were generated on Windows (CRLF), while Git
checkouts on macOS/Linux contain the same text with LF.  The hashes in those
manifests describe content, not platform; compare the three representations
instead of treating a newline-only difference as tampering.  Binary files whose
bytes contain LF sequences are not normalised here.
"""
from __future__ import annotations

import hashlib
from pathlib import Path


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text_variants(data: bytes) -> set[str]:
    """Raw, LF-normalised, and CRLF-normalised SHA-256 of the same text."""
    lf = data.replace(b"\r\n", b"\n")
    return {
        sha256_bytes(data),
        sha256_bytes(lf),
        sha256_bytes(lf.replace(b"\n", b"\r\n")),
    }


def sha256_text_matches(path: str | Path, expected: str) -> bool:
    """True when expected matches the file's raw/LF/CRLF byte representation."""
    return expected in sha256_text_variants(Path(path).read_bytes())


def sha256_crlf_text(path: str | Path) -> str:
    """Canonical CRLF-normalised SHA-256 used for regenerated GT manifests."""
    data = Path(path).read_bytes().replace(b"\r\n", b"\n")
    return sha256_bytes(data.replace(b"\n", b"\r\n"))
