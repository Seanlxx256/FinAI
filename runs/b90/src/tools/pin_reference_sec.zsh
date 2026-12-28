#!/bin/zsh
set -eu
umask 077

root=$(cd -- "$(dirname -- "$0")/.." && pwd)
reference=${1:?Usage: zsh tools/pin_reference_sec.zsh /path/to/answers-online.json [/path/to/output]}
reference_dir=$(cd -- "$(dirname -- "$reference")" && pwd)
cohort=${reference_dir:t}
if [[ "$cohort" == ground-truth-reference-* ]]; then
  cohort="ground-truth-originals-${cohort#ground-truth-reference-}"
else
  cohort="$cohort-originals"
fi
out=${2:-"$root/runs/model-local/$cohort/sec"}
if [[ -z ${CA_EVIDENCE_HTTP_USER_AGENT:-} ]]; then
  read -rs 'project_contact?SEC project contact email: '
  print -r -- ""
  if [[ "$project_contact" != *@*.* || "$project_contact" == *[[:space:]]* ]]; then
    print -u2 -r -- 'Enter one valid project contact email.'
    exit 2
  fi
  export CA_EVIDENCE_HTTP_USER_AGENT="FinAI Research $project_contact"
  unset project_contact
fi

mkdir -p -- "$out"
print -r -- "Log: $out/run.log"
exec python3 "$root/tools/pin_documents.py" --reference "$reference" --sec-only \
  --cache-tree "$root/runs" --out "$out" >> "$out/run.log" 2>&1
