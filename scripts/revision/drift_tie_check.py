"""Check top-level $sort ties on the drifted copy for stale and aware pipelines."""
from __future__ import annotations
import json, sys, time
from pymongo import MongoClient
from bson import json_util
sys.path.insert(0, "scripts")
from build_drift import build_one
from rewrite import Rewriter
from affected import reads_field
from results import deejson, run_pipeline
from unstable_flags import top_sort_index, get_path

URI = "mongodb://127.0.0.1:27017"

def ties_on(coll, pipeline, timeout_ms=8000):
    si = top_sort_index(pipeline)
    if si is None:
        return None
    spec = pipeline[si]["$sort"]
    if not isinstance(spec, dict) or not spec:
        return True
    prefix = pipeline[: si + 1]
    rows, err = run_pipeline(coll, deejson(prefix), timeout_ms=timeout_ms)
    if err or rows is None:
        return True
    keys = []
    for r in rows:
        if not isinstance(r, dict):
            return True
        keys.append(tuple(json_util.dumps(get_path(r, k), sort_keys=True) for k in spec))
    return len(keys) != len(set(keys))

def main():
    client = MongoClient(URI, serverSelectionTimeoutMS=8000)
    plan = json.load(open("out/drift_plan.json")); seed = plan["seed"]
    plans = {p["db_id"]: p for p in plan["plans"]}
    pipes = json.load(open("out/gold_pipelines.json"))
    by_db = {}
    for p in pipes:
        by_db.setdefault(p["db_id"], []).append(p)
    out = {}
    t0 = time.time()
    for i, db in enumerate(sorted(plans)):
        p = plans[db]
        build_one(client, p, seed)
        rw = Rewriter(p, p["coll"])
        coll = client[p["drift_db"]][p["coll"]]
        for rec in by_db.get(db, []):
            key = f"{rec['split']}:{rec['question_id']}"
            val = {}
            t = ties_on(coll, rec["pipeline"])
            if t is not None:
                val["stale_tie"] = t
            affected = reads_field(rec["pipeline"], rec["coll"], p["coll"], p["field"])
            if affected and p["op"] != "remove":
                rp = deejson(rw.rewrite(rec["pipeline"], rec["coll"]))
                t2 = ties_on(coll, rp)
                if t2 is not None:
                    val["aware_tie"] = t2
            if val.get("stale_tie") or val.get("aware_tie"):
                out[key] = val
        client.drop_database(p["drift_db"])
        if (i + 1) % 20 == 0:
            print(f"{i+1}/{len(plans)} {time.time()-t0:.0f}s flagged={len(out)}", flush=True)
    json.dump({"checked_at": "single drift per db, seed " + seed,
               "tasks_with_tie_on_drift": out}, open("results/revision/frozen/drift_tie_flags.json", "w"), indent=1)
    print("tasks with tie on drift:", len(out), "elapsed", round(time.time() - t0))

if __name__ == "__main__":
    main()
