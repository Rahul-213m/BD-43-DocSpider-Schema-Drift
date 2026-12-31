# Google Colab Instructions — DocSpider Drift Benchmark Model Generation

**Project:** DocSpider schema-drift Text-to-MQL benchmark  
**Goal:** Generate model predictions on Colab GPU (T4), download outputs, score locally  
**Models:** Llama-3.1-8B-Instruct, Qwen3-8B (thinking off), Mistral-7B-Instruct-v0.2 (baseline, clean dev only)  
**Settings:** Temperature 0, max 512 new tokens, float16, greedy decoding, one model per run

---

## Prerequisites

- Google account with access to Google Colab
- Google Drive (for persisting files between sessions)
- Local machine with MongoDB 8.2.7 running (for scoring step)

---

## Step 0 — Prepare Files Locally

From your local machine, inside `kaggle_runner/`:

```bash
cd /home/rahul/Documents/curr_sem/BIGDATAANALYTICS/case_study/project/1_5015081050653591827/docspider-drift/kaggle_runner
ls -la
```

You need these 3 files:
- `generate.py` — Colab-compatible generation code
- `prompts.jsonl` — 614 dev-task prompts
- `score_locally.py` — local scoring (run after download)

---

## Step 1 — Open Colab and Connect GPU

1. Go to: https://colab.research.google.com
2. Click **"New notebook"**
3. Rename the notebook (e.g., `docspider-drift-generation`)
4. **Connect GPU runtime:**
   - Runtime → Change runtime type
   - Hardware accelerator: **T4 GPU**
   - Click Save
5. Runtime → Connect

Verify GPU in a code cell:
```python
import torch
print(torch.cuda.is_available())
print(torch.cuda.device_count())
if torch.cuda.is_available():
    for i in range(torch.cuda.device_count()):
        print(torch.cuda.get_device_name(i))
```

Expected: `True`, `1`, `NVIDIA Tesla T4`

---

## Step 2 — Upload Files to Colab

In the Colab file explorer (left sidebar), click the upload icon (folder with arrow) and upload:

| File | Local Path |
|------|-----------|
| `generate.py` | `kaggle_runner/generate.py` |
| `prompts.jsonl` | `kaggle_runner/prompts.jsonl` |

**Alternative — use Python upload in a cell:**
```python
from google.colab import files
files.upload()
```
Then select `generate.py` and `prompts.jsonl` from your local `kaggle_runner/` folder.

Verify upload:
```python
import os
print(os.listdir('.'))
# Should show generate.py and prompts.jsonl
```

---

## Step 3 — Install Dependencies

Run in a Colab cell:

```python
!pip install torch transformers accelerate sentencepiece huggingface-hub pymongo numpy
```

---

## Step 4 — Smoke Test (Confirm GPU + Code Works)

Run in a Colab cell:

```python
!python generate.py --smoke-test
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

If CUDA is False, reconnect with T4 GPU and retry.

---

## Step 5 — Generate Predictions (One Model Per Run)

Run each model in a separate cell or sequentially. Outputs append to `outputs_<model>.jsonl` and skip already-done IDs (resume-safe).

### 5a — Mistral-7B-Instruct-v0.2 (Baseline, Clean Dev Only)

**Prompt:** DocSpider baseline — `Write only the MongoDB ... Schema: ... Question: ...` (no few-shot)  
**Data:** 614 dev tasks only

```python
!python generate.py --model mistral
```

**Output file:** `outputs_mistral.jsonl` (614 lines when complete)

### 5b — Llama-3.1-8B-Instruct (Optional — License Required First)

**Prerequisite:** Accept the **Llama 3.1 Community License** on Hugging Face:  
https://huggingface.co/meta-llama/Llama-3.1-8B-Instruct

**Prompt:** `You write MongoDB shell queries...` + Schema + 3 few-shot examples + Question + `Query:`

```python
!python generate.py --model llama
```

**Output file:** `outputs_llama.jsonl` (up to 614 lines)

### 5c — Qwen3-8B (Optional — Base Model, Thinking Off)

**Note:** Qwen3-8B on Hugging Face is the **base model** (Apache 2.0), not instruct. Uses `/no_think\n` prefix.

```python
!python generate.py --model qwen3
```

**Output file:** `outputs_qwen3.jsonl` (up to 614 lines)

### Monitor Progress

```python
!wc -l outputs_*.jsonl
!tail -3 outputs_mistral.jsonl
```

**Expected time:** ~1–3 minutes for 614 prompts on T4 (depends on output length).

**Generation output format:**
```json
{"id": "dev:255", "model": "mistral", "model_id": "mistralai/Mistral-7B-Instruct-v0.2",
 "raw": "db.ship.find(...)", "prompt_hash": "...", "seconds": 2.34}
