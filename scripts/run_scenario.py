"""Run one drifted scenario per database and score the two controls on it.

For each database with a plan:
  1. copy every collection to `<db>__drift` ($out), leaving the pristine copy alone
  2. apply the seeded drift to the plan's collection, on the documents the
     selection picks, and record which ones in `__drift_meta`
  3. execute, for every gold question on that database, the pre-drift pipeline
     (the `stale` control: a model that never learned the drift) and the
     rewritten pipeline (the `drift_aware` control)
  4. score both against the cached pristine answer, on both comparators
  5. drop the drift copy so the next database starts clean

The two controls are not models. They are the two ends of the measurement: what
a stale schema gives you, and what the correct post-drift query gives you. A real
model number sits between them, and cannot be produced on this machine.

Taxonomy per task:
  same     the answer is unchanged by the drift
  hard     the query fails on the drifted collection
  silent   the query runs and returns a different answer
  lossy    the operation deleted values, so a different answer is expected
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from pymongo import MongoClient

sys.path.insert(0, "scripts")
from affected import reads_field  # noqa: E402
from build_drift import build_one  # noqa: E402
from results import canonical_row, deejson, run_pipeline, summarise  # noqa: E402
from rewrite import Rewriter  # noqa: E402

URI = "mongodb://127.0.0.1:27017"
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


def references_legacy(pipeline, coll, field):
    """SUPERSEDED. Kept only so scripts/reclassify_affected.py can report what
    the old detector said. It treats every path as a head-collection path, so it
    misses reads through a $lookup alias and counts same-named fields on other
    collections. Scoring uses affected.reads_field.

    Does the pipeline read <field> of <coll> anywhere (head or inside $lookup)?"""
    def scan(v, in_coll):
        if isinstance(v, dict):
            for k, x in v.items():
                if k == "$lookup" and isinstance(x, dict):
                    if isinstance(x.get("localField"), str) and in_coll and \
                            (x["localField"] == field or x["localField"].startswith(field + ".")):
                        return True
                    if x.get("from") == coll and isinstance(x.get("foreignField"), str) and \
                            (x["foreignField"] == field or x["foreignField"].startswith(field + ".")):
                        return True
                    if x.get("from") == coll and isinstance(x.get("pipeline"), list):
                        for s in x["pipeline"]:
                            if scan(s, True):
                                return True
                    if scan(x.get("pipeline"), in_coll):
                        return True
                elif k == "$unionWith":
                    if scan(x, in_coll):
                        return True
                elif k.startswith("$"):
                    if scan(x, in_coll):
                        return True
                else:
                    if in_coll and (k == field or k.startswith(field + ".")):
                        return True
                    if scan(x, in_coll):
                        return True
        elif isinstance(v, list):
            for x in v:
                if scan(x, in_coll):
                    return True
        elif isinstance(v, str):
            if v.startswith("$") and not v.startswith("$$") and in_coll:
                p = v[1:]
                if p == field or p.startswith(field + "."):
                    return True
        return False

    for st in pipeline:
        if scan(st, True):
            return True
    return False


ORDERING = ("$sort", "$limit", "$skip")


def order_matters(pipeline):
    """A pipeline that sorts or slices imposes an order; a $group does not.

    Without this, a $group answer compares unequal against itself run twice,
    because the engine returns groups in whatever order it finishes them. The
    published metric has an `unordered` level for exactly this case; AptMQL-Bench
    needed the same distinction and resolved it the same way.
    """
    return any(isinstance(s, dict) and any(k in ORDERING for k in s) for s in pipeline)


def _verdict(gold_d, pred_d, ordered):
    if pred_d is None:
        return "hard"
    if gold_d["n"] != pred_d["n"]:
        return "diff"
    if gold_d["ordered"] == pred_d["ordered"]:
        return "same"
    if not ordered and gold_d["unordered"] == pred_d["unordered"]:
        return "same"
    return "diff"


def _coverage(client, db, rec, stale_rows, v2, timeout_ms):
    grows, err = run_pipeline(client[db][rec["coll"]], deejson(rec["pipeline"]), timeout_ms=timeout_ms)
    if err or grows is None or len(grows) > 50000:
        return None
    pred = {json.dumps(canonical_row(r, False), sort_keys=True, default=str) for r in stale_rows}
    tot = {"v1": 0, "v2": 0}
    hit = {"v1": 0, "v2": 0}
    for r in grows:
        if not isinstance(r, dict) or "_id" not in r:
            return None
        v = "v2" if r["_id"] in v2 else "v1"
        tot[v] += 1
        if json.dumps(canonical_row(r, False), sort_keys=True, default=str) in pred:
            hit[v] += 1
    return {"v1": (hit["v1"] / tot["v1"] if tot["v1"] else None),
            "v2": (hit["v2"] / tot["v2"] if tot["v2"] else None),
            "n_v1": tot["v1"], "n_v2": tot["v2"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default="out/drift_plan.json")
    ap.add_argument("--pipelines", default="out/gold_pipelines.json")
    ap.add_argument("--gold", default="out/gold_answers.json")
    ap.add_argument("--out", default="out/tasks.json")
    ap.add_argument("--budget", type=float, default=95.0)
    ap.add_argument("--timeout-ms", type=int, default=15000)
    ap.add_argument("--dbs", nargs="*")
    ap.add_argument("--exclude", nargs="*", default=[])
    ap.add_argument("--coverage", type=int, default=1)
    args = ap.parse_args()

    plan = json.load(open(args.plan))
    seed = plan["seed"]
    plans = {p["db_id"]: p for p in plan["plans"]}
    pipes = json.load(open(args.pipelines))
    gold = {(r["split"], r["question_id"]): r for r in json.load(open(args.gold))}
    by_db = {}
    for p in pipes:
        by_db.setdefault(p["db_id"], []).append(p)
    client = MongoClient(URI, serverSelectionTimeoutMS=8000)

    done = {}
    try:
        for line in open(args.out + ".jsonl"):
            line = line.strip()
            if line:
                d = json.loads(line)
                done[d["db_id"]] = d
    except FileNotFoundError:
        pass
    todo = [d for d in sorted(plans)
            if d not in done and (not args.dbs or d in args.dbs) and d not in set(args.exclude)]
    print(f"{len(done)} scenarios done, {len(todo)} to run", flush=True)

    fh = open(args.out + ".jsonl", "a")
    t0 = time.time()
    for i, db in enumerate(todo):
        if time.time() - t0 > args.budget:
            print(f"  budget hit at {i}", flush=True)
            break
        p = plans[db]
        t_db = time.time()
        spec = build_one(client, p, seed)
        v2 = {d["_id"] for d in client[p["drift_db"]]["__drift_meta"].find({}, {"_id": 1})}
        rw = Rewriter(p, p["coll"])
        tasks = []
        for rec in by_db.get(db, []):
            key = (rec["split"], rec["question_id"])
            g = gold.get(key)
            if not g or g["error"]:
                continue
            affected = reads_field(rec["pipeline"], rec["coll"], p["coll"], p["field"])
            shaped = shapes_output(rec["pipeline"])
            whole_doc = (not shaped) and rec["coll"] == p["coll"]
            task = {"question_id": rec["question_id"], "split": rec["split"], "db_id": db,
                    "coll": rec["coll"], "op": p["op"], "field": p["field"],
                    "affected": affected, "shaped": shaped, "whole_doc": whole_doc,
                    "lossy": p["op"] == "remove", "n_gold": g["ours"]["n"]}

            rows_s, err_s = run_pipeline(client[p["drift_db"]][rec["coll"]],
                                         deejson(rec["pipeline"]), timeout_ms=args.timeout_ms)
            if affected and not task["lossy"]:
                rpipe = deejson(rw.rewrite(rec["pipeline"], rec["coll"]))
            else:
                rpipe = deejson(rec["pipeline"])
            rows_a, err_a = run_pipeline(client[p["drift_db"]][rec["coll"]],
                                         rpipe, timeout_ms=args.timeout_ms)
            ordered = order_matters(rec["pipeline"])
            for name, rows, err in (("stale", rows_s, err_s), ("aware", rows_a, err_a)):
                if err:
                    task[name] = {"pub": "hard", "ours": "hard", "err": err[:120], "n": None}
                else:
                    sp = summarise(rows, keep_id=False)
                    so = summarise(rows, keep_id=True)
                    task[name] = {"pub": _verdict(g["pub"], sp, ordered),
                                  "ours": _verdict(g["ours"], so, ordered),
                                  "n": so["n"]}
            task["eq_ok"] = (task["aware"]["ours"] == "same") if not task["lossy"] else None

            if args.coverage and affected and not shaped and rows_s is not None and v2:
                task["coverage"] = _coverage(client, db, rec, rows_s, v2, args.timeout_ms)
            tasks.append(task)

        summary = {
            "db_id": db, "op": p["op"], "coll": p["coll"], "field": p["field"],
            "ratio": p["ratio"], "n_docs": spec.get("n_docs"), "n_v2": spec.get("n_v2"),
            "tasks": tasks, "seconds": round(time.time() - t_db, 1),
        }
        fh.write(json.dumps(summary) + "\n")
        client.drop_database(p["drift_db"])
        aff = [t for t in tasks if t["affected"]]
        bit = [t for t in aff if t["stale"]["ours"] != "same"]
        print(f"  {i+1}/{len(todo)} {db:26s} {p['op']:7s} {p['field']:18s} "
              f"tasks {len(tasks):3d} affected {len(aff):3d} biting {len(bit):3d} "
              f"{time.time()-t0:.0f}s", flush=True)
    fh.close()
    allrows = [json.loads(l) for l in open(args.out + ".jsonl") if l.strip()]
    json.dump(allrows, open(args.out, "w"))
    print(f"\n{len(allrows)} scenarios, {sum(len(r['tasks']) for r in allrows)} tasks")


if __name__ == "__main__":
    sys.exit(main())
