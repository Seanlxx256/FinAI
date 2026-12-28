#!/bin/zsh
set -eu
cd -- "${0:A:h:h}"
runtime="${CODEX_WORKSPACE_DEPENDENCIES:-$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies}"
work=$(mktemp -d "${TMPDIR:-/tmp}/ca-history-sheet.XXXXXXXX")
ln -s "$runtime/node/node_modules" "$work/node_modules"
cp reports/jglo-us-46/latest-2026-12-03/build_workbook.mjs "$work/build.mjs"
"$runtime/node/bin/node" "$work/build.mjs"
