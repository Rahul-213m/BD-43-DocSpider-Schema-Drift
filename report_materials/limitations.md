# Limitations

- **Mistral only.** Only `mistralai/Mistral-7B-Instruct-v0.2` was evaluated; no Llama or Qwen results are present.
- **Retype applicability.** The final report has **3 NA retype cells** (`na_cells: 3`); retype has `n=612` all / `n=201` affected, versus `614` / `203` for the other operators.
- **Unstable tasks.** Unstable tasks remain in the all-task and affected-task rows; the stable-only view (`unstable == false`) is reported separately (468 clean/all tasks and 155 affected; 153 affected for the retype task set).
- **Actual shares differ from labels.** Mean actual drifted shares are **14.19%**, **33.36%**, and **51.39%** for target levels 10%, 30%, and 50%, with observed ranges 5.88%–33.33%, 8.33%–53.33%, and 16.67%–77.78%. Level labels are targets, not measured shares.
- **Reference choice.** Headline correctness uses the frozen clean/pristine gold reference; comparison of model and controls is on the same temporary database per cell. Control confidence intervals are not stored in the report JSON.
- **Provenance gaps.** The model revision/commit, actual transformers version used in the Kaggle generation run, and generation/scoring host CPU/RAM are unknown/not recorded in the included logs or files; they are marked unknown in `setup.md`.
- **Excluded material.** Databases, Spider data files, model weights, backups, caches, virtual environments, API keys/tokens, `kaggle.json`, `.env`, and superseded result files were intentionally excluded from `submission.zip`; reproduction from scratch therefore requires the external source data and a MongoDB instance.
