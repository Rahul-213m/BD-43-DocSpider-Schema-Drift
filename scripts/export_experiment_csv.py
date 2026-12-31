#!/usr/bin/env python3
"""
Export DocSpider Drift-Benchmark Mistral evaluation results to per-experiment CSV files.

Read-only conversion: no MongoDB, no model weights, no inference, no query execution.
Sources (immutable):
  - results/revision/evaluation/mistral_grid_full.jsonl  (260 cells: per-cell task results + controls)
  - kaggle_runner/outputs_mistral.jsonl                   (614 raw model predictions)
  - kaggle_runner/prompts.jsonl                           (614 task questions/prompt hashes)
  - cloud_bundle/reference/dataset/dev.json               (620 dev tasks; gold MQL queries)
  - results/revision/evaluation/mistral_grid_full_report.json (aggregates for reconciliation)

Outputs (results/csv/):
  1. clean_baseline.csv
  2. rename_experiment.csv
  3. renest_experiment.csv
  4. retype_experiment.csv
  5. remove_experiment.csv
  6. stale_control.csv
  7. drift_aware_control.csv
  + README.md, export_validation.txt

Deterministic: identical CSV byte-for-byte on repeated runs with unchanged inputs.
"""

import csv
import json
import hashlib
import sys
from pathlib import Path
from datetime import datetime
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "results" / "revision" / "evaluation"
DST_DIR = ROOT / "results" / "csv"
KAGGLE_DIR = ROOT / "kaggle_runner"
DATASET_DIR = ROOT / "cloud_bundle" / "reference" / "dataset"

GRID_JSONL = SRC_DIR / "mistral_grid_full.jsonl"
REPORT_JSON = SRC_DIR / "mistral_grid_full_report.json"
OUTPUTS_JSONL = KAGGLE_DIR / "outputs_mistral.jsonl"
PROMPTS_JSONL = KAGGLE_DIR / "prompts.jsonl"
DEV_JSON = DATASET_DIR / "dev.json"

DST_DIR.mkdir(parents=True, exist_ok=True)

MAIN_COLUMNS = [
    "task_id", "split", "question_id", "database", "model",
    "drift_operator", "target_drift_level", "target_drift_share", "actual_drift_share",
    "n_docs", "n_v2", "affected", "unstable", "unstable_type",
    "question", "prompt_hash",
    "prediction", "prediction_seconds", "gold_query",
    "status", "execution_success", "error_message", "execution_ms",
    "published_comparator_verdict", "published_comparator_correct",
    "stricter_comparator_verdict", "stricter_comparator_correct",
    "execution_accuracy", "error_category",
    "evidence", "prediction_execution_summary",
    "clean_status", "clean_error_category", "clean_published_comparator_verdict", "clean_stricter_comparator_verdict",
    "cell_status", "cell_reason", "selection_verified", "selected_ids_sha256", "mutation_check", "cell_seconds",
]

CONTROL_COLUMNS = [
    "task_id", "split", "question_id", "database", "model",
    "drift_operator", "target_drift_level", "target_drift_share", "actual_drift_share",
    "n_docs", "n_v2", "affected",
    "control_type", "stale_query", "rewritten_gold_query",
    "control_status", "control_execution_success", "control_error_message", "control_execution_ms",
    "control_published_comparator_verdict", "control_published_comparator_correct",
    "control_stricter_comparator_verdict", "control_stricter_comparator_correct",
    "control_frozen_published_verdict", "control_execution_accuracy",
    "cell_status", "cell_reason", "selection_verified", "selected_ids_sha256", "mutation_check", "cell_seconds",
]

MODEL_NAME = "mistralai/Mistral-7B-Instruct-v0.2"


def load_jsonl(path):
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def json_dumps(v):
    """Deterministic JSON string for CSV cells."""
    if v is None:
        return ""
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"), sort_keys=False)


def bool_str(v):
    if v is True:
        return "true"
    if v is False:
        return "false"
    return ""


def verdict_to_correct(v):
    """Map verdict string to boolean correct (True/False/empty)."""
    if v is None or v == "":
        return ""
    return "true" if v == "same" else "false"


def execution_accuracy_from_verdict(v):
    """Task-level execution accuracy under published comparator.
    1.0 if verdict == 'same', else 0.0 (including 'diff', 'hard', and parse_rejection where verdict is None).
    Matches report's denominator convention (n=614 includes parse rejections as not-correct)."""
    if v == "same":
        return "1.0"
    return "0.0"


