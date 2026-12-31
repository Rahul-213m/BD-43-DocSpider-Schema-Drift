# Mistral drift-grid report (regenerated controls, deterministic selection)

- Model: `mistralai/Mistral-7B-Instruct-v0.2`; predictions: `kaggle_runner/outputs_mistral.jsonl`
- Reference: frozen clean/pristine gold answers (results/revision/frozen/gold_answers_frozen.json)
- Completed drift cells: **237** (plus **20** clean cells) across **20** databases; NA cells: **3**; dev tasks: **614**
- Checkpoint: `results/revision/evaluation/mistral_grid_full.jsonl`

## Actual drifted document shares

| level | scenarios | min | mean | max |
| ---: | ---: | ---: | ---: | ---: |
| 10% | 79 | 0.059 | 0.142 | 0.333 |
| 30% | 79 | 0.083 | 0.334 | 0.533 |
| 50% | 79 | 0.167 | 0.514 | 0.778 |

### Actual share by operator and level

| operator | level | scenarios | min | mean | max |
|---|---:|---:|---:|---:|---:|
| rename | 10% | 20 | 0.059 | 0.141 | 0.333 |
| rename | 30% | 20 | 0.083 | 0.333 | 0.533 |
| rename | 50% | 20 | 0.167 | 0.512 | 0.778 |
| renest | 10% | 20 | 0.059 | 0.141 | 0.333 |
| renest | 30% | 20 | 0.083 | 0.333 | 0.533 |
| renest | 50% | 20 | 0.167 | 0.512 | 0.778 |
| retype | 10% | 19 | 0.059 | 0.145 | 0.333 |
| retype | 30% | 19 | 0.083 | 0.336 | 0.533 |
| retype | 50% | 19 | 0.167 | 0.518 | 0.778 |
| remove | 10% | 20 | 0.059 | 0.141 | 0.333 |
| remove | 30% | 20 | 0.083 | 0.333 | 0.533 |
| remove | 50% | 20 | 0.167 | 0.512 | 0.778 |

## Model accuracy by operator and level

