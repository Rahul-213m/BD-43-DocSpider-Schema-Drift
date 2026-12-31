"""Frozen control runner: single drift per database, all executable gold tasks.

Adds vs run_scenario.py:
  * gold source is the frozen gold answer file (60 s + one 120 s retry)
  * each stale/aware execution retries once after a timeout
  * per-query elapsed times are recorded on every task
  * tasks within a database run in a small thread pool
"""
from __future__ import annotations

import argparse, json, sys, time
from concurrent.futures import ThreadPoolExecutor
from pymongo import MongoClient

sys.path.insert(0, "scripts")
from affected import reads_field
from build_drift import build_one
from results import deejson, run_pipeline, summarise
from rewrite import Rewriter
from run_scenario import _verdict, order_matters, shapes_output

URI = "mongodb://127.0.0.1:27017"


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
    return {"pub": _verdict(gold["pub"], sp, ordered),
            "ours": _verdict(gold["ours"], so, ordered),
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default="out/drift_plan.json")
    ap.add_argument("--pipelines", default="out/gold_pipelines.json")
    ap.add_argument("--gold", default="results/revision/frozen/gold_answers_frozen.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout-ms", type=int, default=60000)
    ap.add_argument("--retry-timeout-ms", type=int, default=120000)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--dbs", nargs="*")
    args = ap.parse_args()
    plan = json.load(open(args.plan))
    seed = plan["seed"]
    plans = {p["db_id"]: p for p in plan["plans"]}
    pipes = json.load(open(args.pipelines))
    gold = {(r["split"], r["question_id"]): r
            for r in json.load(open(args.gold)) if not r["error"]}
    by_db = {}
    for p in pipes:
        by_db.setdefault(p["db_id"], []).append(p)
    client = MongoClient(URI, serverSelectionTimeoutMS=8000)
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
        summary = {
            "db_id": db, "op": p["op"], "coll": p["coll"], "field": p["field"],
            "ratio": p["ratio"], "n_docs": spec.get("n_docs"), "n_v2": spec.get("n_v2"),
            "actual_share": round((spec.get("n_v2") or 0) / spec["n_docs"], 6) if spec.get("n_docs") else None,
            "tasks": tasks, "seconds": round(time.time() - t_db, 1),
        }
        client.drop_database(p["drift_db"])
        rows_out.append(summary)
        print(f"  {i+1}/{len(plans)} {db:26s} {p['op']:7s} tasks {len(tasks):3d} "
              f"{time.time()-t0:.0f}s", flush=True)
    json.dump(rows_out, open(args.out, "w"), indent=1)
    print(f"\n{len(rows_out)} scenarios, {sum(len(r['tasks']) for r in rows_out)} tasks, "
          f"{time.time()-t0:.0f}s")

if __name__ == "__main__":
    main()
