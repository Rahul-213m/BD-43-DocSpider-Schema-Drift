"""Execute every DocSpider gold query against the MongoDB build.

DocSpider's gold MQL is shell text, so the extraction step (extract_gold.js)
turns each string into a recorded call, and this executes the call. Three shapes
are handled: aggregate, find with optional sort/limit/skip, and findOne.

Queries that call distinct() inline are not executable as a single command: the
shell would evaluate the inner distinct() first and substitute its result. Those
are reported separately rather than counted as failures of the data.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter

import bson
from pymongo import MongoClient

URI = "mongodb://127.0.0.1:27017"


def deejson(v):
    """Turn the extracted $regularExpression markers into real BSON regexes."""
    if isinstance(v, dict):
        if set(v) == {"$regularExpression"}:
            body = v["$regularExpression"]
            return bson.Regex(body["pattern"], body.get("options") or 0)
        return {k: deejson(x) for k, x in v.items()}
    if isinstance(v, list):
        return [deejson(x) for x in v]
    return v


def run_one(coll, call_list, timeout_ms=10000):
    if not call_list:
        return None, "no call recorded"
    methods = [c["method"] for c in call_list]
    if "distinct" in methods:
        return None, "shell-only: calls distinct() inline"
    head = call_list[0]
    try:
        if head["method"] == "aggregate":
            pipeline = deejson(head["args"][0]) if head["args"] else []
            return list(coll.aggregate(pipeline, maxTimeMS=timeout_ms)), None
        if head["method"] == "find":
            flt = deejson(head["args"][0]) if len(head["args"]) > 0 else {}
            proj = deejson(head["args"][1]) if len(head["args"]) > 1 else None
            cur = coll.find(flt or {}, proj)
            for c in call_list[1:]:
                if c["method"] == "sort" and c["args"]:
                    cur = cur.sort(list(c["args"][0].items()))
                elif c["method"] == "limit" and c["args"]:
                    cur = cur.limit(int(c["args"][0]))
                elif c["method"] == "skip" and c["args"]:
                    cur = cur.skip(int(c["args"][0]))
            return list(cur), None
        if head["method"] == "findOne":
            flt = deejson(head["args"][0]) if len(head["args"]) > 0 else {}
            proj = deejson(head["args"][1]) if len(head["args"]) > 1 else None
            doc = coll.find_one(flt or {}, proj)
            return ([] if doc is None else [doc]), None
        return None, f"unhandled method {head['method']}"
    except Exception as exc:  # noqa: BLE001 - the failure kind is the datum
        return None, f"{type(exc).__name__}: {str(exc)[:180]}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--calls", default="out/gold_calls.json")
    ap.add_argument("--out", default="out/gold_exec.json")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--budget", type=float, default=60.0)
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()

    calls = json.load(open(args.calls))
    if args.limit:
        calls = calls[: args.limit]
    client = MongoClient(URI, serverSelectionTimeoutMS=8000)

    done = {}
    if args.resume:
        try:
            for line in open(args.out + ".jsonl"):
                line = line.strip()
                if line:
                    d = json.loads(line)
                    done[(d["split"], d["question_id"])] = d
        except FileNotFoundError:
            pass
    calls = [c for c in calls if (c["split"], c["question_id"]) not in done]
    print(f"{len(done)} already done, {len(calls)} to run", flush=True)

    fh = open(args.out + ".jsonl", "a")
    tally = Counter(d["status"] for d in done.values())
    t0 = time.time()
    for i, rec in enumerate(calls):
        if time.time() - t0 > args.budget:
            print(f"  budget hit at {i}", flush=True)
            break
        if rec["error"]:
            fh.write(json.dumps({**rec, "status": "parse_error", "rows": None}) + "\n")
            tally["parse_error"] += 1
            continue
        coll = client[rec["db_id"]][rec["calls"][0]["coll"]]
        rows, err = run_one(coll, rec["calls"])
        if err:
            status = "shell_only" if err.startswith("shell-only") else "exec_error"
            tally[status] += 1
            fh.write(json.dumps({**rec, "status": status, "error": err, "rows": None}) + "\n")
        else:
            tally["ok"] += 1
            if not rows:
                tally["ok_empty"] += 1
            fh.write(json.dumps({**rec, "status": "ok", "rows": len(rows)}) + "\n")
        if (i + 1) % 200 == 0:
            print(f"  {i+1}/{len(calls)} {time.time()-t0:.0f}s", flush=True)

    fh.close()
    allrows = []
    try:
        for line in open(args.out + ".jsonl"):
            line = line.strip()
            if line:
                allrows.append(json.loads(line))
    except FileNotFoundError:
        pass
    json.dump(allrows, open(args.out, "w"))
    tally = Counter(r["status"] for r in allrows)
    total = sum(tally.values())
    print(f"\n{total} gold queries in {time.time()-t0:.0f}s")
    for k, v in tally.most_common():
        print(f"  {k:12s} {v:5d}  {v/total:6.2%}")


if __name__ == "__main__":
    sys.exit(main())
