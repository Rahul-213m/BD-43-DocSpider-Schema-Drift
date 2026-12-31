"""Build the drifted copies: copy each database, then apply its seeded drift.

Copy: server-side `$out` per collection into `<db>__drift`, so the pre-drift
database is never touched and both states can be executed against in the same
process. Alternative rejected: rewriting documents client-side, which is slower
and would rebuild the documents through Python types.

Selection: `HMAC-SHA256(seed, "doc", db, coll, str(_id))` mapped to [0,1) and
compared with the plan's ratio. It is a pure function of the seed and the
document id: no RNG state to carry, independent of insertion order, and the same
documents are chosen on any machine from the same database.

Version labels are NOT stored on the documents. A query that projects the whole
document would then return a benchmark field and its answer would differ from the
pristine one for a reason that has nothing to do with the question. Instead the
drifted database carries two side collections:

  __drift_spec  the plan that was applied (one document)
  __drift_meta  one document per drifted document: {_id: <doc id>, v: "v2"}

Everything else in that collection is v1 by construction.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import sys
import time

from pymongo import MongoClient

URI = os.environ.get("MONGODB_URI", "mongodb://127.0.0.1:27017")
BATCH = 5000


def h(seed: str, *parts) -> bytes:
    return hmac.new(seed.encode(), "|".join(map(str, parts)).encode(), hashlib.sha256).digest()


def update_pipeline(plan):
    f = plan["field"]
    if plan["op"] == "rename":
        return [{"$set": {plan["new_field"]: "$" + f}}, {"$unset": f}]
    if plan["op"] == "renest":
        return [{"$set": {plan["new_path"]: "$" + f}}, {"$unset": f}]
    if plan["op"] == "retype":
        return [{"$set": {f: {"$toString": "$" + f}}}]
    if plan["op"] == "remove":
        return [{"$unset": f}]
    raise ValueError(plan["op"])


def build_one(client, plan, seed):
    db, drift_db = plan["db_id"], plan["drift_db"]
    client.drop_database(drift_db)
    src = client[db]
    t0 = time.time()
    colls = [c for c in src.list_collection_names() if not c.startswith("__drift")]
    for c in colls:
        src[c].aggregate([{"$match": {}}, {"$out": {"db": drift_db, "coll": c}}])
    t_copy = time.time() - t0

    target = client[drift_db][plan["coll"]]
    sel = []
    n_docs = 0
    cutoff = plan["ratio"]
    scored = []
    for doc in target.find({plan["field"]: {"$exists": True}}, {"_id": 1}).batch_size(20000):
        n_docs += 1
        u = int.from_bytes(h(seed, "doc", db, plan["coll"], str(doc["_id"])), "big") / 2**256
        scored.append((u, doc["_id"]))
        if u < cutoff:
            sel.append(doc["_id"])
    # a tiny collection can hash past the ratio entirely; drifting nothing would
    # make the scenario inert by accident rather than by design.
    if not sel and scored:
        sel.append(min(scored)[1])
    meta = client[drift_db]["__drift_meta"]
    pipe = update_pipeline(plan)
    for i in range(0, len(sel), BATCH):
        chunk = sel[i:i + BATCH]
        target.update_many({"_id": {"$in": chunk}}, pipe)
        meta.insert_many([{"_id": x, "v": "v2"} for x in chunk], ordered=False)
    spec = dict(plan, seed=seed, n_docs=n_docs, n_v2=len(sel),
                n_collections=len(colls), collections=colls,
                copy_seconds=round(t_copy, 1))
    client[drift_db]["__drift_spec"].insert_one({"_id": "spec", **{k: v for k, v in spec.items()}})
    return spec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default="out/drift_plan.json")
    ap.add_argument("--out", default="out/drift_build.json")
    ap.add_argument("--budget", type=float, default=100.0)
    args = ap.parse_args()
    plan = json.load(open(args.plan))
    seed, plans = plan["seed"], plan["plans"]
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
    todo = [p for p in plans if p["db_id"] not in done]
    print(f"{len(done)} built, {len(todo)} to build", flush=True)
    fh = open(args.out + ".jsonl", "a")
    t0 = time.time()
    for i, p in enumerate(todo):
        if time.time() - t0 > args.budget:
            print(f"  budget hit at {i}", flush=True)
            break
        try:
            spec = build_one(client, p, seed)
        except Exception as exc:  # noqa: BLE001
            spec = {"db_id": p["db_id"], "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
        fh.write(json.dumps(spec) + "\n")
        print(f"  {i+1}/{len(todo)} {p['db_id']:28s} {p['op']:7s} {spec.get('n_v2','?')}/{spec.get('n_docs','?')} docs "
              f"{time.time()-t0:.0f}s", flush=True)
    fh.close()
    allrows = [json.loads(l) for l in open(args.out + ".jsonl") if l.strip()]
    json.dump(allrows, open(args.out, "w"), indent=1)
    errs = [r for r in allrows if r.get("error")]
    print(f"\n{len(allrows)} built, {len(errs)} errors, "
          f"{sum(r.get('n_docs',0) for r in allrows)} docs, "
          f"{sum(r.get('n_v2',0) for r in allrows)} drifted, {time.time()-t0:.0f}s")


if __name__ == "__main__":
    sys.exit(main())
