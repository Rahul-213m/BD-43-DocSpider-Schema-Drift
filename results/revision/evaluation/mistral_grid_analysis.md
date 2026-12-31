# Mistral drift-grid analysis

## Method
- Model: `mistralai/Mistral-7B-Instruct-v0.2`; predictions `kaggle_runner/outputs_mistral.jsonl`, prompts `kaggle_runner/prompts.jsonl`.
- Source report: `results/revision/evaluation/mistral_grid_full_report.json`; saved per-cell results: `results/revision/evaluation/mistral_grid_full.jsonl`.
- Scope: **614** dev tasks across **20** databases; **237** drift cells plus **20** clean cells; **3** NA cells.
- Reference: frozen clean/pristine gold answers (results/revision/frozen/gold_answers_frozen.json).
- Each cell used one temporary database built with deterministic `run_grid` selection; model and both controls (stale, drift-aware) ran on that same database. No legacy grid numbers were used.
- Confidence intervals in the report are cluster bootstrap intervals (seed `20261229`, 10,000 replicates). Added paired-drop CIs are task-paired and database-resampled with the same seed/replicates; added taxonomy, clean-affected, and stable-only figures are computed from the saved checkpoint rows only.

## Results

### 1. Accuracy by change type and level, including clean affected rows
| change | level | all n | all published | all ours | affected n | affected published | affected ours |
|---|---:|---:|---|---|---:|---|---|
| clean | clean | 614 | 147/614, 23.94% [18.84%–28.55%] | 88/614, 14.33% [11.04%–17.66%] | 203 | 25/203, 12.32% [4.54%–21.91%] | 15/203, 7.39% [1.63%–15.21%] |
| clean (retype tasks) | clean | 612 | 147/612, 24.02% [19.04%–28.60%] | 88/612, 14.38% [11.13%–17.67%] | 201 | 25/201, 12.44% [4.62%–22.01%] | 15/201, 7.46% [1.71%–15.58%] |
| rename | 10% | 614 | 133/614, 21.66% [16.89%–26.41%] | 79/614, 12.87% [9.96%–15.52%] | 203 | 12/203, 5.91% [2.12%–10.68%] | 6/203, 2.96% [0.51%–5.99%] |
| rename | 30% | 614 | 126/614, 20.52% [15.86%–25.24%] | 75/614, 12.21% [9.38%–14.93%] | 203 | 5/203, 2.46% [0.00%–6.00%] | 2/203, 0.99% [0.00%–3.03%] |
| rename | 50% | 614 | 124/614, 20.20% [15.76%–24.58%] | 75/614, 12.21% [9.38%–14.93%] | 203 | 3/203, 1.48% [0.00%–3.72%] | 2/203, 0.99% [0.00%–3.03%] |
| renest | 10% | 614 | 133/614, 21.66% [16.89%–26.41%] | 80/614, 13.03% [10.20%–15.68%] | 203 | 12/203, 5.91% [2.12%–10.68%] | 7/203, 3.45% [0.85%–6.71%] |
| renest | 30% | 614 | 126/614, 20.52% [15.86%–25.24%] | 75/614, 12.21% [9.38%–14.93%] | 203 | 5/203, 2.46% [0.00%–6.00%] | 2/203, 0.99% [0.00%–3.03%] |
| renest | 50% | 614 | 124/614, 20.20% [15.76%–24.58%] | 75/614, 12.21% [9.38%–14.93%] | 203 | 3/203, 1.48% [0.00%–3.72%] | 2/203, 0.99% [0.00%–3.03%] |
| retype | 10% | 612 | 131/612, 21.41% [16.87%–25.77%] | 80/612, 13.07% [10.32%–15.83%] | 201 | 10/201, 4.98% [1.52%–8.97%] | 7/201, 3.48% [0.93%–6.80%] |
| retype | 30% | 612 | 124/612, 20.26% [15.93%–24.60%] | 75/612, 12.25% [9.48%–15.01%] | 201 | 3/201, 1.49% [0.00%–3.85%] | 2/201, 1.00% [0.00%–3.09%] |
| retype | 50% | 612 | 124/612, 20.26% [15.93%–24.60%] | 75/612, 12.25% [9.48%–15.01%] | 201 | 3/201, 1.49% [0.00%–3.85%] | 2/201, 1.00% [0.00%–3.09%] |
| remove | 10% | 614 | 133/614, 21.66% [16.89%–26.41%] | 79/614, 12.87% [9.96%–15.52%] | 203 | 12/203, 5.91% [2.12%–10.68%] | 6/203, 2.96% [0.51%–5.99%] |
| remove | 30% | 614 | 126/614, 20.52% [15.86%–25.24%] | 75/614, 12.21% [9.38%–14.93%] | 203 | 5/203, 2.46% [0.00%–6.00%] | 2/203, 0.99% [0.00%–3.03%] |
| remove | 50% | 614 | 124/614, 20.20% [15.76%–24.58%] | 75/614, 12.21% [9.38%–14.93%] | 203 | 3/203, 1.48% [0.00%–3.72%] | 2/203, 0.99% [0.00%–3.03%] |