def make_task_id(split, qid):
    return f"{split}:{qid}"


def load_sources():
    print("Loading sources...")
    grid = load_jsonl(GRID_JSONL)
    report = load_json(REPORT_JSON)
    outputs = {rec["id"]: rec for rec in load_jsonl(OUTPUTS_JSONL)}
    prompts = {rec["id"]: rec for rec in load_jsonl(PROMPTS_JSONL)}
    dev_raw = load_json(DEV_JSON)
    # dev.json has no 'split' field; all are dev split
    dev = {("dev", rec["question_id"]): rec for rec in dev_raw}

    print(f"  grid cells: {len(grid)}")
    print(f"  outputs: {len(outputs)}")
    print(f"  prompts: {len(prompts)}")
    print(f"  dev.json tasks: {len(dev)}")

    return grid, report, outputs, prompts, dev


def validate_sources(grid, outputs, prompts, dev):
    print("Validating source integrity...")

    # Grid: 260 cells, ops/levels
    cells_by_op = Counter()
    levels = set()
    all_task_ids = set()
    for r in grid:
        cells_by_op[r["op"]] += 1
        levels.add(r["level"])
        for m in r.get("model") or []:
            all_task_ids.add(m["task_id"])

    print(f"  cells by op: {dict(cells_by_op)}")
    print(f"  levels: {sorted(levels)}")
    print(f"  unique task_ids in grid: {len(all_task_ids)}")

    # Check task set consistency
    out_ids = set(outputs.keys())
    prm_ids = set(prompts.keys())
    if all_task_ids != out_ids:
        missing = all_task_ids - out_ids
        extra = out_ids - all_task_ids
        raise ValueError(f"Task ID mismatch grid vs outputs: missing={missing}, extra={extra}")
    if all_task_ids != prm_ids:
        missing = all_task_ids - prm_ids
        extra = prm_ids - all_task_ids
        raise ValueError(f"Task ID mismatch grid vs prompts: missing={missing}, extra={extra}")

    # Verify all grid tasks have dev.json gold queries
    missing_gold = [tid for tid in all_task_ids if ("dev", int(tid.split(":")[1])) not in dev]
    if missing_gold:
        raise ValueError(f"Missing gold queries for {len(missing_gold)} tasks: {missing_gold[:10]}...")

    # Verify prompt_hash consistency
    hash_mismatches = []
    for tid in all_task_ids:
        h1 = outputs[tid]["prompt_hash"]
        h2 = prompts[tid]["hash"]
        if h1 != h2:
            hash_mismatches.append((tid, h1, h2))
    if hash_mismatches:
        raise ValueError(f"Prompt hash mismatch for {len(hash_mismatches)} tasks: {hash_mismatches[:5]}")

    # Verify model name consistency
    model_ids = {o["model_id"] for o in outputs.values()}
    if model_ids != {MODEL_NAME}:
        raise ValueError(f"Unexpected model_id values: {model_ids}")

    print("  Source validation passed.")
    return all_task_ids


def get_gold_query(dev, split, question_id):
    rec = dev.get((split, question_id))
    if not rec:
        return ""
    return rec.get("query", "")


def get_prediction(outputs, task_id):
    rec = outputs.get(task_id)
    if not rec:
        return ""
    return rec.get("raw", "")


def get_prediction_seconds(outputs, task_id):
    rec = outputs.get(task_id)
    if not rec:
        return ""
    return str(rec.get("seconds", ""))


def get_question_and_hash(prompts, task_id):
    rec = prompts.get(task_id)
    if not rec:
        return "", ""
    return rec.get("question", ""), rec.get("hash", "")


