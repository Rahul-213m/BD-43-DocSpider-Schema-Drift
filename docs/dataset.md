# Dataset

## Overview

This project uses the **DocSpider** dataset as its foundation — a cross-domain text-to-MongoDB benchmark with natural language questions, gold MongoDB shell queries, and source SQLite databases.

## Source

| Item | Details |
|------|---------|
| **Paper** | Özer, Cekinel, Toroslu, Karagöz, "DocSpider: A Dataset of Cross-Domain Natural Language Querying for MongoDB", *Natural Language Processing* 31(6):1367–1398 (2024) |
| **DOI** | [10.1017/nlp.2024.63](https://doi.org/10.1017/nlp.2024.63) |
| **GitHub Repository** | https://github.com/arifgorkemozer/docspider |
| **Kaggle Private Prompt Dataset** | `rahul2005bharathwaj/docspider-drift-prompts` (recorded in `kaggle_runner/KAGGLE_PROCEDURE.md`) |
| **Kaggle Generation Kernel** | https://www.kaggle.com/code/rahul2005bharathwaj/docspider-drift-benchmark-generate (recorded in `kaggle_runner/KAGGLE_PROCEDURE.md`) |

## Counts

### Published DocSpider (Source)

| Item | Count |
|------|-------|
| Gold questions | 4,663 |
| Parsed into aggregation pipelines | 4,605 |
| Shell-only (inline `distinct()`) | 54 |
| No call recorded | 4 |

### MongoDB Migration

| Item | Count |
|------|-------|
| SQLite databases (source folders) | 166 |
| Empty databases (no tables) | 7 |
| Non-empty migrated databases | 159 |
| Collections total | 876 |
| Collections with documents | 811 |
| Documents total | 1,604,346 |

### Frozen Benchmark Tasks

| Split | Count |
|-------|-------|
| Development (dev) | 614 |
| Training (train) | 3,987 |
| **Total executable tasks** | **4,601** |

| Stability | Count |
|-----------|-------|
| Unstable (observed + potential) | 1,078 |
| Stable | 3,523 |

### Frozen Gold Answers

| Item | Count |
|------|-------|
| Frozen clean gold answer records | 4,605 |

### Final Mistral Evaluation Scope

| Item | Count |
|------|-------|
| Dev databases used | 20 |
| Dev tasks evaluated | 614 |
| Drift cells (4 ops × 3 levels) | 237 |
| Clean cells (level 0) | 20 |
| NA cells (retype) | 3 |
| **Total cells** | **260** |

## Database Selection for Final Evaluation

The 20 databases were selected from the 159 migrated databases to represent diverse domains and drift scenarios. They are:

```
battle_death, car_1, concert_singer, course_teach, cre_Doc_Template_Mgt,
dog_kennels, employee_hire_evaluation, flight_2, museum_visit, network_1,
orchestra, pets_1, poker_player, real_estate_properties, singer,
student_transcripts_tracking, tvshow, voter_1, world_1, wta_1
```

## Preprocessing Steps

1. **SQLite → MongoDB Migration** (`scripts/revision/migrate_deterministic.py`)
   - Deterministic ObjectIds via SHA-256(db_id, table, source_row_index)
   - 0 migration errors

2. **Gold Query Extraction & Normalization**
   - `scripts/extract_gold.js`: Execute shell queries, record calls
   - `scripts/normalise_calls.py`: Convert `aggregate`/`find`/`findOne` → single pipeline AST
   - Output: `out/gold_pipelines.json` (4,605 pipelines)

3. **Field Inventory & Drift Planning**
   - `scripts/inventory_fields.py`: Per-db field/type census
   - `scripts/plan_drift.py` / `scripts/plan_grid.py`: Seeded drift plan (seed 20261228)
   - Output: `results/task4-grid/plan_grid.json`, `results/revision/frozen/frozen_tasks.json`

4. **Gold Answer Freezing**
   - `scripts/revision/freeze_gold.py`: Execute gold pipelines on pristine DBs
   - 60s / 120s timeout, retries, digest computation
   - Output: `results/revision/frozen/gold_answers_frozen.json`

5. **Instability Flagging**
   - `scripts/revision/step0_unstable.py`: Two pristine runs per task
   - Output: `results/revision/frozen/unstable_flags.json`

6. **Prompt Building**
   - `kaggle_runner/build_prompts.py`: 614 dev prompts with clean schema
   - Output: `kaggle_runner/prompts.jsonl`

## Data Availability

**The source DocSpider data (SQLite databases, gold queries) and the clean database archives are NOT included in this repository.**

- Public direct download URL for the source Spider/DocSpider files: not recorded in this repository
- The source dataset is available from the DocSpider GitHub repository: https://github.com/arifgorkemozer/docspider
- Reproduction requires restoring the DocSpider data and the clean database archives (see `docs/reproduction.md` for instructions)

## Key Files in Repository

| Path | Description |
|------|-------------|
| `cloud_bundle/reference/dataset/dev.json` | 620 dev tasks with gold MQL (excluded from git, documented for restoration) |
| `cloud_bundle/reference/dataset/train.json` | Training tasks (excluded) |
| `cloud_bundle/reference/dataset/collections.json` | Collection schemas (excluded) |
| `results/revision/frozen/frozen_tasks.json` | 4,601 frozen task records with drift metadata |
| `results/revision/frozen/gold_answers_frozen.json` | 4,605 frozen clean gold answers |
| `results/revision/frozen/unstable_flags.json` | 1,078 unstable task flags |
| `results/revision/frozen/na_cells.json` | 3 NA cell manifest |
| `results/task4-grid/plan_grid.json` | Deterministic grid plan (seed 20261228) |
| `out/gold_pipelines.json` | 4,605 normalized gold pipelines |
| `kaggle_runner/prompts.jsonl` | 614 frozen dev prompts |
| `kaggle_runner/outputs_mistral.jsonl` | 614 raw Mistral predictions |