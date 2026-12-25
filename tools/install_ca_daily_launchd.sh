#!/bin/bash
# Install/refresh the US Daily Watch LaunchAgent (09:30 Asia/Shanghai, Tue-Sat wrapper guard).
# Usage: bash tools/install_ca_daily_launchd.sh [--load]
set -euo pipefail
cd "$(dirname "$0")/.."
REPO="$(pwd -P)"
DST="$HOME/Library/LaunchAgents/com.finai.ca-daily.plist"
mkdir -p "$HOME/Library/LaunchAgents" "$REPO/runs/ca-daily/us-daily-watch-v1/logs"
sed "s|__REPO__|$REPO|g" config/ca-daily-us-218-v1/com.finai.ca-daily.plist.template > "$DST"
echo "wrote $DST"
if [ "${1:-}" = "--load" ]; then
  launchctl bootout "gui/$(id -u)" "$DST" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$DST"
  echo "loaded LaunchAgent com.finai.ca-daily"
fi
