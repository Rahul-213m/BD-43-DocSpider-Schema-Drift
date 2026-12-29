"""Recompute affected-task detection with the fixed resolver and report the delta.

Reads only the artefacts already on disk (pipelines, drift plan, scored tasks) and
touches no database. Writes to results/task1-affected/, not over out/.

The scored task list in out/tasks.json was produced with the old detector, so its
`affected` flag is the old answer. This script does not rewrite that file: it
reports what changes, so the accuracy tables can be re-run deliberately.
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter

sys.path.insert(0, "scripts")
from affected import field_reads, reads_field  # noqa: E402
from run_scenario import references_legacy  # noqa: E402

OUT = "results/task1-affected"


def main():
    os.makedirs(OUT, exist_ok=True)
    pipes = {(p["split"], p["question_id"]): p for p in json.load(open("out/gold_pipelines.json"))}
    plan = {p["db_id"]: p for p in json.load(open("out/drift_plan.json"))["plans"]}
    tasks = [t for r in json.load(open("out/tasks.json")) for t in r["tasks"]]

    rows = []
    for t in tasks:
        rec = pipes.get((t["split"], t["question_id"]))
        p = plan.get(t["db_id"])
        if not rec or not p:
            continue
        old = bool(references_legacy(rec["pipeline"], p["coll"], p["field"]))
        new = reads_field(rec["pipeline"], rec["coll"], p["coll"], p["field"])
        if old == new:
            continue
        rows.append({
            "db_id": t["db_id"], "split": t["split"], "question_id": t["question_id"],
            "coll": rec["coll"], "op": p["op"], "field": p["field"],
            "old_affected": old, "new_affected": new,
            "was_biting": t["stale"]["ours"] != "same",
            "reads": sorted(f"{c}.{pa}" for c, pa in field_reads(rec["pipeline"], rec["coll"])
                            if c == p["coll"] and pa),
        })

    gained = [r for r in rows if r["new_affected"] and not r["old_affected"]]
    lost = [r for r in rows if r["old_affected"] and not r["new_affected"]]
    total_old = sum(1 for t in tasks if t["affected"])
    total_new = total_old + len(gained) - len(lost)

    summary = {
        "tasks_scored": len(tasks),
        "affected_old": total_old,
        "affected_new": total_new,
        "gained": len(gained),
        "lost": len(lost),
        "gained_by_op": dict(Counter(r["op"] for r in gained)),
        "lost_by_op": dict(Counter(r["op"] for r in lost)),
        "gained_were_biting": sum(1 for r in gained if r["was_biting"]),
        "lost_were_biting": sum(1 for r in lost if r["was_biting"]),
        "databases_touched": len({r["db_id"] for r in rows}),
    }
    # The per-task verdicts in out/tasks.json were produced by real runs and are
    # unaffected by this fix; only membership of the affected set changes. So the
    # affected-set averages can be recomputed here rather than re-executed.
    newflag = {(r["split"], r["question_id"]): r["new_affected"] for r in rows}
    def is_affected(t):
        return newflag.get((t["split"], t["question_id"]), t["affected"])
    aff = [t for t in tasks if is_affected(t)]
    bit = [t for t in aff if t["stale"]["ours"] != "same"]
    def acc(sub, ctl, met):
        c = Counter(t[ctl][met] for t in sub)
        return {"n": len(sub), "same": c["same"], "diff": c["diff"], "hard": c["hard"],
                "acc": c["same"] / len(sub) if sub else None}
    recomputed = {"affected": len(aff), "biting": len(bit),
                  "stale_pub": acc(aff, "stale", "pub"), "stale_ours": acc(aff, "stale", "ours"),
                  "aware_pub": acc(aff, "aware", "pub"), "aware_ours": acc(aff, "aware", "ours"),
                  "biting_stale_ours": acc(bit, "stale", "ours")}
    summary["recomputed_from_same_verdicts"] = recomputed
    json.dump({"summary": summary, "changes": rows}, open(f"{OUT}/affected_delta.json", "w"), indent=1)

    L = ["# Task 1: affected-task detection, before and after", ""]
    L.append("The old detector treated every field path in a pipeline as a path on the")
    L.append("pipeline's head collection. The new one (`scripts/affected.py`) resolves")
    L.append("each path to the collection it actually belongs to, through `$lookup`")
    L.append("aliases, nested lookups, `$unwind`, `$group` and computed output names.")
    L.append("")
    L.append("| measure | value |")
    L.append("| --- | ---: |")
    for k, v in summary.items():
        L.append(f"| {k} | {v} |")
    L.append("")
    r = summary["recomputed_from_same_verdicts"]
    L.append("## Affected-set figures, recomputed with the corrected membership")
    L.append("")
    L.append("The per-task verdicts were produced by real runs and do not change; only")
    L.append("which tasks count as affected changes. These are recomputed from the same")
    L.append("verdicts, not re-executed. out/tasks.json still carries the old flags.")
    L.append("")
    L.append("| set | n | stale (published) | stale (ours) | aware (published) | aware (ours) |")
    L.append("| --- | ---: | ---: | ---: | ---: | ---: |")
    L.append(f"| affected | {r['affected']} | {r['stale_pub']['acc']:.2%} | {r['stale_ours']['acc']:.2%} "
             f"| {r['aware_pub']['acc']:.2%} | {r['aware_ours']['acc']:.2%} |")
    L.append("")
    L.append(f"Biting tasks under the corrected definition: **{r['biting']}**, on which stale "
             f"scores {r['biting_stale_ours']['same']} of {r['biting_stale_ours']['n']} "
             f"({r['biting_stale_ours']['acc']:.2%}) under our comparator.")
    L.append("")
    L.append("## Tasks now counted as affected that were not")
    L.append("")
    L.append("| database | q | head | drift | reads on the drifted collection |")
    L.append("| --- | ---: | --- | --- | --- |")
    for r in gained[:25]:
        L.append(f"| {r['db_id']} | {r['question_id']} | {r['coll']} | {r['op']} {r['field']} "
                 f"| {', '.join(r['reads'][:3])} |")
    if len(gained) > 25:
        L.append(f"| ... | | | | {len(gained) - 25} more in affected_delta.json |")
    L.append("")
    L.append("## Tasks no longer counted as affected")
    L.append("")
    L.append("| database | q | head | drift |")
    L.append("| --- | ---: | --- | --- |")
    for r in lost[:25]:
        L.append(f"| {r['db_id']} | {r['question_id']} | {r['coll']} | {r['op']} {r['field']} |")
    if len(lost) > 25:
        L.append(f"| ... | | | {len(lost) - 25} more in affected_delta.json |")
    L.append("")
    open(f"{OUT}/SUMMARY.md", "w").write("\n".join(L) + "\n")
    print(json.dumps(summary, indent=1))
    print(f"\nwrote {OUT}/SUMMARY.md and {OUT}/affected_delta.json")


if __name__ == "__main__":
    main()
