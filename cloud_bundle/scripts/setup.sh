#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE="$ROOT/docker-compose.yml"

with_gpu=0
case "${1:-}" in
  --with-gpu) with_gpu=1; shift ;;
esac

docker compose -f "$COMPOSE" build app
docker compose -f "$COMPOSE" up -d --wait
docker compose -f "$COMPOSE" exec -T app python /bundle/scripts/restore.py
docker compose -f "$COMPOSE" exec -T app python /bundle/scripts/verify.py --skip-tests --out /bundle/results/setup_verification.json

if [[ "$with_gpu" == "1" ]]; then
  if ! command -v python3.11 >/dev/null 2>&1; then
    echo "python3.11 is required for the pinned GPU environment" >&2
    exit 1
  fi
  python3.11 -m venv "$ROOT/.venv-gpu"
  "$ROOT/.venv-gpu/bin/python" -m pip install --upgrade pip
  "$ROOT/.venv-gpu/bin/python" -m pip install -r "$ROOT/requirements-gpu.txt"
  "$ROOT/.venv-gpu/bin/python" -c "import torch, transformers; print(torch.__version__, transformers.__version__)"
fi

echo "Setup complete."
echo "Verify:  ./scripts/verify.sh"
echo "Generate: ./scripts/generate.sh --model mistral --prompt-style docspider --split dev --out predictions/mistral_dev.jsonl"
echo "Score:   ./scripts/score.sh --predictions predictions/mistral_dev.jsonl --out results/mistral_dev_score.json"
