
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
sys.argv = ["tools/run_independent_discovery.py", *sys.argv[1:]]
print("Windows research launcher: file locks, closed-file atomic replacement, reviewer authentication disabled", flush=True)
runpy.run_path(sys.argv[0], run_name="__main__")

