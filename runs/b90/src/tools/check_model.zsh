#!/bin/zsh
# Reuse the shell's exported key, or read one for this invocation.
unsetopt XTRACE VERBOSE

cd -- "${0:A:h:h}" || exit 1
if [[ $# -eq 0 ]]; then
  action=(model-check --live)
elif [[ $# -eq 1 && "$1" == --list-models ]]; then
  action=(--list-models)
elif [[ $# -eq 1 && "$1" == --sec-shadow ]]; then
  action=(sec-shadow-smoke --live-model)
elif [[ $# -eq 1 && ("$1" == --us-batch-recall || "$1" == --us-batch-binding || "$1" == --us-batch-terms) ]]; then
  action=("$1")
else
  print -u2 -- 'Usage: tools/check_model.zsh [--list-models|--sec-shadow|--us-batch-recall|--us-batch-binding|--us-batch-terms]'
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

if [[ "${action[1]}" == --list-models ]]; then
  python3 - <<'PY'
import json
import os
from pathlib import Path
import subprocess
import tempfile
from datetime import datetime, timezone

key = os.environ.pop("CA_EVIDENCE_MODEL_API_KEY")
if not key.isascii() or any(not 33 <= ord(c) <= 126 for c in key):
    raise SystemExit("Invalid API key format.")
reply = subprocess.run(
    ["/usr/bin/curl", "--disable", "--silent", "--show-error", "--fail",
     "--max-time", "20", "--header", "@-", "https://api.openai.com/v1/models"],
    input=f"Authorization: Bearer {key}\n", capture_output=True, text=True,
)
if reply.returncode:
    import re
    status = re.search(r"returned error: (\d{3})\b", reply.stderr)
    reason = f"HTTP {status.group(1)}" if status else f"curl exit {reply.returncode}"
    raise SystemExit(f"Model list request failed ({reason}).")
try:
    data = json.loads(reply.stdout)
    ids = sorted({item["id"] for item in data["data"] if isinstance(item["id"], str)})
except (ValueError, TypeError, KeyError):
    raise SystemExit("OpenAI returned an invalid model list.")
directory = Path("runs/model-local")
directory.mkdir(mode=0o700, parents=True, exist_ok=True)
stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
with tempfile.NamedTemporaryFile(dir=directory, prefix=f"model-list-{stamp}-", suffix=".json",
                                 mode="w", encoding="utf-8", delete=False) as log:
    json.dump({"endpoint": "api.openai.com", "model_ids": ids}, log, indent=2)
    log.write("\n")
    print(f"Saved report: {Path(log.name).resolve()}")
print("\n".join(ids))
PY
elif [[ "${action[1]}" == --us-batch-terms ]]; then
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
