from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from pymongo import MongoClient

from common import REFERENCE_DIR, RESULTS_DIR, URI, read_json, wait_for_mongo, write_json
from control_lib.build_drift import build_one


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uri", default=URI)
    ap.add_argument("--plan", default=str(REFERENCE_DIR / "drift_plan.json"))
    ap.add_argument("--out", default=str(RESULTS_DIR / "drift_build.json"))
    ap.add_argument("--db", action="append", default=None)
    ap.add_argument("--drop", action="store_true")
    args = ap.parse_args()

    plan = read_json(args.plan)
    seed = plan["seed"]
    plans = plan["plans"]
    if args.db:
        wanted = set(args.db)
        plans = [p for p in plans if p["db_id"] in wanted]
        missing = wanted - {p["db_id"] for p in plans}
        if missing:
            raise SystemExit(f"unknown database(s): {sorted(missing)}")
    client = MongoClient(args.uri, serverSelectionTimeoutMS=8000)
    wait_for_mongo(client)
    rows = []
    t0 = time.time()
    for i, p in enumerate(plans):
        spec = build_one(client, p, seed)
        rows.append(spec)
        print(f"{i + 1}/{len(plans)} {p['db_id']} {p['op']} {spec.get('n_v2')}/{spec.get('n_docs')}", flush=True)
        if args.drop:
            client.drop_database(p["drift_db"])
    write_json(args.out, {"seed": seed, "plans": rows, "seconds": round(time.time() - t0, 1)})
    print(f"{len(rows)} drift databases built in {time.time() - t0:.1f}s")
    print(args.out)


if __name__ == "__main__":
    raise SystemExit(main())
