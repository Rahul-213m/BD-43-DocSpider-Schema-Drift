"""Fast end-to-end fixture for the revised evaluation path.

Builds a tiny synthetic database, a fixed clean + 4 operators x 3 levels grid
(13 applicable cells) plus explicit NA cells, runs deterministic dummy
predictions (including all five taxonomy branches and parse rejections), and
writes reports under results/revision/evaluation/.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import uuid

from pymongo import MongoClient

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from parser import parse_query, to_operation  # noqa: E402
from runner import EvalRunner, ref_from_rows  # noqa: E402
from sandbox import execute_operation  # noqa: E402
import stats  # noqa: E402

URI = os.environ.get("REVISION_MONGO_URI", "mongodb://127.0.0.1:27017")


def _selected(i: int, db: str, level: int) -> bool:
    h = hashlib.sha256(f"20261229|{db}|{i}".encode()).digest()
    u = int.from_bytes(h, "big") / 2**256
    return u < level / 100.0 and level > 0


def _doc(i: int) -> dict:
    return {"_id": i, "CustID": i + 10, "score": (i * 7) % 50 + 1,
            "Code": "C" + str(i % 5)}


def _apply_drift(doc: dict, op: str, selected: bool) -> dict:
    d = dict(doc)
    if not selected:
        return d
    if op == "rename":
        d["customer_id"] = d.pop("CustID")
    elif op == "renest":
        d["profile"] = {"CustID": d.pop("CustID")}
    elif op == "retype":
        d["CustID"] = str(d["CustID"])
    elif op == "remove":
        d.pop("CustID", None)
    return d


def build_fixture(client) -> dict:
    tag = uuid.uuid4().hex[:8]
    prefix = f"rev_fixture_{tag}"
    clean_db = prefix + "_clean"
    clean = client[clean_db]
    docs = [_doc(i) for i in range(60)]
    clean["items"].insert_many(docs)
    # string-only database for explicit NA retype cells
    clean_str = prefix + "_strings_clean"
    client[clean_str]["items"].insert_many([{"_id": i, "Code": "C" + str(i % 4)} for i in range(12)])
    plans = {}
    slots = [{"slot": "clean", "op": "clean", "level": 0, "db": clean_db, "status": "applicable"}]
    for op in ("rename", "renest", "retype", "remove"):
        for level in (10, 30, 50):
            db = f"{prefix}_{op}_{level}"
            coll = client[db]["items"]
            coll.insert_many([_apply_drift(d, op, _selected(i, prefix, level)) for i, d in enumerate(docs)])
            plan = {"db_id": clean_db, "drift_db": db, "coll": "items", "field": "CustID",
                    "op": op, "ratio": level / 100.0, "level": level,
                    "new_field": "customer_id", "new_path": "profile.CustID",
                    "from_type": "int", "to_type": "string"}
            plans[db] = plan
            slots.append({"slot": f"{op}_{level}", "op": op, "level": level,
                          "db": db, "status": "applicable"})
    na_cells = [{"db_id": clean_str, "op": "retype", "level": lvl, "status": "NA",
                 "reason": "no numeric field to retype (string-only fixture collection)"}
                for lvl in (10, 30, 50)]
    plans["__clean_strings__"] = {"db_id": clean_str, "drift_db": None, "coll": "items",
                                  "field": "Code", "op": "retype", "field_type": "string"}
    return {"prefix": prefix, "clean_db": clean_db, "clean_str": clean_str,
            "slots": slots, "plans": plans, "na_cells": na_cells}


def run_fixture(out_dir: str, uri: str = URI) -> dict:
    t0 = time.time()
    client = MongoClient(uri, serverSelectionTimeoutMS=5000)
    fx = build_fixture(client)
    clean_db = fx["clean_db"]
    plan_template = {"field": "CustID", "coll": "items"}
    gold_query = 'db.items.find({"CustID": {"$gt": 30}}, {"_id": 0, "CustID": 1, "score": 1}).sort({"CustID": 1})'
    gop = to_operation(parse_query(gold_query)["ast"])
    assert gop["ok"], gop
    clean_gold_rows = execute_operation(client, clean_db, gop, timeout_ms=5000)["rows"]
    clean_ref = ref_from_rows(clean_gold_rows)
    source = {
        "gold_query": gold_query,
        "bad_parse": "this is not a query",
        "exec_error": 'db.items.aggregate([{"$project": {"x": {"$divide": [1, 0]}}}])',
        "clean_wrong": 'db.items.find({"no_such_field": 1})',
    }
    runner = EvalRunner(client, timeout_ms=5000, max_rows=5000)
    rows = []
    cell_rows = []
    expected_labels = set()
    try:
        for slot in fx["slots"]:
            is_clean = slot["status"] == "applicable" and slot["op"] == "clean"
            if is_clean:
                drift_db = fx["clean_db"]
                plan = dict(plan_template, op="clean", ratio=0.0, level=0)
                drift_ref = clean_ref
                drift_gold_ref = clean_ref
            else:
                drift_db = slot["db"]
                plan = fx["plans"][drift_db]
                drift_gold_rows = execute_operation(client, drift_db, gop, timeout_ms=5000)["rows"]
                drift_gold_ref = ref_from_rows(drift_gold_rows)
                drift_ref = clean_ref
            cell_results = []
            preds = dict(source) if not is_clean else {k: v for k, v in source.items() if k in ("gold_query", "bad_parse", "exec_error", "clean_wrong")}
            for name, pred in preds.items():
                task_id = f"fixture:{slot['slot']}:{name}"
                r = runner.run_prediction(pred, task_id=task_id, clean_db=clean_db,
                                          drift_db=drift_db, coll="items", plan=plan,
                                          clean_ref=clean_ref, drift_ref=drift_ref,
                                          drift_gold_ref=drift_gold_ref)
                r.update({"db_id": "fixture_items", "slot": slot["slot"], "op": slot["op"],
                          "level": slot["level"], "prediction_name": name})
                rows.append(r)
                cell_results.append(r)
                if r.get("label"):
                    expected_labels.add(r["label"])
            cell_rows.append({"slot": slot["slot"], "op": slot["op"], "level": slot["level"],
                              "status": "applicable", "gold_clean_n": clean_ref["ours"]["n"],
                              "results": cell_results})
        # label assertions exercise every branch
        want = {"wrong or old field path", "type mismatch", "missing-value handling",
                "execution error", "wrong even on clean data"}
        assert want <= expected_labels, (want - expected_labels)
        assert runner.parse_rejections, "bad syntax must be recorded separately"
        scored = [r for r in rows if r["status"] == "scored"]
        by_label = {l: sum(1 for r in scored if r["label"] == l) for l in
                    ["wrong or old field path", "type mismatch", "missing-value handling",
                     "execution error", "wrong even on clean data"]}
        ci = stats.bootstrap_ci([{"db_id": r["db_id"], "correct": 1 if r.get("label") is None and r["status"] == "scored" else 0} for r in rows],
                                replicates=2000, seed=20261229)
        report = {
            "fixture": {"db_prefix": fx["prefix"], "documents": 60, "queries_per_cell": 4},
            "grid": {"applicable_cells": len(cell_rows), "na_cells": len(fx["na_cells"]),
                     "na": fx["na_cells"], "note": "clean + 4 ops x 3 levels = 13 applicable; retype NA for string-only collection"},
            "counts": {"executions": len(rows), "scored": len(scored),
                       "parse_rejections": len(runner.parse_rejections),
                       "labels": by_label},
            "bootstrap": ci,
            "parse_rejections": runner.parse_rejections,
            "records": rows,
            "cells": cell_rows,
            "seconds": round(time.time() - t0, 2),
        }
        os.makedirs(out_dir, exist_ok=True)
        json.dump(report, open(os.path.join(out_dir, "dummy_end_to_end.json"), "w"), indent=1)
        json.dump({"cells": cell_rows, "na": fx["na_cells"], "applicable": len(cell_rows),
                   "na_count": len(fx["na_cells"])},
                  open(os.path.join(out_dir, "fixture_matrix.json"), "w"), indent=1)
        with open(os.path.join(out_dir, "dummy_end_to_end.md"), "w") as fh:
            fh.write("# Dummy end-to-end fixture\n\n")
            fh.write(f"Applicable cells: **{len(cell_rows)}** (clean + 4 operators x 3 levels); "
                     f"explicit NA cells: **{len(fx['na_cells'])}** (retype on string-only collection).\n\n")
            fh.write(f"Executions: {len(rows)}; parse rejections recorded separately: "
                     f"{len(runner.parse_rejections)}.\n\n")
            fh.write("| Label | Count |\n|---|---:|\n")
            for l in ["wrong or old field path", "type mismatch", "missing-value handling",
                      "execution error", "wrong even on clean data"]:
                fh.write(f"| {l} | {by_label[l]} |\n")
            fh.write(f"\nCluster bootstrap (fixture, illustrative): estimate={ci['estimate']:.3f}, "
                     f"95% CI [{ci['ci_low']:.3f}, {ci['ci_high']:.3f}], 2000 replicates.\n")
        return report
    finally:
        for name in list(client.list_database_names()):
            if name.startswith(fx["prefix"]):
                client.drop_database(name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results/revision/evaluation")
    ap.add_argument("--uri", default=URI)
    args = ap.parse_args()
    rep = run_fixture(args.out, args.uri)
    print(json.dumps({"applicable": rep["grid"]["applicable_cells"],
                      "na": rep["grid"]["na_cells"], "counts": rep["counts"],
                      "seconds": rep["seconds"]}, indent=1))


if __name__ == "__main__":
    main()
