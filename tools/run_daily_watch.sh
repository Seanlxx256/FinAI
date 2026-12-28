#!/bin/bash
# Run the daily CA watcher (SEC + issuer Q4 feeds -> evidence ledger + digest).
#
# Manual:
#   source .env.ca-evidence 2>/dev/null || true
#   bash tools/run_daily_watch.sh --as-of 2026-12-16 --tickers BMY,AXP
#
# Cron (weekdays 07:05 Asia/Shanghai; adjust TZ/cwd for your host):
#   5 7 * * 1-5 cd /Users/slxx256/Desktop/QIS/runs/model-local/combined-ca && \
#     set -a && . ./.env.ca-evidence && set +a && \
#     bash tools/run_daily_watch.sh --as-of "$(date +\%F)" >> data/daily_watch/cron.log 2>&1
#
# Notes: checkpoints (SEC/Q4 URL watermarks) live in the ledger's `checkpoints` table;
# re-running the same as-of is idempotent. Digests go to data/daily_watch/<as-of>-<run_id>.{md,json} (plus latest.md).
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 -u tools/ca_daily_watch.py "$@"
