from __future__ import annotations

import argparse
from pathlib import Path

from pymongo import MongoClient

from common import DATA_DIR, URI, sha256_file, write_json
kaggle quota

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uri", default=URI)
    ap.add_argument("--data-dir", default=str(DATA_DIR))
    ap.add_argument("--tool-version", default="mongodump 100.14.0")
    ap.add_argument("--out", default=str(DATA_DIR / "clean_databases_manifest.json"))
    ap.add_argument("--sha", default=str(DATA_DIR / "clean_databases.sha256"))
    args = ap.parse_args()

    data_dir = Path(args.data_dir)
    archives = sorted((data_dir / "clean_databases").glob("*.archive.gz"))
    if not archives:
        raise SystemExit("no clean database archives found")
    client = MongoClient(args.uri, serverSelectionTimeoutMS=8000)
    client.admin.command("ping")

    dbs = []
    total_colls = 0
    total_docs = 0
    sha_lines = []
    for path in archives:
        db = path.name[: -len(".archive.gz")]
        if db not in client.list_database_names():
            raise SystemExit(f"archive database missing from MongoDB: {db}")
        colls = {}
        for coll in sorted(client[db].list_collection_names()):
            if coll.startswith("system."):
                continue
            n = client[db][coll].count_documents({})
            colls[coll] = n
            total_colls += 1
            total_docs += n
        digest = sha256_file(path)
        sha_lines.append(f"{digest}  clean_databases/{path.name}\n")
        dbs.append({
            "db_id": db,
            "collections": colls,
            "collection_count": len(colls),
            "document_count": sum(colls.values()),
            "archive": f"clean_databases/{path.name}",
            "bytes": path.stat().st_size,
            "sha256": digest,
        })

    manifest = {
        "format_version": 1,
        "database_count": len(dbs),
        "collection_count": total_colls,
        "document_count": total_docs,
        "dump": {
            "tool": args.tool_version,
            "gzip": True,
            "layout": "one mongodump --gzip --archive file per clean database",
            "excluded_database_prefixes": ["admin", "config", "local", "__drift", "rev_"],
        },
        "databases": dbs,
    }
    Path(args.sha).write_text("".join(sha_lines), encoding="utf-8")
    write_json(args.out, manifest)
    print(f"{len(dbs)} databases, {total_colls} collections, {total_docs} documents")
    print(args.out)
    print(args.sha)


if __name__ == "__main__":
    main()
