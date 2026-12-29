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

