"""Formal unstable-task flags: pristine repetition, undrifted copy, tie/order risk."""
from __future__ import annotations

import argparse, hashlib, json, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pymongo import MongoClient
from bson import json_util

sys.path.insert(0, "scripts")
from results import deejson, run_pipeline, summarise

URI = "mongodb://127.0.0.1:27017"
_client = None
ORDER_OPS = ("$first", "$last", "$push", "$addToSet")


def get_path(doc, path):
    cur = doc
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def scan_order_ops(v, found):
    if isinstance(v, dict):
        for k, x in v.items():
            if k in ORDER_OPS:
                found.add(k)
            scan_order_ops(x, found)
    elif isinstance(v, list):
        for x in v:
            scan_order_ops(x, found)


def top_sort_index(pipeline):
    for i, st in enumerate(pipeline):
        if isinstance(st, dict) and "$sort" in st:
            return i
    return None


def nested_sort(pipeline):
    si = top_sort_index(pipeline)
    for i, st in enumerate(pipeline):
        if i == si:
            continue
        s = json.dumps(st)
        if '"$sort"' in s:
            return True
    return False


def tie_check(p, timeout_ms=8000):
    """Return (has_ties, detail). Prefix up to and incl. first top-level $sort."""
    pipe = p["pipeline"]
    si = top_sort_index(pipe)
    if si is None:
        return None, None
    sort_spec = pipe[si]["$sort"]
    if not isinstance(sort_spec, dict) or not sort_spec:
        return True, "empty_or_weird_sort"
    prefix = pipe[: si + 1]
    coll = _client[p["db_id"]][p["coll"]]
    rows, err = run_pipeline(coll, deejson(prefix), timeout_ms=timeout_ms)
    if err or rows is None:
        return True, f"prefix_unavailable:{str(err)[:60]}"
    keys = []
    for r in rows:
        if not isinstance(r, dict):
            return True, "non_document_row"
        keys.append(tuple(json.dumps(get_path(r, k), sort_keys=True, default=str) for k in sort_spec))
    return len(keys) != len(set(keys)), f"{len(keys)} rows {len(set(keys))} distinct"


def copy_check_for_db(client, db, pipes):
    """Copy db to <db>__copy and compare every pipeline's unordered our-digest."""
    copy_db = db + "__copy"
    client.drop_database(copy_db)
    src = client[db]
    for c in src.list_collection_names():
        if c.startswith("__drift") or c.startswith("system."):
            continue
        src[c].aggregate([{"$match": {}}, {"$out": {"db": copy_db, "coll": c}}])
    out = {}
    for p in pipes:
        coll = client[copy_db][p["coll"]]
        rows, err = run_pipeline(coll, deejson(p["pipeline"]), timeout_ms=20000)
        if err:
            out[(p["split"], p["question_id"])] = "copy_error:" + str(err)[:80]
        else:
            out[(p["split"], p["question_id"])] = summarise(rows, keep_id=True)["unordered"]
    client.drop_database(copy_db)
    return out


def main():
    global _client
    ap = argparse.ArgumentParser()
    ap.add_argument("--pipelines", default="out/gold_pipelines.json")
    ap.add_argument("--gold", default="results/revision/frozen/gold_answers_frozen.json")
    ap.add_argument("--out", default="results/revision/frozen/unstable_flags.json")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    pipes = json.load(open(args.pipelines))
    gold = {(r["split"], r["question_id"]): r for r in json.load(open(args.gold))}
    prist = {(r["split"], r["question_id"]): r for r in json.load(open("results/revision/frozen/unstable_pristine.json"))}
    _client = MongoClient(URI, serverSelectionTimeoutMS=8000)

    by_db = {}
    for p in pipes:
        by_db.setdefault(p["db_id"], []).append(p)

    # undrifted copy checks, one database at a time
    copy_diffs = {}
    t0 = time.time()
    for i, (db, ps) in enumerate(sorted(by_db.items()), 1):
        res = copy_check_for_db(_client, db, ps)
        for p in ps:
            key = (p["split"], p["question_id"])
            g = gold.get(key)
            if not g or g.get("error"):
                continue
            if res[key] != g["ours"]["unordered"]:
                copy_diffs[key] = res[key] if isinstance(res[key], str) else "different_unordered_digest"
        if i % 40 == 0:
            print(f"copy {i}/{len(by_db)} {time.time()-t0:.0f}s diffs={len(copy_diffs)}", flush=True)

    # tie checks in parallel
    tie_res = {}
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(tie_check, p): p for p in pipes}
        for f in as_completed(futs):
            p = futs[f]
            try:
                tie_res[(p["split"], p["question_id"])] = f.result()
            except Exception as exc:  # noqa: BLE001
                tie_res[(p["split"], p["question_id"])] = (True, f"error:{type(exc).__name__}")

    flags = {}
    for p in pipes:
        key = (p["split"], p["question_id"])
        reasons = []
        if prist.get(key, {}).get("unstable"):
            reasons.append("pristine_repeat_diff")
        if key in copy_diffs:
            reasons.append("undrifted_copy_diff")
        ops = set()
        scan_order_ops(p["pipeline"], ops)
        if ops:
            reasons.append("order_dependent_operator:" + ",".join(sorted(ops)))
        has_ties, detail = tie_res.get(key, (None, None))
        if has_ties:
            reasons.append("sort_tie_risk" + ("(" + detail + ")" if detail else ""))
        if nested_sort(p["pipeline"]):
            reasons.append("nested_sort_unverified")
        flags[f"{p['split']}:{p['question_id']}"] = {
            "split": p["split"], "question_id": p["question_id"], "db_id": p["db_id"],
            "unstable": bool(reasons), "reasons": reasons,
            "pristine_repeat_diff": prist.get(key, {}).get("unstable"),
            "undrifted_copy_diff": key in copy_diffs,
            "order_dependent_operators": sorted(ops),
            "tie_detail": detail,
        }
    json.dump({"pipelines": len(pipes),
               "unstable": sum(1 for v in flags.values() if v["unstable"]),
               "copy_diff_count": len(copy_diffs),
               "flags": flags}, open(args.out, "w"), indent=1)
    print("pipelines", len(pipes), "unstable", sum(1 for v in flags.values() if v["unstable"]),
          "copy diffs", len(copy_diffs), "elapsed", round(time.time()-t0))

if __name__ == "__main__":
    main()
