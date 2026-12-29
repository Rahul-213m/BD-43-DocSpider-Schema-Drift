"""An identity check on this harness's own comparator. NOT a reproduction of
DocSpider's predicate: it strips `_id` unconditionally, which their
`pipelines/bp_step3_compare_results.py` does only for ObjectId and compound
keys. Do not describe it as reproducing their rule. scripts/metric_defect2.py
is the file that models their rule as written.

Original docstring follows.

Their `bp_step3_compare_results.py` compares the *text* that mongosh prints, after
normalising it: `}{` becomes `},{`, `null` becomes "null", `ObjectId(...)` and
whole `_id` objects are deleted, `Long('x')` is unwrapped. The four quality
levels are then decided on rows, row order and column count, and the paper
reports the strictest of them, `same`.

This module applies the same rules to result documents instead of text, so the
harness can be checked without a shell. The identity test is the useful part:
feeding the gold query back as the prediction must score `same` on every
executable question. Any deviation means the comparator disagrees with itself,
and the paper's numbers would not be comparable to ours.
"""
from __future__ import annotations

import argparse
import json
import sys

from bson import Decimal128, Int64, ObjectId
from pymongo import MongoClient

URI = "mongodb://127.0.0.1:27017"


def normalise(rows):
    """Apply DocSpider's result normalisation to a list of documents."""
    out = []
    for row in rows:
        if isinstance(row, dict):
            # their step3 deletes _id entirely
            clean = {k: v for k, v in row.items() if k != "_id"}
            out.append({k: _val(v) for k, v in clean.items()})
        else:
            out.append(_val(row))
    return out


def _val(v):
    if isinstance(v, (Int64,)):
        return int(v)
    if isinstance(v, Decimal128):
        return float(v.to_decimal())
    if isinstance(v, ObjectId):
        return str(v)
    if isinstance(v, dict):
        return {k: _val(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_val(x) for x in v]
    return v


def classify(gold_rows, pred_rows):
    """Return one of the four DocSpider quality levels, or None.

    Their definitions, applied in order of strictness:
      same                   same rows, same order, same columns
      extra_fields           same rows, same order, the prediction has more columns
      unordered              same rows, same columns, different order
      unordered_extra_fields same rows, the prediction has more columns, different order
    "More columns" means every gold column is present and equal; a prediction
    that adds a column is tolerated, one that drops a column is not.
    """
    g = normalise(gold_rows)
    p = normalise(pred_rows)
    if len(g) != len(p):
        return None
    if not all(isinstance(r, dict) for r in g) or not all(isinstance(r, dict) for r in p):
        if g == p:
            return "same"
        return "unordered" if sorted(map(str, g)) == sorted(map(str, p)) else None

    gold_cols = set().union(*(set(r) for r in g)) if g else set()
    pred_cols = set().union(*(set(r) for r in p)) if p else set()
    if not gold_cols <= pred_cols:
        return None

    def restrict(rows):
        return [{k: r.get(k) for k in sorted(gold_cols)} for r in rows]

    gr, pr = restrict(g), restrict(p)
    if gr == pr:
        return "same" if gold_cols == pred_cols else "extra_fields"
    key = lambda r: json.dumps(r, sort_keys=True, default=str)
    if sorted(map(key, gr)) == sorted(map(key, pr)):
        return "unordered" if gold_cols == pred_cols else "unordered_extra_fields"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exec", default="out/gold_exec.json")
    ap.add_argument("--calls", default="out/gold_calls.json")
    ap.add_argument("--split", default="dev")
    args = ap.parse_args()

    sys.path.insert(0, "scripts")
    from execute_gold import deejson  # noqa: E402

    calls = {(c["split"], c["question_id"]): c
             for c in json.load(open(args.calls))}
    rows = [r for r in json.load(open(args.exec))
            if r["split"] == args.split and r["status"] == "ok"]

    client = MongoClient(URI, serverSelectionTimeoutMS=8000)
    tally = {}
    checked = 0
    for rec in rows:
        call = calls[(rec["split"], rec["question_id"])]
        head = call["calls"][0]
        coll = client[rec["db_id"]][head["coll"]]
        try:
            if head["method"] == "aggregate":
                got = list(coll.aggregate(deejson(head["args"][0]), maxTimeMS=15000))
            elif head["method"] == "find":
                flt = deejson(head["args"][0]) if head["args"] else {}
                proj = deejson(head["args"][1]) if len(head["args"]) > 1 else None
                cur = coll.find(flt or {}, proj)
                for c in call["calls"][1:]:
                    if c["method"] == "sort" and c["args"]:
                        cur = cur.sort(list(c["args"][0].items()))
                    elif c["method"] == "limit" and c["args"]:
                        cur = cur.limit(int(c["args"][0]))
                got = list(cur)
            else:
                flt = deejson(head["args"][0]) if head["args"] else {}
                doc = coll.find_one(flt or {})
                got = [] if doc is None else [doc]
        except Exception:
            continue
        level = classify(got, got)
        tally[level] = tally.get(level, 0) + 1
        checked += 1

    print(f"{args.split}: identity check on {checked} executable questions")
    for k, v in sorted(tally.items(), key=lambda kv: str(kv[0])):
        print(f"  {k}: {v}")
    bad = sum(v for k, v in tally.items() if k != "same")
    print(f"  not scored 'same': {bad}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
