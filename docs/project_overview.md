# Project Overview

## BD-43: Schema-Drift Benchmark for Text-to-MQL

This project extends the **DocSpider** benchmark (Özer, Cekinel, Toroslu, Karagöz, *Natural Language Processing* 31(6):1367–1398, 2024, doi: [10.1017/nlp.2024.63](https://doi.org/10.1017/nlp.2024.63)) to study how **schema drift** affects the accuracy of natural-language-to-MongoDB query generation.

### What is Schema Drift?

Schema drift refers to unannounced, structural changes in a database schema that occur after a model has been trained or a query has been written. In production MongoDB deployments, fields may be renamed, nested, retyped, or removed without updating dependent applications or models.

### Research Goal

Create a controlled, reproducible benchmark that:
1. **Reproduces** the DocSpider baseline on clean (pristine) databases
2. **Generates** deterministic schema drift (rename, renest, retype, remove) at configurable levels (10%, 30%, 50%)
3. **Adapts** gold MongoDB queries to drifted schemas using a semantic rewriter
4. **Evaluates** LLM-generated queries against both the original gold answers (pristine reference) and the drifted gold answers
5. **Analyzes** accuracy degradation and error categories across drift types and levels

### Key Contributions

- A **frozen, deterministic** benchmark harness: 159 MongoDB databases migrated from DocSpider's SQLite sources, 4,601 executable tasks (614 dev, 3,987 train), with instability flags and gold answers frozen
- **Seeded drift generation**: HMAC-SHA256 seeded document selection ensures exact reproducibility
- **Two comparator rules**: DocSpider's published rule (drop `_id`, compare rows in order) and a stricter rule (keep `_id`, compare full documents)
- **Two control baselines**: "stale" (original gold query on drifted DB) and "drift-aware" (rewritten gold query on drifted DB)
- **Error taxonomy**: Five labeled error categories with precedence rules
- **Full evaluation**: Mistral-7B-Instruct-v0.2 evaluated on 614 dev tasks across 20 databases × 13 conditions (clean + 4 operators × 3 levels)

### Current Scope

- **Model evaluated**: `mistralai/Mistral-7B-Instruct-v0.2` only (Kaggle T4×2 GPU, float16, greedy decoding)
- **Models NOT evaluated**: Llama, Qwen (computational resource constraints)
- **Drift operators**: rename, renest, retype, remove at 10%/30%/50% target levels
- **Actual drift shares** differ from targets (mean: 14.19%, 33.36%, 51.39%)
- **Retype NA cells**: 3 (real_estate_properties at 10/30/50% — no numeric field to retype)