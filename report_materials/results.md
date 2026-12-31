# Results (final report numbers only)

Source: `results/revision/evaluation/mistral_grid_full_report.json` and
`results/revision/evaluation/mistral_grid_analysis.md`. No legacy grid numbers
are used.

## Scope
- Mistral 7B on **614 dev tasks** across **20 databases**.
- **237 drift cells** plus **20 clean cells**, **3 NA retype cells**.
- Reference: frozen clean/pristine gold answers, clean gold digests verified against the saved checkpoint.

## Headline accuracy
- Clean all tasks: **147/614 = 23.94%** under `published` (95% CI 18.84%–28.55%); **88/614 = 14.33%** under `ours` (95% CI 11.04%–17.66%).
- Clean affected tasks: **25/203 = 12.32%** under `published` (4.54%–21.91%); **15/203 = 7.39%** under `ours` (1.63%–15.21%).
- Clean affected retype task set: **25/201 = 12.44%** under `published` (4.62%–22.01%); **15/201 = 7.46%** under `ours` (1.71%–15.58%).
- Stable-only clean all tasks: **121/468 = 25.85%** under `published`; **70/468 = 14.96%** under `ours`.

## Actual drifted document shares
| target level | scenarios | min | mean | max |
|---|---:|---:|---:|---:|
| 10% | 79 | 5.88% | 14.19% | 33.33% |
| 30% | 79 | 8.33% | 33.36% | 53.33% |
| 50% | 79 | 16.67% | 51.39% | 77.78% |

## Drift and controls
- Detailed accuracy tables by change type/level, both comparators, all/affected tasks, confidence intervals, clean-correct-to-wrong splits, paired-drop intervals, taxonomy and stable-only accuracy are in `results/revision/evaluation/mistral_grid_analysis.md` and the final report JSON/MD.
- Clean-correct-to-wrong transitions are silent in every reported cell; hard = 0 in that subset.
- Regenerated stale and drift-aware controls are reported by change type and level in the same report; all control hard counts are **0**.
- At 50% target level, stale all-task accuracy is in the low 70s under both comparators while drift-aware accuracy is near 99% for rename/renest/retype; for remove, stale and drift-aware coincide by construction.

## Scope caution
The accuracy numbers are for the included Mistral output file and the
deterministic grid protocol described in the report; they are not a promise for
other models or other drift seeds.
