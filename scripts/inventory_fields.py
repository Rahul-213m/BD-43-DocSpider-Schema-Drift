"""Field inventory for the collections DocSpider's gold queries actually read.

For each (db, collection) a single aggregation counts every top-level field and
its BSON type:

  [{$project: {kv: {$objectToArray: "$$ROOT"}}},
   {$unwind: "$kv"},
   {$group: {_id: {k: "$kv.k", t: {$type: "$kv.v"}}, n: {$sum: 1}}}]

n / count_documents() is the presence rate. Only top-level fields are counted
because every drift operation here is field-scoped inside one collection; a
dotted path cannot be renamed by $rename or moved by a $set without walking
arrays, and pretending otherwise would produce a plan that cannot be applied.

Resumable: rows are appended to the .jsonl log as they finish.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter

from pymongo import MongoClient

URI = "mongodb://127.0.0.1:27017"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pipelines", default="out/gold_pipelines.json")
    ap.add_argument("--out", default="out/field_inventory.json")
    ap.add_argument("--budget", type=float, default=100.0)
    args = ap.parse_args()

    rows = json.load(open(args.pipelines))
    pairs = sorted({(r["db_id"], r["coll"]) for r in rows})
    client = MongoClient(URI, serverSelectionTimeoutMS=8000)

    done = {}
    try:
        for line in open(args.out + ".jsonl"):
            line = line.strip()
            if line:
                d = json.loads(line)
                done[(d["db_id"], d["coll"])] = d
    except FileNotFoundError:
        pass
    todo = [p for p in pairs if p not in done]
    print(f"{len(done)} done, {len(todo)} to do", flush=True)

    fh = open(args.out + ".jsonl", "a")
    t0 = time.time()
    for i, (db, coll) in enumerate(todo):
        if time.time() - t0 > args.budget:
            print(f"  budget hit at {i}", flush=True)
            break
        rec = {"db_id": db, "coll": coll, "n_docs": 0, "fields": {}, "error": None}
        try:
            c = client[db][coll]
            rec["n_docs"] = c.estimated_document_count()
            agg = c.aggregate([
                {"$project": {"kv": {"$objectToArray": "$$ROOT"}}},
                {"$unwind": "$kv"},
                {"$group": {"_id": {"k": "$kv.k", "t": {"$type": "$kv.v"}}, "n": {"$sum": 1}}},
            ], maxTimeMS=60000)
            for d in agg:
                rec["fields"].setdefault(d["_id"]["k"], {})[d["_id"]["t"]] = d["n"]
        except Exception as exc:  # noqa: BLE001
            rec["error"] = f"{type(exc).__name__}: {str(exc)[:150]}"
        fh.write(json.dumps(rec) + "\n")
        if (i + 1) % 50 == 0:
            print(f"  {i+1}/{len(todo)} {time.time()-t0:.0f}s", flush=True)
    fh.close()

    allrows = []
    for line in open(args.out + ".jsonl"):
        line = line.strip()
        if line:
            allrows.append(json.loads(line))
    json.dump(allrows, open(args.out, "w"))
    print(f"{len(allrows)} collections inventoried in {time.time()-t0:.0f}s, "
          f"{sum(1 for r in allrows if r['error'])} errors, "
          f"{sum(r['n_docs'] for r in allrows)} documents")


if __name__ == "__main__":
    sys.exit(main())
