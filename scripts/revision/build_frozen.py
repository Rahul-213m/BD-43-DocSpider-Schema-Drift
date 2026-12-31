"""Assemble frozen task list, delta audit, NA cells and controls summary."""
from __future__ import annotations
import json, collections, hashlib

FROZEN = "results/revision/frozen"

old = {(r["split"], r["question_id"]): r for r in json.load(open("out/gold_answers.json"))}
env = {(r["split"], r["question_id"]): r for r in json.load(open("results/revision/env/gold_answers.json"))}
rep = {(r["split"], r["question_id"]): r for r in json.load(open("results/revision/repro/gold_answers.json"))}
frz = {(r["split"], r["question_id"]): r for r in json.load(open(f"{FROZEN}/gold_answers_frozen.json"))}
oldok = {k for k, v in old.items() if not v["error"]}
envok = {k for k, v in env.items() if not v["error"]}
repok = {k for k, v in rep.items() if not v["error"]}
frzok = {k for k, v in frz.items() if not v["error"]}

def keyrec(k):
    return {"split": k[0], "question_id": k[1], "db_id": frz[k]["db_id"]}

lost = sorted(oldok - envok)
new = sorted(envok - oldok)
extra_rep_fail = sorted(envok - repok)

# 1. delta audit
lost_rows = []
for k in lost:
    f = frz[k]
    lost_rows.append({**keyrec(k), "old_status": "ok", "step0_status": env[k]["error"],
                      "det10s_status": rep[k]["error"], "frozen_status": f["error"] or "ok",
                      "frozen_attempt1_ms": f["attempt1_ms"],
                      "explanation": "10 s cap timeout under Step 0 load; completes at 60 s budget"})
new_rows = []
for k in new:
    f = frz[k]
    new_rows.append({**keyrec(k), "old_status": old[k]["error"], "step0_status": "ok",
                     "frozen_status": f["error"] or "ok", "frozen_attempt1_ms": f["attempt1_ms"],
                     "explanation": "timed out at 10 s in the old 1-vCPU run; completes in milliseconds in this environment"})
extra_rows = []
for k in extra_rep_fail:
    f = frz[k]
    extra_rows.append({**keyrec(k), "step0_status": env[k]["error"], "det10s_status": rep[k]["error"],
                       "frozen_status": f["error"] or "ok", "frozen_attempt1_ms": f["attempt1_ms"],
                       "explanation": "10 s timeout under concurrent workers in the deterministic gold pass; completes at 60 s budget"})
gold_fails = []
for k, r in sorted(frz.items()):
    if r["error"]:
        cls = r.get("timeout_class")
        kind = "structural_timeout" if cls == "structural_timeout" else (
            "malformed_pipeline_operationfailure" if "OperationFailure" in str(r["error"]) else "other")
        gold_fails.append({**keyrec(k), "error": str(r["error"])[:160], "kind": kind,
                           "attempt1_ms": r["attempt1_ms"], "attempt2_ms": r["attempt2_ms"],
                           "explanation": ("times out at 60 s and again at 120 s: structural slow query on flight_4.airlines"
                                           if kind == "structural_timeout" else
                                           "server rejects pipeline argument (not mindable without changing the gold query)")})

# control structural timeouts from run A
runA = json.load(open(f"{FROZEN}/tasks_runA.json"))
runB = json.load(open(f"{FROZEN}/tasks_runB.json"))
ctrl_timeouts = []
for sc in runA:
    for t in sc["tasks"]:
        for c in ("stale", "aware"):
            if "err" in t[c]:
                ctrl_timeouts.append({"db_id": sc["db_id"], "split": t["split"], "question_id": t["question_id"],
                                      "control": c, "err": t[c]["err"][:120],
                                      "timing": t[c + "_timing"]})