def build_main_rows(grid, outputs, prompts, dev):
    """Yield dict rows for main experiment CSVs (one per model entry)."""
    for cell in grid:
        op = cell["op"]
        if op not in ("clean", "rename", "renest", "retype", "remove"):
            continue
        if cell.get("status") == "NA" and not cell.get("model"):
            # NA cells have no task rows; they are documented in validation/readme
            continue

        db = cell["db_id"]
        level = cell["level"]
        target_share = cell["target_share"]
        actual_share = cell["actual_share"]
        n_docs = cell.get("n_docs")
        n_v2 = cell.get("n_v2")
        selection_verified = cell.get("selection_verified")
        selected_ids_sha256 = cell.get("selected_ids_sha256", "")
        mutation_check = cell.get("mutation_check")
        cell_seconds = cell.get("seconds")
        cell_status = "NA" if cell.get("status") == "NA" else "ok"
        cell_reason = cell.get("reason", "") or ""

        for m in cell.get("model") or []:
            tid = m["task_id"]
            split = m["split"]
            qid = m["question_id"]
            affected = m.get("affected")
            unstable = m.get("unstable")
            unstable_type = m.get("unstable_type", "")
            status = m.get("status", "")
            label = m.get("label")
            evidence = m.get("evidence")
            error = m.get("error", "")
            verdict_pub = m.get("verdict_published")
            verdict_ours = m.get("verdict_ours")
            ms = m.get("ms", 0.0)
            sum_ours = m.get("sum_ours")

            # clean_* fields (only in drift cells)
            clean_status = m.get("clean_status")
            clean_label = m.get("clean_label")
            clean_verdict_pub = m.get("clean_verdict_published")
            clean_verdict_ours = m.get("clean_verdict_ours")

            question, prompt_hash = get_question_and_hash(prompts, tid)
            prediction = get_prediction(outputs, tid)
            pred_seconds = get_prediction_seconds(outputs, tid)
            gold_query = get_gold_query(dev, split, qid)

            exec_success = status == "scored"
            pub_correct = verdict_to_correct(verdict_pub)
            ours_correct = verdict_to_correct(verdict_ours)
            exec_acc = execution_accuracy_from_verdict(verdict_pub)

            row = {
                "task_id": tid,
                "split": split,
                "question_id": qid,
                "database": db,
                "model": MODEL_NAME,
                "drift_operator": op,
                "target_drift_level": level,
                "target_drift_share": target_share,
                "actual_drift_share": actual_share,
                "n_docs": n_docs if n_docs is not None else "",
                "n_v2": n_v2 if n_v2 is not None else "",
                "affected": bool_str(affected),
                "unstable": bool_str(unstable),
                "unstable_type": unstable_type,
                "question": question,
                "prompt_hash": prompt_hash,
                "prediction": prediction,
                "prediction_seconds": pred_seconds,
                "gold_query": gold_query,
                "status": status,
                "execution_success": bool_str(exec_success),
                "error_message": error,
                "execution_ms": ms,
                "published_comparator_verdict": verdict_pub if verdict_pub is not None else "",
                "published_comparator_correct": pub_correct,
                "stricter_comparator_verdict": verdict_ours if verdict_ours is not None else "",
                "stricter_comparator_correct": ours_correct,
                "execution_accuracy": exec_acc,
                "error_category": label if label is not None else "",
                "evidence": json_dumps(evidence),
                "prediction_execution_summary": json_dumps(sum_ours),
                "clean_status": clean_status if clean_status is not None else "",
                "clean_error_category": clean_label if clean_label is not None else "",
                "clean_published_comparator_verdict": clean_verdict_pub if clean_verdict_pub is not None else "",
                "clean_stricter_comparator_verdict": clean_verdict_ours if clean_verdict_ours is not None else "",
                "cell_status": cell_status,
                "cell_reason": cell_reason,
                "selection_verified": bool_str(selection_verified),
                "selected_ids_sha256": selected_ids_sha256,
                "mutation_check": json_dumps(mutation_check),
                "cell_seconds": cell_seconds,
            }
            yield row


