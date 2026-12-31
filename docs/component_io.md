# Component I/O Specification

This document specifies the input/output formats, required fields, and execution commands for every major component in the BD-43 pipeline.

---

## 1. Data Preparation Components

### 1.1 SQLite → MongoDB Migration

| Aspect | Details |
|--------|---------|
| **Script** | `scripts/revision/migrate_deterministic.py` |
| **Input** | DocSpider SQLite databases (`/path/to/spider_data/`) |
| **Output** | MongoDB databases on `mongodb://127.0.0.1:27017` |
| **Key Parameters** | `--report out/migration_report.json` |
| **Output Fields** | `out/migration_report.json`: `{databases, collections, documents, errors}` |
| **Command** | `python3 scripts/revision/migrate_deterministic.py /path/to/spider_data --report out/migration_report.json` |

### 1.2 Gold Query Extraction

| Aspect | Details |
|--------|---------|
| **Script** | `scripts/extract_gold.js` (Node.js) |
| **Input** | DocSpider gold JSON (`gold.json`) |
| **Output** | `out/gold_calls.json` — recorded shell call structures |
| **Command** | `node scripts/extract_gold.js <gold.json> out/gold_calls.json` |

### 1.3 Gold Pipeline Normalization

| Aspect | Details |
|--------|---------|
| **Script** | `scripts/normalise_calls.py` |
| **Input** | `out/gold_calls.json` |
| **Output** | `out/gold_pipelines.json` — 4,605 normalized aggregation pipelines |
| **Pipeline Format** | `{question_id, split, db_id, coll, method, pipeline[], reads[]}` |
| **Command** | `python3 scripts/normalise_calls.py` |

### 1.4 Field Inventory

| Aspect | Details |
|--------|---------|
| **Script** | `scripts/inventory_fields.py` |
| **Input** | `out/gold_pipelines.json`, MongoDB collections |
| **Output** | `out/field_inventory.json` — per-db field/type census |
| **Command** | `python3 scripts/inventory_fields.py` |

---

## 2. Drift Generation Components

### 2.1 Drift Planning (Single-Drift / Grid)

| Aspect | Details |
|--------|---------|
| **Script** | `scripts/plan_drift.py` (single-drift), `scripts/plan_grid.py` (grid) |
| **Input** | `out/field_inventory.json`, `out/gold_pipelines.json` |
| **Parameters** | Seed (`20261228`), target levels (10/30/50), operators (rename/renest/retype/remove) |
| **Output** | `results/task4-grid/plan_grid.json` (grid), `out/drift_plan.json` (single-drift) |
| **Plan Format** | `{db_id, op, field, level, target_share, actual_share, selected_ids_sha256, n_docs, n_v2}` |
| **Command** | `python3 scripts/plan_grid.py` |

### 2.2 Drift Application

| Aspect | Details |
|--------|---------|
| **Script** | `scripts/build_drift.py` (single-drift), `scripts/revision/build_frozen.py` (grid) |
| **Input** | Drift plan, pristine MongoDB databases |
| **Operation** | Copy DB → `<db>__drift`, apply HMAC-selected document mutations |
| **Output** | Drifted databases + `__drift_meta` collection |
| **Mutation Check** | Verifies exactly intended documents modified |
| **Command** | `python3 scripts/revision/build_frozen.py` (part of frozen pipeline) |

---

## 3. Gold Freezing & Instability

### 3.1 Freeze Gold Answers

| Aspect | Details |
|--------|---------|
| **Script** | `scripts/revision/freeze_gold.py` |
| **Input** | Pristine DBs, `out/gold_pipelines.json` |
| **Parameters** | 60s timeout, 120s retry, max rows 50k |
| **Output** | `results/revision/frozen/gold_answers_frozen.json` |
| **Record Format** | `{split, question_id, db_id, coll, pub/ours digests, attempt times, errors}` |
| **Command** | `python3 scripts/revision/freeze_gold.py` |

### 3.2 Instability Detection

| Aspect | Details |
|--------|---------|
| **Script** | `scripts/revision/step0_unstable.py` |
| **Input** | `gold_answers_frozen.json`, pristine DBs |
| **Operation** | Two pristine runs per task; compare results |
| **Labels** | Observed: `pristine_repeat_diff`, `undrifted_copy_diff`, `sort_tie_on_drift`<br>Potential: `order_dependent_operator`, `sort_tie_risk`, `nested_sort_unverified` |
| **Output** | `results/revision/frozen/unstable_flags.json` |
| **Command** | `python3 scripts/revision/step0_unstable.py` |

