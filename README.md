# DocSpider under schema drift

A benchmark built on **DocSpider** (Özer, Cekinel, Toroslu, Karagöz, *Natural
Language Processing* 31(6):1367-1398, doi 10.1017/nlp.2024.63), a dataset of
cross-domain natural-language questions over MongoDB, each with a gold MQL
query, plus the schema drift harness carried over from the earlier
AptMQL-Bench work.

DocSpider ships ground truth and SQLite databases. This project migrates those
databases into MongoDB 8, puts every gold shell query on one execution path,
applies a seeded schema drift to a copy of each database, and scores two
controls against both the published comparison rule and a stricter one.

**No model has been run.** The two controls are what a model holding the old
schema would produce, and what the correct post-drift query produces. They are
not a bound on model accuracy: a model can beat the stale query by guessing the
new shape and lose to the rewritten one by getting the rewrite wrong.

## State of this build (six-task brief)

| Task | State | Where |
| --- | --- | --- |
| 1. affected detection tracks the source collection | done | `scripts/affected.py`, `tests/test_affected.py`, `results/task1-affected/` |
| 2. rewrite.py rebuilt on the same resolver | done | `scripts/rewrite.py`, `tests/test_rewrite.py`, `results/task2-rewrite/` |
| 3. diagnose the remaining failures | done | `scripts/diagnose.py`, `scripts/index_experiment.py`, `results/task3-diagnose/`, `results/task3-index/` |
| 4. drift-level grid, every operator on every database | done | `scripts/plan_grid.py`, `scripts/run_grid.py`, `results/task4-grid/` |
| 5. the removed-field decision | done | Decision 2 in `results/decisions.md` |
| 6. model evaluation harness | done, dummy-verified | `scripts/eval_model.py`, `results/task6-model-dummy/` |

Two decisions were taken without waiting, both reversible in one line:
`results/decisions.md`.

**Which run each table comes from.** The figures below are from
`results/task2-rewrite/`, the run with the corrected affected detection and the
rewritten rewriter. `out/` still holds the earlier run (1,653 affected) and is
kept for comparison only; `out/figures.md` is that earlier run's figure file.

**Task 3 findings.** 30 non-lossy rewrite misses and 42 unaffected failures were
each re-run twice against the pristine collection. 10 of the 30 misses and 20 of
the 42 unaffected failures are unstable: the gold query gives two different
answers on the same untouched data, so no model can be scored fairly on them
(Decision 1). Of the 18 stable misses, 11 are timeouts. The index experiment is
decisive on those: every one of the 16 hard failures, across baseball_1,
flight_4 and formula_1, finishes and matches the pristine answer once the join
fields are indexed on a copy (`<db>__idx`, pristine untouched). The lookup
timeouts are an indexing artifact, not a property of the data.

**Task 4 result.** The grid is complete: 1,908 scenarios over 159 databases. The
7-database shape holds at full scale and is stronger there. Stale accuracy falls
83.29% -> 77.90% -> 73.80% (ours) as the drifted share rises, while the rewritten
control stays flat near 98% for rename, renest and retype. `remove` has no rewrite
(Decision 2), so its two controls coincide by design and its ceiling is the stale
figure. The full tables, with the actual share in every cell, are below.

## Where this sits

This supersedes an earlier build on AptMQL-Bench, which was abandoned as the
foundation: its migration loses rows on some databases, and its gold queries are
already JSON pipelines, so it cannot show what a query written by a person or a
model does under drift. DocSpider ships its own ground truth, and its gold
queries are shell commands.

If a number in this file disagrees with anything said outside this archive, this
archive is right. The last section lists the figures this archive retracts.

## Layout

