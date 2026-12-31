# References

## Primary Paper

1. **Özer, M., Cekinel, S., Toroslu, İ. H., & Karagöz, P.** (2024). DocSpider: A Dataset of Cross-Domain Natural Language Querying for MongoDB. *Natural Language Processing*, 31(6), 1367–1398. https://doi.org/10.1017/nlp.2024.63

   - Source of the DocSpider dataset (questions, gold MongoDB shell queries, SQLite databases)
   - Published zero-shot baselines (Table 3.2): Mistral 7B 20.4%, DeepSeek Coder 33B 29.2%, CodeLlama 70B 42.0%, GPT-3.5 45.4%, GPT-4o 71.0%

## Dataset & Code

2. **DocSpider GitHub Repository** — https://github.com/arifgorkemozer/docspider
   - Source SQLite databases, gold queries, Spider-derived splits
   - Used for migration and gold extraction in this project

3. **Mistral 7B Instruct v0.2** (Hugging Face) — https://huggingface.co/mistralai/Mistral-7B-Instruct-v0.2
   - Model evaluated in this benchmark
   - Paper: Jiang, A. Q., et al. (2023). "Mistral 7B." arXiv:2310.06825

## Key Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| **pymongo** | 4.20.3 | MongoDB driver (scoring, migration, evaluation) |
| **numpy** | 2.2.6 | Numerical operations, bootstrap statistics |
| **pytest** | 9.0.2 | Test framework |
| **torch** | 2.5.1 (pinned) | Model inference (generation) |
| **transformers** | 4.46.3 (pinned) | Hugging Face model loading/generation |
| **accelerate** | 1.2.1 | Model device placement |
| **sentencepiece** | 0.2.0 | Tokenizer |
| **huggingface-hub** | 0.26.5 | Model download |
| **bson** | (via pymongo) | BSON encoding/decoding |
| **hmac**, **hashlib**, **uuid** | stdlib | Deterministic seeding, HMAC document selection |

## Internal References (Project Documents)

| Document | Path | Purpose |
|----------|------|---------|
| Methodology | `docs/methodology.md` | Complete pipeline description |
| Experimental Setup | `docs/experimental_setup.md` | Hardware, software, seeds, settings |
| Dataset | `docs/dataset.md` | Data sources, counts, preprocessing |
| Component I/O | `docs/component_io.md` | Script inputs/outputs/commands |
| Limitations | `docs/limitations.md` | Honest scope and caveats |
| Reproduction | `docs/reproduction.md` | Step-by-step commands |
| Project Overview | `docs/project_overview.md` | High-level summary |
| Problem Statement | `docs/problem_statement.md` | Research motivation |
| Report Materials | `report_materials/` | Frozen snapshots cited in final report |
| Handover Notes | `HANDOVER.md` | Historical decisions & caveats |
| Manifest | `MANIFEST.md` | Submission package contents |

## External Benchmarks (Context)

| Benchmark | Reference | Relation |
|-----------|-----------|----------|
| **Spider** | Yu et al., 2018 | DocSpider builds on Spider's cross-domain NL-to-SQL |
| **BIRD** | Li et al., 2023 | Large-scale text-to-SQL; MongoDB analog not yet standard |
| **AptMQL-Bench** | Earlier project | Abandoned foundation (migration losses, gold already JSON) |

## MongoDB & Tools

| Tool | Version | Source |
|------|---------|--------|
| MongoDB Server | 8.2.7 | `mongo:8.2.7` Docker image |
| MongoDB Database Tools | 100.14.0 | Backup/restore |
| mongosh | (bundled) | Shell query execution |
| Node.js | 22.14.0 | `extract_gold.js` |

## Citation for This Work

If you use this benchmark, please cite:

```
@misc{bd43-docspider-drift,
  title = {BD-43: Schema-Drift Benchmark for Text-to-MQL},
  author = {Rahul Bharathwaj},
  year = {2026},
  note = {Extends DocSpider (Özer et al., NLP 2024) with controlled schema drift evaluation},
  url = {<GitHub repository URL to be added>}
}
```

And cite the base DocSpider paper:

```
@article{ozer2024docspider,
  title = {DocSpider: A Dataset of Cross-Domain Natural Language Querying for MongoDB},
  author = {Özer, M. and Cekinel, S. and Toroslu, İ. H. and Karagöz, P.},
  journal = {Natural Language Processing},
  volume = {31},
  number = {6},
  pages = {1367--1398},
  year = {2024},
  doi = {10.1017/nlp.2024.63}
}
```