#!/bin/zsh
# Reuse the shell's exported key, or read one for this invocation.
unsetopt XTRACE VERBOSE

cd -- "${0:A:h:h}" || exit 1
if [[ $# -eq 0 ]]; then
  action=(model-check --live)
elif [[ $# -eq 1 && "$1" == --sec-shadow ]]; then
  action=(sec-shadow-smoke --live-model)
else
  print -u2 -- 'Usage: tools/check_model.zsh [--sec-shadow]'
  exit 2
fi
if [[ -z "${QIS_MODEL_API_KEY:-}" ]]; then
  if [[ ! -t 0 ]]; then
    print -u2 -- 'Export QIS_MODEL_API_KEY or run this script in an interactive terminal.'
    exit 2
  fi
  if ! read -rs 'QIS_MODEL_API_KEY?OpenAI API key: ' </dev/tty; then
    print -u2 -- ''
    exit 2
  fi
  print -u2 -- ''
  if [[ -z "$QIS_MODEL_API_KEY" ]]; then
    print -u2 -- 'No API key was entered.'
    exit 2
  fi
fi

export QIS_MODEL_API_KEY
export QIS_MODEL_ENDPOINT=https://api.openai.com/v1/chat/completions
export QIS_MODEL_ID=gpt-4.1-mini
export QIS_MODEL_PROFILE=chat
export QIS_MODEL_TRANSPORT=macos_curl
export PYTHONDONTWRITEBYTECODE=1

python3 cli.py "${action[@]}"
