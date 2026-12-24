#!/bin/zsh
# Run the MSFT discovery case from a fresh cache, with terminal-only credentials.
unsetopt XTRACE VERBOSE
set -eu
setopt PIPE_FAIL
umask 077
cd -- "${0:A:h:h}"

if [[ -z "${CA_EVIDENCE_MODEL_API_KEY:-}" ]]; then
  if ! read -rs 'CA_EVIDENCE_MODEL_API_KEY?OpenAI API key: ' </dev/tty; then
    print -u2
    exit 2
  fi
  print -u2
fi
[[ -n "$CA_EVIDENCE_MODEL_API_KEY" ]] || exit 2
export CA_EVIDENCE_MODEL_API_KEY
export CA_EVIDENCE_MODEL_ID=gpt-6.1-sol
export CA_EVIDENCE_MODEL_ENDPOINT=https://api.openai.com/v1/chat/completions
export CA_EVIDENCE_MODEL_PROFILE=completion_tokens
if [[ "$(uname -s)" == Darwin ]]; then
  export CA_EVIDENCE_MODEL_TRANSPORT=macos_curl
else
  export CA_EVIDENCE_MODEL_TRANSPORT=python
fi

mkdir -p runs/model-local
run_root="$(mktemp -d "$PWD/runs/model-local/msft-openai-latest.XXXXXXXX")"
capture="$run_root/capture"
export CA_EVIDENCE_MODEL_USAGE_DB="$run_root/llm-usage.sqlite"
export CA_EVIDENCE_MODEL_PRICES="$PWD/data/model-prices.json"
unset BRAVE_SEARCH_API_KEY
model_config="$(mktemp "${TMPDIR:-/tmp}/ca-msft-model.XXXXXXXX")"
trap 'rm -f -- "$model_config"' EXIT

print -- "Log: $run_root/run.log"
{
  python3 tools/run_independent_discovery.py --ticker MSFT \
    --query latest-known --start 2026-06-06 --end 2026-12-02 \
    --research-policy agent --model required --model-env "$model_config" \
    --expected-model gpt-6.1-sol --web-search openai --search-index issuer \
    --max-model-calls 20 --max-model-tokens 80000 \
    --planner-max-calls 12 --planner-max-tokens 55000 \
    --research-rounds 3 --max-research-actions 12 \
    --max-research-plans 4 --max-research-seconds 120 \
    --max-filings 6 --max-docs 3 --max-ir-pages 4 \
    --max-ir-links 7 --max-archive-pages 2 --out "$capture" --progress &&
  python3 tools/audit_research_run.py --run "$capture" \
    --ledger "$CA_EVIDENCE_MODEL_USAGE_DB" --out "$run_root/audit.json"
} 2>&1 | tee "$run_root/run.log"
print -- "Sealed case: $capture/case-results.json"
