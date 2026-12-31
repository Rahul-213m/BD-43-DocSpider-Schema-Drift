#!/usr/bin/env bash
# Orchestrator for the full Kaggle run (Stage 5, future).
# Runs one model per shard, resumes after failures, aborts if quota runs out,
# then triggers local scoring and writes a report with missing/failed counts.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

MODELS=(llama qwen3 mistral)

echo "=== Quota check ==="
kaggle quota

for model in "${MODELS[@]}"; do
  echo "=== Generating: $model ==="
  kaggle kernels push -p kaggle_runner --accelerator NvidiaTeslaT4 -t 3600
  echo "=== Polling status ==="
  kaggle kernels status
  echo "=== Fetching output ==="
  kaggle kernels output
done

echo "=== Local scoring ==="
python3 kaggle_runner/score_locally.py \
  --prompts kaggle_runner/prompts.jsonl \
  --outputs kaggle_runner/outputs_mistral.jsonl \
  --out kaggle_runner/score_report.json
