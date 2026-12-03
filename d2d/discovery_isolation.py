"""Catch accidental evaluation-data access in a Python discovery run. Not an OS sandbox."""
from contextlib import contextmanager
from contextvars import ContextVar
import os
from pathlib import Path
import sys
from urllib.parse import unquote, urlsplit

_policy = ContextVar("discovery_read_isolation",default=None)
_installed=False

class EvaluationInputAccess(RuntimeError):
    pass

def _check(event,args):
    policy=_policy.get()
    if not policy or event not in {"open","sqlite3.connect","os.listdir","os.scandir"} or not args:return
    value=args[0]
    if not isinstance(value,(bytes,str,os.PathLike)):return
    name=os.fsdecode(value)
    if name==":memory:":return
    if event=="sqlite3.connect" and name.startswith("file:"):
        name=unquote(urlsplit(name).path)
    p=Path(name).resolve()
    forbidden,run_root,ledger=policy
    if p==ledger or p.is_relative_to(run_root):return
    if any(p.is_relative_to(d) for d in forbidden):
        raise EvaluationInputAccess(f"discovery cannot access evaluation or shared run data: {p.name}")

@contextmanager
def isolated_inputs(project,run_root,ledger=None):
    global _installed
    root=Path(project).resolve()
    if not _installed:sys.addaudithook(_check);_installed=True
    protected=('reports','outputs','implementation_handoff','tests','data/snapshots','data/cases','runs')
    token=_policy.set((tuple(root/p for p in protected),Path(run_root).resolve(),
                       Path(ledger).resolve() if ledger else None))
    try:yield
    finally:_policy.reset(token)