Stricter-comparator (`ours`) clean baseline for affected tasks: **15/203 = 7.39%** (95% CI 1.63%–15.21%), and **15/201 = 7.46%** (95% CI 1.71%–15.58%) for the retype task set.

### 2. Clean-correct queries that became wrong
All clean-correct-to-wrong transitions are **silent**; **hard = 0** in every cell/subset.

| change | level | subset | n | published clean→wrong (hard / silent) | ours clean→wrong (hard / silent) |
|---|---:|---|---:|---|---|
| clean | clean | all | 614 | 0 (0 / 0) | 0 (0 / 0) |
| rename | 10% | all | 614 | 14 (0 / 14) | 9 (0 / 9) |
| rename | 10% | affected | 203 | 13 (0 / 13) | 9 (0 / 9) |
| rename | 30% | all | 614 | 21 (0 / 21) | 13 (0 / 13) |
| rename | 30% | affected | 203 | 20 (0 / 20) | 13 (0 / 13) |
| rename | 50% | all | 614 | 23 (0 / 23) | 13 (0 / 13) |
| rename | 50% | affected | 203 | 22 (0 / 22) | 13 (0 / 13) |
| renest | 10% | all | 614 | 14 (0 / 14) | 8 (0 / 8) |
| renest | 10% | affected | 203 | 13 (0 / 13) | 8 (0 / 8) |
| renest | 30% | all | 614 | 21 (0 / 21) | 13 (0 / 13) |
| renest | 30% | affected | 203 | 20 (0 / 20) | 13 (0 / 13) |
| renest | 50% | all | 614 | 23 (0 / 23) | 13 (0 / 13) |
| renest | 50% | affected | 203 | 22 (0 / 22) | 13 (0 / 13) |
| retype | 10% | all | 612 | 16 (0 / 16) | 8 (0 / 8) |
| retype | 10% | affected | 201 | 15 (0 / 15) | 8 (0 / 8) |
| retype | 30% | all | 612 | 23 (0 / 23) | 13 (0 / 13) |
| retype | 30% | affected | 201 | 22 (0 / 22) | 13 (0 / 13) |
| retype | 50% | all | 612 | 23 (0 / 23) | 13 (0 / 13) |
| retype | 50% | affected | 201 | 22 (0 / 22) | 13 (0 / 13) |
| remove | 10% | all | 614 | 14 (0 / 14) | 9 (0 / 9) |
| remove | 10% | affected | 203 | 13 (0 / 13) | 9 (0 / 9) |
| remove | 30% | all | 614 | 21 (0 / 21) | 13 (0 / 13) |
| remove | 30% | affected | 203 | 20 (0 / 20) | 13 (0 / 13) |
| remove | 50% | all | 614 | 23 (0 / 23) | 13 (0 / 13) |
| remove | 50% | affected | 203 | 22 (0 / 22) | 13 (0 / 13) |

### Paired drop from clean to each drift level
Drop is clean accuracy minus drift accuracy, in percentage points; 95% CI is paired by task and resampled by database.

