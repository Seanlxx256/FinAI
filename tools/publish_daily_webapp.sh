#!/bin/bash
# Rebuild Daily Watch webapp data, verify freshness, and commit/push daily files.
# Usage: bash tools/publish_daily_webapp.sh [--dry-run]
set -euo pipefail
cd "$(dirname "$0")/.."
python3 tools/build_daily_webapp.py
python3 tools/check_webapp_fresh.py
if [ "${1:-}" = "--dry-run" ]; then
  echo "dry-run: not committing"
  git status --short -- reports/ca-daily webapp/daily.html webapp/daily.js webapp/daily_data.json webapp/daily_data.js
  exit 0
fi
git add reports/ca-daily webapp/daily.html webapp/daily.js webapp/daily_data.json webapp/daily_data.js
if git diff --cached --quiet; then
  echo "daily webapp data already up to date"
  exit 0
fi
SESSION=$(python3 -c 'import json; print(json.load(open("webapp/daily_data.json")).get("latest_session") or "")')
git commit -m "Daily watch snapshot ${SESSION:-unknown}"
git push origin "$(git rev-parse --abbrev-ref HEAD)"
