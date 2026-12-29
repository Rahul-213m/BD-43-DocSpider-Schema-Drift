"""Choose one seeded drift per DocSpider database.

The unit of drift is one field of one collection inside one database, applied to
a seeded subset of that collection's documents, with the whole database copied to
`<db>__drift`. That keeps the pre-drift database untouched (the paired design
needs both states) and keeps a scenario's blast radius inside one database.

Choices, each with the alternative it rejects:

* Target collection = the one the most gold queries read. Drifting a collection
  nobody queries produces a scenario with zero affected tasks, which measures
  nothing. Alternative rejected: random collection, which spends scenarios on
  collections with no questions.
* Target field = the queried top-level field with the most query references,
  present in at least half the documents, with one dominant scalar type.
  Alternative rejected: any field present in the collection - most fields are
  never read by any question, so the drift would be invisible by construction.
* Operation = the four implemented families, assigned by cycling through a
  seeded shuffle of the databases, so each operation lands on about a quarter of
  the databases instead of whatever the hash happens to favour.
* Ratio = HMAC of the seed and the database, uniform in [0.30, 0.70]. The drift
  is partial on purpose: MongoDB collections are routinely mixed-schema, and a
  drift that rewrote every document would let a query pass by accident on the
  untouched remainder only in the other direction.

Everything here is a pure function of (seed, inventory, pipelines) and is written
out as JSON so it can be recomputed and compared.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import random
from collections import Counter, defaultdict

SCALAR = {"int", "long", "double", "string", "bool", "date", "decimal", "objectId"}
NUMERIC = {"int", "long", "double", "decimal"}
PARENTS = ["meta", "attrs", "details", "info"]
OPS = ["rename", "renest", "retype", "remove"]


def h(seed: str, *parts) -> bytes:
    return hmac.new(seed.encode(), "|".join(map(str, parts)).encode(), hashlib.sha256).digest()


def referenced_fields(pipeline):
    """Top-level field names a pipeline reads, per collection it reads them from."""
    head, others = set(), defaultdict(set)

    def add_str(s, target):
        if isinstance(s, str) and s.startswith("$") and not s.startswith("$$"):
            p = s[1:].split(".")[0]
            if p and not p.startswith("__drift"):
                target.add(p)

    def walk(v, target, key_is_path=False):
        if isinstance(v, dict):
            for k, x in v.items():
                if k.startswith("$") and k not in ("$lookup", "$unionWith"):
                    walk(x, target)
                elif key_is_path and not k.startswith("$"):
                    if not k.startswith("__drift"):
                        target.add(k.split(".")[0])
                    walk(x, target)
                else:
                    walk(x, target)
        elif isinstance(v, list):
            for x in v:
                walk(x, target)
        elif isinstance(v, str):
            add_str(v, target)

    for st in pipeline:
        if not isinstance(st, dict) or not st:
            continue
        name, body = next(iter(st.items()))
        if name in ("$match", "$sort", "$project", "$addFields", "$unset", "$group"):
            walk(body, head, key_is_path=(name in ("$match", "$sort")))
        elif name == "$lookup" and isinstance(body, dict):
            walk(body.get("localField"), head)
            if isinstance(body.get("localField"), str):
                head.add(body["localField"].split(".")[0])
            if isinstance(body.get("foreignField"), str):
                others[body.get("from")].add(body["foreignField"].split(".")[0])
            walk(body.get("let"), head)
            if isinstance(body.get("pipeline"), list):
                for s2 in body["pipeline"]:
                    walk(s2, others[body.get("from")], key_is_path=False)
        elif name == "$unwind":
            p = body if isinstance(body, str) else (body or {}).get("path")
            add_str(p, head)
        else:
            walk(body, head)
    return head, others


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", default="20261228")
    ap.add_argument("--pipelines", default="out/gold_pipelines.json")
    ap.add_argument("--inventory", default="out/field_inventory.json")
    ap.add_argument("--out", default="out/drift_plan.json")
    args = ap.parse_args()

    pipes = json.load(open(args.pipelines))
    inv = {(r["db_id"], r["coll"]): r for r in json.load(open(args.inventory))}

    # how many queries read each (db, coll), and which fields they read there
    qcount = Counter()
    fields_read = defaultdict(Counter)
    for rec in pipes:
        db, head = rec["db_id"], rec["coll"]
        qcount[(db, head)] += 1
        hf, others = referenced_fields(rec["pipeline"])
        for f in hf:
            fields_read[(db, head)][f] += 1
        for coll, fs in others.items():
            if coll:
                qcount[(db, coll)] += 0
                for f in fs:
                    fields_read[(db, coll)][f] += 1

    dbs = sorted({r["db_id"] for r in pipes})
    order = list(dbs)
    random.Random(args.seed).shuffle(order)
    op_of = {db: OPS[i % len(OPS)] for i, db in enumerate(order)}

    plans, skipped = [], []
    for db in dbs:
        cands = [(c, n) for (d, c), n in qcount.items() if d == db]
        if not cands:
            skipped.append({"db_id": db, "reason": "no queried collection"})
            continue
        cands.sort(key=lambda t: (-t[1], t[0]))
        op = op_of[db]
        chosen = None
        for coll, _n in cands:
            rec = inv.get((db, coll))
            if not rec or rec["error"] or not rec["n_docs"]:
                continue
            n_docs = rec["n_docs"]
            existing = set(rec["fields"])
            best = None
            for f, types in rec["fields"].items():
                if f == "_id" or f.startswith("__drift"):
                    continue
                present = sum(types.values())
                if present / n_docs < 0.5:
                    continue
                refs = fields_read[(db, coll)].get(f, 0)
                if refs < 1:
                    continue
                dom_t, dom_n = max(types.items(), key=lambda kv: kv[1])
                if dom_n / present < 0.9:
                    continue
                if dom_t not in SCALAR:
                    continue
                if op == "retype" and dom_t not in NUMERIC:
                    continue
                if op == "renest":
                    parent = next((p for p in PARENTS if p not in existing), None)
                    if parent is None:
                        continue
                score = (refs, present / n_docs)
                if best is None or score > best[0]:
                    best = (score, f, dom_t, present / n_docs, refs)
            if best is None:
                continue
            (score, f, dom_t, rate, refs) = best
            u = int.from_bytes(h(args.seed, "ratio", db, coll, f), "big") / 2**256
            ratio = round(0.30 + 0.40 * u, 3)
            plan = {
                "db_id": db,
                "coll": coll,
                "op": op,
                "field": f,
                "field_type": dom_t,
                "presence": round(rate, 4),
                "query_refs": refs,
                "ratio": ratio,
                "queries_on_collection": qcount[(db, coll)],
                "drift_db": db + "__drift",
            }
            if op == "rename":
                new = f + "_c"
                while new in existing:
                    new += "_c"
                plan["new_field"] = new
            elif op == "renest":
                plan["parent"] = next(p for p in PARENTS if p not in existing)
                plan["new_path"] = plan["parent"] + "." + f
            elif op == "retype":
                plan["from_type"] = dom_t
                plan["to_type"] = "string"
            chosen = plan
            break
        if chosen is None:
            skipped.append({"db_id": db, "reason": "no eligible field on a queried collection"})
        else:
            plans.append(chosen)

    json.dump({"seed": args.seed, "plans": plans, "skipped": skipped},
              open(args.out, "w"), indent=1, sort_keys=True)
    print(f"{len(plans)} drift plans over {len(dbs)} databases, {len(skipped)} databases without a plan")
    print("ops:", Counter(p["op"] for p in plans).most_common())
    print("field types:", Counter(p["field_type"] for p in plans).most_common())
    print("ratio range:", min(p["ratio"] for p in plans), "-", max(p["ratio"] for p in plans))
    print("queries on drifted collection (upper bound on affected):",
          sum(p["queries_on_collection"] for p in plans), "of", len(pipes))
    if skipped:
        print("skipped:", Counter(s["reason"] for s in skipped).most_common())
    print("\nfirst 6 plans:")
    for p in plans[:6]:
        print(" ", p["db_id"], p["coll"], p["op"], p["field"], p.get("new_field") or p.get("new_path") or p.get("to_type"), p["ratio"])


if __name__ == "__main__":
    main()