| change | level | all published drop [95% CI] | all ours drop [95% CI] | affected published drop [95% CI] | affected ours drop [95% CI] |
|---|---:|---|---|---|---|
| rename | 10% | 2.28 pp [0.51–4.44] | 1.47 pp [0.17–3.13] | 6.40 pp [1.06–13.15] | 4.43 pp [0.52–9.60] |
| rename | 30% | 3.42 pp [1.21–6.01] | 2.12 pp [0.52–4.04] | 9.85 pp [3.14–17.74] | 6.40 pp [1.63–12.43] |
| rename | 50% | 3.75 pp [1.54–6.25] | 2.12 pp [0.52–4.04] | 10.84 pp [4.02–18.95] | 6.40 pp [1.63–12.43] |
| renest | 10% | 2.28 pp [0.51–4.44] | 1.30 pp [0.00–2.95] | 6.40 pp [1.06–13.15] | 3.94 pp [0.00–8.97] |
| renest | 30% | 3.42 pp [1.21–6.01] | 2.12 pp [0.52–4.04] | 9.85 pp [3.14–17.74] | 6.40 pp [1.63–12.43] |
| renest | 50% | 3.75 pp [1.54–6.25] | 2.12 pp [0.52–4.04] | 10.84 pp [4.02–18.95] | 6.40 pp [1.63–12.43] |
| retype | 10% | 2.61 pp [0.81–4.83] | 1.31 pp [0.00–3.00] | 7.46 pp [1.76–14.80] | 3.98 pp [0.00–9.28] |
| retype | 30% | 3.76 pp [1.55–6.25] | 2.12 pp [0.55–4.13] | 10.95 pp [4.08–19.15] | 6.47 pp [1.71–12.68] |
| retype | 50% | 3.76 pp [1.55–6.25] | 2.12 pp [0.55–4.13] | 10.95 pp [4.08–19.15] | 6.47 pp [1.71–12.68] |
| remove | 10% | 2.28 pp [0.51–4.44] | 1.47 pp [0.17–3.13] | 6.40 pp [1.06–13.15] | 4.43 pp [0.52–9.60] |
| remove | 30% | 3.42 pp [1.21–6.01] | 2.12 pp [0.52–4.04] | 9.85 pp [3.14–17.74] | 6.40 pp [1.63–12.43] |
| remove | 50% | 3.75 pp [1.54–6.25] | 2.12 pp [0.52–4.04] | 10.84 pp [4.02–18.95] | 6.40 pp [1.63–12.43] |

### 3. Error taxonomy by change type and level
The five taxonomy labels use the stricter (`ours`, `_id`-keeping) comparator for clean/drift gold reference. Unlabelled failures are parse/static rejections; `no error / correct` counts rows with no label that executed. Every row reconciles to its task total (614, or 612 for retype).

| change | level | wrong or old field path | type mismatch | missing-value handling | execution error | wrong even on clean data | unlabelled failures | no error / correct | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| clean | clean | 0 | 0 | 0 | 61 | 317 | 151 | 85 | 614 |
| rename | 10% | 7 | 0 | 1 | 54 | 324 | 151 | 77 | 614 |
| rename | 30% | 9 | 0 | 2 | 54 | 324 | 151 | 74 | 614 |
| rename | 50% | 9 | 0 | 2 | 54 | 324 | 151 | 74 | 614 |
| renest | 10% | 6 | 0 | 1 | 54 | 324 | 151 | 78 | 614 |
| renest | 30% | 9 | 0 | 2 | 54 | 324 | 151 | 74 | 614 |
| renest | 50% | 9 | 0 | 2 | 54 | 324 | 151 | 74 | 614 |
| retype | 10% | 0 | 7 | 0 | 54 | 322 | 151 | 78 | 612 |
| retype | 30% | 0 | 11 | 0 | 54 | 322 | 151 | 74 | 612 |
| retype | 50% | 0 | 11 | 0 | 54 | 322 | 151 | 74 | 612 |
| remove | 10% | 0 | 0 | 8 | 54 | 324 | 151 | 77 | 614 |
| remove | 30% | 0 | 0 | 11 | 54 | 324 | 151 | 74 | 614 |
| remove | 50% | 0 | 0 | 11 | 54 | 324 | 151 | 74 | 614 |

### 4. Accuracy excluding unstable tasks
Stable = `unstable == false`; same layout as the main accuracy table.

