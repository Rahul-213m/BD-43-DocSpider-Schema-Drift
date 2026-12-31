"""Deterministic SHA256 manifest of all Spider databases and documents."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

from bson import json_util
from pymongo import MongoClient

SKIP_SUFFIXES = ("__drift", "__idx", "__copy")


def canonical(doc):
    d = dict(doc)
    d["_id"] = str(d["_id"])
    return json.dumps(d, sort_keys=True, default=str, separators=(",", ":"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uri", default=os.environ.get("MONGODB_URI", "mongodb://127.0.0.1:27017"))
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    client = MongoClient(args.uri, serverSelectionTimeoutMS=10000)
    out = {"databases": 0, "collections": 0, "documents": 0, "db": {}}
    totals = {}
    for db_name in sorted(client.list_database_names()):
        if db_name in ("admin", "config", "local") or db_name.endswith(SKIP_SUFFIXES):
            continue
        db = client[db_name]
        colls = sorted(c for c in db.list_collection_names() if not c.startswith("system."))
        if not colls:
            continue
        out["databases"] += 1
        out["db"][db_name] = {}
        for coll_name in colls:
            h = hashlib.sha256()
            n = 0
            for doc in db[coll_name].find({}, sort=[("_id", 1)]):
                h.update(canonical(doc).encode())
                h.update(b"\n")
                n += 1
            out["db"][db_name][coll_name] = {"rows": n, "sha256": h.hexdigest()}
            out["collections"] += 1
            out["documents"] += n
            totals[coll_name] = totals.get(coll_name, 0) + n
    with open(args.out, "w") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
    print(f"{out['databases']} databases, {out['collections']} collections, {out['documents']} documents")


if __name__ == "__main__":
    main()