```
README.md              this file
HANDOVER.md            method, decisions and their rejected alternatives, caveats
ensure_mongo.py        starts the MongoDB 8.2.7 server used by everything here
scripts/
  migrate_docspider.py   SQLite -> MongoDB (DocSpider's own migration, documented changes)
  extract_gold.js        gold shell string -> recorded call (evaluated as JavaScript, not regexed)
  normalise_calls.py     recorded call -> one aggregation pipeline
  inventory_fields.py    top-level field/type census for the collections questions read
  plan_drift.py          one seeded drift per database
  build_drift.py         copy a database to <db>__drift and apply the drift
  rewrite.py             rewrite a gold pipeline to read the drifted collection
  cache_gold.py          execute every gold pipeline on the pristine databases
  run_scenario.py        per database: build drift, run both controls, score, drop
  metric_defect.py       measure how many wrong answers the published rule accepts
  check_metric.py        reproduce the published comparison predicate
  report.py              compute every figure in this README from out/
out/                   all artefacts (JSON); see below
```

## Reproducing

```
python3 ensure_mongo.py                      # mongod on 127.0.0.1:27017
python3 scripts/migrate_docspider.py /path/to/spider_data --report out/migration_report.json
node    scripts/extract_gold.js <gold.json> out/gold_calls.json
python3 scripts/normalise_calls.py
python3 scripts/inventory_fields.py
python3 scripts/plan_drift.py                # seed 20261228
python3 scripts/cache_gold.py
python3 scripts/run_scenario.py --coverage 0
python3 scripts/metric_defect.py
python3 scripts/report.py                    # regenerates out/figures.md
```

`plan_drift.py` is a pure function of the seed, the field inventory and the
pipelines: re-running it reproduces `out/drift_plan.json` exactly. Every step
resumes from its own `.jsonl` append log, so a killed run continues where it
stopped.

## Method in one page

**One execution path.** DocSpider's gold MQL is MongoDB shell text in three
shapes. `aggregate` is already a pipeline; `find` becomes
`$match/$sort/$skip/$limit/$project` and `findOne` becomes `$match/$limit 1`, in
the order the shell applies them. The 54 queries that call `distinct()` inline
are excluded: the shell evaluates the inner call and substitutes its result, so
there is no single command to execute.

**Drift.** One drift per database, on the collection the most questions read,
on the field those questions read most, present in at least half the documents
with one dominant scalar type. Four operations: `rename`, `renest` (move the
field under a subdocument), `retype` (numbers to strings), `remove`. Two
families are not implemented and not claimed: embedding/referencing changes and
collection split/merge, because they change the collection set rather than a
field inside one.

Application is partial: a seeded ratio in [0.30, 0.70] of the documents that
have the field, chosen by `HMAC-SHA256(seed, "doc", db, coll, _id)`. A database
is copied to `<db>__drift` and the drift applied there; the pristine database is
never touched. Version labels live in a side collection (`__drift_meta`), never
on the documents: a query that returns whole documents would otherwise answer
differently for a reason unrelated to the question.

**Two controls.** `stale` is the published pre-drift pipeline executed against
the drifted collection - a model that never learned the drift. `drift_aware` is
the rewritten pipeline, verified by execution against the pristine answer.
Neither is a model, and the pair does not bound model accuracy: a model can do
better than the stale query by guessing the new shape, and worse than the
rewritten one by getting the rewrite wrong.

**Two comparators.** DocSpider's `pipelines/bp_step3_compare_results.py`
normalises the text mongosh prints, and its rules about `_id` are narrower than
"deletes `_id`": it deletes `_id` when the value is an `ObjectId` or a compound
object, rewrites `_id: null` to the string `"null"`, and keeps a scalar `_id`.
Rows then become tuples of values in column order. So a group-by answer is
exposed to the defect only when its key is a compound object or an ObjectId; an
answer keyed by a scalar is compared on that key. This harness reports both the
published rule and a stricter one that keeps `_id` and compares whole documents,
in every accuracy table, published first.

**Ordering.** A pipeline that sorts or slices imposes an order and is compared
with order. One that ends in `$group` does not: the engine returns groups in
whatever order it finishes them, so those answers are compared as multisets.

**Lossy operation.** `remove` deletes values, so a different post-drift answer
is the correct answer. Those tasks are flagged and excluded from the rewrite
equivalence requirement rather than counted as passes or failures.

