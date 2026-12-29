"""Measure the defect against DocSpider's comparator as it is actually written.

Their `pipelines/bp_step3_compare_results.py` normalises the *text* mongosh
prints, and its rules about `_id` are narrower than "deletes _id":

  _id: ObjectId('...')   -> deleted
  _id: { ... }           -> deleted (the whole compound key)
  _id: null              -> replaced with the string "null", so it is kept
  _id: <scalar>          -> kept and compared

Rows are then turned into tuples of values in column order, so the keys stop
mattering after that point.

So a group-by answer is exposed to the defect only when its key is an ObjectId or
a compound object. This script measures exactly that: it classifies each answer
by the kind of `_id` it carries, corrupts the key in a type-preserving way, and
asks the published rule and ours whether the corrupted answer is correct.

A scalar-keyed answer is the negative control: the published rule should reject
it, and if it does not, the emulation is wrong.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

import bson
from bson import ObjectId
from pymongo import MongoClient

sys.path.insert(0, "scripts")
from results import deejson, run_pipeline  # noqa: E402

URI = "mongodb://127.0.0.1:27017"
_client = None
ZW = "\u200b"


def kind_of(rows):
    kinds = set()
    for r in rows:
        if not isinstance(r, dict) or "_id" not in r:
            return "no_id"
        v = r["_id"]
        if v is None:
            kinds.add("null")
        elif isinstance(v, ObjectId):
            kinds.add("objectid")
        elif isinstance(v, dict):
            kinds.add("compound")
        elif isinstance(v, (list,)):
            kinds.add("array")
        else:
            kinds.add("scalar")
    return kinds.pop() if len(kinds) == 1 else "mixed"


def corrupt(v):
    """Type-preserving corruption of one key value."""
    if isinstance(v, str):
        return v + ZW
    if isinstance(v, bool):
        return not v
    if isinstance(v, (int, float)):
        return v + 1
    if isinstance(v, ObjectId):
        return ObjectId(b"\x00" * 12)
    if isinstance(v, dict):
        return {k: corrupt(x) for k, x in v.items()}
    if isinstance(v, list):
        return [corrupt(x) for x in v]
    return v


def published_tuple(row):
    """Emulate their text rule at the document level, with the rules named."""
    out = []
    for k, v in row.items():
        if k == "_id":
            if isinstance(v, (ObjectId, dict)):
                continue          # their regexes delete these
            if v is None:
                out.append("null")   # their regex rewrites _id: null
                continue
        out.append(v)
    return tuple(out)


def ours_tuple(row):
    out = []
    for k, v in row.items():
        if k.startswith("__drift"):
            continue
        if isinstance(v, ObjectId):
            v = str(v)
        out.append((k, str(v)))
    return tuple(out)


def work(rec, timeout_ms):
    coll = _client[rec["db_id"]][rec["coll"]]
    pipe = deejson(rec["pipeline"])
    rows, err = run_pipeline(coll, pipe, timeout_ms=timeout_ms)
    if err or not rows:
        return {"question_id": rec["question_id"], "split": rec["split"], "db_id": rec["db_id"],
                "skip": err or "empty"}
    kind = kind_of(rows)
    if kind in ("no_id", "mixed", "array"):
        return {"question_id": rec["question_id"], "split": rec["split"], "db_id": rec["db_id"],
                "skip": kind}
    if kind == "null":
        return {"question_id": rec["question_id"], "split": rec["split"], "db_id": rec["db_id"],
                "skip": "null key", "kind": kind}
    bad = []
    for r in rows:
        d = dict(r)
        d["_id"] = corrupt(r["_id"])
        bad.append(d)
    same_pub = [published_tuple(r) for r in rows] == [published_tuple(r) for r in bad]
    same_ours = [ours_tuple(r) for r in rows] == [ours_tuple(r) for r in bad]
    return {"question_id": rec["question_id"], "split": rec["split"], "db_id": rec["db_id"],
            "skip": None, "kind": kind, "n": len(rows), "pub": same_pub, "ours": same_ours}


def main():
    global _client
    ap = argparse.ArgumentParser()
    ap.add_argument("--pipelines", default="out/gold_pipelines.json")
    ap.add_argument("--out", default="out/metric_defect2.json")
    ap.add_argument("--budget", type=float, default=95.0)
    ap.add_argument("--timeout-ms", type=int, default=8000)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    pipes = [p for p in json.load(open(args.pipelines))
             if any(isinstance(s, dict) and "$group" in s for s in p["pipeline"])]
    _client = MongoClient(URI, serverSelectionTimeoutMS=8000)
    done = set()
    try:
        for line in open(args.out + ".jsonl"):
            if line.strip():
                d = json.loads(line)
                done.add((d["split"], d["question_id"]))
    except FileNotFoundError:
        pass
    todo = [p for p in pipes if (p["split"], p["question_id"]) not in done]
    print(f"{len(done)} done, {len(todo)} to run of {len(pipes)} group-by questions", flush=True)
    fh = open(args.out + ".jsonl", "a")
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(work, p, args.timeout_ms): p for p in todo}
        for f in as_completed(futs):
            fh.write(json.dumps(f.result()) + "\n")
            if time.time() - t0 > args.budget:
                for x in futs:
                    x.cancel()
                break
    fh.close()
    rows = [json.loads(l) for l in open(args.out + ".jsonl") if l.strip()]
    json.dump(rows, open(args.out, "w"))
    scored = [r for r in rows if r["skip"] is None]
    print(f"\n{len(scored)} answers corrupted and re-compared")
    for kind in ("compound", "objectid", "scalar"):
        sub = [r for r in scored if r["kind"] == kind]
        if sub:
            print(f"  {kind:9s} n={len(sub):5d}  published accepts {sum(1 for r in sub if r['pub']):5d} "
                  f"({sum(1 for r in sub if r['pub'])/len(sub):6.1%})  ours accepts {sum(1 for r in sub if r['ours'])}")
    print("  skipped:", Counter(r["skip"] for r in rows if r["skip"]).most_common())


if __name__ == "__main__":
    sys.exit(main())
