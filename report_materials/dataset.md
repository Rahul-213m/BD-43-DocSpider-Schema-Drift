# Dataset

## Description
DocSpider is a cross-domain text-to-MongoDB benchmark used here as the source of
questions, gold MQL pipelines and SQLite databases. The project migrates the
source databases to MongoDB, applies deterministic seeded schema drift, and
evaluates frozen dev tasks with Mistral and two non-model controls.

## Links
- Paper DOI recorded in `README.md`: https://doi.org/10.1017/nlp.2024.63
- Kaggle private prompt dataset ID recorded in `kaggle_runner/KAGGLE_PROCEDURE.md`: `rahul2005bharathwaj/docspider-drift-prompts`
- Kaggle generation kernel URL recorded in `kaggle_runner/KAGGLE_PROCEDURE.md`: https://www.kaggle.com/code/rahul2005bharathwaj/docspider-drift-benchmark-generate
- Public direct download URL for the source Spider/DocSpider files: unknown (not recorded in this repository).
- The source Spider data files and the clean database archives are intentionally excluded from this submission.

## Counts
From repository documentation and frozen metadata:
- Published DocSpider gold questions: **4,663**; parsed into aggregation pipelines: **4,605**.
- Original SQLite databases: **166** folders, of which **7** are empty; non-empty migrated databases: **159** with **805** collections containing data and **1,604,346** documents (source migration reports list 876 collections total, 811 with documents).
- Frozen executable benchmark tasks: **4,601** = **614 dev** + **3,987 train**; **1,078 unstable** and **3,523 stable**.
- Frozen gold-answer records: **4,605** (the 4,601 scoreable tasks plus 4 recorded gold failures).
- Final Mistral grid report: **20 dev databases**, **614 dev tasks**, **237 drift cells**, **20 clean cells**, **3 NA retype cells**.

## Preprocessing steps
1. Migrate the DocSpider SQLite tables to MongoDB with deterministic ObjectIds derived from `(db_id, table, source row index)` using SHA-256 (`scripts/revision/migrate_deterministic.py`).
2. Extract shell gold calls from the source dataset and normalize them into one execution form (`scripts/extract_gold.js`, `scripts/normalise_calls.py`); gold pipelines are stored in `out/gold_pipelines.json`.
3. Inventory fields and build the seeded drift plan (seed `20261228`); drift copies rename, renest, retype, or remove a selected field on a fraction of documents selected by `HMAC-SHA256(seed, "doc", db, coll, str(_id))`.
4. Freeze executable gold answers on clean databases (`results/revision/frozen/gold_answers_frozen.json`) and flag unstable tasks (`results/revision/frozen/unstable_flags.json`).
5. Build the dev prompt file `kaggle_runner/prompts.jsonl` (614 DocSpider dev prompts) and score the existing Mistral outputs on clean data plus all drift grid cells built on the fly and dropped after each cell.
