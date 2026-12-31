# Methodology

This document describes the complete research methodology for the BD-43 Schema-Drift Benchmark, from dataset preparation through final evaluation.

## Overview Pipeline

```
DocSpider SQLite → MongoDB Migration → Gold Extraction → Drift Planning → 
Drift Application → Gold Freezing → Prompt Building → Model Inference → 
Grid Evaluation → Analysis & Reporting
```

Each stage produces frozen artifacts for reproducibility.

---

## 1. Dataset Preparation

### 1.1 DocSpider Source

- **Source**: DocSpider dataset (cross-domain NL-to-MongoDB, built on Spider)
- **Paper**: Özer et al., *Natural Language Processing* 31(6):1367–1398 (2024), doi: [10.1017/nlp.2024.63](https://doi.org/10.1017/nlp.2024.63)
- **Repository**: https://github.com/arifgorkemozer/docspider
- **Content**: 4,663 gold questions with MongoDB shell queries over 166 SQLite databases

### 1.2 SQLite → MongoDB Migration (`scripts/revision/migrate_deterministic.py`)

Deterministic migration preserving primary keys and relationships:

- Each SQLite table → MongoDB collection
- Primary key `_id` derived via `SHA256(db_id, table, source_row_index)` for exact reproducibility
- Foreign keys preserved as field references
- 166 databases migrated; 7 empty (no tables); 159 with data (876 collections, 811 with documents, 1,604,346 total documents)
- Migration errors: 0

**Artifact**: `out/migration_report.json`

### 1.3 Gold Query Extraction & Normalization

- `scripts/extract_gold.js`: Execute shell gold queries via mongosh, record call structures
- `scripts/normalise_calls.py`: Convert three shell shapes (`aggregate`, `find`, `findOne`) to a single aggregation pipeline AST
- 4,663 gold questions → 4,605 parseable pipelines (58 shell-only with inline `distinct()` excluded)
- Gold pipelines stored in `out/gold_pipelines.json`

---

## 2. Drift Generation

### 2.1 Field Inventory (`scripts/inventory_fields.py`)

Per database, identify the collection and field most read by gold queries:
- Primary collection = collection read by most questions
- Primary field = field read most within that collection, present in ≥50% of documents, with one dominant scalar type
- 157 numeric fields, 2 string fallbacks (real_estate_properties, wrestler)

### 2.2 Seeded Drift Plan (`scripts/plan_drift.py` / `scripts/plan_grid.py`)

**Single-drift plan** (Task 4, 159 databases):
- Seed: `20261228`
- One operation per database (rename/renest/retype/remove), chosen so all four can act on the primary field
- Drift ratio: HMAC-SHA256(seed, "doc", db, coll, _id) mod 100 in [30, 70] for single-drift
- 39 remove, 40 rename, 40 renest, 40 retype

**Grid plan** (final evaluation, 20 databases):
- Same 20 databases, same primary fields
- 4 operators × 3 levels (10%, 30%, 50%) + clean = 13 cells per database
- Target share = level / 100; actual share computed per cell via deterministic HMAC selection
- Retype NA: 3 cells (real_estate_properties retype at 10/30/50 — no numeric field)

**Artifacts**: `results/task4-grid/plan_grid.json`, `out/drift_plan.json`, `results/revision/frozen/frozen_tasks.json`

### 2.3 Drift Application (`scripts/build_drift.py` / `scripts/revision/build_frozen.py`)

For each cell (database × operator × level):
1. Copy pristine database to `<db>__drift_<op>_<level>`
2. Select documents via HMAC-SHA256(seed, "doc", db, coll, _id) ≤ actual_share threshold
3. Apply operation:
   - **Rename**: `$rename` old→new field
   - **Renest**: `$set` new subdocument, `$unset` old field
   - **Retype**: `$toString` on numeric field
   - **Remove**: `$unset` field
4. Store drift metadata in `__drift_meta` collection (never on documents)
5. Pristine database never modified

**Mutation check**: Post-application verification that exactly the intended documents were modified.

---

## 3. Gold Answer Freezing

### 3.1 Clean Gold Answers (`scripts/revision/freeze_gold.py`)

Execute every gold pipeline on pristine databases:
- 60s first attempt, 120s retry
- 4,601 executable tasks (4,605 pipelines; 4 timeouts on pristine)
- Store full results + digests (ordered/unordered hashes, capped samples)
- Record execution time, timeout class

### 3.2 Instability Detection (`scripts/revision/step0_unstable.py`)

Run each gold pipeline **twice** on pristine DB:
- **Observed unstable**: results differ between runs (pristine_repeat_diff, undrifted_copy_diff, sort_tie_on_drift)
- **Potential unstable**: static risk only (order_dependent_operator, sort_tie_risk, nested_sort_unverified)
- 1,078 unstable tasks flagged; 3,523 stable

### 3.3 Drift Gold Answers

Execute gold pipelines on drifted databases for control comparison. Stored in `results/revision/frozen/gold_answers_frozen.json` (4,605 entries).

---

## 4. Query Rewriting

### 4.1 Rewriter (`scripts/rewrite.py` / `scripts/revision/rules.py`)

Transforms a gold pipeline to read the drifted schema:

| Operation | Rewrite Strategy |
|-----------|------------------|
| Rename | Replace all references to old field name with new name |
| Renest | Replace field path with nested path (e.g., `field` → `subdoc.field`) |
| Retype | Wrap field reads with `$toString` / `$toInt` as needed |
| Remove | Add `$exists: true` / `$ifNull` guards on removed field |

For `remove` operator: no rewrite possible (field gone); aware control = stale control.

**Verification**: Rewritten pipeline executed on drifted DB; results compared to clean gold (equivalence check). 97.36% of non-lossy affected tasks verified equivalent.

**Artifact**: `results/task2-rewrite/tasks.json`

---

## 5. Model Inference

### 5.1 Prompt Construction (`kaggle_runner/build_prompts.py`)

- 614 frozen dev prompts (one per task)
- Each prompt: instruction + clean schema + question
- Prompt hash (SHA-256) recorded for exact traceability
- Unstable flags and primary cause per task copied from frozen analysis

**Artifact**: `kaggle_runner/prompts.jsonl`

### 5.2 Mistral Generation (`kaggle_runner/generate.py`)

- Model: `mistralai/Mistral-7B-Instruct-v0.2`
- Hardware: 2× NVIDIA Tesla T4 (Kaggle), float16
- Settings: `max_new_tokens=512`, `temperature=0.0`, `do_sample=False` (greedy), seed=42
- Output: raw shell text + prompt hash + generation time
- 614 predictions saved

**Artifact**: `kaggle_runner/outputs_mistral.jsonl`

---

## 6. Grid Evaluation

### 6.1 Checkpoint Runner (`kaggle_runner/grid_eval.py`)

For each of 260 cells (20 DBs × 13 conditions):

1. **Build/select drifted DB** using deterministic document selection (HMAC-SHA256)
2. **Verify selection manifest** (SHA-256 of selected IDs) matches frozen plan
3. **Parse predictions** with restricted Python parser (no JS eval)
4. **Execute predictions** on drifted DB (10s timeout, 50k row cap, sandboxed read-only)
5. **Execute controls**: stale (original gold) + drift-aware (rewritten gold) on same DB
6. **Score** against frozen clean gold answers using two comparators
7. **Classify** errors via taxonomy
8. **Append** to resumable JSONL checkpoint

**Determinism**: Every cell independent; selection verified; entire grid resumable from checkpoint.

### 6.2 Two Comparators

| Comparator | Rule | Use Case |
|------------|------|----------|
| **Published** (DocSpider) | Drop `_id` if ObjectId/compound; rewrite `_id:null`→"null"; keep scalar `_id`; compare rows in order | DocSpider's official metric |
| **Stricter** (Ours) | Keep all `_id` values; compare full documents in order | Exposes key-corruption errors |

### 6.3 Error Taxonomy (`scripts/revision/rules.py`)

Five labels with strict precedence:

1. **execution error** — prediction fails on drifted DB
2. **wrong even on clean data** — prediction incorrect on pristine reference
3. **wrong or old field path** — prediction references pre-drift path after rename/renest
4. **type mismatch** — retype prediction lacks conversion
5. **missing-value handling** — remove/partial drift prediction lacks `$exists`/`$ifNull` guards

Parse rejections and correct predictions receive **no label**.

---

## 7. Analysis & Reporting

### 7.1 Aggregation (`scripts/revision/stats.py`)

- Cluster bootstrap (database as cluster unit)
- 10,000 replicates, seed `20261229`, 95% percentile CI
- Paired-drop CIs for model vs. control comparisons
- Holm-Bonferroni correction for multiple contrasts

### 7.2 Reports

- `mistral_grid_full_report.json` — machine-readable (accuracy, controls, CIs, actual shares)
- `mistral_grid_full_report.md` — rendered tables
- `mistral_grid_analysis.md` — extended analysis (taxonomy, stable-only, clean-affected, paired CIs)
- Figures: model/control accuracy vs. drift level (PNG)
- CSV export: `scripts/export_experiment_csv.py` → 7 per-experiment CSV files

### 7.3 Validation

- SHA-256 checksums for all evaluation artifacts (`SHA256SUMS`)
- Per-cell selection manifest verification
- Frozen control cross-check against independently generated references
- Determinism check: re-running grid produces identical checkpoint