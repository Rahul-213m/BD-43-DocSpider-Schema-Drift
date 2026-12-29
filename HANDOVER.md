# DocSpider drift benchmark: state of the build

## What is here

| File | What it does |
| --- | --- |
| `scripts/normalise_calls.py` | turns every gold shell query into one aggregation pipeline (`out/gold_pipelines.json`) |
| `scripts/inventory_fields.py` | top-level field + type census for the collections the questions read |
| `scripts/plan_drift.py` | one seeded drift per database (`out/drift_plan.json`) |
| `scripts/build_drift.py` | copies a database to `<db>__drift` and applies the drift to seeded documents |
| `scripts/rewrite.py` | rewrites a gold pipeline to read the drifted collection correctly |
| `scripts/cache_gold.py` | executes every gold pipeline on the pristine databases (`out/gold_answers.json`) |
| `scripts/run_scenario.py` | per database: build drift, run both controls, score, drop the copy (`out/tasks.json`) |
| `scripts/check_metric.py` | reproduces DocSpider's own comparison predicate |

Seed `20261228` fixes every choice. Everything is a pure function of the seed,
the field inventory and the pipelines; `plan_drift.py` can be re-run and diffed.

## The two controls are not models

`stale` = the published pre-drift pipeline, run against the drifted collection.
`drift_aware` = the rewritten pipeline. Neither is a model and neither bounds a
model's accuracy. No model has been run, and none can be on this machine (no
GPU, no torch, 1 vCPU, 2 GB RAM).

## Two accuracies, side by side, always

DocSpider's `pipelines/bp_step3_compare_results.py` normalises the text mongosh
prints. Its rules about `_id` are narrower than "deletes `_id`": it deletes `_id`
when the value is an ObjectId or a compound object, rewrites `_id: null` to the
string "null", and keeps a scalar `_id`. Rows then become tuples of values in
column order.

So a group-by answer is exposed to the defect only when its key is a compound
object or an ObjectId. `scripts/metric_defect2.py` measures that: 85 such
answers, and their comparator accepts a fully corrupted key in 85 of 85; the
1,385 scalar-keyed answers are the negative control, and it accepts 0 of them.

The harness reports both comparators in every accuracy table:

* `published` - their rule as above
* `ours` - `_id` kept and whole documents compared

The published figure is never replaced by ours. `scripts/check_metric.py` is an
earlier, simpler emulation that does NOT reproduce their rule and must not be
described as doing so.

Ordering: a pipeline that sorts or slices imposes an order and is compared with
order; one that ends in `$group` does not, and is compared as a multiset. Without
that rule a `$group` answer fails to equal itself on a second run.

## Conformance caveats (carry these with any number from this harness)

1. **Gold queries that do not execute.** Of the 4,663 published gold queries,
   58 cannot be expressed as a single pipeline (54 call `distinct()` inline and
   the shell substitutes its result before the outer call runs; 4 record no
   call), and 51 more do not finish inside a 10 s cap on the pristine databases,
   which carry no secondary indexes because SQLite had none to carry. 4,554 of
   4,663 (97.7%) are scoreable. The earlier row-count pass, which had no timeout,
   reported 76 non-executable (54 shell-only, 14 parse errors, 8 execution
   errors). The two figures measure different things and must not be quoted
   together.
2. **Empty answers.** 5 of the 4,554 executable gold answers return no rows. The
   earlier row-count pass reported 43; 38 of those were regex-filter queries it
   returned nothing for because it did not decode the extracted regex markers.
   With the regex passed as a BSON regex they return 1-4 rows each. 5 is the
   correct figure.
3. **Databases.** 166 Spider folders shipped a `.sqlite` file and all 166 were
   migrated: 876 collections, 1,604,346 documents, 0 errors. 7 of them are empty
   (65 collections, 0 rows), leaving 159 databases and 811 collections with data.
   An earlier note said "159 databases, 805 collections"; that was the count of
   databases with data against a different collection tally and is superseded by
   the numbers above.

## Drift design

* One drift per database, on the collection the most questions read, on the
  field the questions read most, present in at least half the documents with one
  dominant scalar type.
* Operations: `rename`, `renest`, `retype`, `remove` (4 of the 6 families; the
  missing two change the collection set, not a field, and are not claimed).
* Partial application: a seeded ratio per database in [0.30, 0.70], selected by
  `HMAC-SHA256(seed, "doc", db, coll, _id)`. Version labels live in
  `__drift_meta`, never on the documents, because a query that returns whole
  documents would otherwise answer differently for a reason unrelated to the
  question.
* `remove` is lossy: the values are gone, so a different post-drift answer is
  correct. Those tasks are flagged and excluded from the equivalence
  requirement.

## Measured (all 159 scenarios, 4,554 tasks)

| Set | Control | Published metric | Ours (_id kept) |
| --- | --- | --- | --- |
| all 4,554 | stale | 74.07% | 73.56% |
| all 4,554 | drift_aware | 91.46% | 91.00% |
| affected 1,653 | stale | 31.70% | 31.22% |
| affected 1,653 | drift_aware | 79.37% | 79.01% |
| biting 1,137 | stale | 0.70% | 0.00% |
| biting 1,137 | drift_aware | 70.45% | 70.18% |

Silent vs hard, stale control on the 1,137 biting tasks: 1,133 silent, 4 hard.
The 8 tasks that score correct under the published metric and wrong under ours
are the `_id` defect appearing in a real table.

Rewrite equivalence: 1,198 of 1,244 non-lossy affected tasks (96.3%).
The 46 failures are 36 silent and 10 timeouts; the timeouts are all the
pipeline-form `$lookup` the rewriter produces, which is slower than the native
join. `remove` (409 affected) is lossy and excluded from the requirement.

Affected tasks by operation, stale accuracy: rename 143/444, retype 165/436,
renest 96/364, remove 112/409.

## How much a wrong answer their comparator accepts (`scripts/metric_defect2.py`)

1,987 gold questions have a `$group`. 1,470 could be measured. Each answer's key
was corrupted in a type-preserving way (strings get a zero-width space appended,
numbers +1, ObjectIds replaced) and the answer re-compared.

| `_id` kind | answers | published accepts | ours accepts |
| --- | ---: | ---: | ---: |
| compound object or ObjectId | 85 | 85 (100%) | 0 |
| scalar (negative control) | 1,385 | 0 | 0 |

Not measured: 431 with `_id: null` (nothing to corrupt), 70 with no `_id` in
every row, 1 with mixed key types, 15 that did not execute.

An earlier version of this file reported 71.39% and then 62.79%. Both are
withdrawn: the perturbation corrupted every `_id` regardless of kind, and the
comparator was described as deleting `_id` unconditionally. Against the rule as
written the defect is real but narrow: it covers the 85 compound/ObjectId-keyed
answers and does not touch the 1,385 scalar-keyed ones.

The practical effect on our own numbers is small: on the control outputs the two
comparators disagree on 23 and 21 of 4,554 tasks. Neither measurement shows that
DocSpider's published model scores are inflated.