## Figures

Every number below is written by `scripts/report.py`. The task tables come from **results/task2-rewrite/ (the post-fix run: corrected affected detection and rewritten rewriter)**; the data and defect figures come from `out/`. Run `REPORT_TASKS=<tasks.json> REPORT_RUN='<label>' python3 scripts/report.py` to regenerate this section from a different run.

### Data

- Gold questions published: **4,663** (3,216 aggregate, 1,323 find, 66 findOne, 54 calling distinct() inline)
- Parsed into one aggregation pipeline: **4,605**
- Not expressible as one pipeline: **58** 54 shell-only: inline distinct(), 4 no call recorded
- Executable gold answers: **4,554** (2 OperationFailure, 2 ExecutionTimeout, 47 timeout not executable)
- Gold answers returning zero rows: **5**
- Databases migrated: **166**, of which **159** hold data; empty: academic, geo, imdb, music_2, restaurants, scholar, yelp
- Collections: **876** total, **811** with documents
- Documents: **1,604,346**; migration errors: 0
- Drift scenarios: **159** (39 remove, 40 rename, 40 renest, 40 retype)
- Tasks: **4,554** (train 3,985, dev 569); affected **1,535**; drift-biting **1,154**
- Affected tasks on the lossy operation: 399; affected tasks whose answer is a whole document: 151
- Inert scenarios: no affected task: course_teach, museum_visit; no biting task: aircraft, course_teach, department_management, museum_visit, party_people, pets_1, wta_1

### Execution accuracy, both comparators

| Task set | n | Control | Published metric | Ours (`_id` kept) |
| --- | ---: | --- | ---: | ---: |
| all tasks | 4,554 | `stale` | 74.22% | 73.74% |
| all tasks | 4,554 | `aware` | 92.18% | 91.74% |
| affected | 1,535 | `stale` | 25.34% | 24.82% |
| affected | 1,535 | `aware` | 78.57% | 78.44% |
| biting | 1,154 | `stale` | 0.69% | 0.00% |
| biting | 1,154 | `aware` | 71.75% | 71.58% |

### Failures on the biting set

- `stale`: silent **1,148**, hard **6**, correct 0 (ours); published metric scores 8 correct
- `drift_aware`: silent **313**, hard **15**, correct 826

### Rewrite equivalence

- Attempted (non-lossy affected tasks): **1,136**
- Verified equivalent on the drifted collection: **1,106** (97.36%)
- Misses: 16 silent, 14 hard (20 renest, 4 rename, 6 retype)
- Misses by database: activity_1 1, bike_1 1, club_1 1, college_3 1, customers_and_addresses 2, customers_card_transactions 1, dog_kennels 1, film_rank 1, flight_4 10, formula_1 4, insurance_fnol 1, manufacturer 1, match_season 1, mountain_photos 1, movie_1 1, soccer_2 2

### By operation, affected tasks

| Operation | affected | stale correct | stale silent | stale hard | aware correct | aware silent | aware hard |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| remove | 399 | 97 | 301 | 1 | 98 | 300 | 1 |
| rename | 422 | 120 | 302 | 0 | 418 | 4 | 0 |
| renest | 354 | 76 | 273 | 5 | 334 | 6 | 14 |
| retype | 360 | 88 | 272 | 0 | 354 | 6 | 0 |

### The metric defect

DocSpider's comparator deletes `_id` when it is an ObjectId or a compound object, rewrites `_id: null` to the string "null", and keeps scalar `_id`. Only answers keyed by a compound object or an ObjectId are exposed to it.

- Group-by gold questions: 1,987; measured: **1,470**
- Keyed by a compound object or an ObjectId: **85** answers; the published comparator accepts the corrupted answer in **85** of them
- Keyed by a scalar (negative control): **1,385** answers; published accepts **0** - the rule keeps scalar keys, so the corruption is caught
- Ours accepts 0 in every group
- Not measured: 431 null key, 70 no _id in every row, 1 mixed key types, 15 did not execute

