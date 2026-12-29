"""Execute every gold pipeline on the pristine databases and cache its answer.

The pre-drift answer is the reference for every later comparison, so it is
computed once, from the databases DocSpider shipped, before any drift copy
exists. Digests rather than rows keep the cache small enough to hold in one
file; a few sample rows are kept so a disputed verdict can be looked at.

A query that cannot finish inside the timeout is recorded as `timeout` and
excluded from scoring rather than counted as a wrong answer: the pristine
databases carry no secondary indexes (SQLite had none to carry), so a $lookup
against a large collection is a nested scan, and that is a property of the
benchmark's data, not of any prediction.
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


def work(p, timeout_ms):
    coll = _client[p["db_id"]][p["coll"]]
    t0 = time.time()
    rows, err = run_pipeline(coll, deejson(p["pipeline"]), timeout_ms=timeout_ms)
    dur = time.time() - t0
    if err and "timeout" in err.lower():
        err = "timeout"
    rec = {"question_id": p["question_id"], "split": p["split"], "db_id": p["db_id"],
           "coll": p["coll"], "error": err, "ms": round(dur * 1000)}
    if err:
        rec["pub"] = rec["ours"] = None
    else:
        rec["pub"] = summarise(rows, keep_id=False)
        rec["ours"] = summarise(rows, keep_id=True)
    return rec


def main():
    global _client
    ap = argparse.ArgumentParser()
    ap.add_argument("--pipelines", default="out/gold_pipelines.json")
    ap.add_argument("--out", default="out/gold_answers.json")
    ap.add_argument("--budget", type=float, default=100.0)
    ap.add_argument("--timeout-ms", type=int, default=10000)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    pipes = json.load(open(args.pipelines))
    _client = MongoClient(URI, serverSelectionTimeoutMS=8000)

    done = {}
    try:
        for line in open(args.out + ".jsonl"):
            line = line.strip()
            if line:
                d = json.loads(line)
                done[(d["split"], d["question_id"])] = d
    except FileNotFoundError:
        pass
    todo = [p for p in pipes if (p["split"], p["question_id"]) not in done]
    print(f"{len(done)} cached, {len(todo)} to run", flush=True)
    fh = open(args.out + ".jsonl", "a")
    t0 = time.time()
    n = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(work, p, args.timeout_ms): p for p in todo}
        for f in as_completed(futs):
            fh.write(json.dumps(f.result()) + "\n")
            n += 1
            if n % 100 == 0:
                print(f"  {n}/{len(todo)} {time.time()-t0:.0f}s", flush=True)
            if time.time() - t0 > args.budget:
                for x in futs:
                    x.cancel()
                print(f"  budget hit after {n}", flush=True)
                break
    fh.close()
    allrows = [json.loads(l) for l in open(args.out + ".jsonl") if l.strip()]
    json.dump(allrows, open(args.out, "w"))
    ok = [r for r in allrows if not r["error"]]
    print(f"{len(allrows)} answers cached in {time.time()-t0:.0f}s; {len(ok)} executed, "
          f"{len(allrows)-len(ok)} failed, {sum(1 for r in ok if r['ours']['n']==0)} empty")


if __name__ == "__main__":
    sys.exit(main())
