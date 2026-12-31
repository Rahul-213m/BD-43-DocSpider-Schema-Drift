from __future__ import annotations

import argparse
import time
from concurrent.futures import ThreadPoolExecutor

from pymongo import MongoClient

from common import REFERENCE_DIR, RESULTS_DIR, URI, read_json, wait_for_mongo, write_json
from control_lib.build_drift import build_one
from control_lib.affected import reads_field
from control_lib.results import deejson, run_pipeline, summarise
from control_lib.rewrite import Rewriter
from driftlib.rules import order_matters, verdict

SHAPING = ("$group", "$count", "$replaceRoot", "$replaceWith", "$facet", "$bucket", "$bucketAuto")


def shapes_output(pipeline):
    for st in pipeline:
        if not isinstance(st, dict) or not st:
            continue
        name, body = next(iter(st.items()))
        if name in SHAPING:
            return True
        if name == "$project" and isinstance(body, dict):
            vals = [v for k, v in body.items() if k != "_id"]
            if vals and all(isinstance(v, (int, bool)) and v in (1, True) for v in vals):
                return True
    return False


def execute_retry(coll, pipeline, timeout_ms, retry_ms):
    t0 = time.time()
    rows, err = run_pipeline(coll, pipeline, timeout_ms=timeout_ms)
    ms1 = round((time.time() - t0) * 1000)
    rec = {"ms1": ms1, "err1": None, "retried": False, "ms2": None}
    if err and "timeout" in err.lower():
        err = "ExecutionTimeout"
        rec["retried"] = True
        t0 = time.time()
        rows, err = run_pipeline(coll, pipeline, timeout_ms=retry_ms)
        rec["ms2"] = round((time.time() - t0) * 1000)
        if err and "timeout" in err.lower():
            err = "ExecutionTimeout"
    return rows, err, rec


def score_control(gold, rows, err, ordered):
    if err:
        return {"pub": "hard", "ours": "hard", "err": err[:120], "n": None}
    sp = summarise(rows, keep_id=False)
    so = summarise(rows, keep_id=True)
    return {"pub": verdict(gold["pub"], sp, ordered),
            "ours": verdict(gold["ours"], so, ordered),
            "n": so["n"]}


def run_task(client, db, p, rec, g, timeout_ms, retry_ms):
    rw = Rewriter(p, p["coll"])
    affected = reads_field(rec["pipeline"], rec["coll"], p["coll"], p["field"])
    shaped = shapes_output(rec["pipeline"])
    whole_doc = (not shaped) and rec["coll"] == p["coll"]
    lossy = p["op"] == "remove"
    ordered = order_matters(rec["pipeline"])
    task = {"question_id": rec["question_id"], "split": rec["split"], "db_id": db,
            "coll": rec["coll"], "op": p["op"], "field": p["field"],
            "affected": affected, "shaped": shaped, "whole_doc": whole_doc,
            "lossy": lossy, "n_gold": g["ours"]["n"]}
    rows_s, err_s, tm_s = execute_retry(client[p["drift_db"]][rec["coll"]],
                                        deejson(rec["pipeline"]), timeout_ms, retry_ms)
    task["stale"] = score_control(g, rows_s, err_s, ordered)
    task["stale_timing"] = tm_s
    if affected and not lossy:
        rpipe = deejson(rw.rewrite(rec["pipeline"], rec["coll"]))
    else:
        rpipe = deejson(rec["pipeline"])
    rows_a, err_a, tm_a = execute_retry(client[p["drift_db"]][rec["coll"]],
                                        rpipe, timeout_ms, retry_ms)
    task["aware"] = score_control(g, rows_a, err_a, ordered)
    task["aware_timing"] = tm_a
    task["eq_ok"] = (task["aware"]["ours"] == "same") if not lossy else None
    return task


