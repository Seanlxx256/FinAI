
import contextlib
import msvcrt
import os
from pathlib import Path
import runpy
import sys
import tempfile
import types

def flock(file, mode):
    if mode & 8:
        msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK if mode & 4 else msvcrt.LK_LOCK, 1)

def no_unix_reviewer(*args):
    raise RuntimeError("Unix reviewer authentication is unavailable in this research-only Windows run")

sys.modules["fcntl"] = types.SimpleNamespace(flock=flock, LOCK_EX=2, LOCK_SH=1, LOCK_NB=4, LOCK_UN=8)
sys.modules["pwd"] = types.SimpleNamespace(getpwuid=no_unix_reviewer)
sys.path.insert(0, str(Path.cwd()))
from d2d import snapshots

def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            name = stream.name
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if name is not None:
            Path(name).unlink(missing_ok=True)

snapshots.atomic_write = atomic_write
from d2d.net import _HOST_MIN_INTERVAL
for host in ("www.sec.gov", "data.sec.gov"):
    _HOST_MIN_INTERVAL[host] = max(1.2, _HOST_MIN_INTERVAL.get(host, 0))
from d2d.ai.client import EnvHttpClient
import json
import re

original_provider_usage = EnvHttpClient._provider_usage

def record_provider_error(self, payload, latency):
    error = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(error, dict):
        safe = {}
        for name in ("code", "type"):
            value = error.get(name)
            if isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", value):
                safe[name] = value
        if safe:
            print("OPENAI_ERROR_METADATA " + json.dumps(safe, sort_keys=True), flush=True)
    return original_provider_usage(self, payload, latency)

EnvHttpClient._provider_usage = record_provider_error


sys.argv = ["tools/run_independent_discovery.py", *sys.argv[1:]]
print("Windows research launcher: file locks, closed-file atomic replacement, reviewer authentication disabled", flush=True)
runpy.run_path(sys.argv[0], run_name="__main__")

