## Figures

Every number below is written by `scripts/report.py`. The task tables come from **out/ (the pre-fix run)**; the data and defect figures come from `out/`. Run `REPORT_TASKS=<tasks.json> REPORT_RUN='<label>' python3 scripts/report.py` to regenerate this section from a different run.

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
- Tasks: **4,554** (train 3,985, dev 569); affected **1,653**; drift-biting **1,137**
- Affected tasks on the lossy operation: 409; affected tasks whose answer is a whole document: 152
- Inert scenarios: no affected task: course_teach, museum_visit; no biting task: aircraft, course_teach, department_management, museum_visit, party_people, pets_1, student_transcripts_tracking, wta_1

### Execution accuracy, both comparators

| Task set | n | Control | Published metric | Ours (`_id` kept) |
| --- | ---: | --- | ---: | ---: |
| all tasks | 4,554 | `stale` | 74.07% | 73.56% |
| all tasks | 4,554 | `aware` | 91.46% | 91.00% |
| affected | 1,653 | `stale` | 31.70% | 31.22% |
| affected | 1,653 | `aware` | 79.37% | 79.01% |
| biting | 1,137 | `stale` | 0.70% | 0.00% |
| biting | 1,137 | `aware` | 70.45% | 70.18% |

### Failures on the biting set

- `stale`: silent **1,133**, hard **4**, correct 0 (ours); published metric scores 8 correct
- `drift_aware`: silent **328**, hard **11**, correct 798

### Rewrite equivalence

- Attempted (non-lossy affected tasks): **1,244**
- Verified equivalent on the drifted collection: **1,198** (96.30%)
- Misses: 36 silent, 10 hard (20 renest, 14 rename, 12 retype)
- Misses by database: bike_1 1, club_1 2, college_3 1, cre_Doc_Tracking_DB 1, customers_and_addresses 2, customers_card_transactions 2, department_store 2, dog_kennels 3, film_rank 1, flight_2 4, flight_4 10, local_govt_in_alabama 1, machine_repair 1, manufacturer 1, match_season 2, medicine_enzyme_interaction 1, mountain_photos 1, movie_1 2, program_share 1, restaurant_1 1, scientist_1 2, soccer_2 3, store_1 1

### By operation, affected tasks

| Operation | affected | stale correct | stale silent | stale hard | aware correct | aware silent | aware hard |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| remove | 409 | 112 | 296 | 1 | 108 | 300 | 1 |
| rename | 444 | 143 | 301 | 0 | 430 | 14 | 0 |
| renest | 364 | 96 | 265 | 3 | 344 | 10 | 10 |
| retype | 436 | 165 | 271 | 0 | 424 | 12 | 0 |

### The metric defect

DocSpider's comparator deletes `_id` when it is an ObjectId or a compound object, rewrites `_id: null` to the string "null", and keeps scalar `_id`. Only answers keyed by a compound object or an ObjectId are exposed to it.

- Group-by gold questions: 1,987; measured: **1,470**
- Keyed by a compound object or an ObjectId: **85** answers; the published comparator accepts the corrupted answer in **85** of them
- Keyed by a scalar (negative control): **1,385** answers; published accepts **0** - the rule keeps scalar keys, so the corruption is caught
- Ours accepts 0 in every group
- Not measured: 431 null key, 70 no _id in every row, 1 mixed key types, 15 did not execute

### Comparator disagreement on real predictions

- `stale`: 23 of 4,554 tasks score differently under the two comparators
- `drift_aware`: 21 of 4,554

Seed: `20261228`

