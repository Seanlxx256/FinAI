#!/usr/bin/env bash
# Cron wrapper: minimal CA ops monitor (read-only over committed artifacts).
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 tools/ca_ops_report.py "$@"