### Comparator disagreement on real predictions

- `stale`: 22 of 4,554 tasks score differently under the two comparators
- `drift_aware`: 20 of 4,554

Seed: `20261228`

## Drift-level grid (all 159 databases)

1,908 scenarios: 159 databases x 4 operators x 3 levels, every operator on every
database, one field per database chosen so all four operators can act on it (157
numeric, 2 string fallbacks: real_estate_properties, wrestler). Level 0 is the
pristine database, where both controls are the gold query and accuracy is 1 by
construction, so it is not executed again.

**Read the actual share, not the level label.** The 10% column averages 0.155 and
ranges to 0.500, because 133 of the 158 collections hold fewer than 20 documents
and a hash cannot pick 10% of four. The level names are targets, not measurements.

## By level

| level | scenarios | tasks | actual share (min/mean/max) | stale pub | stale ours | aware pub | aware ours |
| ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| 10% | 630 | 18176 | 0.043 / 0.155 / 0.500 | 83.90% | 83.29% | 94.84% | 94.45% |
| 30% | 630 | 18176 | 0.067 / 0.314 / 0.833 | 78.37% | 77.90% | 93.44% | 93.04% |
| 50% | 630 | 18176 | 0.125 / 0.519 / 1.000 | 74.26% | 73.80% | 92.35% | 91.91% |

## By operator and level

| operator | level | scenarios | tasks | actual share (mean) | stale pub | stale ours | aware pub | aware ours |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| rename | 10% | 158 | 4549 | 0.155 | 84.39% | 83.73% | 98.53% | 98.18% |
| rename | 30% | 158 | 4549 | 0.313 | 78.79% | 78.26% | 98.42% | 98.04% |
| rename | 50% | 158 | 4549 | 0.519 | 74.43% | 73.91% | 98.33% | 97.85% |
| renest | 10% | 158 | 4549 | 0.155 | 84.17% | 83.60% | 98.46% | 98.18% |
| renest | 30% | 158 | 4549 | 0.313 | 78.63% | 78.08% | 98.40% | 97.98% |
| renest | 50% | 158 | 4549 | 0.519 | 74.37% | 73.95% | 98.35% | 97.93% |
| retype | 10% | 156 | 4529 | 0.155 | 82.78% | 82.20% | 98.30% | 97.88% |
| retype | 30% | 156 | 4529 | 0.314 | 77.43% | 77.13% | 98.34% | 98.01% |
| retype | 50% | 156 | 4529 | 0.519 | 73.79% | 73.39% | 98.26% | 97.90% |
| remove | 10% | 158 | 4549 | 0.155 | 84.24% | 83.62% | 84.08% | 83.58% |
| remove | 30% | 158 | 4549 | 0.313 | 78.63% | 78.13% | 78.63% | 78.15% |
| remove | 50% | 158 | 4549 | 0.519 | 74.46% | 73.93% | 74.50% | 73.99% |

## How far the actual share missed its target

- 10%: 239 of 630 scenarios off by more than 5 points, 108 by more than 10, worst 0.400
- 30%: 386 of 630 scenarios off by more than 5 points, 278 by more than 10, worst 0.533
- 50%: 483 of 630 scenarios off by more than 5 points, 292 by more than 10, worst 0.500
- collections under 20 documents: 133 of 158

scenarios with tasks: 1890; databases: 158; operators: {'rename': 474, 'renest': 474, 'retype': 468, 'remove': 474}

## Limits a reader must carry

- **No model run.** Not feasible on this machine: no GPU, no torch or
  transformers, 1 vCPU, 2 GB RAM. A published baseline needs a GPU box with the
  model weights. The published zero-shot dev numbers in the DocSpider thesis
  (Table 3.2) are Mistral 7B 20.4%, DeepSeek Coder 33B 29.2%, CodeLlama 70B
  42.0%, GPT-3.5 45.4%, GPT-4o 71.0%. There is no Llama and no Qwen in that
  table, so "Llama and Qwen at matched sizes" has no published anchor.
