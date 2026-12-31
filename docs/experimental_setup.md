# Experimental Setup

This document records the exact hardware, software, model configuration, database version, evaluation settings, and random seeds used in the final Mistral evaluation.

> **Source**: `report_materials/setup.md` (canonical). This document consolidates that information with additional context.

---

## Model Configuration

| Parameter | Value |
|-----------|-------|
| Model | `mistralai/Mistral-7B-Instruct-v0.2` |
| Model revision / commit | **Unknown** (not recorded in `cloud_bundle/reference/models.json` or generation logs) |
| Precision | float16 (`torch_dtype=torch.float16`, `DTYPE="float16"`) |
| Max new tokens | 512 |
| Temperature | 0.0 (greedy decoding) |
| Do sample | False |
| Device map | "auto" |
| Random seed | 42 (`torch.manual_seed(42)`) |
| Prompt protocol | 614 frozen dev prompts (`kaggle_runner/prompts.jsonl`) |
| Raw outputs | `kaggle_runner/outputs_mistral.jsonl` |

**Note**: Only Mistral was evaluated. Llama and Qwen (named in the project brief) were **not evaluated** due to computational resource constraints.

---

## Hardware

| Phase | Environment | Details |
|-------|-------------|---------|
| **Generation** (Mistral inference) | Kaggle Notebook | 2× NVIDIA Tesla T4 GPU, 14.6 GiB each, CUDA capability (7, 5) |
| | | GPU driver: 580.178.04, CUDA: 13.0 (nvidia-smi) |
| | | Kernel metadata: `machine_shape: NvidiaTeslaT4`, `enable_gpu: true` |
| | | CPU/RAM of generation host: **Unknown** (not recorded) |
| **Scoring / Evaluation** | Local (Ubuntu 24.04) | CPU model: **Unknown** |
| | | RAM: **Unknown** (16 GB mentioned in doc but not verified) |
| | | OS: Ubuntu 24.04 (local development) |
| | | Python: 3.13.11 |

---

## Software Versions

### Recorded in Logs / Configs

| Component | Version | Source |
|-----------|---------|--------|
| PyTorch (generation) | 2.11.0+cu130 | `notebook_kaggle.ipynb` log |
| Transformers (generation) | **Unknown** (not printed in saved logs) | — |
| Pinned GPU env (`requirements-gpu.txt`) | `torch==2.5.1`, `transformers==4.46.3`, `accelerate==1.2.1`, `sentencepiece==0.2.0`, `huggingface-hub==0.26.5`, `numpy==2.2.6` | `cloud_bundle/requirements-gpu.txt` |
| Pinned scoring env (`requirements.txt`) | `pymongo==4.20.3`, `numpy==2.2.6`, `pytest==9.0.2` | `cloud_bundle/requirements.txt` |
| Observed local scoring | pymongo 4.20.3, numpy 2.2.6, pytest 9.0.2 | Local environment |
| MongoDB binary (local) | 8.2.7 | `ensure_mongo.py`, Docker image |
| Node (cloud bundle) | 22.14.0 | `cloud_bundle/Dockerfile` |
| MongoDB Database Tools | 100.14.0 | `cloud_bundle/Dockerfile` |

> **Important**: The pinned `requirements-gpu.txt` versions are the **file versions**, not a claim that the Kaggle notebook used every pinned version. Actual generation versions are only partially known (PyTorch logged; transformers not logged).

---

## Database

| Parameter | Value |
|-----------|-------|
| MongoDB version (local) | 8.2.7 |
| MongoDB image (cloud) | `mongo:8.2.7` |
| Authentication | Local: none (dev); Cloud: read-only user for sandbox |
| Connection | `mongodb://127.0.0.1:27017` |

---

## Evaluation Settings

### Drift Generation

| Parameter | Value |
|-----------|-------|
| Drift seed | `20261228` |
| Document selection | HMAC-SHA256(seed, "doc", db, coll, _id) |
| Target levels | 10%, 30%, 50% (plus clean/level 0) |
| Operators | rename, renest, retype, remove |
| Single-drift ratio range | [30%, 70%] (grid uses fixed targets) |
| NA cells | 3 (real_estate_properties retype 10/30/50 — no numeric field) |

### Gold Execution

| Parameter | Value |
|-----------|-------|
| First attempt timeout | 60 s |
| Retry timeout | 120 s |
| Frozen gold answers | 4,605 entries (`gold_answers_frozen.json`) |

### Grid Scoring (Mistral + Controls)

| Parameter | Value |
|-----------|-------|
| Execution timeout | 10,000 ms (10 s) |
| Max rows returned | 50,000 |
| Sandbox | Read-only whitelisted methods; `$out`, `$merge`, `$function`, `$accumulate`, `$where`, writes, index/drop blocked |
| Parser | Restricted Python AST (literals, objects, arrays, regexes); no JavaScript evaluator |

### Statistics / Confidence Intervals

| Parameter | Value |
|-----------|-------|
| Bootstrap method | Database-cluster bootstrap |
| Replicates | 10,000 |
| Seed | `20261229` |
| CI type | 95% percentile CI |
| Multiple comparisons | Holm-Bonferroni correction |
| Paired contrasts | Paired-drop CIs (task-paired, database-resampled) |

---

## Reproducibility Notes

- All random seeds are fixed and recorded
- Drift document selection is deterministic HMAC-SHA256
- Every cell uses an independently built temporary database, dropped after scoring
- Checkpoint `mistral_grid_full.jsonl` is resumable (append-only JSONL)
- Selection manifests verified via SHA-256 against frozen plan
- Frozen gold answers and instability flags are immutable references
- The Kaggle generation environment is not fully reproducible (exact transformers version, host CPU/RAM unknown); raw outputs are frozen in `kaggle_runner/outputs_mistral.jsonl`