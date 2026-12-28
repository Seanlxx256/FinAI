#!/bin/bash
# US Daily Watch batch wrapper (manual only since 2026-12-25; LaunchAgent disabled).
# The Tue-Sat guard covers Mon-Fri US sessions; override with CA_DAILY_FORCE=1.
# Manual: bash tools/run_ca_daily_batch.sh --as-of 2026-12-24
set -euo pipefail
cd "$(dirname "$0")/.."
# Guard: Tue-Sat only (date +%u: Mon=1 ... Sun=7). CA_DAILY_FORCE=1 bypasses.
explicit_date=0
for arg in "$@"; do
  case "$arg" in --as-of|--as-of=*) explicit_date=1 ;; esac
done
if [ "${CA_DAILY_FORCE:-0}" != "1" ] && [ "$explicit_date" = 0 ]; then
  dow=$(date +%u)
  if [ "$dow" -lt 2 ] || [ "$dow" -gt 6 ]; then
    echo "[daily] skipped on weekday $dow (US session off); set CA_DAILY_FORCE=1 to force"
    exit 0
  fi
fi
if [ -f .env.ca-evidence ]; then
  set -a; . ./.env.ca-evidence; set +a
fi
mkdir -p runs/ca-daily/us-daily-watch-v1/logs
PYTHON_BIN="${CA_DAILY_PYTHON:-/Library/Frameworks/Python.framework/Versions/3.14/bin/python3}"
if [ ! -x "$PYTHON_BIN" ]; then PYTHON_BIN="$(command -v python3 || true)"; fi
exec "$PYTHON_BIN" -u tools/run_ca_daily_batch.py "$@"
