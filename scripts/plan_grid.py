"""One field per database that all four operators can act on, for the level grid.

The brief asks for a queried numeric field where possible, so the same field can
carry rename, renest, retype and remove at every level and the four operators stay
comparable. Numeric is only required by `retype` (numbers to strings), so requiring
it for all four costs only the databases that have no queried numeric field at all;
those are logged and fall back to the most-queried scalar field.

Levels are nested by construction: a document is drifted when
`HMAC(seed, db, coll, _id) < level/100`, so the 10% set is a subset of the 30% set
and that a subset of the 50% set. Nothing separate needs to be stored.
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter

sys.path.insert(0, "scripts")
from plan_drift import NUMERIC, SCALAR, referenced_fields  # noqa: E402

OPS = ["rename", "renest", "retype", "remove"]
LEVELS = [0, 10, 30, 50]


def main():
    out_dir = "results/task4-grid"
    os.makedirs(out_dir, exist_ok=True)
    pipes = json.load(open("out/gold_pipelines.json"))
    inv = {(r["db_id"], r["coll"]): r for r in json.load(open("out/field_inventory.json"))}

    qcount, fields_read = Counter(), {}
    for rec in pipes:
        db, head = rec["db_id"], rec["coll"]
        qcount[(db, head)] += 1
        hf, others = referenced_fields(rec["pipeline"])
        for f in hf:
            fields_read.setdefault((db, head), Counter())[f] += 1
        for coll, fs in others.items():
            if coll:
                for f in fs:
                    fields_read.setdefault((db, coll), Counter())[f] += 1

    dbs = sorted({r["db_id"] for r in pipes})
    plans, fallbacks, impossible = [], [], []
    for db in dbs:
        cands = sorted(((c, n) for (d, c), n in qcount.items() if d == db), key=lambda t: (-t[1], t[0]))
        best_num, best_any = None, None
        for coll, _n in cands:
            rec = inv.get((db, coll))
            if not rec or rec["error"] or not rec["n_docs"]:
                continue
            n_docs = rec["n_docs"]
            for f, types in rec["fields"].items():
                if f == "_id" or f.startswith("__drift"):
                    continue
                present = sum(types.values())
                if present / n_docs < 0.5:
                    continue
                refs = fields_read.get((db, coll), {}).get(f, 0)
                if refs < 1:
                    continue
                dom_t, dom_n = max(types.items(), key=lambda kv: kv[1])
                if dom_n / present < 0.9 or dom_t not in SCALAR:
                    continue
                cand = {"db_id": db, "coll": coll, "field": f, "field_type": dom_t,
                        "presence": round(present / n_docs, 4), "query_refs": refs,
                        "queries_on_collection": qcount[(db, coll)]}
                score = (refs, present / n_docs)
                if dom_t in NUMERIC and (best_num is None or score > best_num[0]):
                    best_num = (score, cand)
                if best_any is None or score > best_any[0]:
                    best_any = (score, cand)
        pick = best_num or best_any
        if pick is None:
            impossible.append({"db_id": db, "reason": "no queried scalar field on a queried collection"})
            continue
        plan = dict(pick[1])
        if best_num is None:
            fallbacks.append({"db_id": db, "coll": plan["coll"], "field": plan["field"],
                              "field_type": plan["field_type"],
                              "reason": "no queried numeric field; retype not applicable"})
        existing = set(inv[(db, plan["coll"])]["fields"])
        if plan["field_type"] in NUMERIC:
            plan["from_type"] = plan["field_type"]
            plan["to_type"] = "string"
        plan["new_field"] = plan["field"] + "_c"
        while plan["new_field"] in existing:
            plan["new_field"] += "_c"
        plan["parent"] = next((p for p in ("meta", "attrs", "details", "info") if p not in existing), "meta")
        plan["new_path"] = plan["parent"] + "." + plan["field"]
        plans.append(plan)

    json.dump({"seed": "20261228", "levels": LEVELS, "ops": OPS, "plans": plans,
               "fallbacks": fallbacks, "impossible": impossible},
              open(f"{out_dir}/plan_grid.json", "w"), indent=1, sort_keys=True)
    print(f"{len(plans)} databases with a grid plan, {len(fallbacks)} fell back to a non-numeric field, "
          f"{len(impossible)} impossible")
    print("field types:", Counter(p["field_type"] for p in plans).most_common())
    print("scenarios:", len(plans) * len(OPS) * (len(LEVELS) - 1), "drifted +", len(plans), "at level 0")
    if fallbacks:
        print("fallbacks:", [(f["db_id"], f["field_type"]) for f in fallbacks[:6]])
    if impossible:
        print("impossible:", [i["db_id"] for i in impossible][:6])


if __name__ == "__main__":
    main()
