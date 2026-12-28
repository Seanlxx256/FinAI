"""Versioned official source bytes and the legacy latest-by-URL cache."""
from contextlib import contextmanager
try:
    import fcntl
except ImportError:  # Windows: no advisory flock; single-process snapshots are still atomic.
    fcntl = None
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile


def url_base(directory, url):
    key = hashlib.sha256(url.encode()).hexdigest()
    return Path(directory) / key[:2] / key


def version_base(base, sha):
    if not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{64}", sha):
        raise ValueError("invalid snapshot digest")
    return base.parent / "versions" / base.name / sha


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as temp:
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(temp_name, path)
    finally:
        Path(temp_name).unlink(missing_ok=True)


@contextmanager
def write_lock(base):
    with base.with_suffix(".lock").open("a") as lock:
        if fcntl is not None:
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


@contextmanager
def read_lock(base):
    path = base.with_suffix(".lock")
    if not path.is_file():
        yield
        return
    with path.open("r") as lock:
        if fcntl is not None:
            fcntl.flock(lock, fcntl.LOCK_SH)
        yield


def preserve(base, raw, meta):
    """Keep the first authentic capture of this version, together with its transport metadata."""
    version = version_base(base.with_suffix(""), meta["sha256"])
    if hashlib.sha256(raw).hexdigest() != meta["sha256"]:
        raise ValueError("snapshot bytes differ from transport digest")
    body = version.with_suffix(".body")
    if not body.exists() or hashlib.sha256(body.read_bytes()).hexdigest() != meta["sha256"]:
        atomic_write(body, raw)
    sidecar = version.with_suffix(".json")
    if not sidecar.exists():
        atomic_write(sidecar, json.dumps(meta, indent=2).encode())
    return body


def _pinned_pair(directory, url, sha, *, supplied_raw=None):
    base = url_base(directory, url)
    version = version_base(base, sha)
    current = base.with_suffix(".json")
    if not current.is_file() and not version.with_suffix(".json").is_file():
        raise FileNotFoundError(current)
    with read_lock(base):
        meta = json.loads(current.read_bytes()) if current.exists() else {}
        if isinstance(meta,dict) and meta.get("sha256")==sha and supplied_raw is None:
            supplied_raw = base.with_suffix(".body").read_bytes()
    if not isinstance(meta, dict):
        raise ValueError("invalid snapshot sidecar")
    if meta.get("sha256") != sha:
        if not version.with_suffix(".json").is_file():
            raise ValueError("snapshot bytes differ from the queued digest")
        base = version
        meta = json.loads(base.with_suffix(".json").read_bytes())
    raw = base.with_suffix(".body").read_bytes() if supplied_raw is None else supplied_raw
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError("snapshot bytes differ from the queued digest")
    if meta.get("url") != url or meta.get("sha256") != sha:
        raise ValueError("snapshot sidecar does not match candidate provenance")
    return raw, meta, base.with_suffix(".body")


def pinned_pair(directory, url, sha, *, supplied_raw=None, recover_immutable=False):
    # A modified snapshot must still be REFUSED (see test_preserve_refresh...);
    # callers that can degrade must ask for recovery or catch the error.
    """Verify the requested pair. A formal reader can recover the exact immutable pair on disk."""
    try:
        return _pinned_pair(directory, url, sha, supplied_raw=supplied_raw)
    except (OSError, ValueError):
        if not recover_immutable or supplied_raw is not None:
            raise
        original = url_base(directory, url)
        archived = version_base(original, sha)
        # Never combine a broken latest-by-URL sidecar with an archived body.
        with read_lock(original):
            raw = archived.with_suffix(".body").read_bytes()
            meta = json.loads(archived.with_suffix(".json").read_bytes())
        if hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError("snapshot bytes differ from the queued digest")
        if not isinstance(meta, dict) or meta.get("url") != url or meta.get("sha256") != sha:
            raise ValueError("snapshot sidecar does not match candidate provenance")
        return raw, meta, archived.with_suffix(".body")
