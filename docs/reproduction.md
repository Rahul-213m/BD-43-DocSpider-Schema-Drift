# Reproduction Guide

This document provides step-by-step instructions for reproducing the BD-43 experiments from scratch.

---

## Prerequisites

### Hardware
- **Generation (Mistral)**: GPU with ≥14 GB VRAM (2× T4 used; 1× A10G/A100 also works)
- **Scoring/Evaluation**: CPU-only (local Ubuntu 24.04 tested), 16+ GB RAM recommended
- **MongoDB**: Local instance on `127.0.0.1:27017` (v8.2.7)

### Software
- Python 3.11+ (3.13 tested)
- Node.js 22+ (for `extract_gold.js`)
- MongoDB 8.2.7
- pip packages: see `requirements.txt` and `cloud_bundle/requirements-gpu.txt`

---

## 1. Environment Setup

### 1.1 Python Environment (Scoring)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r cloud_bundle/requirements.txt
# Installs: pymongo==4.20.3, numpy==2.2.6, pytest==9.0.2
```

### 1.2 GPU Environment (Generation) — Optional

```bash
python3.11 -m venv .venv-gpu
source .venv-gpu/bin/activate
pip install --upgrade pip
pip install -r cloud_bundle/requirements-gpu.txt
# Installs: torch==2.5.1, transformers==4.46.3, accelerate==1.2.1, ...
```

### 1.3 MongoDB

```bash
# Option A: Local (ensure_mongo.py starts mongod 8.2.7 on 127.0.0.1:27017)
python3 ensure_mongo.py

# Option B: Docker (cloud bundle)
cd cloud_bundle
./scripts/setup.sh
./scripts/verify.sh
```

---

## 2. Data Restoration (Required Before Scoring)

**The source data is NOT in this repository.** You must restore:

### 2.1 DocSpider Source Data
1. Download from DocSpider GitHub: https://github.com/arifgorkemozer/docspider
2. Place SQLite databases at expected path (e.g., `/path/to/spider_data/`)

### 2.2 Clean Database Archives
The `cloud_bundle/data/clean_databases/` directory (52 MB, `.archive.gz` files) is excluded.
- Checksums: `cloud_bundle/data/clean_databases.sha256`
- Manifest: `cloud_bundle/data/clean_databases_manifest.json`
- Restore using `cloud_bundle/scripts/restore.py` (requires MongoDB running)

### 2.3 Reference Dataset
`cloud_bundle/reference/dataset/` (5.8 MB) is excluded.
- Contains: `dev.json`, `train.json`, `collections.json`, `dev_gold.tsv`, `spider_nosql_dev.csv`
- Download from DocSpider repo or restore from backup

---

## 3. Full Pipeline (From Scratch)

### 3.1 Migrate SQLite → MongoDB
```bash
python3 scripts/revision/migrate_deterministic.py /path/to/spider_data --report out/migration_report.json
```

### 3.2 Extract & Normalize Gold Queries
```bash
node scripts/extract_gold.js <gold.json> out/gold_calls.json
python3 scripts/normalise_calls.py
```
Output: `out/gold_pipelines.json`

### 3.3 Inventory Fields
```bash
python3 scripts/inventory_fields.py
```
Output: `out/field_inventory.json`

### 3.4 Plan Drift (Grid)
```bash
python3 scripts/plan_grid.py
# Uses seed 20261228; writes results/task4-grid/plan_grid.json
```

### 3.5 Build Frozen Artifacts (Recommended Order)
```bash
# 1. Build frozen tasks + drift copies + freeze gold + instability
python3 scripts/revision/build_frozen.py

# This runs: migrate_deterministic → build_drift (per cell) → freeze_gold → step0_unstable
# Outputs in results/revision/frozen/
```

### 3.6 Build Prompts
```bash
python3 kaggle_runner/build_prompts.py
# Output: kaggle_runner/prompts.jsonl (614 dev prompts)
```

### 3.7 Generate Mistral Outputs (GPU Required)
```bash
# On GPU host with .venv-gpu activated
cd kaggle_runner
python3 generate.py --model mistral
# Output: outputs_mistral.jsonl (614 raw predictions)
```

### 3.8 Run Grid Evaluation
```bash
# 1. Validate with 2 databases (deterministic check)
python3 kaggle_runner/grid_eval.py --validate-2db \
  --validation-out results/revision/evaluation/grid_validation_2db.json

# 2. Run full grid (resumable; writes checkpoint)
python3 kaggle_runner/grid_eval.py --full