| change | level | all n | all published | all ours | affected n | affected published | affected ours |
|---|---:|---:|---|---|---:|---|---|
| clean | clean | 468 | 121/468, 25.85% [21.25%–30.06%] | 70/468, 14.96% [11.42%–18.53%] | 155 | 17/155, 10.97% [4.64%–19.17%] | 7/155, 4.52% [0.74%–8.82%] |
| clean (retype tasks) | clean | 466 | 121/466, 25.97% [21.43%–30.19%] | 70/466, 15.02% [11.52%–18.74%] | 153 | 17/153, 11.11% [4.74%–19.71%] | 7/153, 4.58% [0.76%–9.04%] |
| rename | 10% | 468 | 113/468, 24.15% [19.60%–28.44%] | 68/468, 14.53% [11.13%–18.20%] | 155 | 10/155, 6.45% [2.02%–12.36%] | 5/155, 3.23% [0.66%–6.37%] |
| rename | 30% | 468 | 107/468, 22.86% [18.53%–27.02%] | 65/468, 13.89% [10.43%–17.62%] | 155 | 4/155, 2.58% [0.00%–7.04%] | 2/155, 1.29% [0.00%–4.12%] |
| rename | 50% | 468 | 105/468, 22.44% [18.28%–26.43%] | 65/468, 13.89% [10.43%–17.62%] | 155 | 2/155, 1.29% [0.00%–4.12%] | 2/155, 1.29% [0.00%–4.12%] |
| renest | 10% | 468 | 113/468, 24.15% [19.60%–28.44%] | 68/468, 14.53% [11.13%–18.20%] | 155 | 10/155, 6.45% [2.02%–12.36%] | 5/155, 3.23% [0.66%–6.37%] |
| renest | 30% | 468 | 107/468, 22.86% [18.53%–27.02%] | 65/468, 13.89% [10.43%–17.62%] | 155 | 4/155, 2.58% [0.00%–7.04%] | 2/155, 1.29% [0.00%–4.12%] |
| renest | 50% | 468 | 105/468, 22.44% [18.28%–26.43%] | 65/468, 13.89% [10.43%–17.62%] | 155 | 2/155, 1.29% [0.00%–4.12%] | 2/155, 1.29% [0.00%–4.12%] |
| retype | 10% | 466 | 111/466, 23.82% [19.54%–27.90%] | 68/466, 14.59% [11.24%–18.31%] | 153 | 8/153, 5.23% [1.28%–10.22%] | 5/153, 3.27% [0.67%–6.59%] |
| retype | 30% | 466 | 105/466, 22.53% [18.50%–26.41%] | 65/466, 13.95% [10.53%–17.76%] | 153 | 2/153, 1.31% [0.00%–4.23%] | 2/153, 1.31% [0.00%–4.23%] |
| retype | 50% | 466 | 105/466, 22.53% [18.50%–26.41%] | 65/466, 13.95% [10.53%–17.76%] | 153 | 2/153, 1.31% [0.00%–4.23%] | 2/153, 1.31% [0.00%–4.23%] |
| remove | 10% | 468 | 113/468, 24.15% [19.60%–28.44%] | 68/468, 14.53% [11.13%–18.20%] | 155 | 10/155, 6.45% [2.02%–12.36%] | 5/155, 3.23% [0.66%–6.37%] |
| remove | 30% | 468 | 107/468, 22.86% [18.53%–27.02%] | 65/468, 13.89% [10.43%–17.62%] | 155 | 4/155, 2.58% [0.00%–7.04%] | 2/155, 1.29% [0.00%–4.12%] |
| remove | 50% | 468 | 105/468, 22.44% [18.28%–26.43%] | 65/468, 13.89% [10.43%–17.62%] | 155 | 2/155, 1.29% [0.00%–4.12%] | 2/155, 1.29% [0.00%–4.12%] |

### 5. Old-query (stale) and rewritten-query (drift-aware) controls
All control hard counts are **0** in the report JSON; silent failures equal `n - correct`. Control CIs are not stored in the report JSON.

