"""Run a model over the drift variants and score it.

The harness is deliberately plain, because the thing being measured is the model and
not the plumbing:

  prompt   schema context for the variant + few-shot examples from train + question
  call     one generation per task, temperature 0, one model per run
  save     every prompt and every raw output, before any parsing
  parse    the same JavaScript evaluation the gold queries go through
  score    execute on the variant's database, compare with both comparators
  classify one of six error categories per failure

Backends are named, never assumed: `dummy` for the end-to-end test, `openai` for any
OpenAI-compatible server (vLLM, llama.cpp, TGI). Only `dummy` can run on this machine -
there is no GPU and no torch here - but the real backend is the same code path with a
different transport, and the dummy run proves the path end to end before a model is
ever pointed at it.

Six error categories, assigned in this order:
  syntax        the answer does not parse as a MongoDB call
  execution     it parses and the server rejects it
  collection    it names a collection the database does not have
  field         it references a field the drifted collection does not have
  aggregation   it runs and returns rows, but the wrong ones
  empty         it runs and returns nothing where the gold answer has rows
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time

from pymongo import MongoClient

sys.path.insert(0, "scripts")
from results import deejson, run_pipeline, summarise  # noqa: E402

URI = "mongodb://127.0.0.1:27017"
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Dummy:
    """Deterministic stand-in. Cycles correct / wrong-field / syntax answers so the
    end-to-end test exercises every branch of the taxonomy without a model."""

    name = "dummy"

    def __init__(self, gold):
        self.gold = gold

    def generate(self, prompt, task):
        g = self.gold.get((task["split"], task["question_id"]), "")
        k = task["question_id"] % 3
        if k == 0:
            return g
        if k == 1:
            return re.sub(r"\b[A-Z][A-Za-z_]*\b", "nonexistent_field", g, count=1)
        return "this is not a query"


class OpenAICompat:
    """Any OpenAI-compatible chat endpoint. Base URL, model and key come from config."""

    def __init__(self, base_url, model, api_key=None, max_tokens=512):
        self.name = model
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.max_tokens = max_tokens

    def generate(self, prompt, task):
        import urllib.request
        body = json.dumps({
            "model": self.model,
            "temperature": 0,
            "max_tokens": self.max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }).encode()
        req = urllib.request.Request(
            self.base_url + "/chat/completions", data=body,
            headers={"Content-Type": "application/json",
                     "Authorization": "Bearer " + self.api_key})
        with urllib.request.urlopen(req, timeout=120) as r:
            d = json.loads(r.read())
        return d["choices"][0]["message"]["content"]


def make_backend(kind, cfg, gold):
    if kind == "dummy":
        return Dummy(gold)
    if kind == "openai":
        return OpenAICompat(cfg["base_url"], cfg["model"], cfg.get("api_key"))
    raise SystemExit(f"unknown backend {kind}")


def schema_text(db, coll, sample_docs):
    """The ORIGINAL schema at every drift level: field names and types from the
    pristine collection, which is what a model is handed before any drift."""
    fields = {}
    for doc in sample_docs:
        for k, v in doc.items():
            fields.setdefault(k, type(v).__name__)
    lines = [f"Collection `{coll}` in database `{db}`. Fields:"]
    for k, t in sorted(fields.items()):
        lines.append(f"  {k}: {t}")
    return "\n".join(lines)


def build_prompt(question, schema, examples):
    parts = ["You write MongoDB shell queries. Answer with one query and nothing else.",
             "", schema, "", "Examples:"]
    for ex in examples:
        parts.append(f"Question: {ex['question']}")
        parts.append(ex["query"])
        parts.append("")
    parts.append(f"Question: {question}")
    parts.append("Query:")
    return "\n".join(parts)


def parse_query(text, workdir):
    """Run the answer through the same JavaScript evaluation the gold uses."""
    js = os.path.join(HERE, "scripts", "extract_gold.js")
    src = [{"question_id": 0, "split": "x", "db_id": "x", "query": text}]
    fin = os.path.join(workdir, "in.json")
    fout = os.path.join(workdir, "out.json")
    json.dump(src, open(fin, "w"))
    subprocess.run(["node", js, fin, fout], check=True, capture_output=True)
    return json.load(open(fout))[0]


def classify(pred, gold_digest, db_name, coll_name, client, timeout_ms):
    if pred.get("error") or not pred.get("calls"):
        return "syntax", None
    head = pred["calls"][0]
    if head["coll"] not in client[db_name].list_collection_names():
        return "collection", None
    if head["method"] == "distinct":
        return "syntax", None
    if head["method"] == "aggregate":
        pipeline = head["args"][0] if head["args"] else []
    else:
        from normalise_calls import pipeline_for
        pipeline, err = pipeline_for(pred["calls"])
        if err:
            return "syntax", None
    rows, err = run_pipeline(client[db_name][head["coll"]], deejson(pipeline), timeout_ms=timeout_ms)
    if err:
        if "unknown field" in err.lower() or "path collision" in err.lower():
            return "field", None
        return "execution", None
    got = summarise(rows, keep_id=True)
    if gold_digest is None:
        return "execution", got
    if got["n"] == 0 and gold_digest["n"] > 0:
        return "empty", got
    if got["ordered"] == gold_digest["ordered"] or got["unordered"] == gold_digest["unordered"]:
        return "correct", got
    return "aggregation", got


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", required=True)
    ap.add_argument("--gold", default="out/gold_answers.json")
    ap.add_argument("--dataset",
                    default="/downloads/docspider/docspider-main/docspider_ground_truth_dataset")
    ap.add_argument("--backend", default="dummy")
    ap.add_argument("--config", default="{}")
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--split", default="dev")
    ap.add_argument("--fewshot", type=int, default=3)
    ap.add_argument("--db-suffix", default="")
    ap.add_argument("--timeout-ms", type=int, default=8000)
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    raw_dir = os.path.join(args.out, "raw")
    os.makedirs(raw_dir, exist_ok=True)
    work = tempfile.mkdtemp()

    dev = json.load(open(os.path.join(args.dataset, "dev.json")))
    train = json.load(open(os.path.join(args.dataset, "train.json")))
    qtext = {("dev", d["question_id"]): d["question"] for d in dev}
    goldq = {("dev", d["question_id"]): d["query"] for d in dev}
    goldq.update({("train", t["question_id"]): t["query"] for t in train})
    examples = [{"question": t["question"], "query": t["query"]} for t in train[: args.fewshot]]

    tasks = [t for r in json.load(open(args.tasks)) for t in r["tasks"] if t["split"] == args.split]
    if args.limit:
        tasks = tasks[: args.limit]
    gold = {(g["split"], g["question_id"]): g for g in json.load(open(args.gold))}
    client = MongoClient(URI, serverSelectionTimeoutMS=8000)
    backend = make_backend(args.backend, json.loads(args.config), goldq)

    fp = open(os.path.join(args.out, "prompts.jsonl"), "w")
    fo = open(os.path.join(args.out, "outputs.jsonl"), "w")
    tally, rows = {}, []
    t0 = time.time()
    for i, task in enumerate(tasks):
        q = qtext.get((task["split"], task["question_id"]), "")
        db, coll = task["db_id"], task["coll"]
        schema = schema_text(db, coll, list(client[db][coll].find({}).limit(3)))
        prompt = build_prompt(q, schema, examples)
        fp.write(json.dumps({"question_id": task["question_id"], "prompt": prompt}) + "\n")
        try:
            raw = backend.generate(prompt, task)
        except Exception as exc:  # noqa: BLE001
            raw = f"__backend_error__: {type(exc).__name__}: {exc}"
        fo.write(json.dumps({"question_id": task["question_id"], "raw": raw}) + "\n")
        open(os.path.join(raw_dir, f"q{task['question_id']}.txt"), "w").write(raw)

        pred = (parse_query(raw, work) if not raw.startswith("__backend_error__")
                else {"error": "backend", "calls": []})
        g = gold.get((task["split"], task["question_id"]))
        verdict, got = classify(pred, (g["ours"] if g and not g["error"] else None),
                                db + args.db_suffix, coll, client, args.timeout_ms)
        tally[verdict] = tally.get(verdict, 0) + 1
        rows.append({"question_id": task["question_id"], "db_id": db, "verdict": verdict,
                     "raw": raw[:400], "n": (got or {}).get("n")})
        if (i + 1) % 25 == 0:
            print(f"  {i+1}/{len(tasks)} {time.time()-t0:.0f}s", flush=True)
    fp.close()
    fo.close()
    json.dump(rows, open(os.path.join(args.out, "scored.json"), "w"), indent=1)
    n = len(rows)
    acc = tally.get("correct", 0) / n if n else 0
    print(f"\n{args.backend} on {n} {args.split} tasks in {time.time()-t0:.0f}s")
    print(f"  execution accuracy {acc:.2%}")
    for k in ("syntax", "execution", "collection", "field", "aggregation", "empty"):
        print(f"  {k:12s} {tally.get(k, 0):4d}")
    json.dump({"backend": args.backend, "tasks": n, "accuracy": acc, "tally": tally},
              open(os.path.join(args.out, "summary.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