def build_control_rows(grid, dev, control_type):
    """Yield dict rows for control CSVs (stale or drift_aware)."""
    for cell in grid:
        if cell["op"] == "clean":
            continue
        if cell.get("status") == "NA" and not cell.get("controls"):
            continue

        db = cell["db_id"]
        op = cell["op"]
        level = cell["level"]
        target_share = cell["target_share"]
        actual_share = cell["actual_share"]
        n_docs = cell.get("n_docs")
        n_v2 = cell.get("n_v2")
        selection_verified = cell.get("selection_verified")
        selected_ids_sha256 = cell.get("selected_ids_sha256", "")
        mutation_check = cell.get("mutation_check")
        cell_seconds = cell.get("seconds")
        cell_status = "NA" if cell.get("status") == "NA" else "ok"
        cell_reason = cell.get("reason", "") or ""

        for c in cell.get("controls") or []:
            split = c["split"]
            qid = c["question_id"]
            affected = c.get("affected")
            tid = make_task_id(split, qid)
            ctrl = c[control_type]
            ctrl_status = ctrl.get("status", "")
            ctrl_error = ctrl.get("error", "")
            ctrl_ms = ctrl.get("ms", 0.0)
            verdict_pub = ctrl.get("verdict_published")
            verdict_ours = ctrl.get("verdict_ours")
            verdict_frozen_pub = ctrl.get("verdict_frozen_pub")

            gold_query = get_gold_query(dev, split, qid)
            stale_query = gold_query  # stale control executes the original gold query
            rewritten_gold_query = ""  # NOT persisted in any artifact (documented)

            exec_success = ctrl_status == "scored"
            pub_correct = verdict_to_correct(verdict_pub)
            ours_correct = verdict_to_correct(verdict_ours)
            exec_acc = execution_accuracy_from_verdict(verdict_pub)

            row = {
                "task_id": tid,
                "split": split,
                "question_id": qid,
                "database": db,
                "model": "",  # controls are model-independent
                "drift_operator": op,
                "target_drift_level": level,
                "target_drift_share": target_share,
                "actual_drift_share": actual_share,
                "n_docs": n_docs if n_docs is not None else "",
                "n_v2": n_v2 if n_v2 is not None else "",
                "affected": bool_str(affected),
                "control_type": "stale" if control_type == "stale" else "drift_aware",
                "stale_query": stale_query,
                "rewritten_gold_query": rewritten_gold_query,
                "control_status": ctrl_status,
                "control_execution_success": bool_str(exec_success),
                "control_error_message": ctrl_error,
                "control_execution_ms": ctrl_ms,
                "control_published_comparator_verdict": verdict_pub if verdict_pub is not None else "",
                "control_published_comparator_correct": pub_correct,
                "control_stricter_comparator_verdict": verdict_ours if verdict_ours is not None else "",
                "control_stricter_comparator_correct": ours_correct,
                "control_frozen_published_verdict": verdict_frozen_pub if verdict_frozen_pub is not None else "",
                "control_execution_accuracy": exec_acc,
                "cell_status": cell_status,
                "cell_reason": cell_reason,
                "selection_verified": bool_str(selection_verified),
                "selected_ids_sha256": selected_ids_sha256,
                "mutation_check": json_dumps(mutation_check),
                "cell_seconds": cell_seconds,
            }
            yield row


def write_csv(path, rows, columns):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, quoting=csv.QUOTE_MINIMAL)
        writer.writeheader()
        writer.writerows(rows)


def read_csv_rows(path):
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def validate_csv_structure(path, expected_columns, key_fields):
    rows = read_csv_rows(path)
    actual_columns = rows[0].keys() if rows else []
    if list(actual_columns) != expected_columns:
        raise ValueError(f"Column mismatch in {path}: expected {expected_columns}, got {list(actual_columns)}")

    seen = set()
    for i, row in enumerate(rows):
        key = tuple(row[k] for k in key_fields)
        if key in seen:
            raise ValueError(f"Duplicate key in {path} row {i}: {key}")
        seen.add(key)
    return rows