```

---

## Step 3 — Download Outputs from Colab

Run in a Colab cell:

```python
from google.colab import files
files.download('outputs_mistral.jsonl')
```

If you generated Llama/Qwen3:
```python
files.download('outputs_llama.jsonl')
files.download('outputs_qwen3.jsonl')
```

**Save to:** Your local `kaggle_runner/` directory:
```
/home/rahul/Documents/curr_sem/BIGDATAANALYTICS/case_study/project/1_5015081050653591827/docspider-drift/kaggle_runner/
```

---

## Step 4 — Local Scoring (Run on Your Machine, Not Colab)

```bash
cd /home/rahul/Documents/curr_sem/BIGDATAANALYTICS/case_study/project/1_5015081050653591827/docspider-drift

# Ensure MongoDB is running
python3 ensure_mongo.py

# Score Mistral outputs
python3 kaggle_runner/score_locally.py \
  --prompts kaggle_runner/prompts.jsonl \
  --outputs kaggle_runner/outputs_mistral.jsonl \
  --out kaggle_runner/score_report_mistral.json
```

Repeat for Llama/Qwen3 outputs if generated.

**Scoring does:** parses with restricted Python parser (no JavaScript evaluation), executes on clean DB + all applicable drift variants (4 ops × 3 levels = 12 variants + clean = 13 per database), blocks write/JS operators, classifies into 5 labels:
- `wrong or old field path`
- `type mismatch`
- `missing-value handling`
- `execution error`
- `wrong even on clean data`

Reports accuracy on:
- All tasks
- Excluding observed unstable tasks
- Excluding observed + potential unstable tasks

**Time:** Under 1 minute for 614 tasks.

---

## Step 5 — Unstable Flag Counts (Same for All Models/Drift Levels)

| Category | Total | dev | train |
|----------|-------|-----|-------|
| Stable | 3,523 | 468 | 3,055 |
| Observed | **771** | **109** | **662** |
| Potential-only | **307** | **37** | **270** |

Dev tasks used: **614** (not 569 — 45 old "errors" were 10 s timeouts that now complete in 1–52 ms).

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `CUDA not available` | Runtime → Change runtime type → T4 GPU → Reconnect |
| `ModuleNotFoundError: torch/transformers` | Run `!pip install torch transformers accelerate sentencepiece huggingface-hub pymongo numpy` |
| `prompts.jsonl not found` | Re-upload via file sidebar or `files.upload()` |
| Generation stops early | Colab time limit hit. Re-run same command; resume skips already-done IDs. |
| `403 / license error` (Llama) | Accept Llama 3.1 Community License on Hugging Face first |

---

## What NOT to Do

- ❌ Do not upload databases, gold queries, `.env` files, API keys, or git data to Colab.
- ❌ Do not store Hugging Face tokens in any file.
- ❌ Do not run model generation locally (no GPU on your machine).
- ❌ Do not pass model output through `extract_gold.js` or any JavaScript evaluator.
- ❌ Do not change prompts, settings, rules, or tests to force a pass.

---

## Done

Once you've downloaded `outputs_mistral.jsonl` and run local scoring, share the `score_report_*.json` results. That completes the generation→scoring loop for this benchmark.