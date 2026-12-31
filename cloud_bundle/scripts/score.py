from __future__ import annotations

import argparse
import json
from pathlib import Path

from pymongo import MongoClient

from common import REFERENCE_DIR, RESULTS_DIR, URI, read_json, read_jsonl, task_id, wait_for_mongo, write_json
from control_lib.build_drift import build_one
from driftlib.runner import EvalRunner
from driftlib.stats import bootstrap_ci

LABELS = [
    "wrong or old field path",
    "type mismatch",
    "missing-value handling",
    "execution error",
    "wrong even on clean data",
]


def load_predictions(path):
    p = Path(path)
    if p.suffix == ".jsonl":
        rows = list(read_jsonl(p))
    else:
        obj = read_json(p)
        rows = obj if isinstance(obj, list) else obj.get("predictions", [])
    out = {}
    duplicates = 0
    for row in rows:
        if "task_id" in row and row["task_id"]:
            tid = str(row["task_id"])
        elif "split" in row and "question_id" in row:
            tid = task_id(row["split"], row["question_id"])
        else:
            continue
        if tid in out:
            duplicates += 1
        pred = row.get("prediction", row.get("output", row.get("answer")))
        if pred is None:
            continue
        out[tid] = pred
    return out, duplicates


def summarize(rows):
    out = {}
    for name, subset in (("all", rows), ("stable_only", [r for r in rows if not r.get("unstable")])):
        scored = [r for r in subset if r["status"] == "scored"]
        labels = {lab: sum(1 for r in scored if r.get("label") == lab) for lab in LABELS}
        correct = sum(1 for r in scored if r.get("label") is None)
        n = len(subset)
        ci = bootstrap_ci([{"db_id": r["db_id"], "correct": 1 if r.get("label") is None and r["status"] == "scored" else 0}
                           for r in subset], replicates=10000, seed=20261229) if subset else None
        out[name] = {
            "n_tasks": n,
            "n_scored": len(scored),
            "n_parse_rejections": sum(1 for r in subset if r["status"] == "parse_rejection"),
            "correct": correct,
            "accuracy_pct": round(100 * correct / n, 2) if n else None,
            "labels": labels,
            "ci95": ci,
        }
    return out


def write_markdown(path, report):
    lines = ["# Model score", ""]
    lines.append(f"Model/prediction file: `{report['predictions']}`; tasks in file: **{report['n_predictions']}**; "
                 f"missing frozen tasks: **{report['missing_tasks']}**; unknown ids: **{report['unknown_task_ids']}**; "
                 f"duplicates: **{report['duplicate_predictions']}**.")
    lines.append("")
    lines.append("| Set | n | Scored | Parse rejections | Correct | Accuracy | 95% CI (cluster bootstrap) |")
    lines.append("|---|---:|---:|---:|---:|---:|---|")
    for name in ("all", "stable_only"):
        s = report["summary"][name]
        ci = s["ci95"]
        ci_s = f"{ci['ci_low']:.2%}–{ci['ci_high']:.2%}" if ci and ci.get("estimate") is not None else "NA"
        lines.append(f"| {name} | {s['n_tasks']} | {s['n_scored']} | {s['n_parse_rejections']} | {s['correct']} | {s['accuracy_pct']}% | {ci_s} |")
    lines.extend(["", "## Taxonomy labels (scored predictions; each row has at most one label)", "",
                  "| Set | " + " | ".join(LABELS) + " |", "|---|" + "---:|" * len(LABELS)])
    for name in ("all", "stable_only"):
        s = report["summary"][name]
        lines.append(f"| {name} | " + " | ".join(str(s["labels"][lab]) for lab in LABELS) + " |")
    lines.append("")
    lines.append("Parse rejections are not labelled and are counted separately; they are not correct.")
    lines.append("")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--predictions", required=True)
    ap.add_argument("--uri", default=URI)
    ap.add_argument("--plan", default=str(REFERENCE_DIR / "drift_plan.json"))
    ap.add_argument("--frozen", default=str(REFERENCE_DIR / "frozen/frozen_tasks.json"))
    ap.add_argument("--gold", default=str(REFERENCE_DIR / "frozen/gold_answers_frozen.json"))
    ap.add_argument("--out", default=str(RESULTS_DIR / "score_report.json"))
    ap.add_argument("--max-tasks", type=int, default=None)
    ap.add_argument("--keep-drift", action="store_true")
    args = ap.parse_args()

    plan = read_json(args.plan)
    seed = plan["seed"]
    plans = {p["db_id"]: p for p in plan["plans"]}
    records = {task_id(r["split"], r["question_id"]): r for r in read_json(args.frozen)["records"]}
    gold = {(r["split"], r["question_id"]): r for r in read_json(args.gold) if not r["error"]}
    preds, duplicates = load_predictions(args.predictions)
    unknown = sorted(set(preds) - set(records))
    todo = [(tid, rec) for tid, rec in records.items()
            if tid in preds and (rec["split"], rec["question_id"]) in gold]
    if args.max_tasks:
        todo = todo[: args.max_tasks]
    by_db = {}
    for tid, rec in todo:
        by_db.setdefault(rec["db_id"], []).append((tid, rec))

    client = MongoClient(args.uri, serverSelectionTimeoutMS=8000)
    wait_for_mongo(client)
    runner = EvalRunner(client, timeout_ms=10000, max_rows=50000)
    rows = []
    for i, db in enumerate(sorted(by_db)):
        p = plans[db]
        spec = build_one(client, p, seed)
        db_rows = []
        for tid, rec in sorted(by_db[db], key=lambda x: (x[1]["split"], x[1]["question_id"])):
            g = gold[(rec["split"], rec["question_id"])]
            ref = {"pub": g["pub"], "ours": g["ours"]}
            res = runner.run_prediction(
                preds[tid], task_id=tid, clean_db=db, drift_db=p["drift_db"], coll=rec["coll"],
                plan=p, clean_ref=ref, drift_ref=ref, drift_gold_ref=None,
            )
            res.update({"split": rec["split"], "question_id": rec["question_id"], "db_id": db,
                        "op": rec["op"], "field": rec["field"], "unstable": rec["unstable"]})
            db_rows.append(res)
        rows.extend(db_rows)
        if not args.keep_drift:
            client.drop_database(p["drift_db"])
        print(f"{i + 1}/{len(by_db)} {db} {len(db_rows)} tasks drift_share={spec.get('n_v2')}/{spec.get('n_docs')}", flush=True)

    report = {
        "predictions": str(args.predictions),
        "n_predictions": len(preds),
        "n_frozen_tasks": len(records),
        "missing_tasks": len(set(records) - set(preds)),
        "unknown_task_ids": len(unknown),
        "duplicate_predictions": duplicates,
        "summary": summarize(rows),
        "rows": rows,
    }
    write_json(args.out, report)
    write_markdown(str(args.out).replace(".json", ".md"), report)
    print(f"scored {len(rows)} tasks -> {args.out}")


if __name__ == "__main__":
    raise SystemExit(main())