- **49 gold queries do not finish** (47 hit the 10 s cap, 2 raise
  ExecutionTimeout) and 2 more fail on a malformed `$lookup` pipeline argument,
  on the pristine databases. Those databases carry no secondary indexes because
  SQLite had none to carry, so a `$lookup` against a large collection is a
  nested scan. This is a property of the data, not of any prediction, and those
  questions are excluded from every denominator.
- **152 affected tasks return whole documents.** Their answer changes shape
  under a rename by construction, so they measure the schema change rather than
  a query mistake.
- **The rewrite is slower than the original.** When a simple-form `$lookup`
  joins on the drifted field, the rewriter must convert it to the pipeline form
  with `$expr`, which cannot use the native join. On `flight_4` that costs the
  query its 5 s budget: 10 of the 46 rewrite misses are timeouts, not wrong
  answers.
- **`drift_aware` accuracy counts the lossy `remove` tasks as failures.** Over
  the 1,244 non-lossy affected tasks it is 1,198/1,244 = 96.30%; over the 840
  non-lossy biting tasks, 798/840 = 95.00%. The 79.01% in the affected row above
  includes the 409 lossy tasks, where a different answer is correct.
- **67 of the 2,901 unaffected tasks fail under the stale control** (2,834 pass,
  97.69%). They are not drift effects by the syntactic definition used here, and
  the residue has not been diagnosed yet; until it is, the biting counts should
  be read as an upper bound on the drift's effect and a lower bound on something
  else that is not yet named.
- **Not every table carries both comparators.** The accuracy tables do. The
  by-operation and rewrite tables report ours only; the published comparator's
  counts for the same tasks are in `out/figures.json` under `by_op`.
- **`drift-biting` is a definition, not a result.** A task is biting when the
  drift changes its answer, so `stale` scoring 0.00% on that set says what the
  set is, not that stale schemas fail. The measurement is the size of the set
  (1,137 of 4,554 tasks) and the stale accuracy on the wider affected set
  (31.22%) and on all tasks (73.56%).
- **7 of the 166 databases are empty** (65 collections, 0 rows). They exist
  because the Spider folder shipped a `.sqlite` file with no tables in it.

## Corrections to figures given earlier

- **Databases and collections.** Earlier: "159 databases, 805 collections."
  Correct: **166 databases, 876 collections**, of which 7 databases and 65
  collections are empty; 159 databases and 811 collections hold 1,604,346
  documents.
- **Empty gold answers.** Earlier: "43." Correct: **5**. The earlier row-count
  pass did not decode the extracted regex markers, so 38 regex-filter queries
  returned no rows there and return 1-4 rows here.
- **Non-executable gold queries.** Earlier: "76" (54 shell-only, 14 parse
  errors, 8 execution errors) from the row-count pass with no timeout. This
  harness reports **58 structurally non-executable plus 51 timeouts = 109**,
  because it caps execution at 10 s. The two figures measure different things;
  quote the one that belongs to the harness that produced the accuracy numbers.
- **Affected-task count.** Earlier: 1,653 affected. Correct: **1,535**. The old
  detector treated every field path as belonging to the pipeline's head
  collection, which missed 22 reads through a `$lookup` alias and counted 140
  same-named fields from other collections as affected.
- **The metric defect rate.** An earlier version of this file reported 71.39%
  (1,325 of 1,856) and then 62.79% (896 of 1,427). Both are withdrawn. They came
  from a perturbation that corrupted every `_id` and a comparator description
  that said `_id` was always deleted; DocSpider's rule deletes `_id` only when it
  is an `ObjectId` or a compound object, and keeps a scalar one. Measured against
the rule as written: **85** group-by answers are keyed by a compound object or an
  ObjectId, and the published comparator accepts a fully corrupted key in **85 of
  85**; the **1,385** scalar-keyed answers are the negative control and it accepts
  **0**. `scripts/metric_defect2.py` produces these; `scripts/check_metric.py`
  is an earlier, simpler emulation that does not reproduce their rule and should
  not be described as doing so.
