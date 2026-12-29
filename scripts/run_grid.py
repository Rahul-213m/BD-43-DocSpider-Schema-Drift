"""Accuracy against drift level, for every operator on every database.

Scenarios are (database, operator, level). Level 0 is the pristine database, where
both controls are the gold query itself and accuracy is 1 by construction - it is
recorded as the reference row, not executed again. Levels 10, 30 and 50 drift that
share of the collection's documents, nested because the selection is
`HMAC(seed, db, coll, _id) < level/100` on the same hash.

Every scenario writes one line to grid.jsonl and is resumable. The actual drifted
share is recorded next to the target, because a collection with four documents
cannot hit 10% exactly: the hash picks documents, it does not round.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter

from pymongo import MongoClient

sys.path.insert(0, "scripts")
from build_drift import update_pipeline  # noqa: E402
import hashlib
import hmac
from results import deejson, run_pipeline, summarise  # noqa: E402
from rewrite import Rewriter  # noqa: E402

URI = "mongodb://127.0.0.1:27017"
ORDERING = ("$sort", "$limit", "$skip")


def order_matters(pipeline):
    return any(isinstance(s, dict) and any(k in ORDERING for k in s) for s in pipeline)


def verdict(gold, pred, ordered):
    if pred is None:
        return "hard"
    if gold["n"] != pred["n"]:
        return "diff"
    if gold["ordered"] == pred["ordered"]:
        return "same"
    if not ordered and gold["unordered"] == pred["unordered"]:
        return "same"
    return "diff"


def h(seed, *parts):
    return hmac.new(seed.encode(), "|".join(map(str, parts)).encode(), hashlib.sha256).digest()


def build_selective(client, sc, seed, needed):
    """Copy only the collections the questions read, then apply the drift.

    The whole-database copy is what makes the big databases unaffordable: flight_4
    takes about 80 s per scenario and the grid asks for twelve scenarios per
    database. Copying the drift collection plus the collections the questions
    actually reference keeps the answers identical (nothing else is read) at a
    fraction of the cost.
    """
    db, drift_db = sc["db_id"], sc["drift_db"]
    client.drop_database(drift_db)
    src = client[db]
    for c in needed:
        src[c].aggregate([{"$match": {}}, {"$out": {"db": drift_db, "coll": c}}])
    target = client[drift_db][sc["coll"]]
    sel, scored = [], []
    for doc in target.find({sc["field"]: {"$exists": True}}, {"_id": 1}).batch_size(20000):
        u = int.from_bytes(h(seed, "doc", db, sc["coll"], str(doc["_id"])), "big") / 2**256
        scored.append((u, doc["_id"]))
        if u < sc["ratio"]:
            sel.append(doc["_id"])
    if not sel and scored:
        sel.append(min(scored)[1])
    meta = client[drift_db]["__drift_meta"]
    pipe = update_pipeline(sc)
    for i in range(0, len(sel), 5000):
        chunk = sel[i:i + 5000]
        target.update_many({"_id": {"$in": chunk}}, pipe)
        meta.insert_many([{"_id": x, "v": "v2"} for x in chunk], ordered=False)
    client[drift_db]["__drift_spec"].insert_one(
        {"_id": "spec", **{k: v for k, v in sc.items() if k != "pipeline"}})
    return {"n_docs": len(scored), "n_v2": len(sel)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default="results/task4-grid/plan_grid.json")
    ap.add_argument("--pipelines", default="out/gold_pipelines.json")
    ap.add_argument("--gold", default="out/gold_answers.json")
    ap.add_argument("--out", default="results/task4-grid/grid.jsonl")
    ap.add_argument("--budget", type=float, default=95.0)
    ap.add_argument("--timeout-ms", type=int, default=5000)
    ap.add_argument("--levels", default="10,30,50")
    ap.add_argument("--max-gold-ms", type=int, default=2000)
    args = ap.parse_args()

    plan_doc = json.load(open(args.plan))
    seed = plan_doc["seed"]
    levels = [int(x) for x in args.levels.split(",")]
    pipes = json.load(open(args.pipelines))
    gold = {(g["split"], g["question_id"]): g for g in json.load(open(args.gold))}
    by_db = {}
    for p in pipes:
        by_db.setdefault(p["db_id"], []).append(p)
    client = MongoClient(URI, serverSelectionTimeoutMS=8000)

    done = set()
    try:
        for line in open(args.out):
            if line.strip():
                d = json.loads(line)
                done.add((d["db_id"], d["op"], d["level"]))
    except FileNotFoundError:
        pass
    # cheap databases first: a handful of big ones take tens of seconds per scenario
    # and would otherwise block every small one behind them in the queue
    size = {}
    try:
        for r in json.load(open("out/migration_report.json")):
            size[r["db_id"]] = r["rows"]
    except FileNotFoundError:
        pass
    order = sorted(plan_doc["plans"], key=lambda p: (size.get(p["db_id"], 0), p["db_id"]))
    todo = [(p, op, lv) for p in order for op in plan_doc["ops"] for lv in levels
            if (p["db_id"], op, lv) not in done]
    print(f"{len(done)} scenarios done, {len(todo)} to run", flush=True)

    fh = open(args.out, "a")
    t0 = time.time()
    for i, (p, op, level) in enumerate(todo):
        if time.time() - t0 > args.budget:
            print(f"  budget hit at {i}", flush=True)
            break
        if op == "retype" and "from_type" not in p:
            fh.write(json.dumps({"db_id": p["db_id"], "op": op, "level": level,
                                 "coll": p["coll"], "field": p["field"],
                                 "field_type": p["field_type"], "tasks": [],
                                 "not_applicable": "retype needs a numeric field"}) + "\n")
            fh.flush()
            continue
        sc = dict(p, op=op, ratio=level / 100.0, drift_db=p["db_id"] + "__drift")
        t_db = time.time()
        needed = {sc["coll"]}
        for rec in by_db.get(p["db_id"], []):
            needed.add(rec["coll"])
            needed |= set(rec.get("reads") or [])
        needed &= set(client[p["db_id"]].list_collection_names())
        spec = build_selective(client, sc, seed, needed)
        rw = Rewriter(sc, sc["coll"])
        tasks, skipped_slow = [], 0
        for rec in by_db.get(p["db_id"], []):
            g = gold.get((rec["split"], rec["question_id"]))
            if not g or g["error"]:
                continue
            if (g.get("ms") or 0) > args.max_gold_ms:
                # a question whose pristine answer takes seconds cannot be re-run
                # twelve times; it is excluded here and counted, not silently lost
                skipped_slow += 1
                continue
            ordered = order_matters(rec["pipeline"])
            rows_s, err_s = run_pipeline(client[sc["drift_db"]][rec["coll"]],
                                         deejson(rec["pipeline"]), timeout_ms=args.timeout_ms)
            rpipe = (deejson(rw.rewrite(rec["pipeline"], rec["coll"]))
                     if op != "remove" else deejson(rec["pipeline"]))
            rows_a, err_a = run_pipeline(client[sc["drift_db"]][rec["coll"]],
                                         rpipe, timeout_ms=args.timeout_ms)
            tasks.append({
                "question_id": rec["question_id"], "split": rec["split"],
                "stale_pub": "hard" if err_s else verdict(g["pub"], summarise(rows_s, False), ordered),
                "stale_ours": "hard" if err_s else verdict(g["ours"], summarise(rows_s, True), ordered),
                "aware_pub": "hard" if err_a else verdict(g["pub"], summarise(rows_a, False), ordered),
                "aware_ours": "hard" if err_a else verdict(g["ours"], summarise(rows_a, True), ordered),
            })
        client.drop_database(sc["drift_db"])
        n_docs, n_v2 = spec.get("n_docs") or 0, spec.get("n_v2") or 0
        fh.write(json.dumps({
            "db_id": p["db_id"], "op": op, "level": level, "coll": p["coll"],
            "field": p["field"], "field_type": p["field_type"],
            "target_share": level / 100.0, "n_docs": n_docs, "n_v2": n_v2,
            "actual_share": (n_v2 / n_docs) if n_docs else None,
            "tasks": tasks, "skipped_slow": skipped_slow,
            "seconds": round(time.time() - t_db, 2),
        }) + "\n")
        fh.flush()
        if (i + 1) % 25 == 0:
            print(f"  {i+1}/{len(todo)} {time.time()-t0:.0f}s", flush=True)
    fh.close()
    rows = [json.loads(l) for l in open(args.out) if l.strip()]
    print(f"\n{len(rows)} scenarios in the grid so far; {len({r['db_id'] for r in rows})} databases, "
          f"ops {dict(Counter(r['op'] for r in rows))}")


if __name__ == "__main__":
    main()
