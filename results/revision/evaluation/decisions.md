# Revised evaluation decisions (Item 3)

This file mirrors the active Step 1 evaluation rules in the revision area. The
historical `results/decisions.md` is intentionally untouched (it is covered by
the old SHA256 manifest).

## Scope and immutability
- Item 3 implementation lives only under `scripts/revision/`, `tests/revision/`,
  and `results/revision/evaluation/`.
- `out/` and `results/task*` are read-only; the old checksum manifest must remain
  63/63 OK.
- No LLM is downloaded or run in Item 3. Item 4 starts only after Item 3 outputs
  and checksums are reviewed.

## Parser and safe execution
- Prediction parsing uses the restricted Python parser in
  `scripts/revision/parser.py`; no JavaScript evaluator is on the prediction path.
- Parser coverage: all **4,663** DocSpider gold queries are accepted
  (`parser_coverage.json`). 4,659 parse strictly; **4 malformed gold strings**
  are repaired minimally in lenient mode and marked `recovered: true`. They are
  excluded from executable tasks.
- Gold pipeline parity: **4,594/4,605** gold pipelines match exactly; the 11
  mismatches are inline subquery / shell-only forms that are rejected by the
  safe executor. Inline `distinct()` is represented in the AST for coverage and
  is not executable as one safe operation.
- All predictions remain strict: parse failures and non-executable inline forms
  go to `parse_rejections.jsonl`/the runner's parse-rejection list, not to a
  taxonomy label.
- Execution goes through `sandbox.execute_operation`: whitelisted read methods
  only; static blocking of `$out`, `$merge`, `$function`, `$accumulate`, `$where`,
  writes, index/drop methods; timeout and row cap. The runtime test uses a
  temporary auth-enabled mongod with a read-only user and proves direct writes
  fail with code 13 `Unauthorized`. The main mongod is compiled/started without
  auth; no main-server restart is required for this proof.

## NA cells and the 13-slot matrix
- The applicable matrix is **clean + 4 operators x 3 drift levels = 13 slots**;
  level 0 is the shared clean baseline, not an operator cell.
- NA cells are explicit records, never silently missing or dropped. The frozen
  grid has 6 NA cells (1,902/1,908 applicable). The dummy fixture has 3 explicit
  retype NA cells for a string-only collection alongside the 13 applicable cells.
- The drift operators are `rename`, `renest`, `retype`, `remove`. `remove` is
  lossy and is flagged; tasks are never silently dropped.

## Reference answers (kept separate)
- Two references are computed and reported separately where needed:
  1. clean/pristine gold answer (frozen pristine reference); and
  2. gold query answer executed on the drifted database.
- Correctness/taxonomy uses the clean/pristine reference; reports also include
  the gold-query-on-drifted verdict rather than mixing the two. Headline
  reference choice remains open for later approval.

## Exact five labels and precedence
Labels:
1. `wrong or old field path`
2. `type mismatch`
3. `missing-value handling`
4. `execution error`
5. `wrong even on clean data`

- Parse rejections get **no label** and are recorded separately.
- If a prediction is correct, it gets **no label**.
- Precedence for a wrong labelled prediction:
  `execution error` (prediction error on drifted) ->
  `wrong even on clean data` (prediction not correct against pristine reference) ->
  drift-specific (`wrong or old field path` -> `type mismatch` ->
  `missing-value handling`, with deterministic fallback by drift operator).
- Drift-specific evidence:
  - path: prediction references the pre-drift field/path after rename/renest;
  - type: `retype` prediction has no conversion or missing-value handling;
  - missing-value: `remove`/partial-drift prediction lacks a missing-value guard
    (`$exists`, `$ifNull`, `$type`, `$isNumber`).

## Stability and statistics
- Unstable tasks are flagged (`unstable_flags.json`) and retained; reports show
  both **all** and **stable-only** subsets. Affected-only and biting subsets are
  also reported.
- Bootstrap resampling unit is the **database** (cluster), with 10,000 seeded
  replicates, 95% percentile CI, and paired p-values. `stats.py` seeds at
  20261229 by default. Multiple contrasts use Holm-Bonferroni correction.
- Planned contrasts include clean vs each drift level, model vs stale/aware,
  and Llama vs Qwen; Item 3 tests the statistics machinery on the fixture.

## Gold-as-prediction and timing
- Full unit/security/fixture/bootstrap/checksum suite runs before the fast
  gold-as-prediction subset.
- Default fast subset: `museum_visit`, 7 frozen dev tasks, clean + one seeded
  drift copy. Recorded timing is in `fast_gold_prediction.json`; no full
  4,601-task sweep is run in Item 3.

## Model evaluation scope (Mistral only)
- Only the Mistral 7B model (`mistralai/Mistral-7B-Instruct-v0.2`) was evaluated for the drift-level evaluation.
- Reason: it is the only existing prediction file for the frozen dev set (`kaggle_runner/outputs_mistral.jsonl`), and this evaluation is scoring-only: no new model run or output generation is performed. The Mistral run also matches the DocSpider published zero-shot anchor. Llama and Qwen outputs were not available, so they were not scored.