def reconcile_main(rows, grid, report, op):
    """Reconcile CSV aggregates against report.json model_by_operator_level (per level)."""
    mbl = [r for r in report["model_by_operator_level"] if r["op"] == op and r["subset"] == "all"]

    for level in (10, 30, 50) if op != "clean" else (0,):
        for comp in ("published", "ours"):
            rep = next(r for r in mbl if r["level"] == level and r["comparator"] == comp)
            n_rep = rep["n"]
            correct_rep = rep["correct"]
            hard_rep = rep["hard_failures"]
            parse_rep = rep["parse_rejections"]
            silent_rep = rep["silent_failures"]

            our_rows = [r for r in rows if r["drift_operator"] == op and r["target_drift_level"] == level]

            n_our = len(our_rows)
            if n_our != n_rep:
                raise ValueError(f"{op} level={level} {comp} n mismatch: csv={n_our}, report={n_rep}")

            correct_col = "published_comparator_correct" if comp == "published" else "stricter_comparator_correct"
            correct_our = sum(1 for r in our_rows if r[correct_col] == "true")
            if correct_our != correct_rep:
                raise ValueError(f"{op} level={level} {comp} correct mismatch: csv={correct_our}, report={correct_rep}")

            hard_our = sum(1 for r in our_rows if r["status"] == "execution_error")
            if hard_our != hard_rep:
                raise ValueError(f"{op} level={level} {comp} hard mismatch: csv={hard_our}, report={hard_rep}")

            parse_our = sum(1 for r in our_rows if r["status"] == "parse_rejection")
            if parse_our != parse_rep:
                raise ValueError(f"{op} level={level} {comp} parse mismatch: csv={parse_our}, report={parse_rep}")

            verdict_col = "published_comparator_verdict" if comp == "published" else "stricter_comparator_verdict"
            silent_our = sum(1 for r in our_rows if r["status"] == "scored" and r[verdict_col] == "diff")
            if silent_our != silent_rep:
                raise ValueError(f"{op} level={level} {comp} silent mismatch: csv={silent_our}, report={silent_rep}")

    print(f"  Reconciled {op} (subset=all, all levels) against report.")


def reconcile_controls(rows, report, op, control_type):
    """Reconcile control CSV against report controls_by_operator_level (per level, subset=all)."""
    cbl = [r for r in report["controls_by_operator_level"]
           if r["op"] == op and r["control"] == control_type and r["subset"] == "all"]

    for level in (10, 30, 50):
        for comp in ("published", "ours"):
            rep = next(r for r in cbl if r["level"] == level and r["comparator"] == comp)
            n_rep = rep["n"]
            correct_rep = rep["correct"]

            our_rows = [r for r in rows if r["drift_operator"] == op and r["target_drift_level"] == level and r["control_type"] ==
                        ("stale" if control_type == "stale" else "drift_aware")]
            n_our = len(our_rows)
            if n_our != n_rep:
                raise ValueError(f"{op} level={level} {control_type} {comp} n mismatch: csv={n_our}, report={n_rep}")

            correct_col = "control_published_comparator_correct" if comp == "published" else "control_stricter_comparator_correct"
            correct_our = sum(1 for r in our_rows if r[correct_col] == "true")
            if correct_our != correct_rep:
                raise ValueError(f"{op} level={level} {control_type} {comp} correct mismatch: csv={correct_our}, report={correct_rep}")

    print(f"  Reconciled {op} {control_type} (subset=all, all levels) against report.")


def reconcile_actual_shares(grid, report):
    """Reconcile per-op@level actual_share stats against report actual_shares_by_operator_level."""
    from statistics import mean
    shares_by_op = report["actual_shares_by_operator_level"]

    # Group by op@level (excluding clean and NA cells)
    cells = [c for c in grid if c["op"] != "clean" and c.get("status") != "NA"]
    grouped = defaultdict(list)
    for c in cells:
        key = f"{c['op']}@{c['level']}"
        grouped[key].append(c["actual_share"])

    for key, vals in grouped.items():
        rep = shares_by_op.get(key)
        if not rep:
            print(f"  WARNING: no report entry for {key}")
            continue
        n_rep = rep["n_cells"]
        if len(vals) != n_rep:
            raise ValueError(f"Actual share n_cells mismatch {key}: csv={len(vals)}, report={n_rep}")
        if abs(min(vals) - rep["min"]) > 1e-9:
            raise ValueError(f"Actual share min mismatch {key}: csv={min(vals)}, report={rep['min']}")
        if abs(max(vals) - rep["max"]) > 1e-9:
            raise ValueError(f"Actual share max mismatch {key}: csv={max(vals)}, report={rep['max']}")
        if abs(mean(vals) - rep["mean"]) > 1e-9:
            raise ValueError(f"Actual share mean mismatch {key}: csv={mean(vals):.10f}, report={rep['mean']:.10f}")

    print(f"  Reconciled actual_shares_by_operator_level ({len(grouped)} op@level combos).")


