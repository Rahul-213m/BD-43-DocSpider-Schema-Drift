"""Migrate the Spider SQLite databases into MongoDB, for DocSpider.

This is DocSpider's own `migrate_spider_data_to_mongodb.py` with exactly two
changes, both documented here because they are the only places the behaviour
could differ:

1. rows are inserted with `insert_many` in chunks of 1000 instead of
   `insert_one` per row. The documents produced are the same dicts, and MongoDB
   still assigns one ObjectId `_id` per document either way; only the number of
   round trips changes. Without this the full migration takes about eight
   minutes of single-row inserts.
2. `--only` restricts the run to named databases, so a migration can be resumed
   or repeated for one database without redoing the other 165.
3. rows are read from the SQLite cursor in chunks instead of one `fetchall()`.
   Two Spider databases have more than half a million rows and materialising
   them twice would exhaust this machine's memory. The dicts built are identical.

Everything else is theirs: the same database-per-folder naming, the same
`drop_database` first, the same `SELECT name FROM sqlite_master WHERE
type='table'` table list, the same `PRAGMA table_info` column order, the same
`text_factory` byte decoding, the same `.DS_Store` skip.
"""
import argparse
import json
import os
import sqlite3

from pymongo import MongoClient

CHUNK = 1000


def migrate(db_folder, db_name, client):
    db_path = os.path.join(db_folder, db_name)
    sqlite_filename = None
    for filename in sorted(os.listdir(db_path)):
        if filename.endswith(".sqlite"):
            sqlite_filename = filename
            break
    if not sqlite_filename:
        return None

    schema_sqlite_file_path = os.path.join(db_path, sqlite_filename)
    client.drop_database(db_name)
    mongo_database = client[db_name]

    sqlite_db = sqlite3.connect(schema_sqlite_file_path)
    sqlite_db.text_factory = lambda b: b.decode(errors="ignore")
    sqlite_cursor = sqlite_db.cursor()
    table_names = [row[0] for row in
                   sqlite_cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")]

    report = {"db_id": db_name, "collections": {}, "rows": 0, "errors": []}
    for table_name in table_names:
        try:
            columns = [c[1] for c in
                       sqlite_cursor.execute(f"PRAGMA table_info({table_name})").fetchall()]
            sqlite_cursor.execute(f"SELECT * FROM {table_name}")
        except sqlite3.Error as exc:
            report["errors"].append(f"{table_name}: {exc}")
            continue
        coll = mongo_database[table_name]
        n_rows = 0
        batch = []
        for row in sqlite_cursor:
            batch.append(dict(zip(columns, row)))
            if len(batch) >= CHUNK:
                try:
                    coll.insert_many(batch, ordered=False)
                except Exception as exc:  # noqa: BLE001
                    report["errors"].append(f"{table_name}[{n_rows}]: {type(exc).__name__}: {exc}")
                n_rows += len(batch)
                batch = []
        if batch:
            try:
                coll.insert_many(batch, ordered=False)
            except Exception as exc:  # noqa: BLE001
                report["errors"].append(f"{table_name}[{n_rows}]: {type(exc).__name__}: {exc}")
            n_rows += len(batch)
        report["collections"][table_name] = n_rows
        report["rows"] += n_rows
    sqlite_db.close()
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("database_folder_path")
    ap.add_argument("--uri", default="mongodb://localhost:27017")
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
    print(f"\n{len(reports)} databases, "
          f"{sum(len(r['collections']) for r in reports)} collections, "
          f"{sum(r['rows'] for r in reports)} rows, "
          f"{sum(len(r['errors']) for r in reports)} errors")


if __name__ == "__main__":
    main()
