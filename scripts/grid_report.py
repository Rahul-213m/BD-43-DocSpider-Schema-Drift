"""The level grid, reported with the share that was actually drifted.

Every cell carries the actual share next to the target, because a collection with
four documents cannot hit 10%: the hash picks documents, it does not round. A cell
whose actual share is far from its target is not a 10% cell, and the table says so
rather than letting a reader assume it.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict


def acc(tasks, key):
    n = len(tasks)
    return (sum(1 for t in tasks if t[key] == "same") / n) if n else None


def main():
    rows = [json.loads(l) for l in open("results/task4-grid/grid.jsonl")]
    rows = [r for r in rows if r.get("tasks")]
    levels = sorted({r["level"] for r in rows})
    ops = ["rename", "renest", "retype", "remove"]

    print("## By level\n")
    print("| level | scenarios | tasks | actual share (min/mean/max) | stale pub | stale ours | aware pub | aware ours |")
    print("| ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |")
    for lv in levels:
        sub = [r for r in rows if r["level"] == lv]
        ts = [t for r in sub for t in r["tasks"]]
        sh = [r["actual_share"] for r in sub if r["actual_share"] is not None]
        print(f"| {lv}% | {len(sub)} | {len(ts)} | {min(sh):.3f} / {sum(sh)/len(sh):.3f} / {max(sh):.3f} "
              f"| {acc(ts,'stale_pub'):.2%} | {acc(ts,'stale_ours'):.2%} "
              f"| {acc(ts,'aware_pub'):.2%} | {acc(ts,'aware_ours'):.2%} |")

    print("\n## By operator and level\n")
    print("| operator | level | scenarios | tasks | actual share (mean) | stale pub | stale ours | aware pub | aware ours |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for op in ops:
        for lv in levels:
            sub = [r for r in rows if r["level"] == lv and r["op"] == op]
            if not sub:
                continue
            ts = [t for r in sub for t in r["tasks"]]
            sh = [r["actual_share"] for r in sub if r["actual_share"] is not None]
            print(f"| {op} | {lv}% | {len(sub)} | {len(ts)} | {sum(sh)/len(sh):.3f} "
                  f"| {acc(ts,'stale_pub'):.2%} | {acc(ts,'stale_ours'):.2%} "
                  f"| {acc(ts,'aware_pub'):.2%} | {acc(ts,'aware_ours'):.2%} |")

    print("\n## How far the actual share missed its target\n")
    miss = defaultdict(list)
    for r in rows:
        if r["actual_share"] is None:
            continue
        miss[r["level"]].append(abs(r["actual_share"] - r["target_share"]))
    for lv in levels:
        d = miss[lv]
        print(f"- {lv}%: {sum(1 for x in d if x > 0.05)} of {len(d)} scenarios off by more than "
              f"5 points, {sum(1 for x in d if x > 0.10)} by more than 10, worst {max(d):.3f}")
    small = {(r["db_id"], r["coll"]) for r in rows if r["n_docs"] and r["n_docs"] < 20}
    allc = {(r["db_id"], r["coll"]) for r in rows}
    print(f"- collections under 20 documents: {len(small)} of {len(allc)}")
    print(f"\nscenarios with tasks: {len(rows)}; databases: {len({r['db_id'] for r in rows})}; "
          f"operators: {dict(Counter(r['op'] for r in rows))}")


if __name__ == "__main__":
    main()
