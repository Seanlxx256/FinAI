#!/bin/zsh
# Six-stock development prerun using the same workflow as the 46-stock runner.
set -eu
unsetopt XTRACE VERBOSE
cd -- "${0:A:h:h}"
if (( $# != 0 )); then
  print -u2 -- 'Usage: zsh tools/prerun_dividend_agent.zsh'
  exit 2
fi
if [[ -z "${CA_EVIDENCE_MODEL_API_KEY:-}" ]]; then
  read -rs 'CA_EVIDENCE_MODEL_API_KEY?OpenAI API key: ' </dev/tty || exit 2
  print -u2
fi
[[ -n "$CA_EVIDENCE_MODEL_API_KEY" ]] || exit 2
export CA_EVIDENCE_MODEL_API_KEY
export CA_EVIDENCE_MODEL_ID=gpt-6.1-sol
export CA_EVIDENCE_MODEL_ENDPOINT=https://api.openai.com/v1/chat/completions
export CA_EVIDENCE_MODEL_PROFILE=completion_tokens
export CA_EVIDENCE_MODEL_TRANSPORT=macos_curl
umask 077
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
out="runs/model-local/dividend-prerun-$stamp"
log="$out.log"
print -- "Saving run to $PWD/$out"
{
  python3 cli.py model-check --model-env .env.ca-evidence --live &&
  python3 tools/run_independent_discovery.py \
    --ticker CVX --ticker DUK --ticker ITW --ticker JPM --ticker KO --ticker PEP \
    --start 2026-09-05 --end 2026-12-02 --out "$out" \
    --research-policy agent --search-index gdelt --model required --expected-model gpt-6.1-sol \
    --max-model-calls 18 --max-model-tokens 72000 --planner-max-calls 6 --planner-max-tokens 24000 \
    --max-research-actions 8 --max-research-seconds 95 &&
  python3 tools/audit_research_run.py --run "$out" --out "$out/audit.json"
} 2>&1 | tee "$log"
exit "${pipestatus[1]}"
