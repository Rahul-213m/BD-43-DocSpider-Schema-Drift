# Kaggle Procedure — DocSpider Drift Benchmark Model Generation

**Project:** DocSpider schema-drift Text-to-MQL benchmark  
**Kernel:** `rahul2005bharathwaj/docspider-drift-benchmark-generate`  
**Dataset:** `rahul2005bharathwaj/docspider-drift-prompts` (private)  
**Goal:** Generate model predictions on Kaggle GPU (T4), download outputs, score locally.

---

## Prerequisites

- You are logged into Kaggle in your browser.
- You have Kaggle CLI installed and authenticated (`kaggle auth login` done once).
- GPU quota: 30h/week available (verify with `kaggle quota`).
- **IMPORTANT:** Llama-3.1-8B-Instruct requires you to accept the **Llama 3.1 Community License** on its Kaggle model page before attaching it. Qwen3-8B (Apache 2.0) and Mistral-7B-Instruct-v0.2 do not require this.

---

## Phase 1 — Files You Already Have (Local)

These files exist locally under `kaggle_runner/`:

| File | Purpose |
|------|---------|
| `build_prompts.py` | Builds `prompts.jsonl` (already done — 614 dev prompts) |
| `prompts.jsonl` | The 614 dev-task prompts to upload as a private dataset |
| `generate.py` | Kaggle kernel code — smoke test + generation |
| `kernel-metadata.json` | Kernel metadata (GPU, dataset_sources, model_sources) |
| `dataset-metadata.json` | Dataset metadata (private, license: other) |
| `KAGGLE_PROCEDURE.md` | This document |
| `score_locally.py` | Local scoring (run after downloading outputs) |
| `run_on_kaggle.sh` | Orchestrator script (optional) |

**Do not upload:** databases, gold queries, `.env` files, API keys, git data, HF tokens.

---

## Phase 2 — Upload the Prompts Dataset to Kaggle (One-Time)

Run this from your local terminal in the `kaggle_runner/` directory:

```bash
cd /home/rahul/Documents/curr_sem/BIGDATAANALYTICS/case_study/project/1_5015081050653591827/docspider-drift/kaggle_runner

# Verify prompts.jsonl exists
ls -la prompts.jsonl
# Expected: ~814 KB, 614 lines

# Create the private dataset (run once)
kaggle datasets create -p . --dir-mode zip
```

Expected output: `Your private Dataset is being created.`

Verify it exists:
```bash
kaggle datasets list -u rahul2005bharathwaj -s docspider-drift-prompts
```

**Result:** Dataset `rahul2005bharathwaj/docspider-drift-prompts` is now private on Kaggle. It will be mounted in the kernel under `/kaggle/input/rahul2005bharathwaj/docspider-drift-prompts/`.

---

## Phase 3 — Push the Kernel to Kaggle

From your local terminal in `kaggle_runner/`:

```bash
# Verify kernel-metadata.json has these key fields:
#   "enable_gpu": true
#   "machine_shape": "NvidiaTeslaT4"
#   "dataset_sources": ["rahul2005bharathwaj/docspider-drift-prompts"]
#   "model_sources": [...]

cat kernel-metadata.json

# Push the kernel (runs automatically)
kaggle kernels push -p . --accelerator NvidiaTeslaT4 -t 3600
```

Expected output: `Kernel version X successfully pushed.`

Check the kernel URL:
```
https://www.kaggle.com/code/rahul2005bharathwaj/docspider-drift-benchmark-generate
```

**Important:** Do not delete the kernel or dataset. Do not push repeatedly if it fails — check status first.

---

## Phase 4 — Open Kaggle VS Code and Verify GPU

1. Open the Kaggle VS Code URL (from your Kaggle notification or the kernel page).
2. Open **Terminal** → **New Terminal**.
3. Confirm you are in `/kaggle/working`.

### Step 4a — Smoke Test (GPU Verification)

```bash
python3 generate.py --smoke-test
```

**Expected output:**
```
torch version: 2.5.1
CUDA available: True
GPU count: 1
  GPU 0: NVIDIA Tesla T4
    CUDA capability: (7, 5)
    Memory: 14.9 GiB
...nvidia-smi output...
Smoke test: GPU OK.
```

**If CUDA is False or GPU count is 0:** Stop. The kernel did not get a GPU. Check Kaggle quota (`kaggle quota`) and wait for capacity. Do not proceed to generation.

---

## Phase 5 — Generate Model Predictions (One Model Per Run)

Run each model separately. Outputs append to `outputs_<model>.jsonl` and are resume-safe (skips already-done IDs).

### 5a — Mistral-7B-Instruct-v0.2 (Baseline, Clean Dev Only)

**Prompt:** DocSpider baseline — `Write only the MongoDB ... Schema: ... Question: ...` (no few-shot)
**Settings:** temperature 0, max 512 new tokens, float16, greedy decoding, clean data only

```bash
python3 generate.py --model mistral
```

**Expected output file:** `outputs_mistral.jsonl` (614 lines when complete)

### 5b — Llama-3.1-8B-Instruct (Optional — License Required First)

**Prerequisite:** Go to `https://www.kaggle.com/models/metaresearch/llama-3.1/Transformers/8b-instruct` and accept the **Llama 3.1 Community License**.

**Prompt:** `You write MongoDB shell queries...` + Schema + 3 few-shot examples + Question + `Query:`

```bash
python3 generate.py --model llama
```

**Expected output file:** `outputs_llama.jsonl` (up to 614 lines)

### 5c — Qwen3-8B (Optional — Base Model, Thinking Off)

**Note:** Qwen3-8B on Kaggle is the **base model** (Apache 2.0), not instruct. Generation uses `/no_think\n` prefix.

