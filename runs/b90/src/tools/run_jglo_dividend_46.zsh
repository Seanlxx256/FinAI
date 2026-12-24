#!/bin/zsh
# Capture the JGLO 46 independently and open reference observations only after sealing.
set -eu
unsetopt XTRACE VERBOSE
setopt PIPE_FAIL
cd -- "${0:A:h:h}"
umask 077

typeset -a resume_options
resume_options=()
if (( $# == 0 )); then
  stamp="$(date -u +%Y%m%dT%H%M%SZ)"
  out="runs/model-local/jglo-dividend-46-$stamp"
  cutoff="$(TZ=America/New_York date +%F)"
elif (( $# == 2 )) && [[ "$1" == --resume && -f "$2/protocol.json" ]]; then
  out="$2"
  cutoff="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["window"][1])' "$out/protocol.json")"
  resume_options=(--resume)
else
  print -u2 -- 'Usage: zsh tools/run_jglo_dividend_46.zsh [--resume RUN_DIRECTORY]'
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

print -- "Saving 46-stock research to $out"
{
  python3 cli.py model-check --model-env .env.ca-evidence --live &&
  python3 tools/run_independent_discovery.py "${resume_options[@]}" \
    --symbols data/watchlists/jglo-us-46/universe.txt \
    --query latest-known --lookback-days 180 --end "$cutoff" --out "$out" --progress \
    --research-policy agent --search-index gdelt --model required --expected-model gpt-6.1-sol \
    --max-model-calls 320 --max-model-tokens 900000 --planner-max-calls 120 --planner-max-tokens 300000 \
    --research-rounds 4 --max-research-actions 12 --max-research-plans 4 --max-research-seconds 120 \
    --max-filings 6 --max-docs 3 --max-ir-pages 4 --max-ir-links 7 --max-archive-pages 2 &&
  { [[ -f "$out/audit.json" ]] || python3 tools/audit_research_run.py --run "$out" --out "$out/audit.json"; } &&
  { [[ -f "$out/score.json" ]] || python3 tools/score_research_outcomes.py --run "$out" \
      --reference reports/jglo-us-46/latest-2026-12-03/issuer-observations.json --out "$out/score.json"; } &&
  python3 tools/report_jglo_dividend_46.py --run "$out" \
    --reference reports/jglo-us-46/latest-2026-12-03/issuer-observations.json --out "$out/report-payload.json" &&
  {
    runtime="${CA_SPREADSHEET_RUNTIME:-$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/node}"
    work="$(mktemp -d /private/tmp/jglo-dividend-report.XXXXXXXX)"
    ln -s "$runtime/node_modules" "$work/node_modules"
    cp tools/build_jglo_dividend_46.mjs "$work/build.mjs"
    workbook="outputs/${out:t}/JGLO-46-dividend.xlsx"
    "$runtime/bin/node" "$work/build.mjs" "$out/report-payload.json" "$workbook" "$out/report-preview" &&
      print -- "Saved workbook to $PWD/$workbook"
  }
} 2>&1 | tee -a "$out.log"
