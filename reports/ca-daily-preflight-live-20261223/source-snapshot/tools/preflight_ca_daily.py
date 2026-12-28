#!/usr/bin/env python3
"""Daily-only environment/config/source preflight; read-only outside --out.

The default run is offline: it checks parsers, daily config, model
configuration (without printing credentials), source-baseline fingerprints,
and optionally writes a source snapshot. `--network` and `--model-probe` are
explicit opt-ins; neither touches the main-flow ledger or outputs.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ca_daily_preflight import run_preflight  # noqa: E402


def _resolve(value):
    if value is None:
        return None
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True,
                        help="Daily preflight output directory (under reports/)")
    parser.add_argument("--model-env", type=Path,
                        help="Read-only CA_EVIDENCE_MODEL_* file; defaults to the 1215 file")
    parser.add_argument("--network", action="store_true",
                        help="Probe configured official sources; no model call")
    parser.add_argument("--model-probe", action="store_true",
                        help="Make one small model request using a temporary usage ledger")
    parser.add_argument("--snapshot", action="store_true",
                        help="Copy daily source/config files into out/source-snapshot")
    parser.add_argument("--baseline", type=Path, default=None,
                        help="Source-audit JSON used for hash comparison")
    parser.add_argument("--timeout", type=float, default=20.0)
    parser.add_argument("--user-agent", default="")
    args = parser.parse_args(argv)
    report = run_preflight(
        ROOT, _resolve(args.out) or args.out,
        model_env=_resolve(args.model_env),
        network=args.network,
        model_probe=args.model_probe,
        snapshot=args.snapshot,
        baseline=_resolve(args.baseline),
        timeout=args.timeout,
        user_agent=args.user_agent or None,
    )
    summary = {
        "ok": report["ok"],
        "failures": report["failures"],
        "warnings": report["warnings"],
        "network_probe": report["network_probe"],
        "model_probe": report["model_probe"],
        "out": str(_resolve(args.out) or args.out),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
