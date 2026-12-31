# MANIFEST

Every file included in `submission.zip` and its purpose. Excluded by design: databases, Spider source data files, model weights, backups, virtual environments, caches, API keys/tokens, `kaggle.json`, `.env`, superseded result files, and the generated `submission.zip` itself.

| file | purpose |
|---|---|
| `.gitignore` | Ignore rules for Python caches and revision outputs. |
| `HANDOVER.md` | Historical method, decisions and caveats for the benchmark. |
| `README.md` | Project overview, method, results, limits and reproduction commands. |
| `cloud_bundle/.dockerignore` | Project file. |
| `cloud_bundle/.gitignore` | Project file. |
| `cloud_bundle/Dockerfile` | Pinned cloud image (Python 3.11.9, Node 22.14.0, tools 100.14.0). |
| `cloud_bundle/README.md` | Self-contained cloud bundle description, expected checks and control numbers. |
| `cloud_bundle/checksums.sha256` | Cloud bundle file checksum manifest. |
| `cloud_bundle/data/clean_databases.sha256` | Checksum list for excluded clean database archives. |
| `cloud_bundle/data/clean_databases_manifest.json` | Manifest/counts/hashes for excluded clean database archives. |
| `cloud_bundle/docker-compose.yml` | Internal-network MongoDB 8.2.7/app compose configuration. |
| `cloud_bundle/reference/drift_plan.json` | Cloud-bundle reference drift plan. |
| `cloud_bundle/reference/frozen/controls_summary.json` | Cloud-bundle frozen reference/gold metadata. |
| `cloud_bundle/reference/frozen/controls_summary.md` | Cloud-bundle frozen reference/gold metadata. |
| `cloud_bundle/reference/frozen/frozen_tasks.json` | Cloud-bundle frozen reference/gold metadata. |
| `cloud_bundle/reference/frozen/gold_answers_frozen.json` | Cloud-bundle frozen reference/gold metadata. |
| `cloud_bundle/reference/frozen/na_cells.json` | Cloud-bundle frozen reference/gold metadata. |
| `cloud_bundle/reference/frozen/unstable_flags.json` | Cloud-bundle frozen reference/gold metadata. |
| `cloud_bundle/reference/gold_pipelines.json` | Cloud-bundle reference gold pipelines. |
| `cloud_bundle/reference/models.json` | Pinned model IDs and generation defaults. |
| `cloud_bundle/requirements-gpu.txt` | Pinned GPU generation dependencies. |
| `cloud_bundle/requirements.txt` | Pinned scoring dependencies. |
| `cloud_bundle/scripts/build_manifest.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/build_prompts.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/common.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/control_lib/__init__.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/control_lib/affected.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/control_lib/build_drift.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/control_lib/results.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/control_lib/rewrite.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/driftlib/__init__.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/driftlib/parser.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/driftlib/rules.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/driftlib/runner.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/driftlib/sandbox.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/driftlib/stats.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/generate.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/generate.sh` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/prompts.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/rebuild_drift.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/restore.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/run_controls.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/run_controls.sh` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/score.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/score.sh` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/setup.sh` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/verify.py` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/scripts/verify.sh` | Cloud-bundle pipeline/control/scoring script. |
| `cloud_bundle/tests/test_bundle.py` | Cloud-bundle portability/integrity tests (data-dependent tests skip when excluded data is absent). |
| `ensure_mongo.py` | Starts the local MongoDB 8.2.7 process on port 27017. |
| `kaggle_runner/COLAB_INSTRUCTIONS.md` | Colab GPU generation instructions. |
| `kaggle_runner/KAGGLE_PROCEDURE.md` | Kaggle CLI generation/scoring procedure and links. |
| `kaggle_runner/KAGGLE_RUN_INSTRUCTIONS.md` | Kaggle run steps and recorded GPU/version log excerpt. |
| `kaggle_runner/build_prompts.py` | Kaggle runner code/config/documentation. |
| `kaggle_runner/dataset-metadata.json` | Kaggle runner code/config/documentation. |
| `kaggle_runner/generate.py` | Kaggle/Colab Mistral/Llama/Qwen generation script with fixed settings. |
| `kaggle_runner/grid_eval.py` | Deterministic 2-db validation, resumable full-grid runner and report writer. |
| `kaggle_runner/kernel-metadata.json` | Kaggle runner code/config/documentation. |
| `kaggle_runner/krishnakrishna.ipynb` | Additional saved Kaggle run log. |
| `kaggle_runner/notebook_kaggle.ipynb` | Saved Kaggle notebook log (GPU/torch versions and generation run). |
| `kaggle_runner/outputs_mistral.jsonl` | Raw Mistral 7B outputs (614 tasks). |
| `kaggle_runner/prompts.jsonl` | Frozen 614 dev prompt records used for Mistral outputs. |
| `kaggle_runner/run_on_kaggle.sh` | Kaggle runner code/config/documentation. |
| `kaggle_runner/score_locally.py` | Local scoring/extraction/comparator/control code and unit tests. |
| `kaggle_runner/t4_gpu_smoke_test/kernel-metadata.json` | Kaggle T4 GPU smoke-test metadata/notebook. |
| `kaggle_runner/t4_gpu_smoke_test/t4_gpu_smoke_test.ipynb` | Kaggle T4 GPU smoke-test metadata/notebook. |
| `out/drift_plan.json` | Single-drift plan reference with seed and database plans. |
| `out/field_inventory.json` | Field/type inventory used to plan drift. |
| `out/gold_pipelines.json` | Normalized gold MQL pipelines for the benchmark tasks. |
| `out/migration_report.json` | SQLite-to-MongoDB migration counts and errors. |
| `report_materials/block_diagram.png` | Submission block diagram image. |
| `report_materials/block_diagram.py` | Source script that generates block_diagram.png. |
| `report_materials/dataset.md` | Dataset links, description, counts and preprocessing steps. |
| `report_materials/limitations.md` | Scope, provenance and interpretation limitations. |
| `report_materials/reproduce.md` | Exact commands to test, validate, run the grid and regenerate reports. |
| `report_materials/results.md` | Short results summary using final report numbers only. |
| `report_materials/setup.md` | Recorded hardware/software/model versions, precision, settings and seeds (unknowns marked). |
| `results/decisions.md` | Historical project decisions including dev-task count correction. |
| `results/revision/evaluation/SHA256SUMS` | Item-3 evaluation artifact checksums (decisions line updated for added section). |
| `results/revision/evaluation/decisions.md` | Revision decisions and Mistral-only evaluation rationale. |
| `results/revision/evaluation/figures/controls_accuracy_affected.png` | Final stale/aware control accuracy vs drift level figure, affected tasks. |
| `results/revision/evaluation/figures/controls_accuracy_all.png` | Final stale/aware control accuracy vs drift level figure, all tasks. |
| `results/revision/evaluation/figures/model_accuracy_affected.png` | Final model accuracy vs drift level figure, affected tasks. |
| `results/revision/evaluation/figures/model_accuracy_all.png` | Final model accuracy vs drift level figure, all tasks (actual share labels). |
| `results/revision/evaluation/grid_validation_2db.json` | 2-db deterministic selection/manifest/control validation proof. |
| `results/revision/evaluation/mistral_grid_analysis.md` | Extended final analysis with clean rows, paired CIs, taxonomy, stable table and figures. |
| `results/revision/evaluation/mistral_grid_full.jsonl` | Resumable per-cell checkpoint of final model and control results. |
| `results/revision/evaluation/mistral_grid_full_report.json` | Final machine-readable grid report (accuracy, controls, CIs, shares). |
| `results/revision/evaluation/mistral_grid_full_report.md` | Final rendered grid report. |
| `results/revision/frozen/controls_summary.json` | Frozen single-drift control summary reference. |
| `results/revision/frozen/controls_summary.md` | Human-readable frozen single-drift control summary. |
| `results/revision/frozen/frozen_tasks.json` | Frozen 4,601 task records with split, drift metadata and unstable flags. |
| `results/revision/frozen/gold_answers_frozen.json` | Frozen clean gold answer records (4,605 entries) used as reference. |
| `results/revision/frozen/na_cells.json` | Explicit grid NA-cell manifest. |
| `results/revision/frozen/tasks_runA.json` | Frozen deterministic control tasks used to validate matching cells. |
| `results/revision/frozen/unstable_flags.json` | Unstable-task flags used by scoring/reporting. |
| `results/revision/repro/manifest_a.json` | Frozen deterministic clean-database document manifest (run A). |
| `results/revision/repro/manifest_b.json` | Frozen deterministic clean-database document manifest (run B). |
| `results/task4-grid/plan_grid.json` | Deterministic grid plan: ops, levels, databases, fields and seed 20261228. |
| `scripts/affected.py` | Benchmark pipeline/analysis script. |
| `scripts/build_drift.py` | Benchmark pipeline/analysis script. |
| `scripts/cache_gold.py` | Benchmark pipeline/analysis script. |
| `scripts/check_metric.py` | Benchmark pipeline/analysis script. |
| `scripts/diagnose.py` | Benchmark pipeline/analysis script. |
| `scripts/eval_model.py` | Benchmark pipeline/analysis script. |
| `scripts/execute_gold.py` | Benchmark pipeline/analysis script. |
| `scripts/extract_gold.js` | Benchmark pipeline/analysis script. |
| `scripts/grid_report.py` | Benchmark pipeline/analysis script. |
| `scripts/index_experiment.py` | Benchmark pipeline/analysis script. |
| `scripts/inventory_fields.py` | Benchmark pipeline/analysis script. |
| `scripts/metric_defect.py` | Benchmark pipeline/analysis script. |
| `scripts/metric_defect2.py` | Benchmark pipeline/analysis script. |
| `scripts/migrate_docspider.py` | Benchmark pipeline/analysis script. |
| `scripts/normalise_calls.py` | Benchmark pipeline/analysis script. |
| `scripts/plan_drift.py` | Benchmark pipeline/analysis script. |
| `scripts/plan_grid.py` | Benchmark pipeline/analysis script. |
| `scripts/reclassify_affected.py` | Benchmark pipeline/analysis script. |
| `scripts/report.py` | Benchmark pipeline/analysis script. |
| `scripts/results.py` | Benchmark pipeline/analysis script. |
| `scripts/revision/build_frozen.py` | Revision evaluation/scoring/reproducibility script. |
| `scripts/revision/check_drift_determinism.py` | Revision evaluation/scoring/reproducibility script. |
| `scripts/revision/db_manifest.py` | Revision evaluation/scoring/reproducibility script. |
| `scripts/revision/drift_tie_check.py` | Revision evaluation/scoring/reproducibility script. |
| `scripts/revision/fast_gold_pred.py` | Revision evaluation/scoring/reproducibility script. |
| `scripts/revision/fixture.py` | Revision evaluation/scoring/reproducibility script. |
| `scripts/revision/freeze_gold.py` | Revision evaluation/scoring/reproducibility script. |
| `scripts/revision/migrate_deterministic.py` | Revision evaluation/scoring/reproducibility script. |
| `scripts/revision/parser.py` | Revision evaluation/scoring/reproducibility script. |
| `scripts/revision/rules.py` | Revision evaluation/scoring/reproducibility script. |
| `scripts/revision/run_frozen.py` | Revision evaluation/scoring/reproducibility script. |
| `scripts/revision/runner.py` | Revision evaluation/scoring/reproducibility script. |
| `scripts/revision/sandbox.py` | Revision evaluation/scoring/reproducibility script. |
| `scripts/revision/stats.py` | Revision evaluation/scoring/reproducibility script. |
| `scripts/revision/step0_unstable.py` | Revision evaluation/scoring/reproducibility script. |
| `scripts/revision/unstable_flags.py` | Revision evaluation/scoring/reproducibility script. |
| `scripts/rewrite.py` | Benchmark pipeline/analysis script. |
| `scripts/run_grid.py` | Benchmark pipeline/analysis script. |
| `scripts/run_scenario.py` | Benchmark pipeline/analysis script. |
| `tests/revision/test_fixture_runner.py` | Revision evaluation test (external-data tests skip when data is excluded). |
| `tests/revision/test_parser_sandbox.py` | Revision evaluation test (external-data tests skip when data is excluded). |
| `tests/revision/test_rules_stats.py` | Revision evaluation test (external-data tests skip when data is excluded). |
| `tests/revision/test_sandbox_runtime.py` | Revision evaluation test (external-data tests skip when data is excluded). |
| `tests/test_affected.py` | Project test suite. |
| `tests/test_rewrite.py` | Project test suite. |
| `MANIFEST.md` | Project file. |
