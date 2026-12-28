#!/bin/bash
# Rebuild Daily Watch webapp data, verify freshness, and commit/push daily files.
# Usage: bash tools/publish_daily_webapp.sh [--dry-run]
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHON_BIN="${CA_DAILY_PYTHON:-$(command -v python3)}"
"$PYTHON_BIN" tools/build_daily_webapp.py
"$PYTHON_BIN" tools/check_webapp_fresh.py
if [ "${1:-}" = "--dry-run" ]; then
  echo "dry-run: not committing"
  /usr/bin/git status --short -- reports/ca-daily webapp/daily.html webapp/daily.js webapp/daily_calendar.js webapp/daily_data.json webapp/daily_data.js
  exit 0
fi
/usr/bin/git add reports/ca-daily webapp/daily.html webapp/daily.js webapp/daily_calendar.js webapp/daily_data.json webapp/daily_data.js
if /usr/bin/git diff --cached --quiet; then
  echo "daily webapp data already up to date"
  exit 0
fi
SESSION=$("$PYTHON_BIN" -c 'import json; print(json.load(open("webapp/daily_data.json")).get("latest_session") or "")')
/usr/bin/git commit -q -m "Daily watch snapshot ${SESSION:-unknown}"
/usr/bin/git push origin "$(git rev-parse --abbrev-ref HEAD)"
