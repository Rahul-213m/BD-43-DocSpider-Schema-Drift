# Limitations

This document honestly describes the limitations of the implementation, experiments, and results in the BD-43 Schema-Drift Benchmark.

---

## 1. Model Scope

| Limitation | Details |
|------------|---------|
| **Single model evaluated** | Only `mistralai/Mistral-7B-Instruct-v0.2` was evaluated. Llama and Qwen (named in the project brief) were **not evaluated** due to computational resource constraints. |
| **No model comparison** | Cannot compare Mistral against other LLMs or against published DocSpider baselines (Table 3.2: Mistral 7B 20.4%, DeepSeek Coder 33B 29.2%, CodeLlama 70B 42.0%, GPT-3.5 45.4%, GPT-4o 71.0%). |
| **Generation environment not fully reproducible** | Exact transformers version, Kaggle host CPU/RAM, and OS version were not recorded. Raw outputs are frozen in `kaggle_runner/outputs_mistral.jsonl`. |

---

## 2. Dataset & Task Scope

| Limitation | Details |
|------------|---------|
| **Dev subset only** | Final evaluation uses 614 dev tasks across 20 databases (from 4,601 total frozen tasks: 614 dev + 3,987 train). Results do not generalize to train split or the 139 databases not in the 20-db subset. |
| **6 dev tasks excluded** | 620 dev tasks in the 20 databases → 614 used. 6 excluded because no frozen gold answer was produced (pristine execution failed): q220 (museum_visit), q297 (student_transcripts_tracking), q448 (world_1), q497/q498 (orchestra), q618 (singer). |
| **49 gold queries timeout on pristine** | 47 hit 10s cap, 2 raise `ExecutionTimeout` on pristine DBs. These are excluded from all denominators. SQLite carried no secondary indexes, so `$lookup` against large collections is a nested scan. This is a data property, not a prediction failure. |
| **5 gold queries return zero rows** | Empty results on pristine; included but may affect comparator behavior. |
| **Source data not included** | DocSpider SQLite databases, clean database archives, and `cloud_bundle/reference/dataset/` are excluded from the repository. Reproduction requires external download. |

---

## 3. Drift Generation

| Limitation | Details |
|------------|---------|
| **Actual drift shares differ from targets** | Target 10% → mean actual 14.19% (range 5.88%–33.33%)<br>Target 30% → mean actual 33.36% (range 8.33%–53.33%)<br>Target 50% → mean actual 51.39% (range 16.67%–77.78%)<br>**Level labels are targets, not measurements.** Small collections (<20 docs) cause large deviations (133 of 158 collections <20 docs). |
| **Retype NA cells** | 3 cells: `real_estate_properties` retype at 10%/30%/50% — no numeric field to retype (`na_cells: 3`). Retype denominator: n=612 / affected n=201 (vs 614/203 for other ops). |
| **Single field per database** | Drift applies to one field per database (the most-read field in the most-read collection). Real schema drift may affect multiple fields/collections simultaneously. |
| **Four operators only** | rename, renest, retype, remove. Not modeled: embedding/referencing changes, collection split/merge, index changes, sharding changes. |
| **Single drift per database per cell** | Grid applies one operator at one level per cell. Compositional drift (e.g., rename + retype) not evaluated. |

---

## 4. Reference Choice & Comparators

| Limitation | Details |
|------------|---------|
| **Two references, not unified** | Headline correctness uses **frozen clean/pristine gold reference**. Controls are also compared against **gold query executed on drifted DB**. These are reported separately but not unified into a single headline metric. |
| **Comparator disagreement** | 22/4,554 stale tasks and 20/4,554 drift-aware tasks score differently under the two comparators. The published comparator (drop `_id`) accepts corrupted group-by keys in 85/85 cases; the stricter comparator catches all. |
| **Control CIs not stored** | Control confidence intervals are computed in analysis but not persisted in `mistral_grid_full_report.json`. |

---

## 5. Model Evaluation

