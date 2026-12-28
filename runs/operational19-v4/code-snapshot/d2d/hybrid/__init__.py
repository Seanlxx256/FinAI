"""Hybrid rule+AI work packages (handoff P0-P2).

Everything here is ADDITIVE. The frozen rule pipeline under ``d2d/`` keeps its
behaviour; new artefacts land in ``runs/hybrid/<run_id>/`` so no historical
snapshot, playbook or frozen result is ever overwritten (acceptance A01).
"""

RUN_SCHEMA_VERSION = "hybrid-run-1"