def summarize(tasks, subset):
    if subset == "all":
        ts = tasks
    elif subset == "affected":
        ts = [t for t in tasks if t["affected"]]
    else:
        ts = [t for t in tasks if t["affected"] and t["stale"]["ours"] != "same"]
    out = {}
    for ctrl in ("stale", "aware"):
        for m in ("pub", "ours"):
            ok = sum(1 for t in ts if t[ctrl][m] == "same")
            hard = sum(1 for t in ts if t[ctrl][m] == "hard")
            out[f"{ctrl}_{m}"] = {"correct": ok, "hard": hard, "silent": len(ts) - ok - hard,
                                   "n": len(ts),
                                   "accuracy": round(100 * ok / len(ts), 2) if ts else None}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uri", default=URI)
    ap.add_argument("--plan", default=str(REFERENCE_DIR / "drift_plan.json"))
    ap.add_argument("--pipelines", default=str(REFERENCE_DIR / "gold_pipelines.json"))
    ap.add_argument("--gold", default=str(REFERENCE_DIR / "frozen/gold_answers_frozen.json"))
    ap.add_argument("--out", default=str(RESULTS_DIR / "controls_tasks.json"))
    ap.add_argument("--timeout-ms", type=int, default=60000)
    ap.add_argument("--retry-timeout-ms", type=int, default=120000)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--dbs", nargs="*")
    args = ap.parse_args()
    plan = read_json(args.plan)
    seed = plan["seed"]
    plans = {p["db_id"]: p for p in plan["plans"]}
    pipes = read_json(args.pipelines)
    gold = {(r["split"], r["question_id"]): r
            for r in read_json(args.gold) if not r["error"]}
    frozen = read_json(REFERENCE_DIR / "frozen/frozen_tasks.json")
    unstable = {(r["split"], r["question_id"]): bool(r["unstable"])
                for r in frozen["records"]}
    by_db = {}
    for p in pipes:
        by_db.setdefault(p["db_id"], []).append(p)
    client = MongoClient(args.uri, serverSelectionTimeoutMS=8000)
    wait_for_mongo(client)
    rows_out = []
    t0 = time.time()
    for i, db in enumerate(sorted(plans)):
        if args.dbs and db not in args.dbs:
            continue
        p = plans[db]
        t_db = time.time()
        spec = build_one(client, p, seed)
        tasks = []
        todo = [(rec, gold.get((rec["split"], rec["question_id"]))) for rec in by_db.get(db, [])]
        todo = [(rec, g) for rec, g in todo if g is not None]
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            futs = [ex.submit(run_task, client, db, p, rec, g,
                              args.timeout_ms, args.retry_timeout_ms) for rec, g in todo]
            for f in futs:
                tasks.append(f.result())
        tasks.sort(key=lambda t: (t["split"], t["question_id"]))
        for t in tasks:
            t["unstable"] = unstable.get((t["split"], t["question_id"]), False)
        rows_out.append({"db_id": db, "op": p["op"], "coll": p["coll"], "field": p["field"],
                         "ratio": p["ratio"], "n_docs": spec.get("n_docs"), "n_v2": spec.get("n_v2"),
                         "actual_share": round((spec.get("n_v2") or 0) / spec["n_docs"], 6) if spec.get("n_docs") else None,
                         "tasks": tasks, "seconds": round(time.time() - t_db, 1)})
        client.drop_database(p["drift_db"])
        print(f"{i + 1}/{len(plans)} {db} {p['op']} tasks {len(tasks)}", flush=True)
    flat = [t for r in rows_out for t in r["tasks"]]
    stable = [t for t in flat if not t.get("unstable", False)]
    summary = {
        "summary": {label: {s: summarize(ts, s) for s in ("all", "affected", "biting")}
                    for label, ts in (("all", flat), ("stable_only", stable))},
        "seconds": round(time.time() - t0, 1),
    }
    write_json(args.out, rows_out)
    write_json(str(args.out).replace(".json", "_summary.json"), summary)
    print(f"{len(rows_out)} scenarios, {len(flat)} tasks in {time.time() - t0:.1f}s")
    print(args.out)


if __name__ == "__main__":
    raise SystemExit(main())
