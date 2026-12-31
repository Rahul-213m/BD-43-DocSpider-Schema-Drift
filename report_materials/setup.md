# Setup and provenance

## Model
- Model: `mistralai/Mistral-7B-Instruct-v0.2` (Mistral 7B Instruct v0.2).
- Model revision/commit: **unknown** (`cloud_bundle/reference/models.json` records `revision: null`; raw output records do not include a revision).
- Precision: **float16** (`kaggle_runner/generate.py` sets `torch_dtype=torch.float16`, `DTYPE = "float16"`, with the comment that T4 has no bfloat16).
- Generation settings (`kaggle_runner/generate.py` and Kaggle/Colab instructions): `max_new_tokens=512`, `temperature=0.0`, `do_sample=False` (greedy decoding), `device_map="auto"`, `torch.manual_seed(42)`, prompt-token guard against truncation. Mistral uses the prompt text directly.
- Prompt protocol: 614 frozen dev prompts from the DocSpider prompt records (`kaggle_runner/prompts.jsonl`); raw outputs are in `kaggle_runner/outputs_mistral.jsonl`.

## Hardware recorded in logs/files
- Generation run logs (`kaggle_runner/notebook_kaggle.ipynb`, `kaggle_runner/krishnakrishna.ipynb`): **2× NVIDIA Tesla T4**, reported 14.6 GiB each, CUDA capability **(7, 5)**.
- Kernel metadata requests `machine_shape: NvidiaTeslaT4`, `enable_gpu: true`.
- GPU driver/CUDA log: driver **580.178.04**, CUDA reported **13.0** (nvidia-smi output in `notebook_kaggle.ipynb`).
- CPU/RAM of the generation host: **unknown** (not recorded).
- Scoring host CPU/RAM and OS: **unknown** (not recorded).

## Software versions recorded in logs/configs
- Generation notebook log: `Torch version: 2.11.0+cu130`.
- Actual `transformers` version of the Kaggle generation run: **unknown** (not printed in the saved logs).
- Pinned GPU environment file `cloud_bundle/requirements-gpu.txt`: `torch==2.5.1`, `transformers==4.46.3`, `accelerate==1.2.1`, `sentencepiece==0.2.0`, `huggingface-hub==0.26.5`, `numpy==2.2.6`. These are the pinned file versions, not a claim that the earlier Kaggle notebook used every pinned version.
- Pinned scoring file `cloud_bundle/requirements.txt`: `pymongo==4.20.3`, `numpy==2.2.6`, `pytest==9.0.2`.
- Observed local scoring environment: Python **3.13.11**, pymongo **4.20.3**, numpy **2.2.6**, pytest **9.0.2**; MongoDB binary **8.2.7**.
- Cloud package pins: MongoDB image **mongo:8.2.7**, Python **3.11.9**, Node **22.14.0**, MongoDB Database Tools **100.14.0** (`cloud_bundle/Dockerfile`, `cloud_bundle/docker-compose.yml`).

## Seeds and evaluation settings
- Drift seed: **20261228** (`results/task4-grid/plan_grid.json`, `results/revision/frozen/frozen_tasks.json`).
- Grid: 4 operators (`rename`, `renest`, `retype`, `remove`) × 3 target levels (`10`, `30`, `50`), plus clean.
- Frozen gold execution: 60 s first attempt, 120 s retry (`scripts/revision/freeze_gold.py`); grid model/control scoring timeout used in this run: **10,000 ms**, max rows 50,000.
- Bootstrap: database-cluster bootstrap, **10,000** replicates, seed **20261229** (`scripts/revision/stats.py`).
- Raw model outputs and prompts are included; database/Spider data files and model weights are excluded.