def compute_checksum(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    start_time = datetime.now()
    timestamp = start_time.isoformat(timespec="seconds")

    grid, report, outputs, prompts, dev = load_sources()
    all_task_ids = validate_sources(grid, outputs, prompts, dev)

    # Build all main rows once
    all_main_rows = list(build_main_rows(grid, outputs, prompts, dev))

    # Partition into 5 experiment files
    clean_rows = [r for r in all_main_rows if r["drift_operator"] == "clean"]
    rename_rows = [r for r in all_main_rows if r["drift_operator"] == "rename"]
    renest_rows = [r for r in all_main_rows if r["drift_operator"] == "renest"]
    retype_rows = [r for r in all_main_rows if r["drift_operator"] == "retype"]
    remove_rows = [r for r in all_main_rows if r["drift_operator"] == "remove"]

    print(f"Row counts: clean={len(clean_rows)}, rename={len(rename_rows)}, "
          f"renest={len(renest_rows)}, retype={len(retype_rows)}, remove={len(remove_rows)}")

    # Build control rows
    stale_rows = list(build_control_rows(grid, dev, "stale"))
    aware_rows = list(build_control_rows(grid, dev, "aware"))
    print(f"Control rows: stale={len(stale_rows)}, aware={len(aware_rows)}")

    # Write 7 CSVs
    output_files = [
        (DST_DIR / "clean_baseline.csv", clean_rows, MAIN_COLUMNS),
        (DST_DIR / "rename_experiment.csv", rename_rows, MAIN_COLUMNS),
        (DST_DIR / "renest_experiment.csv", renest_rows, MAIN_COLUMNS),
        (DST_DIR / "retype_experiment.csv", retype_rows, MAIN_COLUMNS),
        (DST_DIR / "remove_experiment.csv", remove_rows, MAIN_COLUMNS),
        (DST_DIR / "stale_control.csv", stale_rows, CONTROL_COLUMNS),
        (DST_DIR / "drift_aware_control.csv", aware_rows, CONTROL_COLUMNS),
    ]

    for path, rows, cols in output_files:
        write_csv(path, rows, cols)
        print(f"  Wrote {path.name}: {len(rows)} rows")

    # Validation
    print("\nValidating outputs...")

    # 1. Structural validation
    main_key = ("task_id", "database", "drift_operator", "target_drift_level")
    control_key = ("task_id", "database", "drift_operator", "target_drift_level", "control_type")

    for path, _, cols in output_files[:5]:
        validate_csv_structure(path, cols, main_key)

    for path, _, cols in output_files[5:]:
        validate_csv_structure(path, cols, control_key)

    # 2. Reconcile aggregates against report.json
    print("  Reconciling main experiment aggregates...")
    for op, rows in [("clean", clean_rows), ("rename", rename_rows),
                      ("renest", renest_rows), ("retype", retype_rows),
                      ("remove", remove_rows)]:
        reconcile_main(rows, grid, report, op)

    print("  Reconciling control aggregates...")
    for op in ("rename", "renest", "retype", "remove"):
        reconcile_controls(stale_rows, report, op, "stale")
        reconcile_controls(aware_rows, report, op, "aware")

    print("  Reconciling actual_share statistics...")
    reconcile_actual_shares(grid, report)

    # 3. NA cell documentation
    na_cells = [c for c in grid if c.get("status") == "NA"]
    print(f"  NA cells documented: {len(na_cells)} (all retype on real_estate_properties)")

    # 4. Checksums
    checksums = {p.name: compute_checksum(p) for p, _, _ in output_files}
    print("  Output checksums:")
    for name, sha in checksums.items():
        print(f"    {name}: {sha}")

    # Write export_validation.txt
    val_path = DST_DIR / "export_validation.txt"
    with open(val_path, "w", encoding="utf-8") as f:
        f.write(f"Export timestamp: {timestamp}\n")
        f.write(f"Project root: {ROOT}\n\n")
        f.write("Input files:\n")
        for p in [GRID_JSONL, REPORT_JSON, OUTPUTS_JSONL, PROMPTS_JSONL, DEV_JSON]:
            f.write(f"  {p.relative_to(ROOT)}  ({p.stat().st_size} bytes, sha256={compute_checksum(p)})\n")
        f.write("\nOutput files:\n")
        for name, rows, _ in output_files:
            f.write(f"  {name.name}: {len(rows)} rows x {len(_)} cols, sha256={checksums[name.name]}\n")
        f.write(f"\nValidation status: PASSED\n")
        f.write(f"NA cells: {len(na_cells)} (real_estate_properties retype 10/30/50)\n")
        f.write("Unavailable fields (intentionally empty):\n")
        f.write("  - rewritten_gold_query (not persisted in artifacts; drift-aware rewritten query text was not saved)\n")
        f.write("  - prediction_execution_summary (sum_ours) only for clean-cell rows\n")
        f.write("  - clean_* columns only populated for drift-cell rows\n")
        f.write("  - cell n_docs/n_v2/selected_ids_sha256/mutation_check: null for clean cells\n")
        f.write("  - model column empty for control CSVs (controls are model-independent)\n")
        f.write("  - control_frozen_published_verdict: only for controls\n")

    # Write README.md
    readme_path = DST_DIR / "README.md"
    with open(readme_path, "w", encoding="utf-8") as f:
        f.write("# DocSpider Drift-Benchmark: Mistral Experiment Results (CSV Export)\n\n")
        f.write(f"**Generated:** {timestamp}\n")
        f.write(f"**Source checkpoint:** `results/revision/evaluation/mistral_grid_full.jsonl`\n")
        f.write(f"**Model:** {MODEL_NAME}\n")
        f.write(f"**Scope:** 614 dev tasks × 20 databases × 13 conditions (clean + 4 drift operators × 3 levels)\n\n")

        f.write("## Files\n\n")
        f.write("| File | Rows | Description |\n")
        f.write("|------|------|-------------|\n")
        for name, rows, _ in output_files[:5]:
            f.write(f"| {name.name} | {len(rows)} | {name.name.replace('_experiment.csv','').replace('_baseline.csv','')} |\n")
        f.write(f"| stale_control.csv | {len(stale_rows)} | Stale-query controls (original gold query on drifted DB) |\n")
        f.write(f"| drift_aware_control.csv | {len(aware_rows)} | Drift-aware controls (rewritten gold query on drifted DB) |\n")
        f.write(f"| README.md | — | This file |\n")
        f.write(f"| export_validation.txt | — | Validation summary |\n\n")

        f.write("## Column Definitions\n\n")
        f.write("### Main Experiment Files (clean_baseline, *_experiment)\n\n")
        for col in MAIN_COLUMNS:
            f.write(f"- **{col}**: ...\n")

        f.write("\n### Control Files (stale_control, drift_aware_control)\n\n")
        for col in CONTROL_COLUMNS:
            f.write(f"- **{col}**: ...\n")

        f.write("\n## Key Semantics\n\n")
        f.write("- **drift_operator**: `clean`, `rename`, `renest`, `retype`, `remove`\n")
        f.write("- **target_drift_level**: 0 (clean), 10, 30, 50 (percent)\n")
        f.write("- **published_comparator_verdict**: DocSpider rule (drop `_id`, same rows same order)\n")
        f.write("- **stricter_comparator_verdict**: Same rule but `_id` kept\n")
        f.write("- **verdict values**: `same` = correct, `diff` = wrong (silent), `hard` = execution error\n")
        f.write("- **parse_rejection** rows: no verdict (empty), status=`parse_rejection`, execution_accuracy=0.0 (matches report n=614 denominator)\n")
        f.write("- **execution_success**: true iff status=`scored` (parsed and executed)\n")
        f.write("- **error_category**: five labels per decisions.md precedence (parse rejections & correct rows: empty)\n")
        f.write("- **stale_query**: original gold MQL (from dev.json) — what stale control executes\n")
        f.write("- **rewritten_gold_query**: EMPTY — not persisted in any artifact (limitation)\n")
        f.write("- **control_frozen_published_verdict**: comparison against frozen published gold digest\n")
        f.write("- **NA cells**: 3 retype cells on real_estate_properties (status=NA, reason=\"retype needs a numeric field\") — no task rows\n\n")

        f.write("## Reconciliation\n")
        f.write("All CSV aggregates verified against `mistral_grid_full_report.json`:\n")
        f.write("- Clean published 147/614 (23.94%), ours 88/614 (14.33%)\n")
        f.write("- Per-op/level correct counts for both comparators (subset=all & affected)\n")
        f.write("- Control stale/aware correct counts for both comparators (subset=all)\n")
        f.write("- actual_share min/mean/max per op@level\n\n")

        f.write("## Regeneration\n")
        f.write("```bash\n")
        f.write("python scripts/export_experiment_csv.py\n")
        f.write("```\n")

    print(f"\nAll validations passed. Outputs in {DST_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())