---

## 4. Query Rewriting

### 4.1 Gold Query Rewriter

| Aspect | Details |
|--------|---------|
| **Script** | `scripts/rewrite.py` (core), `scripts/revision/rules.py` (classification) |
| **Class** | `Rewriter(schema, collection)` |
| **Method** | `rewrite(pipeline, collection)` → rewritten pipeline |
| **Operations** | Rename: field substitution<br>Renest: path substitution<br>Retype: `$toString`/`$toInt` injection<br>Remove: no rewrite (aware = stale) |
| **Verification** | `scripts/revision/results.py` — compare rewritten vs. clean gold on drifted DB |
| **Output** | `results/task2-rewrite/tasks.json` |

---

## 5. Model Inference

### 5.1 Prompt Building

| Aspect | Details |
|--------|---------|
| **Script** | `kaggle_runner/build_prompts.py` |
| **Input** | `frozen_tasks.json`, `gold_answers_frozen.json`, `unstable_flags.json`, `dev.json`, `collections.json` |
| **Output** | `kaggle_runner/prompts.jsonl` (614 records) |
| **Record Format** | `{id, database, question, schema, prompt, hash, split, op, coll, field, lossy, unstable, unstable_type, primary_cause, n_gold}` |
| **Command** | `python3 kaggle_runner/build_prompts.py` |

### 5.2 Mistral Generation

| Aspect | Details |
|--------|---------|
| **Script** | `kaggle_runner/generate.py` |
| **Input** | `prompts.jsonl`, model weights (HF hub) |
| **Parameters** | `--model mistral` (also supports `llama`, `qwen`) |
| **Generation Config** | float16, max_new_tokens=512, temperature=0.0, do_sample=False, seed=42, device_map="auto" |
| **Output** | `kaggle_runner/outputs_mistral.jsonl` |
| **Record Format** | `{id, model, model_id, raw, prompt_hash, seconds}` |
| **Command** | `python3 kaggle_runner/generate.py --model mistral` (on GPU) |

---

## 6. Evaluation & Scoring

### 6.1 Grid Evaluation (Mistral + Controls)

| Aspect | Details |
|--------|---------|
| **Script** | `kaggle_runner/grid_eval.py` |
| **Input** | `prompts.jsonl`, `outputs_mistral.jsonl`, `gold_answers_frozen.json`, drift plan, MongoDB |
| **Modes** | `--validate-2db` (2-db deterministic check), `--full` (resumable grid), `--report-only` (regenerate reports) |
| **Validation** | `--validation-out results/revision/evaluation/grid_validation_2db.json` |
| **Scoring** | Parser → sandbox execution → two comparators → error classification |
| **Timeout** | 10,000 ms per query, max 50,000 rows |
| **Output** | Checkpoint: `results/revision/evaluation/mistral_grid_full.jsonl` (append-only, resumable) |
| **Report** | `results/revision/evaluation/mistral_grid_full_report.json` + `.md` |
| **Commands** | |
| | `python3 kaggle_runner/grid_eval.py --validate-2db --validation-out results/revision/evaluation/grid_validation_2db.json` |
| | `python3 kaggle_runner/grid_eval.py --full` |
| | `python3 kaggle_runner/grid_eval.py --report-only` |

### 6.2 Two Comparators

| Comparator | Rule |
|------------|-------|
| **Published** (DocSpider) | Drop `_id` if ObjectId/compound; rewrite `_id:null`→"null"; keep scalar `_id`; compare rows in order |
| **Stricter / Ours** | Keep all `_id`; compare full documents in order |

### 6.3 Error Classification (`scripts/revision/rules.py`)

| Label | Precedence | Condition |
|-------|------------|-----------|
| `execution error` | 1 | Prediction fails on drifted DB |
| `wrong even on clean data` | 2 | Incorrect on pristine reference |
| `wrong or old field path` | 3 | References pre-drift path after rename/renest |
| `type mismatch` | 4 | Retype prediction lacks conversion |
| `missing-value handling` | 5 | Remove/partial drift prediction lacks `$exists`/`$ifNull` guards |

**No label** for: parse rejections, correct predictions.

---

## 7. Analysis & Reporting

### 7.1 Statistics

