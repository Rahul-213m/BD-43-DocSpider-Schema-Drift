"""Put every DocSpider gold query on one execution path: an aggregation pipeline.

DocSpider's gold MQL arrives as shell text in three shapes (aggregate, find,
findOne). The shell methods are sugar over the same engine, so each shape is
converted to the pipeline the server would actually run:

  aggregate(pipe)                      -> pipe
  find(filter, proj).sort(s).skip(k).limit(n)
                                       -> [{$match}, {$sort}, {$skip}, {$limit}, {$project}]
  findOne(filter, proj)                -> [{$match}, {$limit: 1}, {$project}]

The find order matters: the shell applies the filter, then the sort, then skip,
then limit, then the projection, and the pipeline above does the same.

Anything that is not expressible as one pipeline is excluded here rather than
executed approximately: inline distinct() (the shell substitutes its result
before the outer call runs) and queries with no recorded call.
"""
from __future__ import annotations

import json
import sys


def pipeline_for(calls):
    if not calls:
        return None, "no call recorded"
    methods = [c["method"] for c in calls]
    if "distinct" in methods:
        return None, "shell-only: inline distinct()"
    head, tail = calls[0], calls[1:]
    if head["method"] == "aggregate":
        args = head["args"]
        pipe = list(args[0]) if args else []
        for c in tail:
            if c["method"] == "sort" and c["args"]:
                pipe.append({"$sort": c["args"][0]})
            elif c["method"] == "limit" and c["args"]:
                pipe.append({"$limit": int(c["args"][0])})
            elif c["method"] == "skip" and c["args"]:
                pipe.append({"$skip": int(c["args"][0])})
        return pipe, None
    if head["method"] in ("find", "findOne"):
        args = head["args"]
        flt = args[0] if len(args) > 0 and args[0] is not None else {}
        proj = args[1] if len(args) > 1 and args[1] is not None else None
        pipe = [{"$match": flt}]
        sort = None
        limit = None
        skip = None
        for c in tail:
            if c["method"] == "sort" and c["args"]:
                sort = c["args"][0]
            elif c["method"] == "limit" and c["args"]:
                limit = int(c["args"][0])
            elif c["method"] == "skip" and c["args"]:
                skip = int(c["args"][0])
        if head["method"] == "findOne":
            limit = 1
        if sort:
            pipe.append({"$sort": sort})
        if skip:
            pipe.append({"$skip": skip})
        if limit is not None:
            pipe.append({"$limit": limit})
        if proj:
            pipe.append({"$project": proj})
        return pipe, None
    return None, f"unhandled method {head['method']}"


def lookup_sources(pipe):
    """Collections a pipeline reads besides its head collection."""
    out = []

    def walk(v):
        if isinstance(v, dict):
            if "$lookup" in v and isinstance(v["$lookup"], dict):
                f = v["$lookup"].get("from")
                if isinstance(f, str):
                    out.append(f)
            if "$unionWith" in v:
                u = v["$unionWith"]
                if isinstance(u, str):
                    out.append(u)
                elif isinstance(u, dict) and isinstance(u.get("coll"), str):
                    out.append(u["coll"])
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    walk(pipe)
    return out


def main():
    src, dst = "out/gold_calls.json", "out/gold_pipelines.json"
    calls = json.load(open(src))
    out, skipped = [], []
    for rec in calls:
        pipe, err = pipeline_for(rec["calls"])
        if err:
            skipped.append({"question_id": rec["question_id"], "split": rec["split"],
                            "db_id": rec["db_id"], "reason": err})
            continue
        out.append({
            "question_id": rec["question_id"],
            "split": rec["split"],
            "db_id": rec["db_id"],
            "coll": rec["calls"][0]["coll"],
            "method": rec["calls"][0]["method"],
            "pipeline": pipe,
            "reads": sorted(set(lookup_sources(pipe))),
        })
    json.dump(out, open(dst, "w"))
    json.dump(skipped, open("out/gold_skipped.json", "w"), indent=1)
    from collections import Counter
    print(f"{len(out)} queries on one pipeline path; {len(skipped)} skipped")
    print(Counter(s["reason"] for s in skipped).most_common())
    print("methods:", Counter(r["method"] for r in out).most_common())
    print("with $lookup:", sum(1 for r in out if r["reads"]))
    print("dbs:", len({r["db_id"] for r in out}), "colls:", len({(r['db_id'], r['coll']) for r in out}))


if __name__ == "__main__":
    sys.exit(main())