| change | level | subset | n | stale published | aware published | stale ours | aware ours |
|---|---:|---|---:|---|---|---|---|
| rename | 10% | all | 614 | 525/614, 85.50% | 609/614, 99.19% | 523/614, 85.18% | 610/614, 99.35% |
| rename | 10% | affected | 203 | 117/203, 57.64% | 202/203, 99.51% | 117/203, 57.64% | 201/203, 99.01% |
| rename | 30% | all | 614 | 472/614, 76.87% | 611/614, 99.51% | 474/614, 77.20% | 608/614, 99.02% |
| rename | 30% | affected | 203 | 66/203, 32.51% | 202/203, 99.51% | 66/203, 32.51% | 201/203, 99.01% |
| rename | 50% | all | 614 | 452/614, 73.62% | 609/614, 99.19% | 452/614, 73.62% | 608/614, 99.02% |
| rename | 50% | affected | 203 | 44/203, 21.67% | 202/203, 99.51% | 44/203, 21.67% | 201/203, 99.01% |
| renest | 10% | all | 614 | 524/614, 85.34% | 608/614, 99.02% | 525/614, 85.50% | 609/614, 99.19% |
| renest | 10% | affected | 203 | 117/203, 57.64% | 201/203, 99.01% | 118/203, 58.13% | 202/203, 99.51% |
| renest | 30% | all | 614 | 473/614, 77.04% | 610/614, 99.35% | 473/614, 77.04% | 611/614, 99.51% |
| renest | 30% | affected | 203 | 66/203, 32.51% | 201/203, 99.01% | 66/203, 32.51% | 202/203, 99.51% |
| renest | 50% | all | 614 | 449/614, 73.13% | 611/614, 99.51% | 451/614, 73.45% | 608/614, 99.02% |
| renest | 50% | affected | 203 | 44/203, 21.67% | 202/203, 99.51% | 44/203, 21.67% | 201/203, 99.01% |
| retype | 10% | all | 612 | 521/612, 85.13% | 608/612, 99.35% | 521/612, 85.13% | 607/612, 99.18% |
| retype | 10% | affected | 201 | 113/201, 56.22% | 200/201, 99.50% | 113/201, 56.22% | 199/201, 99.00% |
| retype | 30% | all | 612 | 472/612, 77.12% | 607/612, 99.18% | 470/612, 76.80% | 608/612, 99.35% |
| retype | 30% | affected | 201 | 63/201, 31.34% | 200/201, 99.50% | 63/201, 31.34% | 199/201, 99.00% |
| retype | 50% | all | 612 | 452/612, 73.86% | 608/612, 99.35% | 450/612, 73.53% | 609/612, 99.51% |
| retype | 50% | affected | 201 | 44/201, 21.89% | 200/201, 99.50% | 44/201, 21.89% | 199/201, 99.00% |
| remove | 10% | all | 614 | 525/614, 85.50% | 525/614, 85.50% | 524/614, 85.34% | 527/614, 85.83% |
| remove | 10% | affected | 203 | 117/203, 57.64% | 117/203, 57.64% | 118/203, 58.13% | 117/203, 57.64% |
| remove | 30% | all | 614 | 475/614, 77.36% | 472/614, 76.87% | 473/614, 77.04% | 474/614, 77.20% |
| remove | 30% | affected | 203 | 66/203, 32.51% | 66/203, 32.51% | 66/203, 32.51% | 66/203, 32.51% |
| remove | 50% | all | 614 | 451/614, 73.45% | 453/614, 73.78% | 451/614, 73.45% | 453/614, 73.78% |
| remove | 50% | affected | 203 | 45/203, 22.17% | 45/203, 22.17% | 45/203, 22.17% | 45/203, 22.17% |

### Actual drifted document shares
| target level | scenarios | min | mean | max |
|---|---:|---:|---:|---:|
| 10% | 79 | 5.88% | 14.19% | 33.33% |
| 30% | 79 | 8.33% | 33.36% | 53.33% |
| 50% | 79 | 16.67% | 51.39% | 77.78% |

### Figures
X-axis labels show the actual mean drifted share next to each target level.

![Model accuracy all tasks](figures/model_accuracy_all.png)

![Model accuracy affected tasks](figures/model_accuracy_affected.png)

![Control accuracy all tasks](figures/controls_accuracy_all.png)

![Control accuracy affected tasks](figures/controls_accuracy_affected.png)

## Limitations
- Only Mistral 7B was evaluated; no Llama or Qwen comparison is present.
- Retype has **3 NA grid cells** (`na_cells: 3`); retype therefore has `n=612` all / `n=201` affected, versus `614` / `203` for the other operators.
- Unstable tasks remain in the main all-task and affected-task rows; the stable-only table (`unstable == false`) reports 468 all tasks and 155 affected tasks (153 for the retype task set).
- Actual drifted shares differ from the 10/30/50 labels: means are **14.19%**, **33.36%**, and **51.39%**, with ranges **5.88%–33.33%**, **8.33%–53.33%**, and **16.67%–77.78%**.
- All requested additions were computable from the saved report JSON and checkpoint rows; no queries were rerun and no existing result files were changed.
