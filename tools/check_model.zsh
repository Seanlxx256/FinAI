#!/bin/zsh
# Reuse the shell's exported key, or read one for this invocation.
unsetopt XTRACE VERBOSE

cd -- "${0:A:h:h}" || exit 1
if [[ $# -eq 0 ]]; then
  action=(model-check --live)
elif [[ $# -eq 1 && "$1" == --sec-shadow ]]; then
  action=(sec-shadow-smoke --live-model)
elif [[ $# -eq 1 && ("$1" == --us-batch-recall || "$1" == --us-batch-binding || "$1" == --us-batch-terms) ]]; then
  action=("$1")
else
  print -u2 -- 'Usage: tools/check_model.zsh [--sec-shadow|--us-batch-recall|--us-batch-binding|--us-batch-terms]'
  exit 2
fi
if [[ -z "${CA_EVIDENCE_MODEL_API_KEY:-}" ]]; then
  if [[ ! -t 0 ]]; then
    print -u2 -- 'Export CA_EVIDENCE_MODEL_API_KEY or run this script in an interactive terminal.'
    exit 2
  fi
  if ! read -rs 'CA_EVIDENCE_MODEL_API_KEY?Model API key: ' </dev/tty; then
    print -u2 -- ''
    exit 2
  fi
  print -u2 -- ''
  if [[ -z "$CA_EVIDENCE_MODEL_API_KEY" ]]; then
    print -u2 -- 'No API key was entered.'
    exit 2
  fi
fi

export CA_EVIDENCE_MODEL_API_KEY
export CA_EVIDENCE_MODEL_ENDPOINT="${CA_EVIDENCE_MODEL_ENDPOINT:-https://api.openai.com/v1/chat/completions}"
export CA_EVIDENCE_MODEL_ID="${CA_EVIDENCE_MODEL_ID:-gpt-4.1-mini}"
export CA_EVIDENCE_MODEL_PROFILE="${CA_EVIDENCE_MODEL_PROFILE:-chat}"
if [[ "$OSTYPE" == darwin* ]]; then
  export CA_EVIDENCE_MODEL_TRANSPORT="${CA_EVIDENCE_MODEL_TRANSPORT:-macos_curl}"
else
  export CA_EVIDENCE_MODEL_TRANSPORT="${CA_EVIDENCE_MODEL_TRANSPORT:-python}"
fi
export PYTHONDONTWRITEBYTECODE=1

if [[ "${action[1]}" == --us-batch-terms ]]; then
  python3 implementation_handoff/us_batch_recall/replay.py --live-model \
    --output runs/model-local/us-batch-recall/terms-live.json
elif [[ "${action[1]}" == --us-batch-binding ]]; then
  python3 implementation_handoff/us_batch_recall/replay.py --live-model \
    --output runs/model-local/us-batch-recall/binding-live.json
elif [[ "${action[1]}" == --us-batch-recall ]]; then
  python3 implementation_handoff/us_batch_recall/replay.py --live-model \
    --output runs/model-local/us-batch-recall/live.json
else
  python3 cli.py "${action[@]}"
fi
