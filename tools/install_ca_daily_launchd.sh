#!/bin/bash
# Install/refresh the US Daily Watch LaunchAgent.
# It invokes the Python runner directly (not through bash) so on macOS only the
# configured Python binary needs Full Disk Access to reach a repo under ~/Desktop.
# Usage: bash tools/install_ca_daily_launchd.sh [--load]
set -euo pipefail
cd "$(dirname "$0")/.."
REPO="$(pwd -P)"
PYTHON_BIN="${CA_DAILY_PYTHON:-$(command -v python3 || true)}"
if [ -z "$PYTHON_BIN" ]; then echo "python3 not found; set CA_DAILY_PYTHON" >&2; exit 2; fi
DST="$HOME/Library/LaunchAgents/com.finai.ca-daily.plist"
mkdir -p "$HOME/Library/LaunchAgents" "$REPO/runs/ca-daily/us-daily-watch-v1/logs"
sed -e "s|__REPO__|$REPO|g" -e "s|__PYTHON__|$PYTHON_BIN|g" \
  config/ca-daily-us-218-v1/com.finai.ca-daily.plist.template > "$DST"
echo "wrote $DST (python=$PYTHON_BIN)"
if [ "${1:-}" = "--load" ]; then
  launchctl bootout "gui/$(id -u)" "$DST" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$DST"
  echo "loaded LaunchAgent com.finai.ca-daily"
fi
