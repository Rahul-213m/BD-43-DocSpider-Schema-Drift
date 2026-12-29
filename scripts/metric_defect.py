"""WITHDRAWN MEASUREMENT - kept for provenance, do not quote its numbers.

This script corrupts every `_id` regardless of kind and assumes DocSpider's
comparator deletes `_id` unconditionally. Their `pipelines/bp_step3_compare_results.py`
deletes `_id` only when it is an ObjectId or a compound object, keeps a scalar
one, and rewrites `_id: null` to the string "null". The numbers this script
produces (71.39% and 62.79% in earlier drafts) are therefore wrong.
Use scripts/metric_defect2.py.

Original docstring follows.

Measure how much a wrong answer DocSpider's comparator will still accept.

Their normalisation deletes `_id` from every document before comparing. So for a
group-by question, whose answer is a set of keys with counts, a prediction with
every key replaced and every count untouched compares equal to the gold answer.

The test is direct: take each group-by gold query that returns `_id`, run it, then
run the same pipeline with `_id` overwritten by a deterministic function of
itself, and ask each comparator whether the wrong answer is correct.

  published   their rule, `_id` deleted   -> the defect shows as "same"
  ours        `_id` kept                  -> should always be "diff"

Nothing here is a model. It measures the comparator, not a prediction.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from pymongo import MongoClient

sys.path.insert(0, "scripts")
from results import deejson, run_pipeline, summarise  # noqa: E402

URI = "mongodb://127.0.0.1:27017"
_client = None
SHIFT = {"$addFields": {"_id": {"$concat": [{"$toString": "$_id"}, "\u200b"]}}}


def has_group(pipeline):
    return any(isinstance(s, dict) and "$group" in s for s in pipeline)


def work(rec, timeout_ms):
    coll = _client[rec["db_id"]][rec["coll"]]
    pipe = deejson(rec["pipeline"])
    rows, err = run_pipeline(coll, pipe, timeout_ms=timeout_ms)
    if err or not rows:
        return {"question_id": rec["question_id"], "split": rec["split"], "db_id": rec["db_id"],
                "skip": err or "empty", "pub": None, "ours": None}
    if not all(isinstance(r, dict) and "_id" in r for r in rows):
        return {"question_id": rec["question_id"], "split": rec["split"], "db_id": rec["db_id"],
                "skip": "no _id in every row", "pub": None, "ours": None}
    bad, err2 = run_pipeline(coll, pipe + [SHIFT], timeout_ms=timeout_ms)
    if err2 or bad is None:
        return {"question_id": rec["question_id"], "split": rec["split"], "db_id": rec["db_id"],
                "skip": err2, "pub": None, "ours": None}
    g_pub, g_ours = summarise(rows, False), summarise(rows, True)
    b_pub, b_ours = summarise(bad, False), summarise(bad, True)
    same_pub = g_pub["n"] == b_pub["n"] and g_pub["ordered"] == b_pub["ordered"]
    same_ours = g_ours["n"] == b_ours["n"] and g_ours["ordered"] == b_ours["ordered"]
    return {"question_id": rec["question_id"], "split": rec["split"], "db_id": rec["db_id"],
            "skip": None, "n": len(rows), "pub": same_pub, "ours": same_ours}


def main():
    global _client
    ap = argparse.ArgumentParser()
    ap.add_argument("--pipelines", default="out/gold_pipelines.json")
    ap.add_argument("--out", default="out/metric_defect.json")
    ap.add_argument("--budget", type=float, default=90.0)
    ap.add_argument("--timeout-ms", type=int, default=8000)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    pipes = [p for p in json.load(open(args.pipelines)) if has_group(p["pipeline"])]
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
    acc_pub = sum(1 for r in scored if r["pub"]) / max(1, len(scored))
    acc_ours = sum(1 for r in scored if r["ours"]) / max(1, len(scored))
    print(f"{len(scored)} group-by answers perturbed; published comparator calls "
          f"{sum(1 for r in scored if r['pub'])} of them correct ({acc_pub:.1%}), "
          f"ours calls {sum(1 for r in scored if r['ours'])} ({acc_ours:.1%})")


if __name__ == "__main__":
    sys.exit(main())