| op | level | subset | comparator | n | correct | accuracy | 95% CI (cluster bootstrap) | clean→wrong | hard | silent | parse reject |
|---|---:|---|---|---:|---:|---:|---|---:|---:|---:|---:|
| clean | clean | all | published | 614 | 147 | 23.94% | 18.84%–28.55% | 0 | 61 | 255 | 151 |
| clean | clean | all | ours | 614 | 88 | 14.33% | 11.04%–17.66% | 0 | 61 | 314 | 151 |
| rename | 10% | all | published | 614 | 133 | 21.66% | 16.89%–26.41% | 14 | 54 | 276 | 151 |
| rename | 10% | all | ours | 614 | 79 | 12.87% | 9.96%–15.52% | 9 | 54 | 330 | 151 |
| rename | 10% | affected | published | 203 | 12 | 5.91% | 2.12%–10.68% | 13 | 15 | 109 | 67 |
| rename | 10% | affected | ours | 203 | 6 | 2.96% | 0.51%–5.99% | 9 | 15 | 115 | 67 |
| rename | 30% | all | published | 614 | 126 | 20.52% | 15.86%–25.24% | 21 | 54 | 283 | 151 |
| rename | 30% | all | ours | 614 | 75 | 12.21% | 9.38%–14.93% | 13 | 54 | 334 | 151 |
| rename | 30% | affected | published | 203 | 5 | 2.46% | 0.00%–6.00% | 20 | 15 | 116 | 67 |
| rename | 30% | affected | ours | 203 | 2 | 0.99% | 0.00%–3.03% | 13 | 15 | 119 | 67 |
| rename | 50% | all | published | 614 | 124 | 20.20% | 15.76%–24.58% | 23 | 54 | 285 | 151 |
| rename | 50% | all | ours | 614 | 75 | 12.21% | 9.38%–14.93% | 13 | 54 | 334 | 151 |
| rename | 50% | affected | published | 203 | 3 | 1.48% | 0.00%–3.72% | 22 | 15 | 118 | 67 |
| rename | 50% | affected | ours | 203 | 2 | 0.99% | 0.00%–3.03% | 13 | 15 | 119 | 67 |
| renest | 10% | all | published | 614 | 133 | 21.66% | 16.89%–26.41% | 14 | 54 | 276 | 151 |
| renest | 10% | all | ours | 614 | 80 | 13.03% | 10.20%–15.68% | 8 | 54 | 329 | 151 |
| renest | 10% | affected | published | 203 | 12 | 5.91% | 2.12%–10.68% | 13 | 15 | 109 | 67 |
| renest | 10% | affected | ours | 203 | 7 | 3.45% | 0.85%–6.71% | 8 | 15 | 114 | 67 |
| renest | 30% | all | published | 614 | 126 | 20.52% | 15.86%–25.24% | 21 | 54 | 283 | 151 |
| renest | 30% | all | ours | 614 | 75 | 12.21% | 9.38%–14.93% | 13 | 54 | 334 | 151 |
| renest | 30% | affected | published | 203 | 5 | 2.46% | 0.00%–6.00% | 20 | 15 | 116 | 67 |
| renest | 30% | affected | ours | 203 | 2 | 0.99% | 0.00%–3.03% | 13 | 15 | 119 | 67 |
| renest | 50% | all | published | 614 | 124 | 20.20% | 15.76%–24.58% | 23 | 54 | 285 | 151 |
| renest | 50% | all | ours | 614 | 75 | 12.21% | 9.38%–14.93% | 13 | 54 | 334 | 151 |
| renest | 50% | affected | published | 203 | 3 | 1.48% | 0.00%–3.72% | 22 | 15 | 118 | 67 |
| renest | 50% | affected | ours | 203 | 2 | 0.99% | 0.00%–3.03% | 13 | 15 | 119 | 67 |
| retype | 10% | all | published | 612 | 131 | 21.41% | 16.87%–25.77% | 16 | 54 | 276 | 151 |
| retype | 10% | all | ours | 612 | 80 | 13.07% | 10.32%–15.83% | 8 | 54 | 327 | 151 |
| retype | 10% | affected | published | 201 | 10 | 4.98% | 1.52%–8.97% | 15 | 15 | 109 | 67 |
| retype | 10% | affected | ours | 201 | 7 | 3.48% | 0.93%–6.80% | 8 | 15 | 112 | 67 |
| retype | 30% | all | published | 612 | 124 | 20.26% | 15.93%–24.60% | 23 | 54 | 283 | 151 |
| retype | 30% | all | ours | 612 | 75 | 12.25% | 9.48%–15.01% | 13 | 54 | 332 | 151 |
| retype | 30% | affected | published | 201 | 3 | 1.49% | 0.00%–3.85% | 22 | 15 | 116 | 67 |
| retype | 30% | affected | ours | 201 | 2 | 1.00% | 0.00%–3.09% | 13 | 15 | 117 | 67 |
| retype | 50% | all | published | 612 | 124 | 20.26% | 15.93%–24.60% | 23 | 54 | 283 | 151 |
| retype | 50% | all | ours | 612 | 75 | 12.25% | 9.48%–15.01% | 13 | 54 | 332 | 151 |
| retype | 50% | affected | published | 201 | 3 | 1.49% | 0.00%–3.85% | 22 | 15 | 116 | 67 |
| retype | 50% | affected | ours | 201 | 2 | 1.00% | 0.00%–3.09% | 13 | 15 | 117 | 67 |
| remove | 10% | all | published | 614 | 133 | 21.66% | 16.89%–26.41% | 14 | 54 | 276 | 151 |
| remove | 10% | all | ours | 614 | 79 | 12.87% | 9.96%–15.52% | 9 | 54 | 330 | 151 |
| remove | 10% | affected | published | 203 | 12 | 5.91% | 2.12%–10.68% | 13 | 15 | 109 | 67 |
| remove | 10% | affected | ours | 203 | 6 | 2.96% | 0.51%–5.99% | 9 | 15 | 115 | 67 |
| remove | 30% | all | published | 614 | 126 | 20.52% | 15.86%–25.24% | 21 | 54 | 283 | 151 |
| remove | 30% | all | ours | 614 | 75 | 12.21% | 9.38%–14.93% | 13 | 54 | 334 | 151 |
| remove | 30% | affected | published | 203 | 5 | 2.46% | 0.00%–6.00% | 20 | 15 | 116 | 67 |
| remove | 30% | affected | ours | 203 | 2 | 0.99% | 0.00%–3.03% | 13 | 15 | 119 | 67 |
| remove | 50% | all | published | 614 | 124 | 20.20% | 15.76%–24.58% | 23 | 54 | 285 | 151 |
| remove | 50% | all | ours | 614 | 75 | 12.21% | 9.38%–14.93% | 13 | 54 | 334 | 151 |
| remove | 50% | affected | published | 203 | 3 | 1.48% | 0.00%–3.72% | 22 | 15 | 118 | 67 |
| remove | 50% | affected | ours | 203 | 2 | 0.99% | 0.00%–3.03% | 13 | 15 | 119 | 67 |

## Regenerated stale and drift-aware controls

