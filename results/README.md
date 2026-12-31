# Results Directory

This directory contains frozen benchmark artifacts and final evaluation results.

## Structure

```
results/
├── csv/                          # Per-experiment CSV exports (7 files)
│   ├── clean_baseline.csv        # Clean database baseline (614 rows)
│   ├── rename_experiment.csv     # Rename drift (1,842 rows)
│   ├── renest_experiment.csv     # Renest drift (1,842 rows)
│   ├── retype_experiment.csv     # Retype drift (1,836 rows; 3 NA cells excluded)
│   ├── remove_experiment.csv     # Remove drift (1,842 rows)
│   ├── stale_control.csv         # Stale-query controls (7,362 rows)
│   ├── drift_aware_control.csv   # Drift-aware controls (7,362 rows)
│   ├── README.md                 # CSV documentation
│   └── export_validation.txt     # Validation summary with checksums
│
├── revision/
│   └── evaluation/               # Final Mistral grid evaluation (curated)
│       ├── mistral_grid_full.jsonl          # 260-cell resumable checkpoint (7,976 model + 14,724 control rows)
│       ├── mistral_grid_full_report.json    # Aggregated accuracy, CIs, actual shares
│       ├── mistral_grid_full_report.md      # Rendered report tables
│       ├── mistral_grid_analysis.md         # Extended analysis (taxonomy, stable-only, paired CIs)
│       ├── decisions.md                      # Evaluation decisions (Mistral-only, two comparators, etc.)
│       ├── SHA256SUMS                       # Artifact checksums
│       └── figures/                          # Accuracy vs drift level plots (4 PNGs)
│
├── frozen/                       # Frozen reference artifacts
│   ├── frozen_tasks.json           # 4,601 tasks with drift metadata
│   ├── gold_answers_frozen.json    # 4,605 clean gold answer records
│   ├── unstable_flags.json         # 1,078 unstable task flags
│   ├── na_cells.json               # 3 retype NA cells
│   ├── controls_summary.json/md    # Single-drift control summary
│   ├── tasks_runA.json             # Frozen deterministic control tasks (run A)
│   └── tasks_runB.json             # Frozen deterministic control tasks (run B)
│
├── repro/                          # Reproducibility manifests
│   ├── manifest_a.json             # Clean DB document manifest (run A)
│   └── manifest_b.json             # Clean DB document manifest (run B)
│
├── task1-affected/                 # Affected field detection results
├── task2-rewrite/                  # Query rewriting verification
├── task3-diagnose/                 # Failure diagnosis
├── task3-index/                    # Index experiment
├── task4-grid/                     # Grid planning (plan_grid.json)
└── task6-model-dummy/              # Dummy model evaluation
```

## Key Artifacts

| Artifact | Purpose |
|----------|---------|
| `revision/evaluation/mistral_grid_full.jsonl` | Primary checkpoint (resumable, append-only) |
| `revision/evaluation/mistral_grid_full_report.json` | Machine-readable final report |
| `revision/evaluation/mistral_grid_analysis.md` | Extended analysis with taxonomy, CIs |
| `frozen/gold_answers_frozen.json` | Immutable clean gold reference |
| `frozen/unstable_flags.json` | Instability flags for stable-only analysis |
| `csv/*.csv` | Professor-facing per-experiment CSV files |

## Validation

All CSV exports validated against `mistral_grid_full_report.json`:
- Clean published: 147/614 = 23.94%
- Clean stricter: 88/614 = 14.33%
- Per-op/level correct counts match for both comparators
- Control stale/aware counts match for both comparators
- actual_share min/mean/max per op@level reconciled

See `csv/export_validation.txt` for full validation log with SHA-256 checksums.

## Regeneration

```bash
# Regenerate CSV exports from frozen checkpoint
python3 scripts/export_experiment_csv.py

# Regenerate reports from checkpoint
python3 kaggle_runner/grid_eval.py --report-only
```