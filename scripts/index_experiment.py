"""Is a lookup timeout a property of the data, or fixable with an index?

The migrated databases carry only the `_id` index, because SQLite had no others to
carry. A $lookup is therefore a nested scan, and a question can exceed the cap for
reasons that have nothing to do with a prediction.

The test copies the database to `<db>__idx` (the pristine copy is never touched),
creates an index on each join field there, and re-runs the same pipeline with the
same cap. If it finishes and matches the pristine answer, the timeout is an
indexing problem and the question belongs in the benchmark; if it still fails, the
question is out on data grounds.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter

from pymongo import MongoClient

sys.path.insert(0, "scripts")
from results import deejson, run_pipeline, summarise  # noqa: E402

URI = "mongodb://127.0.0.1:27017"


def joins(pipeline):
    out = []

    def walk(v):
        if isinstance(v, dict):
            if "$lookup" in v and isinstance(v["$lookup"], dict):
                lk = v["$lookup"]
                if isinstance(lk.get("from"), str):
                    for k in ("localField", "foreignField"):
                        if isinstance(lk.get(k), str):
                            out.append((lk["from"], lk[k]))
                walk(lk.get("pipeline"))
            else:
                for x in v.values():
                    walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    walk(pipeline)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default="results/task2-rewrite/tasks.json")
    ap.add_argument("--pipelines", default="out/gold_pipelines.json")
    ap.add_argument("--gold", default="out/gold_answers.json")
    ap.add_argument("--out", default="results/task3-index")
    ap.add_argument("--timeout-ms", type=int, default=5000)
    ap.add_argument("--budget", type=float, default=90.0)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    pipes = {(p["split"], p["question_id"]): p for p in json.load(open(args.pipelines))}
    gold = {(g["split"], g["question_id"]): g for g in json.load(open(args.gold))}
    tasks = [t for r in json.load(open(args.tasks)) for t in r["tasks"]]
    hard = [t for t in tasks if t["aware"]["ours"] == "hard" or t["stale"]["ours"] == "hard"]
    by_db = {}
    for t in hard:
        by_db.setdefault(t["db_id"], []).append(t)
    print(f"{len(hard)} tasks failed hard on {len(by_db)} databases: {sorted(by_db)}", flush=True)

    out_path = os.path.join(args.out, "index_experiment.jsonl")
    done = set()
    try:
        for line in open(out_path):
            if line.strip():
                d = json.loads(line)
                done.add((d["db_id"], d["question_id"]))
    except FileNotFoundError:
        pass
    fh = open(out_path, "a")
    client = MongoClient(URI, serverSelectionTimeoutMS=8000)
    t0 = time.time()
    for db in sorted(by_db):
        items = [t for t in by_db[db] if (db, t["question_id"]) not in done]
        if not items:
            continue
        if time.time() - t0 > args.budget:
            print("  budget hit", flush=True)
            break
        idx_db = db + "__idx"
        client.drop_database(idx_db)
        for c in [x for x in client[db].list_collection_names() if not x.startswith("__drift")]:
            client[db][c].aggregate([{"$match": {}}, {"$out": {"db": idx_db, "coll": c}}])
        made = []
        for t in items:
            rec = pipes[(t["split"], t["question_id"])]
            for coll, field in joins(rec["pipeline"]):
                if (coll, field) in made:
                    continue
                try:
                    client[idx_db][coll].create_index(field)
                    made.append((coll, field))
                except Exception:  # noqa: BLE001
                    pass
        for t in items:
            rec = pipes[(t["split"], t["question_id"])]
            rows, err = run_pipeline(client[idx_db][rec["coll"]], deejson(rec["pipeline"]),
                                     timeout_ms=args.timeout_ms)
            g = gold.get((t["split"], t["question_id"]))
            ok = None
            if not err and g and not g["error"]:
                s = summarise(rows, keep_id=True)
                ok = s["ordered"] == g["ours"]["ordered"] or s["unordered"] == g["ours"]["unordered"]
            fh.write(json.dumps({"db_id": db, "question_id": t["question_id"],
                                 "error": err[:120] if err else None, "matches_gold": ok,
                                 "indexes": [f"{c}.{f}" for c, f in made]}) + "\n")
            fh.flush()
            done.add((db, t["question_id"]))
        client.drop_database(idx_db)
    fh.close()
    rows = [json.loads(l) for l in open(out_path) if l.strip()]
    json.dump(rows, open(os.path.join(args.out, "index_experiment.json"), "w"), indent=1)
    print(f"{len(rows)} re-run: "
          f"{dict(Counter('still fails' if r['error'] else ('matches gold' if r['matches_gold'] else 'runs, differs') for r in rows))}")


if __name__ == "__main__":
    main()
