from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

BUNDLE_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = BUNDLE_ROOT / "data"
REFERENCE_DIR = BUNDLE_ROOT / "reference"
RESULTS_DIR = BUNDLE_ROOT / "results"
URI = os.environ.get("MONGODB_URI", "mongodb://127.0.0.1:27017")


def read_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def read_jsonl(path):
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield json.loads(line)


def write_json(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1, sort_keys=True)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def task_id(split, question_id):
    return f"{split}:{question_id}"


def wait_for_mongo(client, timeout_s=60):
    deadline = time.time() + timeout_s
    last = None
    while time.time() < deadline:
        try:
            client.admin.command("ping")
            return
        except Exception as exc:
            last = exc
            time.sleep(1)
    raise RuntimeError(f"MongoDB is not reachable: {last}")
