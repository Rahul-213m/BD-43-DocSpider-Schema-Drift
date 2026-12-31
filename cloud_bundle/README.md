# DocSpider drift benchmark - cloud bundle

This directory is the self-contained package for rebuilding and scoring the
schema-drift benchmark on a cloud machine. It contains no model weights and no
API keys. Model inference is intentionally a separate, explicit command.

## What is inside

| Path | Contents |
| --- | --- |
| `data/clean_databases/*.archive.gz` | 159 per-database `mongodump --gzip --archive` files with the pristine DocSpider data |
| `data/clean_databases_manifest.json` | Exact database/collection/document counts and the SHA-256 of every archive |
| `data/clean_databases.sha256` | Standalone checksum file for the 159 archives |
| `reference/drift_plan.json` | The fixed drift plan: one seeded drift per database, seed `20261228` |
| `reference/gold_pipelines.json` | 4,605 normalised gold pipelines |
| `reference/frozen/frozen_tasks.json` | 4,601 frozen benchmark tasks (614 dev + 3,987 train), 1,078 flagged unstable |
| `reference/frozen/gold_answers_frozen.json` | Frozen clean/pristine gold answers for the 4,601 scoreable tasks plus 4 recorded gold failures |
| `reference/frozen/controls_summary.json` / `.md` | The expected stale and drift-aware control results |
| `reference/dataset/` | DocSpider `dev.json`, `train.json`, `collections.json`, `dev_gold.tsv`, and the original dev prompt CSV |
| `reference/models.json` | Pinned Hugging Face model IDs and generation defaults |
| `scripts/` | Setup, restore, verify, prompt, generate, drift-rebuild, score, and control scripts |
| `tests/` | Package integrity and portability tests |
| `Dockerfile`, `docker-compose.yml` | Pinned MongoDB 8.2.7, Python 3.11.9, Node 22.14.0, and MongoDB tools 100.14.0 environment |

## Requirements

### Database and scoring

- Linux x86_64
- Docker Engine with Compose v2
- At least 10 GB free disk
- At least 4 GB RAM for MongoDB plus the scoring process
- Internet access for the first `./scripts/setup.sh`, to pull/build the pinned images

MongoDB is reachable only inside the Compose network. `docker-compose.yml`
publishes no host ports, and the network is marked `internal: true`. No
password or API key is stored in this bundle.

### Optional GPU generation

- NVIDIA GPU with at least 20 GB VRAM for a 7-8B instruct model in bfloat16
- Python 3.11 available as `python3.11`
- Run `./scripts/setup.sh --with-gpu` to create the pinned `.venv-gpu`
- Model weights are downloaded only when `generate.py` is explicitly run; they
  are not part of this package

## One command per stage

Run every command from this `cloud_bundle` directory.

```bash
# 1. Start MongoDB 8.2.7, restore the clean dump, and verify the counts.
./scripts/setup.sh

# Optional: also create the pinned GPU virtual environment.
./scripts/setup.sh --with-gpu

# 2. Verify archives, reference files, MongoDB counts, and the test suite.
./scripts/verify.sh

# 3. Generate predictions on a GPU host.
# Mistral-7B-Instruct-v0.2 baseline, original DocSpider prompt, frozen dev split:
./scripts/generate.sh \
  --model mistral \
  --prompt-style docspider \
  --split dev \
  --out predictions/mistral_dev.jsonl

# Core models with the full pristine schema prompt:
./scripts/generate.sh --model llama --split dev --out predictions/llama_dev.jsonl
./scripts/generate.sh --model qwen  --split dev --out predictions/qwen_dev.jsonl

# 4. Rebuild drift from the fixed seed and score predictions.
./scripts/score.sh \
  --predictions predictions/mistral_dev.jsonl \
  --out results/mistral_dev_score.json
```

`score.sh` writes a JSON report, a Markdown report, and per-task rows. It
rebuilds each needed `<db>__drift` database from `reference/drift_plan.json`,
executes only whitelisted read operations, and drops the drift copy when
finished. A separate command reproduces the two non-model controls if needed:

```bash
./scripts/run_controls.sh --out results/controls_tasks.json
```

## Expected verification numbers

`verify.py` must report:

- **159** restored non-empty clean databases
- **805** collections with data
- **1,604,346** documents
- Drift seed: **20261228**
- **159** drift plans
- **4,601** frozen tasks: **614 dev + 3,987 train**
- **1,078** unstable tasks, leaving **3,523** stable tasks
- **4,605** gold-answer records: the 4,601 scoreable tasks plus 4 recorded
  gold failures (train 600, 623, 3974, 3975)

The original migration covered 166 database folders and 876 collections. Seven
databases were empty, so MongoDB does not persist them as database objects.
The dump therefore contains the 159 non-empty databases and their 805
collections with data; the seven empty databases cannot be restored as MongoDB
database objects and are intentionally not counted by verification.

The compressed clean dump is about **51 MiB**. Uncompressed BSON and MongoDB
storage together remain well below the 10 GB requirement.

## Expected control results

These are the frozen control numbers that `run_controls.sh` must reproduce.

### All 4,601 frozen tasks

| Set | n | Control | Published metric | Ours (`_id` kept) |
| --- | ---: | --- | ---: | ---: |
| all | 4,601 | stale | 73.20% | 72.64% |
| all | 4,601 | drift-aware | 91.63% | 91.35% |
| affected | 1,556 | stale | 22.94% | 22.43% |
| affected | 1,556 | drift-aware | 77.44% | 77.31% |
| biting | 1,207 | stale | 0.66% | 0.00% |
| biting | 1,207 | drift-aware | 71.50% | 71.33% |

### Stable subset only (3,523 tasks)

| Set | n | Control | Published metric | Ours (`_id` kept) |
| --- | ---: | --- | ---: | ---: |
| all | 3,523 | stale | 72.58% | 72.50% |
| all | 3,523 | drift-aware | 91.74% | 91.71% |
| affected | 1,204 | stale | 20.76% | 20.51% |
| affected | 1,204 | drift-aware | 76.83% | 76.74% |
| biting | 957 | stale | 0.31% | 0.00% |
| biting | 957 | drift-aware | 71.16% | 71.06% |

No model accuracy is promised by this package. The controls are not models and
do not bound a model's accuracy. For the Mistral baseline, the published
DocSpider zero-shot anchor is 20.4% on dev; any cloud reproduction must report
its own accuracy and document protocol differences rather than treat that
number as an expected output of this harness.

## Determinism

- The drift plan and seed are fixed in `reference/drift_plan.json`.
- Documents are selected with
  `HMAC-SHA256(seed, "doc", db, coll, str(_id))`, so the same documents are
  chosen on every machine and insertion order cannot change the result.
- `scripts/rebuild_drift.py` rebuilds any selected database from the clean
  dump and the fixed seed.
- Generation defaults are deterministic: temperature 0, seed 42, and greedy
  decoding. Hardware, driver, and library versions can still change sampled
  model bit patterns across GPU vendors; the generated JSONL records the model,
  revision, prompt style, prompt digest, and library versions.
- The cluster-bootstrap seed is fixed at `20261229`.

## Prompt protocol

- `core`: every collection in the pristine database appears in the prompt. This
  is the schema used for the drift benchmark.
- `docspider`: the exact prompt text shipped in DocSpider's
  `spider_nosql_dev.csv`, including its trailing newline, for the 614 frozen
  dev tasks. This is the Mistral baseline protocol.
- Prompts contain the pristine schema only. The drift is never mentioned in a
  prompt.

## Scoring contract

- Prediction execution goes through a restricted parser and a read-only
  sandbox. Writes, `$function`, `$where`, `$out`, `$merge`, index changes, and
  similar operations are rejected before reaching MongoDB.
- Parse failures are recorded separately and are never assigned one of the
  five quality labels.
- Quality labels, in precedence order:
  1. `execution error`
  2. `wrong even on clean data`
  3. `wrong or old field path`
  4. `type mismatch`
  5. `missing-value handling`
- A scored prediction with no quality label is drift-correct.
- Accuracy is reported for all frozen tasks and for the stable subset, with a
  95% cluster-bootstrap confidence interval where the database is the resampling
  unit.

## Security notes

- MongoDB has no published port and lives on an internal Compose network.
- No database password, API key, or Hugging Face token is stored in a file.
- If a private Hugging Face model is needed, pass `HF_TOKEN` as an environment
  variable outside this bundle; `generate.py` does not write it anywhere.
- Model weights are never committed to or shipped inside this bundle.