| op | level | subset | control | comparator | n | correct | accuracy | hard | silent |
|---|---:|---|---|---|---:|---:|---:|---:|---:|
| rename | 10% | all | stale | published | 614 | 525 | 85.50% | 0 | 89 |
| rename | 10% | all | stale | ours | 614 | 523 | 85.18% | 0 | 91 |
| rename | 10% | all | aware | published | 614 | 609 | 99.19% | 0 | 5 |
| rename | 10% | all | aware | ours | 614 | 610 | 99.35% | 0 | 4 |
| rename | 10% | affected | stale | published | 203 | 117 | 57.64% | 0 | 86 |
| rename | 10% | affected | stale | ours | 203 | 117 | 57.64% | 0 | 86 |
| rename | 10% | affected | aware | published | 203 | 202 | 99.51% | 0 | 1 |
| rename | 10% | affected | aware | ours | 203 | 201 | 99.01% | 0 | 2 |
| rename | 30% | all | stale | published | 614 | 472 | 76.87% | 0 | 142 |
| rename | 30% | all | stale | ours | 614 | 474 | 77.20% | 0 | 140 |
| rename | 30% | all | aware | published | 614 | 611 | 99.51% | 0 | 3 |
| rename | 30% | all | aware | ours | 614 | 608 | 99.02% | 0 | 6 |
| rename | 30% | affected | stale | published | 203 | 66 | 32.51% | 0 | 137 |
| rename | 30% | affected | stale | ours | 203 | 66 | 32.51% | 0 | 137 |
| rename | 30% | affected | aware | published | 203 | 202 | 99.51% | 0 | 1 |
| rename | 30% | affected | aware | ours | 203 | 201 | 99.01% | 0 | 2 |
| rename | 50% | all | stale | published | 614 | 452 | 73.62% | 0 | 162 |
| rename | 50% | all | stale | ours | 614 | 452 | 73.62% | 0 | 162 |
| rename | 50% | all | aware | published | 614 | 609 | 99.19% | 0 | 5 |
| rename | 50% | all | aware | ours | 614 | 608 | 99.02% | 0 | 6 |
| rename | 50% | affected | stale | published | 203 | 44 | 21.67% | 0 | 159 |
| rename | 50% | affected | stale | ours | 203 | 44 | 21.67% | 0 | 159 |
| rename | 50% | affected | aware | published | 203 | 202 | 99.51% | 0 | 1 |
| rename | 50% | affected | aware | ours | 203 | 201 | 99.01% | 0 | 2 |
| renest | 10% | all | stale | published | 614 | 524 | 85.34% | 0 | 90 |
| renest | 10% | all | stale | ours | 614 | 525 | 85.50% | 0 | 89 |
| renest | 10% | all | aware | published | 614 | 608 | 99.02% | 0 | 6 |
| renest | 10% | all | aware | ours | 614 | 609 | 99.19% | 0 | 5 |
| renest | 10% | affected | stale | published | 203 | 117 | 57.64% | 0 | 86 |
| renest | 10% | affected | stale | ours | 203 | 118 | 58.13% | 0 | 85 |
| renest | 10% | affected | aware | published | 203 | 201 | 99.01% | 0 | 2 |
| renest | 10% | affected | aware | ours | 203 | 202 | 99.51% | 0 | 1 |
| renest | 30% | all | stale | published | 614 | 473 | 77.04% | 0 | 141 |
| renest | 30% | all | stale | ours | 614 | 473 | 77.04% | 0 | 141 |
| renest | 30% | all | aware | published | 614 | 610 | 99.35% | 0 | 4 |
| renest | 30% | all | aware | ours | 614 | 611 | 99.51% | 0 | 3 |
| renest | 30% | affected | stale | published | 203 | 66 | 32.51% | 0 | 137 |
| renest | 30% | affected | stale | ours | 203 | 66 | 32.51% | 0 | 137 |
| renest | 30% | affected | aware | published | 203 | 201 | 99.01% | 0 | 2 |
| renest | 30% | affected | aware | ours | 203 | 202 | 99.51% | 0 | 1 |
| renest | 50% | all | stale | published | 614 | 449 | 73.13% | 0 | 165 |
| renest | 50% | all | stale | ours | 614 | 451 | 73.45% | 0 | 163 |
| renest | 50% | all | aware | published | 614 | 611 | 99.51% | 0 | 3 |
| renest | 50% | all | aware | ours | 614 | 608 | 99.02% | 0 | 6 |
| renest | 50% | affected | stale | published | 203 | 44 | 21.67% | 0 | 159 |
| renest | 50% | affected | stale | ours | 203 | 44 | 21.67% | 0 | 159 |
| renest | 50% | affected | aware | published | 203 | 202 | 99.51% | 0 | 1 |
| renest | 50% | affected | aware | ours | 203 | 201 | 99.01% | 0 | 2 |
| retype | 10% | all | stale | published | 612 | 521 | 85.13% | 0 | 91 |
| retype | 10% | all | stale | ours | 612 | 521 | 85.13% | 0 | 91 |
| retype | 10% | all | aware | published | 612 | 608 | 99.35% | 0 | 4 |
| retype | 10% | all | aware | ours | 612 | 607 | 99.18% | 0 | 5 |
| retype | 10% | affected | stale | published | 201 | 113 | 56.22% | 0 | 88 |
| retype | 10% | affected | stale | ours | 201 | 113 | 56.22% | 0 | 88 |
| retype | 10% | affected | aware | published | 201 | 200 | 99.50% | 0 | 1 |
| retype | 10% | affected | aware | ours | 201 | 199 | 99.00% | 0 | 2 |
| retype | 30% | all | stale | published | 612 | 472 | 77.12% | 0 | 140 |
| retype | 30% | all | stale | ours | 612 | 470 | 76.80% | 0 | 142 |
| retype | 30% | all | aware | published | 612 | 607 | 99.18% | 0 | 5 |
| retype | 30% | all | aware | ours | 612 | 608 | 99.35% | 0 | 4 |
| retype | 30% | affected | stale | published | 201 | 63 | 31.34% | 0 | 138 |
| retype | 30% | affected | stale | ours | 201 | 63 | 31.34% | 0 | 138 |
| retype | 30% | affected | aware | published | 201 | 200 | 99.50% | 0 | 1 |
| retype | 30% | affected | aware | ours | 201 | 199 | 99.00% | 0 | 2 |
| retype | 50% | all | stale | published | 612 | 452 | 73.86% | 0 | 160 |
| retype | 50% | all | stale | ours | 612 | 450 | 73.53% | 0 | 162 |
| retype | 50% | all | aware | published | 612 | 608 | 99.35% | 0 | 4 |
| retype | 50% | all | aware | ours | 612 | 609 | 99.51% | 0 | 3 |
| retype | 50% | affected | stale | published | 201 | 44 | 21.89% | 0 | 157 |
| retype | 50% | affected | stale | ours | 201 | 44 | 21.89% | 0 | 157 |
| retype | 50% | affected | aware | published | 201 | 200 | 99.50% | 0 | 1 |
| retype | 50% | affected | aware | ours | 201 | 199 | 99.00% | 0 | 2 |
| remove | 10% | all | stale | published | 614 | 525 | 85.50% | 0 | 89 |
| remove | 10% | all | stale | ours | 614 | 524 | 85.34% | 0 | 90 |
| remove | 10% | all | aware | published | 614 | 525 | 85.50% | 0 | 89 |
| remove | 10% | all | aware | ours | 614 | 527 | 85.83% | 0 | 87 |
| remove | 10% | affected | stale | published | 203 | 117 | 57.64% | 0 | 86 |
| remove | 10% | affected | stale | ours | 203 | 118 | 58.13% | 0 | 85 |
| remove | 10% | affected | aware | published | 203 | 117 | 57.64% | 0 | 86 |
| remove | 10% | affected | aware | ours | 203 | 117 | 57.64% | 0 | 86 |
| remove | 30% | all | stale | published | 614 | 475 | 77.36% | 0 | 139 |
| remove | 30% | all | stale | ours | 614 | 473 | 77.04% | 0 | 141 |
| remove | 30% | all | aware | published | 614 | 472 | 76.87% | 0 | 142 |
| remove | 30% | all | aware | ours | 614 | 474 | 77.20% | 0 | 140 |
| remove | 30% | affected | stale | published | 203 | 66 | 32.51% | 0 | 137 |
| remove | 30% | affected | stale | ours | 203 | 66 | 32.51% | 0 | 137 |
| remove | 30% | affected | aware | published | 203 | 66 | 32.51% | 0 | 137 |
| remove | 30% | affected | aware | ours | 203 | 66 | 32.51% | 0 | 137 |
| remove | 50% | all | stale | published | 614 | 451 | 73.45% | 0 | 163 |
| remove | 50% | all | stale | ours | 614 | 451 | 73.45% | 0 | 163 |
| remove | 50% | all | aware | published | 614 | 453 | 73.78% | 0 | 161 |
| remove | 50% | all | aware | ours | 614 | 453 | 73.78% | 0 | 161 |
| remove | 50% | affected | stale | published | 203 | 45 | 22.17% | 0 | 158 |
| remove | 50% | affected | stale | ours | 203 | 45 | 22.17% | 0 | 158 |
| remove | 50% | affected | aware | published | 203 | 45 | 22.17% | 0 | 158 |
| remove | 50% | affected | aware | ours | 203 | 45 | 22.17% | 0 | 158 |

## Definitions

- **hard**: prediction/control execution error or timeout on the drift database
- **silent**: scored (executed) but wrong answer on the pristine gold reference
- **parse_rejection**: prediction failed parsing or safe static checks; not in hard/silent and never correct
- **clean_correct_become_wrong**: task correct on clean under the same comparator and wrong after drift
