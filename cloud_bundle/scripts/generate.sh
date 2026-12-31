#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ -x "$ROOT/.venv-gpu/bin/python" ]]; then
  PYTHON="$ROOT/.venv-gpu/bin/python"
else
  PYTHON="${PYTHON:-python3}"
fi
cd "$ROOT"
"$PYTHON" scripts/generate.py "$@"
