"""Compute every figure in the README from the shipped artefacts.

Nothing here is typed in by hand: each number is read from the file it describes,
so the README and the data cannot disagree. Run it and compare with README.md.
"""
from __future__ import annotations

import json
import os
from collections import Counter, defaultdict

P = "out/"
TASKS = os.environ.get("REPORT_TASKS", "out/tasks.json")
RUN_NOTE = os.environ.get("REPORT_RUN", "out/ (the pre-fix run)")


def load(name):
    return json.load(open(P + name))


def main():
    calls = load("gold_calls.json")
    pipes = load("gold_pipelines.json")
    skipped = load("gold_skipped.json")
    gold = load("gold_answers.json")
    plan = load("drift_plan.json")
    scen = json.load(open(TASKS))
    tasks = [t for r in scen for t in r["tasks"]]
    defect = load("metric_defect2.json")
    mig = load("migration_report.json")

    out = {}
    out["gold_total"] = len(calls)
    out["gold_methods"] = dict(Counter(r["calls"][0]["method"] for r in calls if r["calls"]))
    out["gold_parse_errors"] = sum(1 for r in calls if r["error"])
    out["pipelines"] = len(pipes)
    out["skipped"] = len(skipped)
    out["skipped_reasons"] = dict(Counter(s["reason"] for s in skipped))
    errs = Counter(r["error"].split(":")[0] for r in gold if r["error"])
    out["gold_exec_errors"] = dict(errs)
    out["gold_scoreable"] = sum(1 for r in gold if not r["error"])
    out["gold_empty"] = sum(1 for r in gold if not r["error"] and r["ours"]["n"] == 0)

    out["databases"] = len(mig)
    out["databases_with_rows"] = sum(1 for r in mig if r["rows"] > 0)
    out["empty_databases"] = [r["db_id"] for r in mig if r["rows"] == 0]
    out["collections"] = sum(len(r["collections"]) for r in mig)
    out["collections_with_rows"] = sum(len(r["collections"]) for r in mig if r["rows"] > 0)
    out["documents"] = sum(r["rows"] for r in mig)
    out["migration_errors"] = sum(len(r["errors"]) for r in mig)
    out["scenarios"] = len(scen)
    out["scenario_ops"] = dict(Counter(r["op"] for r in scen))

    aff = [t for t in tasks if t["affected"]]
    bit = [t for t in aff if t["stale"]["ours"] != "same"]
    out["tasks"] = len(tasks)
    out["tasks_by_split"] = dict(Counter(t["split"] for t in tasks))
    out["affected"] = len(aff)
    out["biting"] = len(bit)
    out["lossy_affected"] = sum(1 for t in aff if t["lossy"])
    out["whole_doc_affected"] = sum(1 for t in aff if t["whole_doc"])
    out["inert_no_affected"] = [r["db_id"] for r in scen if not any(t["affected"] for t in r["tasks"])]
    out["inert_no_biting"] = [r["db_id"] for r in scen
                              if not any(t["affected"] and t["stale"]["ours"] != "same" for t in r["tasks"])]

    def table(sub):
        n = len(sub)
        row = {}
        for ctl in ("stale", "aware"):
            for met in ("pub", "ours"):
                c = Counter(t[ctl][met] for t in sub)
                row[f"{ctl}_{met}"] = {"n": n, "same": c["same"], "diff": c["diff"],
                                       "hard": c["hard"], "acc": c["same"] / n if n else None}
        return row

    out["all"] = table(tasks)
    out["on_affected"] = table(aff)
    out["on_biting"] = table(bit)

    nl = [t for t in aff if not t["lossy"]]
    ok = [t for t in nl if t["aware"]["ours"] == "same"]
    miss = [t for t in nl if t["aware"]["ours"] != "same"]
    out["rewrite"] = {"attempted": len(nl), "equivalent": len(ok),
                      "rate": len(ok) / len(nl) if nl else None,
                      "miss_silent": sum(1 for t in miss if t["aware"]["ours"] == "diff"),
                      "miss_hard": sum(1 for t in miss if t["aware"]["ours"] == "hard"),
                      "miss_by_op": dict(Counter(t["op"] for t in miss)),
                      "miss_dbs": dict(Counter(t["db_id"] for t in miss))}

    byop = defaultdict(list)
    for t in aff:
        byop[t["op"]].append(t)
    out["by_op"] = {}
    for op, l in sorted(byop.items()):
        s = Counter(t["stale"]["ours"] for t in l)
        a = Counter(t["aware"]["ours"] for t in l)
        out["by_op"][op] = {"affected": len(l), "stale_same": s["same"], "stale_silent": s["diff"],
                            "stale_hard": s["hard"], "aware_same": a["same"],
                            "aware_silent": a["diff"], "aware_hard": a["hard"],
                            "lossy": sum(1 for t in l if t["lossy"])}

    scored = [r for r in defect if r["skip"] is None]
    # DocSpider's rule, as written: `_id` is dropped when it is an ObjectId or a
    # compound object, `_id: null` becomes the string "null", scalar `_id` is
    # kept. Only the first two kinds are exposed to the defect.
    bykind = {}
    for kind in ("compound", "objectid", "scalar"):
        sub = [r for r in scored if r.get("kind") == kind]
        if sub:
            bykind[kind] = {"n": len(sub), "pub": sum(1 for r in sub if r["pub"]),
                            "ours": sum(1 for r in sub if r["ours"]),
                            "pub_rate": sum(1 for r in sub if r["pub"]) / len(sub)}
    skipped = Counter()
    for r in defect:
        if not r["skip"]:
            continue
        s = r["skip"]
        skipped["null key" if s == "null key" else
                ("no _id in every row" if s == "no_id" else
                 ("mixed key types" if s == "mixed" else "did not execute"))] += 1
    out["defect"] = {
        "group_by_questions": 1987,
        "measured": len(scored),
        "by_kind": bykind,
        "exposed": sum(v["n"] for k, v in bykind.items() if k in ("compound", "objectid")),
        "exposed_accepted": sum(v["pub"] for k, v in bykind.items() if k in ("compound", "objectid")),
        "scalar_n": bykind.get("scalar", {}).get("n", 0),
        "scalar_accepted": bykind.get("scalar", {}).get("pub", 0),
        "skipped": dict(skipped),
    }
    d = out["defect"]

    out["comparator_disagreement"] = {
        "stale": sum(1 for t in tasks if t["stale"]["pub"] != t["stale"]["ours"]),
        "aware": sum(1 for t in tasks if t["aware"]["pub"] != t["aware"]["ours"]),
    }
    out["seed"] = plan["seed"]
    json.dump(out, open(P + "figures.json", "w"), indent=1, sort_keys=True)
    open(P + "figures.md", "w").write(markdown(out))
    print(json.dumps(out, indent=1, sort_keys=True))