```bash
python3 generate.py --model qwen3
```

**Expected output file:** `outputs_qwen3.jsonl` (up to 614 lines)

### Monitor Progress

```bash
wc -l outputs_*.jsonl
tail -3 outputs_mistral.jsonl
```

**What each output line looks like:**
```json
{"id": "dev:255", "model": "mistral", "model_id": "mistralai/Mistral-7B-Instruct-v0.2",
 "raw": "db.ship.find(...)", "prompt_hash": "...", "seconds": 2.34}
```

---

## Phase 6 — Download Outputs from Kaggle

After all generation runs complete, download each `outputs_*.jsonl` file.

### Option A — Kaggle CLI (Local Terminal)

```bash
cd /home/rahul/Documents/curr_sem/BIGDATAANALYTICS/case_study/project/1_5015081050653591827/docspider-drift/kaggle_runner

# Download the latest kernel outputs
kaggle kernels output rahul2005bharathwaj/docspider-drift-benchmark-generate -p .
```

### Option B — VS Code File Explorer (In Kaggle Browser)

1. Open the file explorer sidebar in Kaggle VS Code.
2. Locate `outputs_mistral.jsonl` (and `outputs_llama.jsonl`, `outputs_qwen3.jsonl` if generated).
3. Right-click → **Download**.

**Save locally to:** `kaggle_runner/outputs_<model>.jsonl`

---

## Phase 7 — Local Scoring (Run on Your Machine, Not Kaggle)

After downloading outputs, score them locally against the clean and drifted MongoDB databases.

### 7a — Ensure MongoDB Is Running

```bash
cd /home/rahul/Documents/curr_sem/BIGDATAANALYTICS/case_study/project/1_5015081050653591827/docspider-drift
python3 ensure_mongo.py
```

### 7b — Run Local Scoring

```bash
# Score Mistral baseline outputs
python3 kaggle_runner/score_locally.py \
  --prompts kaggle_runner/prompts.jsonl \
  --outputs kaggle_runner/outputs_mistral.jsonl \
  --out kaggle_runner/score_report_mistral.json

# Score Llama outputs (if generated)
python3 kaggle_runner/score_locally.py \
  --prompts kaggle_runner/prompts.jsonl \
  --outputs kaggle_runner/outputs_llama.jsonl \
  --out kaggle_runner/score_report_llama.json

# Score Qwen3 outputs (if generated)
python3 kaggle_runner/score_locally.py \
  --prompts kaggle_runner/prompts.jsonl \
  --outputs kaggle_runner/outputs_qwen3.jsonl \
  --out kaggle_runner/score_report_qwen3.json
```

### What Scoring Does

1. Strips markdown fences/prose from raw output (raw output preserved)
2. Parses with restricted Python parser (**no JavaScript evaluation**)
3. Executes on clean DB + all applicable drift variants (4 ops × 3 levels = 12 variants + clean = 13 per database)
4. Blocks write and server-side JavaScript operators (read-only sandbox)
5. Classifies failures into the 5 brief labels:
   - `wrong or old field path`
   - `type mismatch`
   - `missing-value handling`
   - `execution error`
   - `wrong even on clean data`
6. Reports accuracy on:
   - All tasks
   - Excluding observed unstable tasks
   - Excluding observed + potential unstable tasks

**Expected output:** `kaggle_runner/score_report_*.json` with summary + per-task results.

**Estimated local scoring time:** Under 1 minute for 614 tasks × 13 variants.

---

## Phase 8 — Unstable Flag Counts (For Your Report)

These flags are identical for all models and drift levels:

| Category | Total | dev | train |
|----------|-------|-----|-------|
| Stable | 3,523 | 468 | 3,055 |
| Observed (results differed) | **771** | **109** | **662** |
| Potential-only (static risk) | **307** | **37** | **270** |
| **Total unstable** | **1,078** | **146** | **932** |

Observed breakdown: `sort_tie_on_drift` 706, `pristine_repeat_diff` 55, `undrifted_copy_diff` 10.  
Potential breakdown: `order_dependent_operator` 186, `sort_tie_risk` 120, `nested_sort_unverified` 1.

**Dev tasks used:** 614 (not 569 — the 45 old "errors" were 10 s timeouts on a 1-vCPU machine; all now complete in 1–52 ms).

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `CUDA not available` | Kernel did not get GPU. Check `kaggle quota`, wait for capacity, re-push with `--accelerator NvidiaTeslaT4`. |
| `403 / license error` (Llama) | Accept Llama 3.1 Community License on Kaggle model page, then re-run. |
| `prompts.jsonl not found` | Dataset not mounted. Confirm `dataset_sources` in `kernel-metadata.json`. |
| Output file has fewer than 614 lines | Time limit hit. Re-run same command; resume skips already-done IDs. |
| `KeyError: 'question_id'` | Use `p["id"]` (format `"dev:255"`), not `p["question_id"]`. |
| Kernel stuck QUEUED | Kaggle-side scheduling. Check Kaggle web UI; do not push repeatedly. |

---

## What NOT to Do

- ❌ Do not upload databases, gold queries, `.env` files, API keys, or git data to Kaggle.
- ❌ Do not store Hugging Face tokens in any file.
- ❌ Do not run model generation locally (no GPU on this machine).
- ❌ Do not pass model output through `extract_gold.js` or any JavaScript evaluator.
- ❌ Do not change prompts, settings, rules, or tests to force a run to pass.

---

## Done

Once you have downloaded `outputs_mistral.jsonl` (and optionally Llama/Qwen3 outputs), run the Phase 7 scoring command and share the `score_report_*.json` results. That completes the generation→scoring loop for this benchmark.