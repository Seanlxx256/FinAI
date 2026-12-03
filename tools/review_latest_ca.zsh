#!/bin/zsh
# One bounded live review on real captured public inputs; never echo a credential.
unsetopt XTRACE VERBOSE
set -eu
cd -- "${0:A:h:h}"
umask 077
ticker=${1:-AAPL}
[[ "$ticker" =~ '^[A-Z0-9.-]{1,12}$' && -f "reports/jglo-us-46/latest-2026-12-03/claims/$ticker.json" ]] || { print -u2 'No captured claim for this ticker'; exit 2; }
envfile=( ); [[ ! -f .env.ca-evidence ]] || envfile=(--model-env .env.ca-evidence)
[[ "$OSTYPE" != darwin* ]] || export CA_EVIDENCE_MODEL_TRANSPORT=macos_curl
if [[ ! -f .env.ca-evidence ]]; then
export CA_EVIDENCE_MODEL_ID="${CA_EVIDENCE_MODEL_ID:-gpt-4.1-mini}"
export CA_EVIDENCE_MODEL_ENDPOINT="${CA_EVIDENCE_MODEL_ENDPOINT:-https://api.openai.com/v1/chat/completions}"
fi
if ! python3 -c 'import sys;from pathlib import Path;from d2d.ai.config import configure;p=Path(".env.ca-evidence");sys.exit(configure(p if p.exists() else None)[0] is None)'; then
  [[ -t 0 ]] || { print -u2 'Use your own terminal for the hidden API key prompt.'; exit 2; }
  read -rs 'CA_EVIDENCE_MODEL_API_KEY?Model API key (hidden): ' </dev/tty
  print -u2 ''
  export CA_EVIDENCE_MODEL_API_KEY
fi
python3 tools/run_history_claims.py --ticker "$ticker" --audit-model "${envfile[@]}"
if [[ -f reports/jglo-us-46/latest-2026-12-03/build_report.py ]]; then
  python3 reports/jglo-us-46/latest-2026-12-03/build_report.py
  tools/build_latest_workbook.zsh
fi