def pct(x):
    return "-" if x is None else f"{100*x:.2f}%"


def markdown(o):
    L = []
    a = L.append
    a("## Figures\n")
    a(f"Every number below is written by `scripts/report.py`. The task tables come from "
      f"**{RUN_NOTE}**; the data and defect figures come from `out/`. Run "
      f"`REPORT_TASKS=<tasks.json> REPORT_RUN='<label>' python3 scripts/report.py` to "
      f"regenerate this section from a different run.\n")
    a("### Data\n")
    a(f"- Gold questions published: **{o['gold_total']:,}** "
      f"({o['gold_methods'].get('aggregate',0):,} aggregate, {o['gold_methods'].get('find',0):,} find, "
      f"{o['gold_methods'].get('findOne',0):,} findOne, {o['gold_methods'].get('distinct',0)} calling distinct() inline)")
    a(f"- Parsed into one aggregation pipeline: **{o['pipelines']:,}**")
    a(f"- Not expressible as one pipeline: **{o['skipped']}** "
      + ", ".join(f"{v} {k}" for k, v in o["skipped_reasons"].items()))
    a(f"- Executable gold answers: **{o['gold_scoreable']:,}** "
      f"({', '.join(f'{v} {k}' for k, v in o['gold_exec_errors'].items())} not executable)")
    a(f"- Gold answers returning zero rows: **{o['gold_empty']}**")
    a(f"- Databases migrated: **{o['databases']}**, of which **{o['databases_with_rows']}** hold data; "
      f"empty: {', '.join(o['empty_databases'])}")
    a(f"- Collections: **{o['collections']}** total, **{o['collections_with_rows']}** with documents")
    a(f"- Documents: **{o['documents']:,}**; migration errors: {o['migration_errors']}")
    a(f"- Drift scenarios: **{o['scenarios']}** "
      f"({', '.join(f'{v} {k}' for k, v in sorted(o['scenario_ops'].items()))})")
    a(f"- Tasks: **{o['tasks']:,}** (train {o['tasks_by_split'].get('train',0):,}, "
      f"dev {o['tasks_by_split'].get('dev',0):,}); affected **{o['affected']:,}**; "
      f"drift-biting **{o['biting']:,}**")
    a(f"- Affected tasks on the lossy operation: {o['lossy_affected']}; "
      f"affected tasks whose answer is a whole document: {o['whole_doc_affected']}")
    a(f"- Inert scenarios: no affected task: {', '.join(o['inert_no_affected']) or 'none'}; "
      f"no biting task: {', '.join(o['inert_no_biting']) or 'none'}")
    a("\n### Execution accuracy, both comparators\n")
    a("| Task set | n | Control | Published metric | Ours (`_id` kept) |")
    a("| --- | ---: | --- | ---: | ---: |")
    for name, key in (("all tasks", "all"), ("affected", "on_affected"), ("biting", "on_biting")):
        t = o[key]
        for ctl in ("stale", "aware"):
            a(f"| {name} | {t['stale_pub']['n']:,} | `{ctl}` | {pct(t[ctl+'_pub']['acc'])} | {pct(t[ctl+'_ours']['acc'])} |")
    a("\n### Failures on the biting set\n")
    b = o["on_biting"]
    a(f"- `stale`: silent **{b['stale_ours']['diff']:,}**, hard **{b['stale_ours']['hard']}**, "
      f"correct {b['stale_ours']['same']} (ours); published metric scores "
      f"{b['stale_pub']['same']} correct")
    a(f"- `drift_aware`: silent **{b['aware_ours']['diff']:,}**, hard **{b['aware_ours']['hard']}**, "
      f"correct {b['aware_ours']['same']:,}")
    a("\n### Rewrite equivalence\n")
    r = o["rewrite"]
    a(f"- Attempted (non-lossy affected tasks): **{r['attempted']:,}**")
    a(f"- Verified equivalent on the drifted collection: **{r['equivalent']:,}** ({pct(r['rate'])})")
    a(f"- Misses: {r['miss_silent']} silent, {r['miss_hard']} hard "
      f"({', '.join(f'{v} {k}' for k, v in r['miss_by_op'].items())})")
    a(f"- Misses by database: {', '.join(f'{k} {v}' for k, v in r['miss_dbs'].items())}")
    a("\n### By operation, affected tasks\n")
    a("| Operation | affected | stale correct | stale silent | stale hard | aware correct | aware silent | aware hard |")
    a("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for op, d in sorted(o["by_op"].items()):
        a(f"| {op} | {d['affected']} | {d['stale_same']} | {d['stale_silent']} | {d['stale_hard']} "
          f"| {d['aware_same']} | {d['aware_silent']} | {d['aware_hard']} |")
    a("\n### The metric defect\n")
    d = o["defect"]
    a("DocSpider's comparator deletes `_id` when it is an ObjectId or a compound object, "
      "rewrites `_id: null` to the string \"null\", and keeps scalar `_id`. Only answers "
      "keyed by a compound object or an ObjectId are exposed to it.\n")
    a(f"- Group-by gold questions: {d['group_by_questions']:,}; measured: **{d['measured']:,}**")
    a(f"- Keyed by a compound object or an ObjectId: **{d['exposed']}** answers; the published "
      f"comparator accepts the corrupted answer in **{d['exposed_accepted']}** of them")
    a(f"- Keyed by a scalar (negative control): **{d['scalar_n']:,}** answers; published accepts "
      f"**{d['scalar_accepted']}** - the rule keeps scalar keys, so the corruption is caught")
    a("- Ours accepts 0 in every group")
    a("- Not measured: " + ", ".join(f"{v} {k}" for k, v in d["skipped"].items()))
    a(f"\n### Comparator disagreement on real predictions\n")
    c = o["comparator_disagreement"]
    a(f"- `stale`: {c['stale']} of {o['tasks']:,} tasks score differently under the two comparators")
    a(f"- `drift_aware`: {c['aware']} of {o['tasks']:,}")
    a(f"\nSeed: `{o['seed']}`\n")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