| Limitation | Details |
|------------|---------|
| **Low clean affected baseline** | Affected tasks were infrequently correct on clean data (published 12.32%, ours 7.39%). This limits observed correct→incorrect transitions (clean-correct→wrong transitions are all silent; hard = 0). |
| **Unstable tasks included** | 1,078 unstable tasks remain in all-task and affected-task rows. Stable-only view reported separately (468 clean/all, 155 affected; 153 for retype). |
| **Rewrite failures include timeouts** | On `flight_4`, 10/46 rewrite misses are timeouts (rewriter converts simple `$lookup` to `$expr` pipeline form, losing native join optimization). These are not wrong answers but execution budget exceeded. |
| **Drift-aware accuracy includes lossy remove** | For `remove`, drift-aware = stale by construction (no rewrite possible). Reported drift-aware accuracy (79.01% affected) includes 409 lossy tasks where a different answer is correct. Non-lossy drift-aware: 96.30% (1,198/1,244). |

---

## 6. Implementation & Provenance

| Limitation | Details |
|------------|---------|
| **Rewritten gold query text not persisted** | Drift-aware control executes a rewritten pipeline (`rw.rewrite()`). The rewritten query text was **not persisted** in any artifact; only verdicts are saved. CSV `rewritten_gold_query` column is empty (documented limitation). |
| **Prediction execution summary only for clean cells** | `sum_ours` (ordered/unordered hashes + sample) saved only for clean-cell model rows. Drift-cell rows lack this. |
| **Model revision unknown** | `mistralai/Mistral-7B-Instruct-v0.2` revision/commit not recorded. `cloud_bundle/reference/models.json` has `revision: null`. |
| **Transformers version (generation) unknown** | Pinned `requirements-gpu.txt` has `transformers==4.46.3` but actual Kaggle run version not logged. |
| **Kaggle host CPU/RAM unknown** | Only GPU specs recorded (2× T4, 14.6 GiB each). |
| **Provenance gaps in pipeline** | Exact `transformers` version, generation host CPU/RAM, and OS version not recorded in logs. |

---

## 7. Reproducibility Constraints

| Limitation | Details |
|------------|---------|
| **Source data excluded** | DocSpider SQLite databases, clean DB archives, `cloud_bundle/reference/dataset/` excluded. Must be restored externally. |
| **Model weights excluded** | `mistralai/Mistral-7B-Instruct-v0.2` weights not included (download from Hugging Face Hub). |
| **GPU required for generation** | Mistral inference requires GPU (float16, 2× T4 used). CPU-only generation not tested. |
| **Kaggle environment not replicable locally** | Generation run performed on Kaggle; exact environment (transformers version, CUDA, driver) not fully replicable locally. |
| **Superseded artifacts excluded** | `results/task*/`, `out/` (early run), `project_complete/`, `submission.zip`, `project_complete.zip`, `cloud_bundle.zip`, `kaggle_run.zip` excluded. Final results in `results/revision/evaluation/` and `results/csv/`. |

---

## 8. CSV Export Specific

| Limitation | Details |
|------------|---------|
| **`rewritten_gold_query` empty** | Not persisted in source artifacts; drift-aware rewritten query text unavailable. |
| **`prediction_execution_summary` (`sum_ours`) only for clean cells** | Drift-cell model rows lack execution digests in source checkpoint. |
| **`clean_*` columns only for drift cells** | Clean-cell rows lack `clean_status`, `clean_error_category`, etc. (they ARE the clean reference). |
| **Cell metadata null for clean cells** | `n_docs`, `n_v2`, `selected_ids_sha256`, `mutation_check` are null for clean cells (no drift applied). |
| **`model` column empty for controls** | Controls are model-independent gold-query executions. |
| **`execution_accuracy` convention** | Parse rejections → 0.0 (matches report's n=614 denominator); `published_comparator_correct` empty for parse rejections. |

---

## Summary

This benchmark provides a **rigorous, reproducible, frozen evaluation** of one model (Mistral-7B) under controlled schema drift. The results are **not** a general statement about LLM robustness to schema drift — they are a precise measurement of **this model, this seed, these 20 databases, these 614 tasks, these drift operators at these actual shares**, with all raw data and code preserved for audit and extension.

**For extension**: The framework supports adding models (drop predictions into `kaggle_runner/outputs_<model>.jsonl` and re-run `grid_eval.py`), adding drift operators (extend `rewrite.py` + `plan_grid.py`), and expanding to the full 159-database grid (run `build_frozen.py` on all databases).