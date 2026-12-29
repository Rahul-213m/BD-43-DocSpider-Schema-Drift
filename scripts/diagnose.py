"""Diagnose the failures that are left: unstable answers, and lookup timeouts.

Both checks run against untouched databases.

1. STABILITY. Run the same gold pipeline twice on the pristine collection and
   compare. If the two answers differ, the question has no stable answer and no
   model can be scored fairly on it - ties under $sort with $limit, $first with no
   ordering, $push order. That is Decision 1 in results/decisions.md.

2. TIMEOUTS. A query that cannot finish is a property of the data, not of a
   prediction: the migrated databases carry only the _id index, so a $lookup is a
   nested scan. The fix, if any, is an index on the join fields - applied to a copy
   (<db>__idx), never to the pristine database, per the brief.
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


def join_fields(pipeline):
    out = []

    def walk(v):
        if isinstance(v, dict):
            if "$lookup" in v and isinstance(v["$lookup"], dict):
                lk = v["$lookup"]
                for k in ("localField", "foreignField"):
                    if isinstance(lk.get(k), str):
                        out.append((lk.get("from"), lk[k]))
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
    ap.add_argument("--out", default="results/task3-diagnose")
    ap.add_argument("--timeout-ms", type=int, default=10000)
    ap.add_argument("--budget", type=float, default=95.0)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    pipes = {(p["split"], p["question_id"]): p for p in json.load(open(args.pipelines))}
    tasks = [t for r in json.load(open(args.tasks)) for t in r["tasks"]]
    client = MongoClient(URI, serverSelectionTimeoutMS=8000)

    misses = [t for t in tasks if t["affected"] and not t["lossy"] and t["aware"]["ours"] != "same"]
    unaff = [t for t in tasks if not t["affected"] and t["stale"]["ours"] != "same"]
    print(f"{len(misses)} rewrite misses, {len(unaff)} unaffected failures", flush=True)

    out_path = os.path.join(args.out, "diagnosis.jsonl")
    done = set()
    try:
        for line in open(out_path):
            if line.strip():
                d = json.loads(line)
                done.add((d["group"], d["question_id"]))
    except FileNotFoundError:
        pass
    fh = open(out_path, "a")
    t0 = time.time()
    for group, items in (("rewrite_miss", misses), ("unaffected_failure", unaff)):
        for t in items:
            if (group, t["question_id"]) in done:
                continue
            if time.time() - t0 > args.budget:
                print(f"  budget hit, {len(done)} done", flush=True)
                break
            rec = pipes.get((t["split"], t["question_id"]))
            if not rec:
                continue
            coll = client[rec["db_id"]][rec["coll"]]
            pipe = deejson(rec["pipeline"])
            a, ea = run_pipeline(coll, pipe, timeout_ms=args.timeout_ms)
            b, eb = run_pipeline(coll, pipe, timeout_ms=args.timeout_ms)
            if ea or eb:
                stable = None
                why = "timeout" if "timeout" in (ea or eb or "").lower() else "error"
            else:
                sa, sb = summarise(a, True), summarise(b, True)
                stable = sa["n"] == sb["n"] and sa["ordered"] == sb["ordered"]
                why = None if stable else "two runs of the gold pipeline differ"
            fh.write(json.dumps({"group": group, "db_id": t["db_id"],
                                 "question_id": t["question_id"], "op": t["op"],
                                 "field": t["field"], "stable": stable, "why": why,
                                 "aware": t["aware"]["ours"], "n_gold": t["n_gold"],
                                 "joins": join_fields(rec["pipeline"])[:4]}) + "\n")
            fh.flush()
            done.add((group, t["question_id"]))
    fh.close()
    rows = [json.loads(l) for l in open(out_path) if l.strip()]
    json.dump(rows, open(os.path.join(args.out, "diagnosis.json"), "w"), indent=1)
    for group in ("rewrite_miss", "unaffected_failure"):
        sub = [r for r in rows if r["group"] == group]
        c = Counter("stable" if r["stable"] else ("timeout" if r["why"] == "timeout" else "unstable")
                    for r in sub)
        print(f"{group}: n={len(sub)} {dict(c)}")
    print(f"wrote {args.out}/diagnosis.json")


if __name__ == "__main__":
    main()
