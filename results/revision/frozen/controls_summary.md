# Frozen controls summary

Frozen tasks: **4601** across 159 databases (single-seeded drift per database, seed 20261228).
Flagged unstable: **1078**; stable subset: **3523**.

## All frozen tasks

| Set | n | Control | Metric | Correct | Hard | Silent | Accuracy |
|---|---:|---|---|---:|---:|---:|---:|
| all | 4601 | stale | pub | 3368 | 0 | 1233 | 73.2% |
| all | 4601 | stale | ours | 3342 | 0 | 1259 | 72.64% |
| all | 4601 | aware | pub | 4216 | 9 | 376 | 91.63% |
| all | 4601 | aware | ours | 4203 | 9 | 389 | 91.35% |
| affected | 1556 | stale | pub | 357 | 0 | 1199 | 22.94% |
| affected | 1556 | stale | ours | 349 | 0 | 1207 | 22.43% |
| affected | 1556 | aware | pub | 1205 | 9 | 342 | 77.44% |
| affected | 1556 | aware | ours | 1203 | 9 | 344 | 77.31% |
| biting | 1207 | stale | pub | 8 | 0 | 1199 | 0.66% |
| biting | 1207 | stale | ours | 0 | 0 | 1207 | 0.0% |
| biting | 1207 | aware | pub | 863 | 7 | 337 | 71.5% |
| biting | 1207 | aware | ours | 861 | 7 | 339 | 71.33% |

## Stable subset (unstable=false)

| Set | n | Control | Metric | Correct | Hard | Silent | Accuracy |
|---|---:|---|---|---:|---:|---:|---:|
| all | 3523 | stale | pub | 2557 | 0 | 966 | 72.58% |
| all | 3523 | stale | ours | 2554 | 0 | 969 | 72.5% |
| all | 3523 | aware | pub | 3232 | 7 | 284 | 91.74% |
| all | 3523 | aware | ours | 3231 | 7 | 285 | 91.71% |
| affected | 1204 | stale | pub | 250 | 0 | 954 | 20.76% |
| affected | 1204 | stale | ours | 247 | 0 | 957 | 20.51% |
| affected | 1204 | aware | pub | 925 | 7 | 272 | 76.83% |
| affected | 1204 | aware | ours | 924 | 7 | 273 | 76.74% |
| biting | 957 | stale | pub | 3 | 0 | 954 | 0.31% |
| biting | 957 | stale | ours | 0 | 0 | 957 | 0.0% |
| biting | 957 | aware | pub | 681 | 5 | 271 | 71.16% |
| biting | 957 | aware | ours | 680 | 5 | 272 | 71.06% |

## Actual realised drift shares (single-drift scenarios)

- scenarios: 159, min 0.142857, mean 0.5175, max 1.0
- remove: n=1090, min 0.142857, mean 0.4928, max 0.866667
- rename: n=1131, min 0.166667, mean 0.5748, max 1.0
- renest: n=1090, min 0.166667, mean 0.4849, max 0.875
- retype: n=1290, min 0.142857, mean 0.5158, max 1.0

## Structural timeouts

- gold pipelines: 2 (train 3974, 3975)
- control executions (aware rewrites on flight_4): 9
- malformed gold pipelines (OperationFailure): 2 (train 600, 623)
