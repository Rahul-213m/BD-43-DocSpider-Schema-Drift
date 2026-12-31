"""Execute all gold pipelines with load-robust timeout handling and elapsed times.

First attempt: 60 s under 4 workers.  Any timeout is retried once, sequentially,
with 120 s.  A query that times out twice is classified timeout_after_retry.
"""
from __future__ import annotations

import argparse, json, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pymongo import MongoClient
sys.path.insert(0, "scripts")
from results import deejson, run_pipeline, summarise

URI = "mongodb://127.0.0.1:27017"
_client = None


def execute(pipeline, timeout_ms):
    coll = _client[pipeline["db_id"]][pipeline["coll"]]
    t0 = time.time()
    rows, err = run_pipeline(coll, deejson(pipeline["pipeline"]), timeout_ms=timeout_ms)
    ms = round((time.time() - t0) * 1000)
    if err and "timeout" in err.lower():
        err = "timeout"
    return rows, err, ms


def work(p, timeout_ms):
    rows, err, ms = execute(p, timeout_ms)
    rec = {"split": p["split"], "question_id": p["question_id"], "db_id": p["db_id"],
           "coll": p["coll"], "attempt1_ms": ms, "attempt1_error": err,
           "retried": False, "attempt2_ms": None, "attempt2_error": None}
    if err == "timeout":
        rec["retried"] = True
        rec["timeout_class"] = "transient_pending"
    return rec, rows, err


def digests(rows):
    return {"pub": summarise(rows, keep_id=False), "ours": summarise(rows, keep_id=True)}


def main():
    global _client
    ap = argparse.ArgumentParser()
    ap.add_argument("--pipelines", default="out/gold_pipelines.json")
    ap.add_argument("--out", default="results/revision/frozen/gold_answers_frozen.json")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--timeout-ms", type=int, default=60000)
    ap.add_argument("--retry-timeout-ms", type=int, default=120000)
    args = ap.parse_args()
    pipes = json.load(open(args.pipelines))
    _client = MongoClient(URI, serverSelectionTimeoutMS=8000)
    results = {}
    timeouts = []
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(work, p, args.timeout_ms) for p in pipes]
        for i, f in enumerate(as_completed(futs), 1):
            rec, rows, err = f.result()
            key = (rec["split"], rec["question_id"])
            if err == "timeout":
                timeouts.append((pipes[i - 1] if False else None, rec, key))
            elif err:
                rec["error"] = err
                rec["timeout_class"] = None
            else:
                rec["error"] = None
                rec["timeout_class"] = None
                rec.update(digests(rows))
            results[key] = rec
            if i % 500 == 0:
                print(f"{i}/{len(pipes)} {time.time()-t0:.0f}s timeouts={len(timeouts)}", flush=True)
    # retry timeouts sequentially with the longer timeout
    for _, rec, key in timeouts:
        p = next(x for x in pipes if (x["split"], x["question_id"]) == key)
        rows, err, ms = execute(p, args.retry_timeout_ms)
        rec["attempt2_ms"] = ms
        rec["attempt2_error"] = err
        if err == "timeout":
            rec["error"] = "timeout"
            rec["timeout_class"] = "structural_timeout"
        elif err:
            rec["error"] = err
            rec["timeout_class"] = None
        else:
            rec["error"] = None
            rec["timeout_class"] = "transient_resolved"
            rec.update(digests(rows))
        results[key] = rec
        print("retried", key, "->", rec["error"] or "ok", rec["timeout_class"], "ms", ms, flush=True)
    rows = list(results.values())
    json.dump(rows, open(args.out, "w"), indent=1)
    ok = [r for r in rows if not r["error"]]
    print(f"{len(rows)} pipelines, {len(ok)} executed, {len(rows)-len(ok)} failed, "
          f"empty {sum(1 for r in ok if r['ours']['n']==0)}, "
          f"transient_resolved {sum(1 for r in rows if r.get('timeout_class')=='transient_resolved')}, "
          f"structural_timeout {sum(1 for r in rows if r.get('timeout_class')=='structural_timeout')}, "
          f"elapsed {time.time()-t0:.0f}s")

if __name__ == "__main__":
    main()
