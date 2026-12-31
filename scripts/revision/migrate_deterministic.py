"""Deterministic SQLite -> MongoDB migration for the drift benchmark.

Document _id is derived from (db_id, collection/table, source row order), so the
same Spider SQLite files always produce the same ObjectIds and therefore the same
seeded drift subset.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3

from bson import ObjectId
from pymongo import MongoClient

CHUNK = 1000


def oid_for(db_name: str, table: str, row_index: int) -> ObjectId:
    digest = hashlib.sha256(f"{db_name}\x00{table}\x00{row_index}".encode("utf-8")).digest()
    return ObjectId(digest[:12])


def migrate(db_folder, db_name, client):
    db_path = os.path.join(db_folder, db_name)
    sqlite_filename = None
    for filename in sorted(os.listdir(db_path)):
        if filename.endswith(".sqlite"):
            sqlite_filename = filename
            break
    if not sqlite_filename:
        return None
    path = os.path.join(db_path, sqlite_filename)
    client.drop_database(db_name)
    mongo_database = client[db_name]
    sqlite_db = sqlite3.connect(path)
    sqlite_db.text_factory = lambda b: b.decode(errors="ignore")
    cur = sqlite_db.cursor()
    tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    report = {"db_id": db_name, "collections": {}, "rows": 0, "errors": []}
    for table in tables:
        try:
            columns = [c[1] for c in cur.execute(f"PRAGMA table_info({table})").fetchall()]
            cur.execute(f"SELECT * FROM {table}")
        except sqlite3.Error as exc:
            report["errors"].append(f"{table}: {exc}")
            continue
        coll = mongo_database[table]
        index = 0
        batch = []
        for row in cur:
            doc = dict(zip(columns, row))
            doc["_id"] = oid_for(db_name, table, index)
            index += 1
            batch.append(doc)
            if len(batch) >= CHUNK:
                coll.insert_many(batch, ordered=True)
                report["rows"] += len(batch)
                batch = []
        if batch:
            coll.insert_many(batch, ordered=True)
            report["rows"] += len(batch)
        report["collections"][table] = index
    sqlite_db.close()
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("database_folder_path")
    ap.add_argument("--uri", default=os.environ.get("MONGODB_URI", "mongodb://127.0.0.1:27017"))
    ap.add_argument("--only", action="append")
    ap.add_argument("--report", default="migration_report.json")
    args = ap.parse_args()
    client = MongoClient(args.uri, serverSelectionTimeoutMS=10000)
    databases = sorted(os.listdir(args.database_folder_path))
    if args.only:
        databases = [d for d in databases if d in set(args.only)]
    reports = []
    for db_name in databases:
        if db_name in (".DS_Store", "__MACOSX"):
            continue
        if not os.path.isdir(os.path.join(args.database_folder_path, db_name)):
            continue
        r = migrate(args.database_folder_path, db_name, client)
        if r is None:
            print("Skipped (no .sqlite):", db_name, flush=True)
            continue
        reports.append(r)
        print(f"{db_name:32s} {len(r['collections']):3d} coll {r['rows']:7d} rows"
              + (f"  ERRORS {len(r['errors'])}" if r["errors"] else ""), flush=True)
    with open(args.report, "w") as fh:
        json.dump(reports, fh, indent=1)
    print(f"\n{len(reports)} databases, {sum(len(r['collections']) for r in reports)} collections, "
          f"{sum(r['rows'] for r in reports)} rows, {sum(len(r['errors']) for r in reports)} errors")


if __name__ == "__main__":
    main()
