#!/bin/zsh
# Keep the project key in this invocation and write results under runs/model-local.
set -eu
unsetopt XTRACE VERBOSE
cd -- "${0:A:h:h}"
case "$#" in
  0) ;;
  1) [[ "$1" == --reading-only ]] || exit 2 ;;
  3) [[ "$1" == --reading-only && "$2" == --capture ]] || exit 2 ;;
  *) exit 2 ;;
esac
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
exec python3 tools/benchmark_research_models.py --arm sol --out "runs/model-local/benchmark-sol-$stamp" "$@"
