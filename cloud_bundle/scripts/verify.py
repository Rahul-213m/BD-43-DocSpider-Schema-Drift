#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from pymongo import MongoClient

from common import DATA_DIR, REFERENCE_DIR, URI, read_json, sha256_file, wait_for_mongo, write_json


def verify_files(data_dir: Path):
    manifest = read_json(data_dir / "clean_databases_manifest.json")
    problems = []
    for db in manifest["databases"]:
        path = data_dir / db["archive"]
        if not path.exists():
            problems.append(f"missing archive: {path}")
            continue
        digest = sha256_file(path)
        if digest != db["sha256"]:
            problems.append(f"checksum mismatch: {path}")
    sha_path = data_dir / "clean_databases.sha256"
    if not sha_path.exists():
        problems.append(f"missing checksum file: {sha_path}")
    expected = {db["archive"]: db["sha256"] for db in manifest["databases"]}
    for line in sha_path.read_text(encoding="utf-8").splitlines():
        digest, name = line.split(maxsplit=1)
        name = name.removeprefix("*").strip()
        if expected.get(name) != digest:
            problems.append(f"checksum file mismatch: {name}")
    return manifest, problems


def verify_references():
    problems = []
    plan = read_json(REFERENCE_DIR / "drift_plan.json")
    if plan["seed"] != "20261228":
        problems.append(f"unexpected drift seed: {plan['seed']}")
    if len(plan["plans"]) != 159:
        problems.append(f"expected 159 drift plans, got {len(plan['plans'])}")
    frozen = read_json(REFERENCE_DIR / "frozen/frozen_tasks.json")
    if frozen["seed"] != "20261228":
        problems.append(f"unexpected frozen seed: {frozen['seed']}")
    if frozen["tasks"] != 4601 or len(frozen["records"]) != 4601:
        problems.append("frozen task count is not 4601")
    if frozen["unstable"] != 1078:
        problems.append("unstable task count is not 1078")
    gold = read_json(REFERENCE_DIR / "frozen/gold_answers_frozen.json")
    if len(gold) != 4605:
        problems.append(f"expected 4605 frozen gold answers, got {len(gold)}")
    return problems


def verify_mongo(uri, manifest):
    problems = []
    client = MongoClient(uri, serverSelectionTimeoutMS=8000)
    wait_for_mongo(client)
    expected = {db["db_id"]: db for db in manifest["databases"]}
    actual = set(client.list_database_names()) - {"admin", "config", "local"}
    unexpected = sorted(name for name in actual - set(expected)
                        if not name.endswith("__drift") and not name.startswith("rev_"))
    missing = sorted(set(expected) - actual)
    if missing:
        problems.append(f"missing databases: {missing[:10]} ({len(missing)} total)")
    if unexpected:
        problems.append(f"unexpected databases: {unexpected[:10]} ({len(unexpected)} total)")

    total_colls = 0
    total_docs = 0
    for db_id, expected_db in sorted(expected.items()):
        if db_id not in actual:
            continue
        actual_colls = set(client[db_id].list_collection_names())
        expected_colls = set(expected_db["collections"])
        if actual_colls != expected_colls:
            problems.append(f"collection mismatch in {db_id}: "
                            f"missing={sorted(expected_colls - actual_colls)[:5]}, "
                            f"extra={sorted(actual_colls - expected_colls)[:5]}")
        for coll, expected_docs in sorted(expected_db["collections"].items()):
            count = client[db_id][coll].count_documents({})
            total_docs += count
            if count != expected_docs:
                problems.append(f"document count mismatch {db_id}.{coll}: "
                                f"expected {expected_docs}, got {count}")
        total_colls += len(actual_colls)
    if total_colls != manifest["collection_count"]:
        problems.append(f"collection total mismatch: expected {manifest['collection_count']}, got {total_colls}")
    if total_docs != manifest["document_count"]:
        problems.append(f"document total mismatch: expected {manifest['document_count']}, got {total_docs}")
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uri", default=URI)
    ap.add_argument("--data-dir", default=str(DATA_DIR))
    ap.add_argument("--static-only", action="store_true")
    ap.add_argument("--skip-tests", action="store_true")
    ap.add_argument("--out", default="results/verification.json")
    args = ap.parse_args()

    data_dir = Path(args.data_dir)
    manifest, static_problems = verify_files(data_dir)
    static_problems += verify_references()
    problems = list(static_problems)
    mongo_ok = None
    if not args.static_only:
        mongo_problems = verify_mongo(args.uri, manifest)
        problems += mongo_problems
        mongo_ok = not mongo_problems

    tests_ok = None
    if not args.skip_tests:
        proc = subprocess.run(
            [ "python", "-m", "pytest", "-q", "tests" ],
            cwd=Path(__file__).resolve().parent.parent,
            text=True,
            capture_output=True,
        )
        tests_ok = proc.returncode == 0
        if proc.returncode != 0:
            problems.append("test suite failed")
            print(proc.stdout)
            print(proc.stderr)

    result = {
        "ok": not problems,
        "static_ok": not static_problems,
        "mongo_ok": mongo_ok,
        "tests_ok": tests_ok,
        "problems": problems,
        "expected": {
            "databases": manifest["database_count"],
            "collections": manifest["collection_count"],
            "documents": manifest["document_count"],
            "drift_seed": "20261228",
            "frozen_tasks": 4601,
            "unstable_tasks": 1078,
        },
    }
    write_json(args.out, result)
    print(json.dumps(result, indent=1))
    if problems:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