# 3. Regenerate reports from checkpoint
python3 kaggle_runner/grid_eval.py --report-only
```

### 3.9 Export CSV Results
```bash
python3 scripts/export_experiment_csv.py
# Output: results/csv/*.csv + README.md + export_validation.txt
```

---

## 4. Selective Reproduction

### 4.1 Re-run Only Reports (from Checkpoint)
```bash
python3 kaggle_runner/grid_eval.py --report-only
```

### 4.2 Re-run Only CSV Export
```bash
python3 scripts/export_experiment_csv.py
```

### 4.3 Run Controls Only (Cloud Bundle)
```bash
cd cloud_bundle
./scripts/run_controls.sh --out results/controls_tasks.json
./scripts/score.sh --predictions predictions/mistral_dev.jsonl --out results/mistral_dev_score.json
```

---

## 5. Running Tests

```bash
# Core tests
python3 -m pytest -q tests

# Revision tests (some skip if data excluded)
python3 -m pytest -q tests/revision

# Cloud bundle tests (skips if data excluded)
python3 -m pytest -q cloud_bundle/tests

# All tests
python3 -m pytest -q tests cloud_bundle/tests
```

**Note**: Tests that require excluded data (databases, DocSpider files) will be skipped with a message.

---

## 6. Regenerating Documentation

### 6.1 Regenerate Block Diagram
```bash
python3 report_materials/block_diagram.py
# Output: report_materials/block_diagram.png
```

### 6.2 Regenerate Final Analysis & Figures
```bash
# After grid_eval.py --full or --report-only
# Figures written to results/revision/evaluation/figures/
```

---

## 7. Key Artifacts & Expected Outputs

| Step | Output | Location |
|------|--------|----------|
| Migration | Migration report | `out/migration_report.json` |
| Gold pipelines | 4,605 pipelines | `out/gold_pipelines.json` |
| Field inventory | Per-db census | `out/field_inventory.json` |
| Drift plan (grid) | 260 cells | `results/task4-grid/plan_grid.json` |
| Frozen tasks | 4,601 tasks | `results/revision/frozen/frozen_tasks.json` |
| Frozen gold answers | 4,605 records | `results/revision/frozen/gold_answers_frozen.json` |
| Unstable flags | 1,078 tasks | `results/revision/frozen/unstable_flags.json` |
| NA cells | 3 retype cells | `results/revision/frozen/na_cells.json` |
| Prompts | 614 dev | `kaggle_runner/prompts.jsonl` |
| Mistral outputs | 614 predictions | `kaggle_runner/outputs_mistral.jsonl` |
| Grid checkpoint | 260 cells × tasks | `results/revision/evaluation/mistral_grid_full.jsonl` |
| Final report (JSON) | Aggregated accuracy | `results/revision/evaluation/mistral_grid_full_report.json` |
| Final report (MD) | Rendered tables | `results/revision/evaluation/mistral_grid_full_report.md` |
| Extended analysis | Taxonomy, CIs, stable-only | `results/revision/evaluation/mistral_grid_analysis.md` |
| Figures (4 PNGs) | Accuracy vs drift level | `results/revision/evaluation/figures/` |
| CSV exports (7) | Per-experiment | `results/csv/*.csv` |
| CSV README & validation | Documentation | `results/csv/README.md`, `export_validation.txt` |

---

## 8. Troubleshooting

| Issue | Resolution |
|------|------------|
| `pymongo` connection failed | Ensure `ensure_mongo.py` running; check `mongodb://127.0.0.1:27017` |
| `torch` not found (generation) | Activate `.venv-gpu`; install `requirements-gpu.txt` |
| `extract_gold.js` fails | Ensure Node.js 22+ and MongoDB running |
| Grid eval hangs | Check 10s timeout; MongoDB may be overloaded; reduce concurrency |
| Tests skip with "data excluded" | Restore `cloud_bundle/data/clean_databases/` and `cloud_bundle/reference/dataset/` |
| `project_complete.zip` / `submission.zip` missing | These are excluded backup archives; not needed for reproduction |

---

## 8. Minimal Reproduction (If Only Reports Needed)

If you only need to regenerate reports from the frozen checkpoint:

```bash
# 1. Ensure MongoDB running (not strictly needed for report-only)
python3 ensure_mongo.py

# 2. Regenerate reports from existing checkpoint
python3 kaggle_runner/grid_eval.py --report-only

# 3. Regenerate CSV exports
python3 scripts/export_experiment_csv.py
```

This requires only the frozen checkpoint `results/revision/evaluation/mistral_grid_full.jsonl` and its report JSON — no databases or model weights needed.