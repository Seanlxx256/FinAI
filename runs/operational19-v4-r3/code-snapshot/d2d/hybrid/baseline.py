"""P0: reproducible engineering baseline, recorded before any code change.

Three things are captured and none of them is a claim about correctness:

* a manifest pinning code, data, environment and the exact commands run;
* the offline regression results, produced in an ISOLATED checkout so the
  project's own ``runs/`` and ``playbooks/`` are never rewritten (A01);
* a per-case failure taxonomy over the real cases, with a pointer to the
  attempt / document / reason that justifies each classification.

Read-only git inspection only. This module never stages, commits or pushes.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from ..model import to_json

# Checks whose output files must exist for the offline test suite to run.
_REQUIRED_RUN_FILES = ("comparison.json", "review_queue.csv", "freeze-v3.1.json")

# Offline by construction: unittest uses tmp dirs, sentinel-check reads the
# snapshot corpus, consistency reads README + comparison.json. None of the three
# opens a socket. Declared here so the manifest can state it rather than imply it.
CHECKS = (
    {"name": "unit_tests", "argv": [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-q"],
     "network": False, "writes": []},
    {"name": "sentinel_check", "argv": [sys.executable, "cli.py", "sentinel-check"],
     "network": False, "writes": ["runs/sentinel-check.json"]},
    {"name": "consistency", "argv": [sys.executable, "cli.py", "consistency"],
     "network": False, "writes": ["runs/consistency.json"]},
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _git(root: Path, *args: str) -> tuple[int, str]:
    try:
        p = subprocess.run(["git", *args], cwd=str(root), capture_output=True,
                           text=True, timeout=60)
        return p.returncode, p.stdout
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, f"git unavailable: {exc}"


def git_state(root: Path) -> dict:
    """HEAD plus a hash of the uncommitted work, so a reviewer can tell whether
    the tree they are reading is the tree that produced the results."""
    rc_head, head = _git(root, "rev-parse", "HEAD")
    rc_st, status = _git(root, "status", "--porcelain")
    _, diff = _git(root, "diff", "--no-color")
    _, staged = _git(root, "diff", "--cached", "--no-color")
    tracked = [l for l in status.splitlines() if l and not l.startswith("??")]
    untracked = [l[3:] for l in status.splitlines() if l.startswith("??")]
    return {
        "head_commit": head.strip() if rc_head == 0 else None,
        "git_available": rc_head == 0,
        "status_exit_code": rc_st,
        "dirty_tracked_paths": [l[3:] for l in tracked],
        "untracked_paths": untracked,
        "dirty_diff_hash": _sha_bytes((diff + staged).encode()) if (diff or staged) else None,
        "worktree_clean": not tracked and not untracked,
        "note": "read-only inspection; no staging, commit or push performed",
    }


def dataset_hash(root: Path) -> dict:
    p = root / "data" / "cases" / "cases.json"
    raw = p.read_bytes()
    cases = json.loads(raw).get("cases", [])
    return {
        "path": "data/cases/cases.json",
        "sha256": _sha_bytes(raw),
        "case_count": len(cases),
        "case_id_hash": _sha_bytes("\n".join(sorted(c["case_id"] for c in cases)).encode()),
    }


def snapshot_manifest_hash(root: Path) -> dict:
    """Hash the corpus WITHOUT re-reading 200 MB of bodies.

    Each snapshot already carries its own sha256 in the sidecar written at fetch
    time; hashing the sorted (path, sha256, bytes) triples pins the same corpus.
    Sidecars that are missing or unreadable are listed, not silently skipped.
    """
    base = root / "data" / "snapshots"
    rows, broken = [], []
    for body in sorted(base.rglob("*.body")):
        meta_p = body.with_suffix(".json")
        try:
            meta = json.loads(meta_p.read_text())
            rows.append(f"{body.relative_to(base)}|{meta['sha256']}|{meta['bytes']}")
        except (OSError, KeyError, json.JSONDecodeError):
            broken.append(str(body.relative_to(base)))
            rows.append(f"{body.relative_to(base)}|UNREADABLE|{body.stat().st_size}")
    return {
        "snapshot_count": len(rows),
        "unreadable_sidecars": broken,
        "manifest_sha256": _sha_bytes("\n".join(rows).encode()),
        "method": "sha256 over sorted (relpath, recorded sha256, byte length) triples",
    }


def code_hash(root: Path) -> dict:
    rows = []
    for p in sorted((root / "d2d").rglob("*.py")):
        rows.append(f"{p.relative_to(root)}|{_sha_bytes(p.read_bytes())}")
    for name in ("cli.py",):
        p = root / name
        if p.exists():
            rows.append(f"{name}|{_sha_bytes(p.read_bytes())}")
    return {"file_count": len(rows), "sha256": _sha_bytes("\n".join(rows).encode())}


def environment_info() -> dict:
    optional = {}
    for mod in ("pypdf", "lxml", "charset_normalizer", "chardet", "fitz",
                "PIL", "pytesseract", "playwright", "openai", "anthropic"):
        try:
            __import__(mod)
            optional[mod] = True
        except Exception:
            optional[mod] = False
    cred_names = sorted(k for k in os.environ
                        if any(t in k.upper() for t in
                               ("OPENAI", "ANTHROPIC", "AZURE_", "DASHSCOPE",
                                "DEEPSEEK", "MOONSHOT", "ARK_API", "CA_EVIDENCE_MODEL")))
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "optional_dependencies": optional,
        # Names only. Values are never read into a report, a log or a prompt.
        "model_credential_env_names_present": cred_names,
        "model_credentials_available": bool(cred_names),
        "third_party_required_by_core": False,
    }


def _isolated_checkout(root: Path, dest: Path) -> dict:
    """A throwaway tree that can run the CLI without touching the real outputs.

    ``cli.py`` resolves ROOT from ``__file__``, not from cwd, so changing the
    working directory alone would still write into the project's runs/. Code and
    the three read-only result files are copied; the snapshot corpus is symlinked
    because it is only ever read in replay mode.
    """
    for name in ("cli.py", "README.md"):
        shutil.copy2(root / name, dest / name)
    for name in ("d2d", "tests"):
        shutil.copytree(root / name, dest / name,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (dest / "runs").mkdir()
    copied = []
    for name in _REQUIRED_RUN_FILES:
        src = root / "runs" / name
        if src.exists():
            shutil.copy2(src, dest / "runs" / name)
            copied.append(name)
    os.symlink(root / "data", dest / "data", target_is_directory=True)
    # playbooks are copied, not linked: `train` deletes them, and even though we
    # do not run train here, a linked directory would make that a live hazard.
    shutil.copytree(root / "playbooks", dest / "playbooks")
    return {"copied_run_files": copied, "data_symlinked": True,
            "playbooks_copied": True, "isolation": "code+results copied, corpus symlinked read-only"}


def run_checks(root: Path, out_dir: Path) -> list[dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    with tempfile.TemporaryDirectory(prefix="ca-evidence-baseline-") as td:
        iso = Path(td) / "checkout"
        iso.mkdir()
        note = _isolated_checkout(root, iso)
        for chk in CHECKS:
            log = out_dir / f"{chk['name']}.log"
            proc = subprocess.run(chk["argv"], cwd=str(iso), capture_output=True,
                                  text=True, timeout=900)
            log.write_text(f"$ {' '.join(chk['argv'])}\ncwd: {iso}\n"
                           f"exit_code: {proc.returncode}\n\n"
                           f"--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}")
            rec = {"name": chk["name"], "command": " ".join(chk["argv"]),
                   "cwd": "<isolated checkout>", "isolation": note,
                   "network": chk["network"], "exit_code": proc.returncode,
                   "log": str(log.relative_to(out_dir.parent.parent.parent))
                   if out_dir.is_relative_to(root) else str(log),
                   "stdout_tail": proc.stdout.strip().splitlines()[-4:],
                   "stderr_tail": proc.stderr.strip().splitlines()[-4:]}
            for rel in chk["writes"]:
                produced = iso / rel
                if produced.exists():
                    dest = out_dir / Path(rel).name
                    shutil.copy2(produced, dest)
                    rec.setdefault("artifacts", []).append(dest.name)
            results.append(rec)
    return results


def build_manifest(root: Path, run_id: str, *, phase: str = "P0") -> dict:
    return {
        "run_id": run_id,
        "phase": phase,
        "started_at": _now(),
        "finished_at": None,
        "git": git_state(root),
        "code": code_hash(root),
        "dataset": dataset_hash(root),
        "snapshots": snapshot_manifest_hash(root),
        "split_version": "legacy-91-regression-only",
        "parser_version": None,
        "rule_version": "v3.3-frozen",
        "prompt_version": None,
        "schema_version": None,
        "model_id": None,
        "sampling_parameters": None,
        "feature_flags": {"ai_enabled": False, "ai_mode": "off",
                          "adaptive_retrieval": False, "market_profile": "US-only-implicit"},
        "budget_config": None,
        "price_table_version": None,
        "environment": environment_info(),
        "commands": [],
        "artifacts": [],
        "labeling_status": {
            "human_reviewed_cases": 0,
            "machine_attestation_cases": 7,
            "pending_review_cases": 16,
            "constructed_cases": 45,
            "scenario_unlabelled_cases": 23,
            "note": "no human sign-off exists; correctness baselines stay unverified",
        },
    }


def write_json(path: Path, payload: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(to_json(payload))
    return path