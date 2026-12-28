#!/bin/bash
# Refresh webapp data from the latest run, commit it if changed, then push.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 tools/refresh_webapp.py
if ! git diff --quiet -- webapp/data.json webapp/data.js webapp/index.html data/webapp-run.json; then
  git add webapp/data.json webapp/data.js webapp/index.html data/webapp-run.json
  git commit -m "Refresh webapp data from latest dividend run"
  echo "Committed webapp data refresh."
else
  echo "webapp data already up to date."
fi
git push origin "$(git rev-parse --abbrev-ref HEAD)" "$@"
