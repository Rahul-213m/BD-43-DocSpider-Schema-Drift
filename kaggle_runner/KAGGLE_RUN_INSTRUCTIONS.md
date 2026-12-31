# Kaggle Run Instructions — DocSpider Drift Benchmark

**Files in `kaggle_run.zip`:**
- `generate.py` — kernel code (smoke test + generation)
- `kernel-metadata.json` — kernel metadata (GPU, dataset/model sources)
- `prompts.jsonl` — 614 dev-task prompts (dataset)

---

## What You Need

- Kaggle account, logged in
- Kaggle CLI installed & authenticated (`kaggle auth login`)
- ~30h GPU quota available per week (`kaggle quota`)
- **Llama-3.1-8B-Instruct** requires accepting the **Llama 3.1 Community License** on Kaggle before attaching it. Qwen3-8B (Apache 2.0) and Mistral-7B-Instruct-v0.2 do not.

---

## Step 1 — Open Kaggle VS Code

1. Open the Kaggle VS Code URL you received (Jupyter proxy).
2. Wait for VS Code to load.
3. Open **Terminal** → **New Terminal**.
4. Confirm working directory: `pwd` should show `/kaggle/working`.

---

## Step 2 — Upload the Zip

**Option A — Drag & drop in VS Code file explorer:**
- Drag `kaggle_run.zip` into the VS Code file explorer.
- It will appear as `kaggle_run.zip` in `/kaggle/working`.

**Option B — Kaggle CLI:**
```bash
kaggle kernels push -p . --accelerator NvidiaTeslaT4 -t 3600
```
This pushes `generate.py` + `kernel-metadata.json` as a kernel version. The `prompts.jsonl` is mounted automatically via `dataset_sources` (`rahul2005bharathwaj/docspider-drift-prompts`).

---

## Step 3 — Unzip (if you dragged the zip)

```bash
cd /kaggle/working
unzip kaggle_run.zip
ls -la
```

Expected files: `generate.py`, `kernel-metadata.json`, `prompts.jsonl`

---

## Step 4 — Smoke Test (Confirm GPU)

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

**If CUDA is False or GPU count is 0:** Stop. The kernel did not get a GPU. Check `kaggle quota` and wait for capacity. Do not proceed.

---

## Step 5 — Generate Predictions (One Model Per Run)

Run each model separately. Outputs append to `outputs_<model>.jsonl` and skip already-done IDs (resume-safe).

### 5a — Mistral-7B-Instruct-v0.2 (Baseline, Clean Dev Only)

**Prompt:** DocSpider baseline — `Write only the MongoDB ... Schema: ... Question: ...` (no few-shot)
**Settings:** temperature 0, max 512 new tokens, float16, greedy decoding

```bash
python3 generate.py --model mistral
```

**Output:** `outputs_mistral.jsonl` (614 lines when complete)

### 5b — Llama-3.1-8B-Instruct (Optional — License Required First)

**Prerequisite:** Accept the **Llama 3.1 Community License** at:
`https://www.kaggle.com/models/metaresearch/llama-3.1/Transformers/8b-instruct`

**Prompt:** `You write MongoDB shell queries...` + Schema + 3 few-shot examples + Question + `Query:`

```bash
python3 generate.py --model llama
```

**Output:** `outputs_llama.jsonl` (up to 614 lines)

### 5c — Qwen3-8B (Optional — Base Model, Thinking Off)

**Note:** Qwen3-8B on Kaggle is the **base model** (Apache 2.0), not instruct. Uses `/no_think\n` prefix.

```bash
python3 generate.py --model qwen3
```

**Output:** `outputs_qwen3.jsonl` (up to 614 lines)

### Monitor Progress

```bash
wc -l outputs_*.jsonl
tail -3 outputs_mistral.jsonl
```

---

## Step 6 — Download Outputs

**From VS Code file explorer:**
1. Locate `outputs_mistral.jsonl` (and `outputs_llama.jsonl`, `outputs_qwen3.jsonl` if generated).
2. Right-click → **Download**.

**Save to:** Your local `kaggle_runner/` directory.

---

## Step 7 — Local Scoring (Your Machine, Not Kaggle)

```bash
cd /home/rahul/Documents/curr_sem/BIGDATAANALYTICS/case_study/project/1_5015081050653591827/docspider-drift

python3 ensure_mongo.py

python3 kaggle_runner/score_locally.py \
  --prompts kaggle_runner/prompts.jsonl \
  --outputs kaggle_runner/outputs_mistral.jsonl \
  --out kaggle_runner/score_report_mistral.json
```

Scoring executes predictions on clean DB + all drift variants (4 ops × 3 levels), blocks write/JS operators, and classifies into 5 labels:
- `wrong or old field path`
- `type mismatch`
- `missing-value handling`
- `execution error`
- `wrong even on clean data`

Takes under 1 minute for 614 tasks.

---

## Unstable Flag Counts (Same for All Models/Drift Levels)

| Category | Total | dev | train |
|----------|-------|-----|-------|
| Stable | 3,523 | 468 | 3,055 |
| Observed | **771** | **109** | **662** |
| Potential-only | **307** | **37** | **270** |

Dev tasks used: **614** (not 569 — 45 old "errors" were 10 s timeouts that now complete in 1–52 ms).

---

## What NOT to Do

- ❌ Do not upload databases, gold queries, `.env` files, API keys, or git data.
- ❌ Do not store Hugging Face tokens in any file.
- ❌ Do not run model generation locally (no GPU).
- ❌ Do not pass model output through `extract_gold.js` or any JavaScript evaluator.
- ❌ Do not change prompts, settings, rules, or tests to force a pass.

---

## Done

After downloading outputs and running local scoring, share the `score_report_*.json` results.