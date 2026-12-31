"""Build prompts.jsonl for Kaggle model generation.

Reads frozen tasks + gold answers + dataset + collections schema.
Emits one record per scoreable dev task with prompt, hash, and unstable flags.
Does not touch MongoDB. No model inference here.

Prompt contract:
  - `prompt` is the Mistral-style base prompt (instruction + schema + question).
  - Llama/Qwen3 re-format using `question` + `schema` in generate.py.
  - `hash` is sha256 of `prompt`.
  - Unstable flags are identical for all models and drift levels:
      observed = results actually differed (repeat / copy / tie check)
      potential = static risk only (order op / tie risk / nested sort)
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

FROZEN_TASKS = ROOT / "results/revision/frozen/frozen_tasks.json"
FROZEN_GOLD = ROOT / "results/revision/frozen/gold_answers_frozen.json"
UNSTABLE_FLAGS = ROOT / "results/revision/frozen/unstable_flags.json"
DATASET_DIR = ROOT.parent.parent / "docspider-main" / "docspider_ground_truth_dataset"
COLLECTIONS = DATASET_DIR / "collections.json"
DEV_JSON = DATASET_DIR / "dev.json"
TRAIN_JSON = DATASET_DIR / "train.json"
OUT = ROOT / "kaggle_runner/prompts.jsonl"

MISTRAL_INSTRUCTION = (
    "Write only the MongoDB with no explanation for the query using the "
    "following schema. Do not select extra columns that are not explicitly requested."
)

OBS_PAT = ("pristine_repeat_diff", "undrifted_copy_diff", "sort_tie_on_drift")
POT_PAT = ("order_dependent_operator", "sort_tie_risk", "nested_sort_unverified")
PRIORITY = [
    "pristine_repeat_diff",
    "undrifted_copy_diff",
    "sort_tie_on_drift",
    "order_dependent_operator",
    "sort_tie_risk",
    "nested_sort_unverified",
]


def classify_unstable(reasons):
    has_obs = any(any(p in r for p in OBS_PAT) for r in reasons)
    return "observed" if has_obs else "potential"


def primary_cause(reasons):
    for p in PRIORITY:
        if any(p in r for r in reasons):
            return p
    return "stable"


def load_collections_schema():
    """Return {db_id: schema_text} with the full original schema of ALL collections."""
    data = json.loads(COLLECTIONS.read_text(encoding="utf-8"))
    by_db = {}
    for entry in data:
        db_id = entry["db_id"]
        coll_names = entry["collection_names"]
        col_entries = entry["column_names"]
        # col_entries: [coll_index, field_name]
        fields_by_coll = {i: [] for i in range(len(coll_names))}
        for ci, fname in col_entries:
            fields_by_coll.setdefault(int(ci), []).append(fname)
        lines = []
        for i, name in enumerate(coll_names):
            fields = [f for f in fields_by_coll.get(i, []) if f != "_id"]
            lines.append(f"{name}({', '.join(fields)})")
        by_db[db_id] = "\n".join(lines)
    return by_db


def load_questions():
    q = {}
    for split, path in (("dev", DEV_JSON), ("train", TRAIN_JSON)):
        for row in json.loads(path.read_text(encoding="utf-8")):
            q[(split, row["question_id"])] = row["question"]
    return q


def load_gold():
    g = {}
    for row in json.loads(FROZEN_GOLD.read_text(encoding="utf-8")):
        g[(row["split"], row["question_id"])] = row
    return g


def load_unstable():
    flags = json.loads(UNSTABLE_FLAGS.read_text(encoding="utf-8"))["flags"]
    out = {}
    for key, v in flags.items():
        split, qid = key.split(":")
        out[(split, int(qid))] = v
    return out


def mistral_prompt(schema, question):
    return (
        f"{MISTRAL_INSTRUCTION}\nSchema:\n{schema}\nQuestion:\n{question}\n"
    )


def build_prompt(schema, question, model):
    if model == "mistral":
        return mistral_prompt(schema, question)
    # Llama / Qwen3: eval_model.py style with few-shot examples
    examples = [
        {"question": "Show name, country, age for all singers ordered by age from the oldest to the youngest.",
         "query": "db.singer.find({}, { Name: 1, Country: 1, Age: 1 }).sort({ Age: -1 })"},
        {"question": "What is the average, minimum, and maximum age of all singers from France?",
         "query": "db.singer.aggregate([ { $match: { Country: 'France' } }, { $group: { _id: null, average_age: { $avg: '$Age' }, min_age: { $min: '$Age' }, max_age: { $max: '$Age' } } }, { $project: { average_age: 1, min_age: 1, max_age: 1 } } ])"},
        {"question": "Which year has most number of concerts?",
         "query": "db.concert.aggregate([ { $group: { _id: '$Year', numConcerts: { $sum: 1 } } }, { $sort: { numConcerts: -1 } }, { $limit: 1 }, { $project: { _id: 1 } } ])"},
    ]
    parts = [
        "You write MongoDB shell queries. Answer with one query and nothing else.",
        "",
        "Schema:",
        schema,
        "",
        "Examples:",
    ]
    for ex in examples:
        parts.append(f"Question: {ex['question']}")
        parts.append(ex["query"])
        parts.append("")
    parts.append(f"Question: {question}")
    parts.append("Query:")
    return "\n".join(parts)


def main():
    schemas = load_collections_schema()
    questions = load_questions()
    gold = load_gold()
    unstable_map = load_unstable()

    tasks = json.loads(FROZEN_TASKS.read_text(encoding="utf-8"))["records"]

    # Keep only scoreable dev tasks (gold error == null).
    dev_tasks = [t for t in tasks if t["split"] == "dev"]
    dev_tasks = [t for t in dev_tasks if gold.get((t["split"], t["question_id"]), {}).get("error") is None]

    # No gold query may enter any prompt: assert question != gold query text.
    dev_rows = json.loads(DATASET_DIR.joinpath("dev.json").read_text(encoding="utf-8"))
    gold_queries = {("dev", t["question_id"]): t.get("query", "") for t in dev_rows}

    OUT.parent.mkdir(parents=True, exist_ok=True)
    records = []
    for t in dev_tasks:
        key = (t["split"], t["question_id"])
        db_id = t["db_id"]
        question = questions[key]
        schema = schemas.get(db_id, "")
        prompt = mistral_prompt(schema, question)
        # Safety: prompt must not contain the gold query text.
        gq = gold_queries.get(key, "")
        if gq and gq in prompt:
            raise SystemExit(f"GOLD QUERY LEAKED INTO PROMPT for {key}")
        u = unstable_map.get(key, {})
        reasons = u.get("reasons", [])
        utype = classify_unstable(reasons) if u.get("unstable") else "stable"
        records.append({
            "id": f"{t['split']}:{t['question_id']}",
            "database": db_id,
            "question": question,
            "schema": schema,
            "prompt": prompt,
            "hash": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
            "split": t["split"],
            "op": t["op"],
            "coll": t["coll"],
            "field": t["field"],
            "lossy": bool(t.get("lossy")),
            "unstable": bool(u.get("unstable")),
            "unstable_type": utype,
            "primary_cause": primary_cause(reasons) if u.get("unstable") else "stable",
            "n_gold": t.get("n_gold"),
        })

    with open(OUT, "w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    # Print stats (item 2 from the request)
    all_tasks = json.loads(FROZEN_TASKS.read_text(encoding="utf-8"))["records"]
    unst = [r for r in all_tasks if r["unstable"]]
    obs = [r for r in unst if classify_unstable(r["unstable_reasons"]) == "observed"]
    pot = [r for r in unst if classify_unstable(r["unstable_reasons"]) == "potential"]
    stable = [r for r in all_tasks if not r["unstable"]]

    print("=== Unstable flags (identical for all models and drift levels) ===")
    print(f"Total tasks: {len(all_tasks)} (dev 614, train {len(all_tasks)-614})")
    print(f"Stable: {len(stable)} (dev {sum(1 for r in stable if r['split']=='dev')}, train {sum(1 for r in stable if r['split']=='train')})")
    print(f"Observed: {len(obs)} (dev {sum(1 for r in obs if r['split']=='dev')}, train {sum(1 for r in obs if r['split']=='train')})")
    print(f"Potential-only: {len(pot)} (dev {sum(1 for r in pot if r['split']=='dev')}, train {sum(1 for r in pot if r['split']=='train')})")
    print()
    print("=== Dev scoreable tasks in prompts.jsonl ===")
    print(f"Count: {len(records)}")
    obs_dev = sum(1 for r in records if r["unstable_type"] == "observed")
    pot_dev = sum(1 for r in records if r["unstable_type"] == "potential")
    stab_dev = sum(1 for r in records if r["unstable_type"] == "stable")
    print(f"Stable: {stab_dev}, Observed: {obs_dev}, Potential: {pot_dev}")
    print(f"Wrote {len(records)} records -> {OUT}")


if __name__ == "__main__":
    main()
