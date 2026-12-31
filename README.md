# BD-43: Schema-Drift Benchmark for Text-to-MQL

[![Python](https://img.shields.io/badge/Python-3.11%2B-blue)](https://www.python.org/)
[![MongoDB](https://img.shields.io/badge/MongoDB-8.2.7-green)](https://www.mongodb.com/)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

---

## 1. Project Title

**BD-43: Schema-Drift Benchmark for Text-to-MQL**

---

## 2. Research Overview

This project extends the **DocSpider** benchmark (Özer, Cekinel, Toroslu, Karagöz, *Natural Language Processing* 31(6):1367–1398, 2024) to study how **schema drift** — unannounced structural changes to a database schema — affects the accuracy of natural-language-to-MongoDB query generation.

In production MongoDB deployments, schemas evolve: fields are renamed, nested, retyped, or removed. Models trained or prompted on the old schema generate queries that fail or return wrong results. This benchmark provides a **controlled, reproducible, frozen** framework to measure that degradation.

---

## 3. Research Problem

We model four fundamental schema-drift operations, applied to a single field per database at configurable intensity:

| Operator | Description | Example |
|----------|-------------|---------|
| **Rename** | Field name changes | `population` → `pop_count` |
| **Renest** | Field moves into a subdocument | `address.city` → `location.address.city` |
| **Retype** | Scalar type changes | `age: int` → `age: string` |
| **Remove** | Field deleted from some documents | `phone` field removed from 30% of documents |

Each operation represents a real-world schema evolution pattern. The benchmark applies drift to the **most-read field** of the **most-read collection** per database, ensuring maximal query impact.

---

## 4. Research Objectives

1. **Reproduce** the DocSpider baseline on clean (pristine) databases
2. **Develop** controlled, deterministic schema-drift mutations (seeded HMAC-SHA256)
3. **Adapt** gold MongoDB queries to drifted schemas using a semantic rewriter
4. **Evaluate** LLM predictions across drift levels (10%, 30%, 50%) and operators
5. **Analyze** execution accuracy, error categories, and control behavior

---

## 5. System Architecture

The benchmark pipeline consists of these major stages:

```
DocSpider SQLite → MongoDB Migration → Gold Extraction → Drift Planning →
Drift Application → Gold Freezing → Prompt Building → Model Inference →
Grid Evaluation → Analysis & Reporting
```

![System Architecture](report_materials/block_diagram.png)

*Block diagram: `report_materials/block_diagram.png`*

---

## 6. Dataset Information

| Aspect | Details |
|--------|---------|
| **Source** | DocSpider (Özer et al., NLP 2024, doi: [10.1017/nlp.2024.63](https://doi.org/10.1017/nlp.2024.63)) |
| **MongoDB Migration** | 166 SQLite DBs → 159 non-empty MongoDB DBs, 876 collections, 1,604,346 documents |
| **Gold Queries** | 4,663 published → 4,605 parsed aggregation pipelines |
| **Frozen Benchmark** | 4,601 executable tasks (614 dev + 3,987 train); 1,078 unstable, 3,523 stable |
| **Final Evaluation Scope** | **614 dev tasks** across **20 databases** × **13 conditions** (clean + 4 ops × 3 levels) |
| **Drift Levels** | 10%, 30%, 50% (target); actual shares vary (see Results) |
| **Retype NA Cells** | 3 (real_estate_properties retype 10/30/50 — no numeric field) |

> **Note**: The complete source dataset (DocSpider SQLite, clean DB archives) is **not included** in this repository. See `docs/dataset.md` for download/restoration instructions.

---

## 7. Experimental Setup

| Parameter | Value |
|-----------|-------|
| **Model** | `mistralai/Mistral-7B-Instruct-v0.2` |
| **Precision** | float16 |
| **Generation** | Greedy (`temperature=0.0`, `do_sample=False`, `max_new_tokens=512`, seed=42) |
| **Generation Hardware** | 2× NVIDIA Tesla T4 (Kaggle), 14.6 GiB each, CUDA 13.0 |
| **Scoring Hardware** | Local Ubuntu 24.04, Python 3.13, MongoDB 8.2.7 |
| **MongoDB Version** | 8.2.7 |
| **Drift Seed** | `20261228` (HMAC-SHA256 document selection) |
| **Bootstrap Seed** | `20261229` (10,000 replicates, database-cluster) |
| **Grid** | 20 DBs × 4 ops × 3 levels + clean = 260 cells |
| **Timeout** | 10 s per query, 50k row cap, sandboxed read-only |
| **Parser** | Restricted Python AST (no JS eval) |

> **Important**: Only **Mistral-7B-Instruct-v0.2** was evaluated. **Llama and Qwen were NOT evaluated** due to computational resource constraints. The published DocSpider zero-shot baselines (Table 3.2) are: Mistral 7B 20.4%, DeepSeek Coder 33B 29.2%, CodeLlama 70B 42.0%, GPT-3.5 45.4%, GPT-4o 71.0%.

### Two Comparators

| Comparator | Rule |
|------------|-------|
| **Published** (DocSpider) | Drop `_id` if ObjectId/compound; rewrite `_id:null`→"null"; keep scalar `_id`; compare rows in order |
| **Stricter** (Ours) | Keep all `_id`; compare full documents in order |

### Two Controls

| Control | Description |
|---------|-------------|
| **Stale** | Original gold query executed on drifted DB (model never learned drift) |
| **Drift-Aware** | Rewritten gold query executed on drifted DB (verified equivalent on clean) |

---

## 8. Repository Structure

```
BD-43-DocSpider-Schema-Drift/
│
├── README.md                 # This file
├── .gitignore
├── requirements.txt          # Scoring dependencies (pymongo, numpy, pytest)
├── LICENSE
│
├── docs/                     # Documentation
│   ├── project_overview.md
│   ├── problem_statement.md
│   ├── methodology.md
│   ├── experimental_setup.md
│   ├── dataset.md
│   ├── component_io.md
│   ├── limitations.md
│   ├── reproduction.md
│   └── references.md
│
├── scripts/                  # Core pipeline scripts
│   ├── revision/             # Revision evaluation (frozen, grid, stats)
│   ├── *.py                  # Migration, drift, rewrite, evaluation, export
│   └── export_experiment_csv.py  # CSV export (7 per-experiment files)
│
├── tests/                    # Test suite (affected, rewrite, revision)
│
├── kaggle_runner/            # Model inference & grid evaluation
│   ├── generate.py           # Mistral/Llama/Qwen generation
│   ├── grid_eval.py          # Deterministic grid evaluation
│   ├── build_prompts.py      # Prompt building
│   └── outputs_mistral.jsonl # Frozen Mistral predictions
│
├── out/                      # Pipeline intermediates (gold pipelines, drift plan)
│
├── results/                  # Frozen & final results
│   ├── csv/                  # 7 per-experiment CSV files
│   │   ├── clean_baseline.csv
│   │   ├── rename_experiment.csv
│   │   ├── renest_experiment.csv
│   │   ├── retype_experiment.csv
│   │   ├── remove_experiment.csv
│   │   ├── stale_control.csv
│   │   └── drift_aware_control.csv
│   └── revision/
│       └── evaluation/       # Final Mistral grid results
│           ├── mistral_grid_full.jsonl
│           ├── mistral_grid_full_report.json
│           ├── mistral_grid_full_report.md
│           ├── mistral_grid_analysis.md
│           ├── decisions.md
│           └── figures/
│
├── cloud_bundle/             # Cloud deployment bundle (Docker, scripts)
│
├── report_materials/         # Report assets (cited in Final_Report_Revised.docx)
│   ├── block_diagram.png
│   ├── dataset.md
│   ├── limitations.md
│   ├── reproduce.md
│   ├── results.md
│   └── setup.md
│
└── Final_Report_Revised.docx # Final academic report
```

---

## 9. Installation

### Scoring Environment (CPU)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
# Installs: pymongo==4.20.3, numpy==2.2.6, pytest==9.0.2
```

### Generation Environment (GPU) — Optional

```bash
python3.11 -m venv .venv-gpu
source .venv-gpu/bin/activate
pip install --upgrade pip
pip install -r cloud_bundle/requirements-gpu.txt
# Installs: torch==2.5.1, transformers==4.46.3, accelerate==1.2.1, ...
```

### MongoDB

```bash
python3 ensure_mongo.py  # Starts mongod 8.2.7 on 127.0.0.1:27017
```

---

## 10. Reproduction Instructions

### Prerequisites
- Restore DocSpider source data (see `docs/dataset.md`)
- Restore clean database archives (`cloud_bundle/data/clean_databases/`)
- Restore reference dataset (`cloud_bundle/reference/dataset/`)

### Commands

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Start MongoDB
python3 ensure_mongo.py

# 3. Run tests
python3 -m pytest -q tests

# 4. Generate CSV exports (from frozen checkpoint)
python3 scripts/export_experiment_csv.py

# 5. Full pipeline (requires data + GPU for generation)
# See docs/reproduction.md for complete step-by-step commands
```

### Key Artifacts (Already Frozen)

| Artifact | Path |
|----------|------|
| Mistral predictions | `kaggle_runner/outputs_mistral.jsonl` |
| Grid checkpoint | `results/revision/evaluation/mistral_grid_full.jsonl` |
| Final report (JSON) | `results/revision/evaluation/mistral_grid_full_report.json` |
| Final report (MD) | `results/revision/evaluation/mistral_grid_full_report.md` |
| Extended analysis | `results/revision/evaluation/mistral_grid_analysis.md` |
| CSV exports | `results/csv/*.csv` |

---

## 11. Results

### Clean Baseline (614 dev tasks, 20 databases)

| Comparator | Correct / Total | Accuracy | 95% CI |
|------------|-----------------|----------|--------|
| **Published** (DocSpider) | 147 / 614 | **23.94%** | [18.84%, 28.55%] |
| **Stricter** (Ours) | 88 / 614 | **14.33%** | [11.04%, 17.66%] |

### Clean Affected Tasks (203 tasks)

| Comparator | Accuracy | 95% CI |
|------------|----------|--------|
| Published | 12.32% | [4.54%, 21.91%] |
| Stricter | 7.39% | [1.63%, 15.21%] |

### Actual Drift Shares (Mean across 20 databases × 4 operators)

| Target Level | Mean Actual Share | Range (min–max) |
|--------------|-------------------|-----------------|
| 10% | **14.19%** | 5.88% – 33.33% |
| 30% | **33.36%** | 8.33% – 53.33% |
| 50% | **51.39%** | 16.67% – 77.78% |

> **Clarification**: Level labels (10%/30%/50%) are **targets**, not exact measurements. Small collections (<20 docs) cause large deviations (133 of 158 collections <20 docs). Always read the actual share, not the level label.

### Drift Trends (Model Accuracy by Level)

| Operator | 10% (Pub/Ours) | 30% (Pub/Ours) | 50% (Pub/Ours) |
|----------|----------------|----------------|----------------|
| Rename | 21.66% / 12.87% | 20.52% / 12.21% | 20.20% / 12.21% |
| Renest | 21.66% / 13.03% | 20.52% / 12.21% | 20.20% / 12.21% |
| Retype | 21.41% / 13.07% | 20.26% / 12.25% | 20.26% / 12.25% |
| Remove | 21.66% / 12.87% | 20.52% / 12.21% | 20.20% / 12.21% |

### Controls (Stale vs. Drift-Aware)

| Control | 10% (Pub) | 30% (Pub) | 50% (Pub) |
|---------|-----------|-----------|-----------|
| Stale | 85.50% | 76.87% | 73.62% |
| Drift-Aware | 99.19% | 99.51% | 99.19% |

- **Stale** accuracy declines steeply with drift
- **Drift-Aware** stays near 99% for rename/renest/retype
- For **remove**, stale and drift-aware coincide (no rewrite possible)

### Error Taxonomy (5 Labels, Precedence Order)

1. `execution error` — prediction fails on drifted DB
2. `wrong even on clean data` — incorrect on pristine reference
3. `wrong or old field path` — references pre-drift path after rename/renest
4. `type mismatch` — retype prediction lacks conversion
5. `missing-value handling` — remove/partial drift prediction lacks `$exists`/`$ifNull` guards

Parse rejections and correct predictions receive **no label**.

---

## 12. Limitations

| Limitation | Details |
|------------|---------|
| **Single model** | Only Mistral-7B evaluated; Llama/Qwen not evaluated |
| **Dev subset only** | 614 tasks (20 DBs) of 4,601 frozen tasks |
| **6 dev tasks excluded** | No frozen gold answer (pristine timeout) |
| **Actual ≠ target drift** | Mean actual shares: 14.19% / 33.36% / 51.39% |
| **Retype NA cells** | 3 cells (real_estate_properties retype 10/30/50) |
| **Rewritten query text not persisted** | Drift-aware verdicts saved; rewritten query text not saved |
| **Generation environment not fully reproducible** | Transformers version, host CPU/RAM unknown |
| **Source data excluded** | DocSpider SQLite, clean DB archives not in repo |
| **GPU required for generation** | CPU-only generation not tested |

See `docs/limitations.md` for complete details.

---

## 13. References

1. **Özer, M., Cekinel, S., Toroslu, İ. H., & Karagöz, P.** (2024). DocSpider: A Dataset of Cross-Domain Natural Language Querying for MongoDB. *Natural Language Processing*, 31(6), 1367–1398. https://doi.org/10.1017/nlp.2024.63

2. **DocSpider GitHub Repository** — https://github.com/arifgorkemozer/docspider

3. **Mistral 7B Instruct v0.2** — https://huggingface.co/mistralai/Mistral-7B-Instruct-v0.2

4. **Jiang, A. Q., et al.** (2023). Mistral 7B. arXiv:2310.06825

---

## Citation

```bibtex
@misc{bd43-docspider-drift,
  title = {BD-43: Schema-Drift Benchmark for Text-to-MQL},
  author = {Rahul Bharathwaj},
  year = {2026},
  note = {Extends DocSpider (Özer et al., NLP 2024) with controlled schema drift evaluation},
  url = {<GitHub repository URL to be added>}
}
```

---

**Final Report**: `Final_Report_Revised.docx` (section 8 updated post-push with repository URL and commit hash)