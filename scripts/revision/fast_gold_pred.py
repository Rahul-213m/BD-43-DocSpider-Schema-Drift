"""Fast gold-as-prediction subset on real DocSpider databases.

Uses only the parser+sandbox path, a temporary drift copy (never writes out/ or
results/task*), and reports clean correctness + timing before any full sweep.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid

from pymongo import MongoClient

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from parser import parse_query, to_operation  # noqa: E402
from runner import EvalRunner, ref_from_frozen_answer, ref_from_rows  # noqa: E402
from sandbox import execute_operation  # noqa: E402
from build_drift import build_one  # noqa: E402

URI = os.environ.get("REVISION_MONGO_URI", "mongodb://127.0.0.1:27017")
DATASET = "/home/rahul/Documents/curr_sem/BIGDATAANALYTICS/case_study/project/docspider-main/docspider_ground_truth_dataset"


def run(out_dir: str, db_name: str = "museum_visit", limit: int = 7, uri: str = URI) -> dict:
    t0 = time.time()
    client = MongoClient(uri, serverSelectionTimeoutMS=8000)
    frozen = {(r["split"], r["question_id"]): r
              for r in json.load(open(os.path.join(ROOT, "results/revision/frozen/frozen_tasks.json")))["records"]
              if r["db_id"] == db_name}
    answers = {(r["split"], r["question_id"]): r
               for r in json.load(open(os.path.join(ROOT, "results/revision/frozen/gold_answers_frozen.json")))}
    pipes = {(r["split"], r["question_id"]): r
             for r in json.load(open(os.path.join(ROOT, "out/gold_pipelines.json")))}
    queries = {}
    for split in ("dev", "train"):
        for q in json.load(open(os.path.join(DATASET, split + ".json"))):
            queries[(split, q["question_id"])] = q["query"]
    plan = next(p for p in json.load(open(os.path.join(ROOT, "out/drift_plan.json")))["plans"]
                if p["db_id"] == db_name)
    tag = uuid.uuid4().hex[:8]
    tmp_plan = dict(plan)
    tmp_plan["drift_db"] = f"rev_goldpred_{tag}__drift"
    drift_db = tmp_plan["drift_db"]
    runner = EvalRunner(client, timeout_ms=10000, max_rows=50000)
    records = []
    t_build0 = time.time()
    try:
        build_one(client, tmp_plan, json.load(open(os.path.join(ROOT, "out/drift_plan.json")))["seed"])
        build_s = time.time() - t_build0
        for key in sorted(frozen):
            if len(records) >= limit:
                break
            f = frozen[key]
            gp = pipes.get(key)
            gold_pipeline = gp["pipeline"] if gp else None
            if gold_pipeline is None:
                records.append({"split": key[0], "question_id": key[1],
                                "status": "skipped_no_pipeline"})
                continue
            gold_op = {"ok": True, "coll": gp["coll"], "method": gp["method"],
                       "pipeline": gold_pipeline}
            clean_ref = ref_from_frozen_answer(answers[key])
            drift_rows = execute_operation(client, drift_db, gold_op, timeout_ms=10000)["rows"]
            drift_gold_ref = ref_from_rows(drift_rows)
            t_task = time.time()
            r = runner.run_prediction(queries[key], task_id=f"{db_name}:{key[0]}:{key[1]}",
                                      clean_db=db_name, drift_db=drift_db,
                                      coll=gp["coll"], plan=plan, clean_ref=clean_ref,
                                      drift_ref=clean_ref, drift_gold_ref=drift_gold_ref)
            r.update({"db_id": db_name, "split": key[0], "question_id": key[1],
                      "coll": gp["coll"], "clean_gold_n": clean_ref["ours"]["n"],
                      "drift_gold_query_n": drift_gold_ref["ours"]["n"],
                      "task_seconds": round(time.time() - t_task, 3)})
            records.append(r)
        scored = [r for r in records if r.get("status") == "scored"]
        clean_ok = [r for r in scored if r.get("clean_verdict") == "same"]
        report = {
            "db": db_name,
            "tasks": len(scored),
            "limit": limit,
            "timing_seconds": {"total": round(time.time() - t0, 2),
                               "drift_build": round(build_s, 2),
                               "per_task_mean": round(sum(r["task_seconds"] for r in scored) / len(scored), 3) if scored else None},
            "clean_correct": len(clean_ok),
            "clean_accuracy": (len(clean_ok) / len(scored)) if scored else None,
            "gold_as_prediction_100_clean": len(clean_ok) == len(scored) and len(scored) > 0,
            "records": records,
            "parse_rejections": runner.parse_rejections,
            "note": "clean reference = frozen pristine answer; drift_gold_query_verdict reports the separate gold-query-on-drifted reference",
        }
        os.makedirs(out_dir, exist_ok=True)
        json.dump(report, open(os.path.join(out_dir, "fast_gold_prediction.json"), "w"), indent=1)
        with open(os.path.join(out_dir, "fast_gold_prediction.md"), "w") as fh:
            fh.write("# Fast gold-as-prediction subset\n\n")
            fh.write(f"- Database: `{db_name}`, tasks: **{report['tasks']}**\n")
            fh.write(f"- Clean correct: **{report['clean_correct']}/{report['tasks']}** "
                     f"({100 * (report['clean_accuracy'] or 0):.1f}%)\n")
            fh.write(f"- Timing: total {report['timing_seconds']['total']} s "
                     f"(drift build {report['timing_seconds']['drift_build']} s, "
                     f"mean/task {report['timing_seconds']['per_task_mean']} s)\n")
            fh.write(f"- Parse rejections: {len(runner.parse_rejections)}\n")
            fh.write("- No full 4,601-task sweep was run.\n")
        return report
    finally:
        client.drop_database(drift_db)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results/revision/evaluation")
    ap.add_argument("--db", default="museum_visit")
    ap.add_argument("--limit", type=int, default=7)
    args = ap.parse_args()
    r = run(args.out, args.db, args.limit)
    print(json.dumps({k: r[k] for k in ("db", "tasks", "clean_correct", "clean_accuracy",
                                        "gold_as_prediction_100_clean", "timing_seconds")}, indent=1))


if __name__ == "__main__":
    main()
