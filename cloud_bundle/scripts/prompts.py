from __future__ import annotations

import csv
from pathlib import Path

from common import REFERENCE_DIR, read_json

DATASET_DIR = REFERENCE_DIR / "dataset"


def load_collections():
    rows = read_json(DATASET_DIR / "collections.json")
    by_db = {}
    for row in rows:
        names = row["collection_names"]
        cols = {i: [] for i in range(len(names))}
        for idx, name in row["column_names"]:
            if name != "_id":
                cols[int(idx)].append(name)
        by_db[row["db_id"]] = [(name, cols.get(i, [])) for i, name in enumerate(names)]
    return by_db


def load_questions():
    out = {}
    for split in ("dev", "train"):
        for row in read_json(DATASET_DIR / f"{split}.json"):
            out[(split, row["question_id"])] = row
    return out


def load_docspider_prompts():
    path = DATASET_DIR / "spider_nosql_dev.csv"
    out = {}
    if not path.exists():
        return out
    with open(path, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh, delimiter=";"):
            out[(row["database"], row["Query"].strip())] = row["Prompt"]
    return out


def schema_prompt(db_id, question, collections):
    lines = [
        "Write only the MongoDB with no explanation for the query using the following schema. "
        "Do not select extra columns that are not explicitly requested.",
        "Schema:",
    ]
    for coll, cols in collections.get(db_id, []):
        lines.append(f"{coll}({', '.join(cols)})")
    lines.extend(["Question:", question])
    return "\n".join(lines)


def build_prompt(task, *, style, questions, collections, docspider_prompts):
    row = questions[(task["split"], task["question_id"])]
    question = row["question"]
    if style == "docspider":
        hit = docspider_prompts.get((task["db_id"], question.strip()))
        if hit:
            return hit
    return schema_prompt(task["db_id"], question, collections)


def load_tasks(split="all", style="core"):
    frozen = read_json(REFERENCE_DIR / "frozen/frozen_tasks.json")
    questions = load_questions()
    collections = load_collections()
    docspider = load_docspider_prompts()
    tasks = []
    for rec in frozen["records"]:
        if split != "all" and rec["split"] != split:
            continue
        row = questions.get((rec["split"], rec["question_id"]))
        if row is None:
            continue
        task = {
            "task_id": f"{rec['split']}:{rec['question_id']}",
            "split": rec["split"],
            "question_id": rec["question_id"],
            "db_id": rec["db_id"],
            "coll": rec["coll"],
            "op": rec["op"],
            "field": rec["field"],
            "affected": rec["affected"],
            "unstable": rec["unstable"],
            "question": row["question"],
        }
        task["prompt"] = build_prompt(task, style=style, questions=questions,
                                      collections=collections, docspider_prompts=docspider)
        tasks.append(task)
    return tasks
