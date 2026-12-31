# Problem Statement

## Why Schema Drift Matters for Text-to-MQL

Natural language interfaces to databases (NLIDB) have made significant progress on static benchmarks like Spider and DocSpider. However, production databases are **not static** — schemas evolve due to:

- Feature additions (new fields, collections)
- Refactoring (renaming, restructuring)
- Data quality fixes (type corrections, normalization)
- Legacy field removal

When the schema changes, a model trained or prompted on the old schema will generate queries that **fail to execute** or **return wrong results**. This is the **schema drift problem**.

## The Four Drift Operations

This benchmark models four fundamental schema drift operations, applied to a single field per database at configurable intensity:

| Operator | Description | Example |
|----------|-------------|---------|
| **Rename** | Field name changes | `population` → `pop_count` |
| **Renest** | Field moves into a subdocument | `address.city` → `location.address.city` |
| **Retype** | Scalar type changes | `age: int` → `age: string` |
| **Remove** | Field deleted from some documents | `phone` field removed from 30% of documents |

Each operation represents a real-world schema evolution pattern. The benchmark applies drift to the **most-read field** of the **most-read collection** per database, ensuring maximal query impact.

## Research Questions

1. **Accuracy degradation**: How does execution accuracy decline as drift level increases?
2. **Error categorization**: What types of errors does drift induce (missing-value handling, type mismatches, wrong field paths)?
3. **Control behavior**: How does the "stale" control (old schema) compare to "drift-aware" (rewritten query)?
4. **Drift-type sensitivity**: Which operations hurt model accuracy most?
5. **Comparator sensitivity**: How much does the choice of comparator (published vs. stricter) affect reported accuracy?

## Why This Benchmark Is Needed

Existing NLIDB benchmarks (Spider, DocSpider, BIRD) evaluate on **static schemas**. They do not measure:
- Model robustness to schema evolution
- The gap between "knowing the old schema" and "adapting to the new schema"
- The efficacy of query rewriting as a mitigation strategy
- Whether error patterns are systematic and predictable

This benchmark fills that gap by providing a **controlled, reproducible, and extensible** drift evaluation framework.