#!/bin/zsh
# Compare live research policies, or replay the same sealed public responses.
set -eu
unsetopt XTRACE VERBOSE
setopt PIPE_FAIL
cd -- "${0:A:h:h}"

if (( $# > 1 )); then
  print -u2 -- 'Usage: zsh tools/compare_dividend_feedback.zsh [sealed-capture]'
  exit 2
fi
capture="${1:-}"
if [[ -n "$capture" && ! -f "$capture/predictions.sha256" ]]; then
  print -u2 -- "Capture is not sealed: $capture"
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
out="runs/model-local/dividend-feedback-comparison-$stamp"
mkdir "$out"
print -- "Saving comparison to $PWD/$out"

run_comparison() {
  local -a args model_args
  args=(--symbols data/watchlists/us-dividend-feedback-holdout/universe.txt
        --start 2026-07-15 --end 2026-08-25 --search-index gdelt
        --max-research-actions 8 --max-research-seconds 95 --research-rounds 3 --max-model-calls 18 --max-model-tokens 72000
        --planner-max-calls 6 --planner-max-tokens 24000)
  local runner=tools/run_independent_discovery.py
  local -a rule_args=(--model off)
  model_args=(--model required --expected-model gpt-6.1-sol)
  if [[ -n "$capture" ]]; then
    runner=tools/replay_ticker_research.py
    args+=(--source "$capture")
    rule_args=()
    model_args=(--openai-model gpt-6.1-sol)
  fi
  python3 "$runner" "${args[@]}" "${rule_args[@]}" --out "$out/rules" --research-policy rules &&
    python3 "$runner" "${args[@]}" "${model_args[@]}" --out "$out/menu" --planning-trigger menu &&
    python3 "$runner" "${args[@]}" "${model_args[@]}" --out "$out/evidence" --planning-trigger evidence || return $?
  local arm
  for arm in rules menu evidence; do
    python3 tools/audit_research_run.py --run "$out/$arm" --out "$out/$arm/audit.json" &&
      python3 tools/score_research_outcomes.py --run "$out/$arm" --out "$out/$arm/score.json" \
        --reference reports/active-research-agent/feedback-holdout-positives.json \
        --negative-reference reports/active-research-agent/feedback-holdout-negatives.json || return $?
  done
}

run_comparison 2>&1 | tee "$out/run.log"