delta_audit = {
    "counts": {
        "published_pipelines": len(old),
        "old_reference_executable": len(oldok),
        "old_reference_failed": len(old) - len(oldok),
        "step0_executable": len(envok),
        "step0_failed": len(env) - len(envok),
        "deterministic_10s_executable": len(repok),
        "deterministic_10s_failed": len(rep) - len(repok),
        "frozen_executable": len(frzok),
        "frozen_failed": len(frz) - len(frzok),
        "lost_old_to_step0": len(lost),
        "new_old_to_step0": len(new),
        "step0_vs_deterministic_diff": len(extra_rep_fail),
    },
    "lost_tasks": lost_rows,
    "newly_executable_tasks": new_rows,
    "step0_15_vs_deterministic_16_failed": {
        "extra_failed_in_deterministic_run": extra_rows,
        "keys_failed_in_step0": sorted(f"{k[0]}:{k[1]}" for k in envok.symmetric_difference(envok) ),
        "step0_failed_keys": sorted(f"{k[0]}:{k[1]}" for k, r in env.items() if r["error"]),
        "deterministic_failed_keys": sorted(f"{k[0]}:{k[1]}" for k, r in rep.items() if r["error"]),
    },
    "frozen_failures": gold_fails,
    "control_structural_timeouts": ctrl_timeouts,
    "timeout_rule": {
        "gold": "60 s first attempt (4 workers); single retry of 120 s sequentially on timeout; timeout twice = structural_timeout",
        "controls": "60 s first attempt (4 workers per database); single retry of 120 s on timeout; elapsed recorded per attempt",
        "load_borderline_examples": "the 11 lost tasks finish in 6.7-43.4 s at the 60 s budget; the 47 new tasks finish in 1-52 ms",
    },
}
json.dump(delta_audit, open(f"{FROZEN}/task_delta_audit.json", "w"), indent=1)

# 2. unstable flags file already assembled; ensure metadata
flags = json.load(open(f"{FROZEN}/unstable_flags.json"))
flag_map = flags["flags"]
flags["frozen_tasks_unstable"] = sum(1 for k in frzok
                                     if flag_map.get(f"{k[0]}:{k[1]}", {}).get("unstable"))
json.dump(flags, open(f"{FROZEN}/unstable_flags.json", "w"), indent=1)

# 3. frozen task list flattened with flags and timings
flat = []
for sc in runA:
    for t in sc["tasks"]:
        k = (t["split"], t["question_id"])
        fk = f"{k[0]}:{k[1]}"
        f = flag_map.get(fk, {})
        g = frz[k]
        rec = dict(t)
        rec.update({
            "ratio": sc["ratio"], "n_docs": sc["n_docs"], "n_v2": sc["n_v2"],
            "actual_share": sc["actual_share"],
            "unstable": bool(f.get("unstable")),
            "unstable_reasons": f.get("reasons", []),
            "gold_attempt1_ms": g["attempt1_ms"],
            "gold_attempt2_ms": g.get("attempt2_ms"),
            "gold_timeout_class": g.get("timeout_class"),
        })
        flat.append(rec)
flat.sort(key=lambda r: (r["db_id"], r["split"], r["question_id"]))
json.dump({"seed": "20261228", "tasks": len(flat),
           "unstable": sum(1 for r in flat if r["unstable"]),
           "records": flat}, open(f"{FROZEN}/frozen_tasks.json", "w"), indent=1)
with open(f"{FROZEN}/frozen_tasks.jsonl", "w") as fh:
    for r in flat:
        fh.write(json.dumps(r) + "\n")

# 4. NA cells for the database x operator x level grid
grid = json.load(open("results/task4-grid/plan_grid.json"))
fallback_dbs = {f["db_id"]: f for f in grid["fallbacks"]}
na = []
for p in grid["plans"]:
    db = p["db_id"]
    if db in fallback_dbs:
        for op in grid["ops"]:
            if op == "retype":
                for lvl in (10, 30, 50):
                    na.append({"db_id": db, "op": op, "level": lvl, "status": "NA",
                               "reason": "no queried numeric field; field_type=" + p["field_type"] +
                                         "; retype not applicable (grid fallback)"})
