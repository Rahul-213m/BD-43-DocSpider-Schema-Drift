#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from pymongo import MongoClient

from common import DATA_DIR, URI, read_json, wait_for_mongo


def restore_archive(path: Path, uri: str, binary: str) -> None:
    subprocess.run(
        [binary, "--uri", uri, "--gzip", "--archive", str(path), "--quiet"],
        check=True,
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uri", default=URI)
    ap.add_argument("--data-dir", default=str(DATA_DIR))
    ap.add_argument("--binary", default="mongorestore")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    archives = sorted(Path(args.data_dir).glob("clean_databases/*.archive.gz"))
    if not archives:
        raise SystemExit("no clean database archives found")

    client = MongoClient(args.uri, serverSelectionTimeoutMS=8000)
    wait_for_mongo(client)
    manifest = read_json(Path(args.data_dir) / "clean_databases_manifest.json")
    expected = [db["db_id"] for db in manifest["databases"]]
    existing = set(client.list_database_names()) - {"admin", "config", "local"}
    populated = {name for name in expected if name in existing}

    if populated and not args.force:
        print(f"skip restore: {len(populated)} clean databases already present")
        return

    if args.force:
        for name in list(existing):
            if name.endswith("__drift") or name in expected:
                client.drop_database(name)
        print(f"dropped {len(expected)} clean and drift databases")

    for i, path in enumerate(archives, 1):
        restore_archive(path, args.uri, args.binary)
        print(f"{i}/{len(archives)} restored {path.name}")

    restored = set(client.list_database_names()) - {"admin", "config", "local"}
    missing = set(expected) - restored
    if missing:
        raise SystemExit(f"restore incomplete; missing databases: {sorted(missing)}")
    print(f"restored {len(expected)} clean databases")


if __name__ == "__main__":
    main()
