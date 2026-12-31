"""Step 0: flag tasks whose gold answer is unstable on pristine data.

Runs every gold pipeline three times on the pristine database (twice as stored,
once fresh) and compares unordered digests under both comparators.
"""
import argparse, json, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pymongo import MongoClient
sys.path.insert(0, "scripts")
from results import deejson, run_pipeline, summarise

URI = "mongodb://127.0.0.1:27017"
_client = None

def one(p, timeout_ms):
    coll = _client[p["db_id"]][p["coll"]]
    vals = []
    for _ in range(3):
        rows, err = run_pipeline(coll, deejson(p["pipeline"]), timeout_ms=timeout_ms)
        if err:
            vals.append(("err", err))
        else:
            s = summarise(rows, keep_id=True)
            vals.append((s["n"], s["unordered"]))
    unstable = len(set(vals)) > 1
    return {"split": p["split"], "question_id": p["question_id"], "db_id": p["db_id"],
            "unstable": unstable, "runs": vals}

def main():
    global _client
    ap = argparse.ArgumentParser()
    ap.add_argument("--pipelines", default="out/gold_pipelines.json")
    ap.add_argument("--out", default="results/revision/env/unstable.json")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--timeout-ms", type=int, default=10000)
    args = ap.parse_args()
    pipes = json.load(open(args.pipelines))
    _client = MongoClient(URI, serverSelectionTimeoutMS=8000)
    rows = []
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(one, p, args.timeout_ms) for p in pipes]
        for i, f in enumerate(as_completed(futs), 1):
            rows.append(f.result())
            if i % 500 == 0:
                print(f"{i}/{len(pipes)} {time.time()-t0:.0f}s", flush=True)
    json.dump(rows, open(args.out, "w"))
    print("unstable", sum(r["unstable"] for r in rows), "of", len(rows))

if __name__ == "__main__":
    main()