na_cells = {
    "grid": {"databases": len(grid["plans"]), "ops": grid["ops"], "levels": [10, 30, 50],
             "cells": len(grid["plans"]) * len(grid["ops"]) * 3},
    "na_count": len(na),
    "applicable_count": len(grid["plans"]) * len(grid["ops"]) * 3 - len(na),
    "cells": sorted(na, key=lambda r: (r["db_id"], r["op"], r["level"])),
    "note": "grid levels are 10/30/50%; level 0 is the shared pristine baseline, not an operator cell",
}
json.dump(na_cells, open(f"{FROZEN}/na_cells.json", "w"), indent=1)

# 5. controls summary
def summarize(tasks, subset):
    ts = tasks if subset == "all" else [t for t in tasks if t["affected"]] if subset == "affected" else [t for t in tasks if t["affected"] and t["stale"]["ours"] != "same"]
    out = {}
    for ctrl in ("stale", "aware"):
        for m in ("pub", "ours"):
            ok = sum(1 for t in ts if t[ctrl][m] == "same")
            hard = sum(1 for t in ts if t[ctrl][m] == "hard")
            diff = len(ts) - ok - hard
            out[f"{ctrl}_{m}"] = {"correct": ok, "hard": hard, "silent": diff,
                                   "n": len(ts), "accuracy": round(100 * ok / len(ts), 2) if ts else None}
    return out

stable = [t for t in flat if not t["unstable"]]
summ = {}
for label, tasks in (("all", flat), ("stable_only", stable)):
    summ[label] = {s: summarize(tasks, s) for s in ("all", "affected", "biting")}
# actual shares
shares = [r["actual_share"] for r in flat if r["actual_share"] is not None]
by_op = {}
for r in flat:
    by_op.setdefault(r["op"], []).append(r["actual_share"])
share_summary = {
    "scenarios": len({r["db_id"] for r in flat}),
    "min": min(shares), "mean": round(sum(shares) / len(shares), 4), "max": max(shares),
    "by_op": {op: {"n": len(v), "min": min(v), "mean": round(sum(v) / len(v), 4), "max": max(v)}
              for op, v in sorted(by_op.items())},
}
json.dump({"summary": summ, "actual_shares": share_summary},
          open(f"{FROZEN}/controls_summary.json", "w"), indent=1)

with open(f"{FROZEN}/controls_summary.md", "w") as fh:
    fh.write("# Frozen controls summary\n\n")
    fh.write(f"Frozen tasks: **{len(flat)}** across {share_summary['scenarios']} databases (single-seeded drift per database, seed 20261228).\n")
    fh.write(f"Flagged unstable: **{len(flat) - len(stable)}**; stable subset: **{len(stable)}**.\n\n")
    for label, name in (("all", "All frozen tasks"), ("stable_only", "Stable subset (unstable=false)")):
        fh.write(f"## {name}\n\n| Set | n | Control | Metric | Correct | Hard | Silent | Accuracy |\n|---|---:|---|---|---:|---:|---:|---:|\n")
        for s in ("all", "affected", "biting"):
            for key, v in summ[label][s].items():
                ctrl, m = key.split("_")
                fh.write(f"| {s} | {v['n']} | {ctrl} | {m} | {v['correct']} | {v['hard']} | {v['silent']} | {v['accuracy']}% |\n")
        fh.write("\n")
    fh.write("## Actual realised drift shares (single-drift scenarios)\n\n")
    fh.write(f"- scenarios: {share_summary['scenarios']}, min {share_summary['min']}, mean {share_summary['mean']}, max {share_summary['max']}\n")
    for op, v in share_summary["by_op"].items():
        fh.write(f"- {op}: n={v['n']}, min {v['min']}, mean {v['mean']}, max {v['max']}\n")
    fh.write("\n## Structural timeouts\n\n")
    fh.write(f"- gold pipelines: {sum(1 for r in gold_fails if r['kind']=='structural_timeout')} (train 3974, 3975)\n")
    fh.write(f"- control executions (aware rewrites on flight_4): {len(ctrl_timeouts)}\n")
    fh.write("- malformed gold pipelines (OperationFailure): 2 (train 600, 623)\n")
print("built", len(flat), "frozen tasks; unstable", sum(1 for r in flat if r["unstable"]),
      "NA cells", len(na), "gold failures", len(gold_fails), "control timeouts", len(ctrl_timeouts))