| Aspect | Details |
|--------|---------|
| **Script** | `scripts/revision/stats.py` |
| **Method** | Database-cluster bootstrap, 10,000 replicates, seed 20261229 |
| **CI** | 95% percentile, Holm-Bonferroni correction |
| **Paired** | Paired-drop CIs (task-paired, database-resampled) |
| **Output** | Embedded in `mistral_grid_full_report.json` |

### 7.2 Report Generation

| Aspect | Details |
|--------|---------|
| **Script** | `kaggle_runner/grid_eval.py --report-only` |
| **Input** | `mistral_grid_full.jsonl` checkpoint |
| **Outputs** | `mistral_grid_full_report.json`, `mistral_grid_full_report.md`, `mistral_grid_analysis.md` |
| **Figures** | `results/revision/evaluation/figures/` (4 PNGs) |
| **Command** | `python3 kaggle_runner/grid_eval.py --report-only` |

### 7.2 CSV Export

| Aspect | Details |
|--------|---------|
| **Script** | `scripts/export_experiment_csv.py` |
| **Input** | `mistral_grid_full.jsonl`, `mistral_grid_full_report.json`, `outputs_mistral.jsonl`, `prompts.jsonl`, `dev.json` |
| **Output** | 7 CSV files in `results/csv/` + `README.md` + `export_validation.txt` |
| **Files** | `clean_baseline.csv`, `rename_experiment.csv`, `renest_experiment.csv`, `retype_experiment.csv`, `remove_experiment.csv`, `stale_control.csv`, `drift_aware_control.csv` |
| **Command** | `python3 scripts/export_experiment_csv.py` |

---

## 8. Statistics & Analysis

### 8.1 Bootstrap Statistics

| Aspect | Details |
|--------|---------|
| **Script** | `scripts/revision/stats.py` |
| **Function** | `bootstrap_ci(data, statistic, replicates=10000, seed=20261229)` |
| **Unit** | Database (cluster) |
| **Correction** | Holm-Bonferroni |

### 8.2 Extended Analysis

| Aspect | Details |
|--------|---------|
| **Script** | `scripts/revision/stats.py` + `kaggle_runner/grid_eval.py` |
| **Output** | `mistral_grid_analysis.md` |
| **Contents** | Taxonomy breakdown, stable-only accuracy, clean-affected, paired-drop CIs, clean-correct→wrong transitions |

---

## 9. Testing

### 9.1 Core Tests

| Test File | Target |
|-----------|--------|
| `tests/test_affected.py` | Affected field detection |
| `tests/test_rewrite.py` | Rewriter equivalence & edge cases |
| `tests/revision/test_parser_sandbox.py` | Parser + sandbox execution |
| `tests/revision/test_sandbox_runtime.py` | Sandbox read-only enforcement |
| `tests/revision/test_rules_stats.py` | Classification rules + bootstrap |
| `tests/revision/test_fixture_runner.py` | Fixture runner determinism |

### 9.2 Cloud Bundle Tests

| Test File | Target |
|-----------|--------|
| `cloud_bundle/tests/test_bundle.py` | Portability / integrity (skips if data excluded) |

### 9.3 Run All Tests

```bash
python3 -m pytest -q tests cloud_bundle/tests
```

---

## Summary of Key Artifacts

| Artifact | Path | Purpose |
|----------|------|---------|
| Drift plan | `results/task4-grid/plan_grid.json` | Deterministic grid (seed 20261228) |
| Frozen tasks | `results/revision/frozen/frozen_tasks.json` | 4,601 tasks with drift metadata |
| Frozen gold answers | `results/revision/frozen/gold_answers_frozen.json` | 4,605 clean gold records |
| Unstable flags | `results/revision/frozen/unstable_flags.json` | 1,078 unstable tasks |
| Gold pipelines | `out/gold_pipelines.json` | 4,605 normalized pipelines |
| Prompts | `kaggle_runner/prompts.jsonl` | 614 dev prompts |
| Mistral outputs | `kaggle_runner/outputs_mistral.jsonl` | 614 raw predictions |
| Grid checkpoint | `results/revision/evaluation/mistral_grid_full.jsonl` | Resumable per-cell results |
| Final report | `results/revision/evaluation/mistral_grid_full_report.json` | Aggregated accuracy, CIs |
| CSV exports | `results/csv/*.csv` | 7 per-experiment CSVs |