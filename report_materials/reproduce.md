# Reproduce

All commands are from the project root unless noted. Databases and source
Spider data files are excluded from this submission; restore them to MongoDB
`mongodb://127.0.0.1:27017` before rerunning scoring.

## 1. Install and test
```bash
python3 -m pip install -r cloud_bundle/requirements.txt
python3 -m pytest -q tests cloud_bundle/tests
```
GPU generation environment (optional; only needed to regenerate raw outputs):
```bash
python3.11 -m venv .venv-gpu
.venv-gpu/bin/pip install -r cloud_bundle/requirements-gpu.txt
```

## 2. Start/verify MongoDB (when database archives are available)
```bash
python3 ensure_mongo.py
cd cloud_bundle && ./scripts/setup.sh && ./scripts/verify.sh
```
The cloud bundle setup/verify scripts require the excluded `cloud_bundle/data/clean_databases/` archives and restored databases.

## 3. Generate raw Mistral outputs (optional; included outputs already exist)
From `kaggle_runner/` on a GPU host, or follow `KAGGLE_PROCEDURE.md`:
```bash
python3 generate.py --model mistral
```
The recorded generation protocol is float16, greedy decoding (`temperature=0.0`, `do_sample=False`), `max_new_tokens=512`, seed 42, model `mistralai/Mistral-7B-Instruct-v0.2`.

## 4. Validate, run the full grid, and regenerate the report
With clean databases present in local MongoDB and no legacy temporary databases:
```bash
python3 kaggle_runner/grid_eval.py --validate-2db \
  --validation-out results/revision/evaluation/grid_validation_2db.json
python3 kaggle_runner/grid_eval.py --full
python3 kaggle_runner/grid_eval.py --report-only
```
`--full` writes the resumable checkpoint `results/revision/evaluation/mistral_grid_full.jsonl` and the final JSON/Markdown report; it verifies deterministic selected ids and stops on unexplained mismatches. Existing generated reports/figures are included; `mistral_grid_analysis.md` and the four figures in `results/revision/evaluation/figures/` are derived from the saved `mistral_grid_full_report.json` and checkpoint without rerunning queries.

## 5. Control/cloud bundle commands (when data archives are supplied)
```bash
cd cloud_bundle
./scripts/run_controls.sh --out results/controls_tasks.json
./scripts/score.sh --predictions predictions/mistral_dev.jsonl --out results/mistral_dev_score.json
```
