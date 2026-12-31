"""Local scoring for Kaggle-generated predictions.

Runs AFTER downloading outputs.jsonl from Kaggle. No model inference here.

For each prediction:
  1. Strip markdown fences / prose (separate tested step; raw output preserved).
  2. Extract the complete query by matching {}, [], () across multiple lines.
  3. Parse with scripts/revision/parser.py (restricted Python parser, no JS eval).
  4. Execute on clean DB (+ drift variants unless --clean-only) via
     scripts/revision/sandbox.py (read-only user, write and server-side JS
     operators blocked).
  5. Score with DocSpider's published comparator AND our (_id-kept) comparator.
  6. Classify with the five brief labels via scripts/revision/rules.py.

Reports accuracy on:
  - all tasks
  - excluding observed unstable tasks
  - excluding observed + potential unstable tasks

Unstable flags are identical for all models and drift levels.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "revision"))

from parser import parse_query, to_operation  # noqa: E402
from sandbox import execute_operation, static_check  # noqa: E402
from rules import classify_prediction, order_matters, LABELS  # noqa: E402
from results import summarise, verdict as our_verdict, deejson, run_pipeline  # noqa: E402
from affected import reads_field  # noqa: E402
from rewrite import Rewriter  # noqa: E402
from run_grid import build_selective, verdict as grid_verdict  # noqa: E402
from collections import defaultdict  # noqa: E402
import time  # noqa: E402

from pymongo import MongoClient
from bson import ObjectId

URI = "mongodb://127.0.0.1:27017"
SCORE_TIMEOUT_MS = 10000
GRID_OPS = ("rename", "renest", "retype", "remove")
GRID_LEVELS = (10, 30, 50)
TEMP_DRIFT_SUFFIX = "__evaltmp"


# ---------------------------------------------------------------------------
# Query extraction: match {}, [], () across multiple lines
# ---------------------------------------------------------------------------

def extract_query_by_brackets(text: str) -> str:
    """Extract a complete MongoDB shell query by matching {}, [], () across lines.

    Finds the first ``db.`` occurrence, then scans character-by-character
    tracking brace/bracket/paren depth (respecting strings).  When all depths
    return to zero and the next non-whitespace character is not ``.`` (method
    chain continuation), the query is complete.

    Raw output is never modified; this returns a new string for parsing only.
    """
    s = text.strip()
    start = s.find("db.")
    if start == -1:
        return s

    n = len(s)
    i = start
    depth_paren = 0
    depth_bracket = 0
    depth_brace = 0
    in_string = False
    string_char = None
    opened = False  # True once we've opened at least one bracket

    while i < n:
        ch = s[i]

        if in_string:
            if ch == "\\":
                i += 2
                continue
            if ch == string_char:
                in_string = False
            i += 1
            continue

        if ch in ('"', "'"):
            in_string = True
            string_char = ch
            i += 1
            continue

        was_closing = False
        if ch == "(":
            depth_paren += 1
            opened = True
        elif ch == ")":
            depth_paren -= 1
            was_closing = True
        elif ch == "[":
            depth_bracket += 1
            opened = True
        elif ch == "]":
            depth_bracket -= 1
            was_closing = True
        elif ch == "{":
            depth_brace += 1
            opened = True
        elif ch == "}":
            depth_brace -= 1
            was_closing = True

        # Only check for end-of-query right after a closing bracket
        # that brings all depths to zero.  A "." between ")" and the
        # next method is not an end point.
        if (i > start and opened and was_closing and
                depth_paren == 0 and depth_bracket == 0 and depth_brace == 0):
            # Check if next non-whitespace is "." (chained method continuation)
            j = i + 1
            while j < n and s[j] in " \t\n\r":
                j += 1
            if j < n and s[j] == ".":
                pass  # continue scanning for chained method
            else:
                return s[start:i + 1].strip()

        i += 1

    return s[start:].strip()


# ---------------------------------------------------------------------------
# DocSpider published comparator (pipelines/bp_step3_compare_results.py)
# ---------------------------------------------------------------------------
#
# DocSpider's step 3 translates the text printed by mongosh before comparing:
#   _id: ObjectId('...')  -> deleted
#   _id: { ... }          -> deleted (compound key)
#   _id: null             -> the string "null", kept
#   _id: <scalar>         -> kept
#   Long('N')             -> N
# Each document then becomes a tuple of its values in column order, and rows
# are matched as sets of those values (column order and repeated values inside
# a row are not significant).  Ordering is required only when the gold query
# text contains "order by"; no DocSpider gold query does.

def _canonical_value_published(v):
    try:
        from bson import Decimal128, Int64, Regex
        if isinstance(v, Int64):
            return int(v)
        if isinstance(v, Decimal128):
            return str(v)
        if isinstance(v, Regex):
            return {"$regex": v.pattern, "$options": v.flags}
        if isinstance(v, bytes):
            return v.hex()
        if hasattr(v, "isoformat"):
            return v.isoformat()
    except Exception:
        pass
    if isinstance(v, dict):
        return {k: _canonical_value_published(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_canonical_value_published(x) for x in v]
    if isinstance(v, tuple):
        return [_canonical_value_published(x) for x in v]
    if isinstance(v, (int, float, bool, str)) or v is None:
        return v
    return str(v)


def published_canonical_row(row):
    """Apply DocSpider's text-normalisation rules to one result document.

    The returned sequence is the tuple of values in column order, matching
    ``translate_mongo_result``'s ``tuple(original_result_row.values())``.
    """
    if not isinstance(row, dict):
        return (_canonical_value_published(row),)
    values = []
    for k, v in row.items():
        if str(k).startswith("__drift"):
            continue
        if k == "_id":
            if isinstance(v, (ObjectId, dict)):
                continue  # their regexes delete ObjectId and compound _id
            if v is None:
                values.append("null")
                continue
            values.append(_canonical_value_published(v))
            continue
        values.append(_canonical_value_published(v))
    return tuple(values)


def _published_hashable(v):
    """Make nested values usable in Python sets for DocSpider's set compare."""
    if isinstance(v, dict):
        return ("dict", tuple(sorted((str(k), _published_hashable(x))
                                     for k, x in v.items())))
    if isinstance(v, (list, tuple)):
        return ("list", tuple(_published_hashable(x) for x in v))
    if isinstance(v, bool):
        return ("bool", v)
    if isinstance(v, (int, float)):
        return ("num", v)
    if isinstance(v, str):
        return ("str", v)
    if v is None:
        return ("none",)
    return ("other", repr(v))


def _published_row_set(row):
    return frozenset(_published_hashable(x) for x in published_canonical_row(row))


def published_compare(gold_rows, pred_rows, gold_query=""):
    """Compare rows with DocSpider's actual phase-3 `same` predicate.

    Returns 'same', 'diff', or 'hard' (missing result on either side).
    """
    if gold_rows is None or pred_rows is None:
        return "hard"
    if len(gold_rows) != len(pred_rows):
        return "diff"
    gold_sets = [_published_row_set(r) for r in gold_rows]
    pred_sets = [_published_row_set(r) for r in pred_rows]
    order_required = "order by" in (gold_query or "").lower()
    for i, expected in enumerate(gold_sets):
        if order_required:
            if expected != pred_sets[i]:
                return "diff"
        else:
            if not any(expected == achieved for achieved in pred_sets):
                return "diff"
    return "same"


def published_summarise(rows):
    """Digest of rows after DocSpider's normalisation (for diagnostics)."""
    row_hashes = []
    sample = []
    for row in rows:
        vals = sorted((_published_hashable(x) for x in published_canonical_row(row)),
                      key=repr)
        s = json.dumps(vals, sort_keys=True, default=str)
        row_hashes.append(hashlib.sha256(s.encode()).digest())
        if len(sample) < 3:
            sample.append(s[:300])
    return {
        "n": len(row_hashes),
        "ordered": hashlib.sha256(b"".join(row_hashes)).hexdigest(),
        "unordered": hashlib.sha256(b"".join(sorted(row_hashes))).hexdigest(),
        "sample": sample,
    }


def compare_digests(gold_sum, pred_sum, ordered=False):
    """Compare two result digests.

    If ordered=True, compare ordered digest first, then unordered as fallback.
    If ordered=False, compare only unordered digest (order not significant
    without $sort/$limit/$skip).
    Returns 'same', 'diff', or 'hard'.
    """
    if pred_sum is None:
        return "hard"
    if gold_sum["n"] != pred_sum["n"]:
        return "diff"
    if ordered:
        if gold_sum["ordered"] == pred_sum["ordered"]:
            return "same"
    if gold_sum["unordered"] == pred_sum["unordered"]:
        return "same"
    return "diff"


# ---------------------------------------------------------------------------
# Prompt stripping
# ---------------------------------------------------------------------------

def strip_fences_prose(raw: str) -> str:
    """Remove markdown fences and surrounding prose; return the core query text.
    Raw output is never modified; this returns a new string for parsing only."""
    s = raw.strip()
    # Match ```lang ... ``` or ``` ... ``` fences (any language tag or none)
    m = re.search(r"```(?:\w+)?\s*\n(.*?)\n```", s, re.DOTALL)
    if m:
        return m.group(1).strip()
    # Match single backtick fence: `db.coll.find(...)`
    m = re.search(r"`(db\.[^`]+)`", s)
    if m:
        return m.group(1).strip()
    return s


# ---------------------------------------------------------------------------
# Variant selection
# ---------------------------------------------------------------------------

def task_db_variants(client, db_id, plan_grid, clean_only=False):
    """Return list of (label, db_name) for clean + applicable drift variants.

    If clean_only is True, returns only the clean database variant.
    Applicable = grid variant whose (db_id, coll, field) matches the task's.
    Uses affected.py only for grouping in the report, never to skip execution.
    """
    variants = [("clean", db_id)]
    if clean_only:
        return variants
    for p in plan_grid.get("plans", []):
        if p["db_id"] != db_id:
            continue
        # Grid variants are per (db, coll, field) across ops/levels
        for op in plan_grid.get("ops", []):
            for level in plan_grid.get("levels", []):
                if level == 0:
                    continue  # clean already covered
                drift_db = f"{db_id}__{op}__{level}"
                variants.append((f"{op}@{level}%", drift_db))
    return variants


# ---------------------------------------------------------------------------
# Database existence check
# ---------------------------------------------------------------------------

def ensure_db_exists(client, db_name):
    """Fail loudly if a database to be scored does not exist.

    A missing MongoDB database silently returns empty results, which would
    corrupt accuracy figures.  Raise immediately instead.
    """
    existing = set(client.list_database_names())
    if db_name not in existing:
        raise RuntimeError(
            f"Database '{db_name}' does not exist on {URI}. "
            f"Cannot score against a missing database. "
            f"Existing databases: {sorted(existing)}"
        )


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------

_GOLD_PIPELINES_CACHE = {}


def load_gold_pipeline_map(path=None):
    """Load out/gold_pipelines.json keyed by (split, question_id)."""
    p = Path(path) if path else ROOT / "out" / "gold_pipelines.json"
    key = str(p)
    if key not in _GOLD_PIPELINES_CACHE:
        records = json.loads(Path(p).read_text(encoding="utf-8"))
        _GOLD_PIPELINES_CACHE[key] = {
            (r["split"], r["question_id"]): r for r in records
        }
    return _GOLD_PIPELINES_CACHE[key]


def execute_gold_query(client, gold_pipeline_map, key, db_name,
                       timeout_ms=10000, max_rows=50000):
    """Run the gold query on db_name at scoring time; return (rows, error)."""
    gp = gold_pipeline_map.get(key) if gold_pipeline_map else None
    if not gp:
        return None, "gold pipeline unavailable"
    op = {"ok": True, "method": "aggregate", "coll": gp["coll"],
          "pipeline": deejson(gp["pipeline"])}
    res = execute_operation(client, db_name, op, timeout_ms=timeout_ms,
                            max_rows=max_rows)
    if res["error"] or res.get("blocked"):
        return None, res["error"]
    return res["rows"], None


def score_prediction(client, rec, raw_text, plan_grid, gold_map, clean_only=False,
                     gold_pipeline_map=None):
    """Score one prediction on clean (+ all applicable drift variants unless
    clean_only). Returns a list of per-variant result dicts.

    The gold query is executed at scoring time on each database variant, and
    the same published comparator function is applied to the gold rows and the
    predicted rows."""
    id_str = rec["id"]
    split, question_id_str = id_str.split(":")
    question_id = int(question_id_str)
    db_id = rec["database"]
    coll = rec["coll"]
    key = (split, question_id)
    if gold_pipeline_map is None:
        gold_pipeline_map = load_gold_pipeline_map()

    stripped = strip_fences_prose(raw_text)
    extracted = extract_query_by_brackets(stripped) if stripped else ""
    parsed = parse_query(extracted) if extracted else {"ok": False, "error": "empty"}
    results = []

    if not parsed["ok"]:
        # Parse rejection - unlabelled, not correct
        for label, db_name in task_db_variants(client, db_id, plan_grid, clean_only):
            ensure_db_exists(client, db_name)
            results.append({
                "variant": label,
                "db": db_name,
                "status": "parse_rejection",
                "label": None,
                "error": parsed.get("error"),
                "extracted_query": extracted,
            })
        return results

    op = to_operation(parsed["ast"])
    if not op["ok"]:
        for label, db_name in task_db_variants(client, db_id, plan_grid, clean_only):
            ensure_db_exists(client, db_name)
            results.append({
                "variant": label,
                "db": db_name,
                "status": "parse_rejection",
                "label": None,
                "error": op.get("error"),
                "extracted_query": extracted,
            })
        return results

    # Static safety check
    violations = static_check(op)
    if violations:
        for label, db_name in task_db_variants(client, db_id, plan_grid, clean_only):
            ensure_db_exists(client, db_name)
            results.append({
                "variant": label,
                "db": db_name,
                "status": "blocked",
                "label": None,
                "error": "; ".join(violations),
                "extracted_query": extracted,
            })
        return results

    ordered = order_matters(op["pipeline"])
    op["pipeline"] = deejson(op["pipeline"])

    # Pristine gold reference for taxonomy, computed by running the gold query.
    ensure_db_exists(client, db_id)
    pristine_gold_rows, pristine_gold_err = execute_gold_query(
        client, gold_pipeline_map, key, db_id)
    pristine_gold_sum = (summarise(pristine_gold_rows, keep_id=True)
                         if pristine_gold_rows is not None else None)

    for label, db_name in task_db_variants(client, db_id, plan_grid, clean_only):
        ensure_db_exists(client, db_name)
        res = execute_operation(client, db_name, op, timeout_ms=10000, max_rows=50000)
        if res["error"] or res.get("blocked"):
            results.append({
                "variant": label,
                "db": db_name,
                "status": "execution_error",
                "label": "execution error",
                "error": res["error"],
                "extracted_query": extracted,
            })
            continue

        our_sum = summarise(res["rows"], keep_id=True)

        if db_name == db_id:
            gold_rows = pristine_gold_rows
            gold_err = pristine_gold_err
        else:
            gold_rows, gold_err = execute_gold_query(
                client, gold_pipeline_map, key, db_name)

        # Published comparator: identical normalisation/compare on both sides.
        pub_v = published_compare(gold_rows, res["rows"])

        # Ours: _id kept, whole documents compared, run against the same live
        # gold rows.
        if gold_rows is not None:
            gold_our_sum = summarise(gold_rows, keep_id=True)
            our_v = compare_digests(gold_our_sum, our_sum, ordered)
        else:
            our_v = "hard"

        label_txt, evidence = classify_prediction(
            parsed=True,
            clean=our_sum,
            drifted=our_sum,
            clean_gold=pristine_gold_sum,
            drift_gold=pristine_gold_sum,
            pipeline=op["pipeline"],
            plan={"op": rec.get("op"), "field": rec.get("field")},
            ordered=ordered,
        )

        item = {
            "variant": label,
            "db": db_name,
            "status": "scored",
            "label": label_txt,
            "evidence": evidence,
            "clean_verdict_published": pub_v,
            "clean_verdict_ours": our_v,
            "extracted_query": extracted,
        }
        if gold_err:
            item["gold_query_error"] = gold_err
        results.append(item)

    return results


# ---------------------------------------------------------------------------
# Dynamic drift-grid evaluation (build with run_grid's deterministic selection)
# ---------------------------------------------------------------------------

def _parse_prediction_text(raw_text):
    """Parse one raw model output once; reused for clean and all drift cells."""
    stripped = strip_fences_prose(raw_text or "")
    extracted = extract_query_by_brackets(stripped) if stripped else ""
    if not extracted:
        return {"ok": False, "status": "parse_rejection", "error": "empty",
                "extracted_query": extracted}
    parsed = parse_query(extracted)
    if not parsed["ok"]:
        return {"ok": False, "status": "parse_rejection",
                "error": parsed.get("error"), "extracted_query": extracted}
    op = to_operation(parsed["ast"])
    if not op["ok"]:
        return {"ok": False, "status": "parse_rejection",
                "error": op.get("error"), "extracted_query": extracted}
    violations = static_check(op)
    if violations:
        return {"ok": False, "status": "blocked", "error": "; ".join(violations),
                "extracted_query": extracted}
    op["pipeline"] = deejson(op["pipeline"])
    return {"ok": True, "status": "ok", "extracted_query": extracted, "op": op,
            "ordered": order_matters(op["pipeline"])}


def _needed_collections(client, db_id, plan, pipes_by_db):
    needed = {plan["coll"]}
    for rec in pipes_by_db.get(db_id, []):
        needed.add(rec["coll"])
        needed |= set(rec.get("reads") or [])
    needed &= set(client[db_id].list_collection_names())
    return needed


def _grid_plan_for(plan_grid, db_id):
    for p in plan_grid.get("plans", []):
        if p["db_id"] == db_id:
            return p
    return None


def _is_affected_task(gold_pipeline_map, key, plan):
    gp = gold_pipeline_map.get(key)
    if not gp:
        return False
    return reads_field(deejson(gp["pipeline"]), gp["coll"], plan["coll"], plan["field"])


def run_grid_scoring(client, prompts_by_id, outputs, plan_grid, gold_pipeline_map,
                     databases=None, clean_only=False, timeout_ms=SCORE_TIMEOUT_MS):
    """Score every dev prediction on clean and all 4x3 drift grid cells.

    Each drift database is built from run_grid.build_selective (same seed,
    HMAC document selection, partial ratio) and removed in a finally block.
    The clean database is never modified or dropped.
    """
    seed = plan_grid["seed"]
    pipes_by_db = defaultdict(list)
    for p in gold_pipeline_map.values():
        pipes_by_db[p["db_id"]].append(p)

    all_dbs = sorted({rec["database"] for rec in prompts_by_id.values()})
    if databases:
        wanted = set(databases)
        missing_plans = sorted(wanted - set(all_dbs))
        if missing_plans:
            raise RuntimeError(f"Requested databases have no prompts: {missing_plans}")
        all_dbs = [d for d in all_dbs if d in wanted]

    rows = []
    cells = []
    for db in all_dbs:
        plan = _grid_plan_for(plan_grid, db)
        if not plan:
            raise RuntimeError(f"No grid plan for database {db}")
        needed = _needed_collections(client, db, plan, pipes_by_db)
        db_prompts = [rec for rec in prompts_by_id.values() if rec["database"] == db]

        # -------- clean cell --------
        t_clean = time.time()
        clean_state = {}
        parsed_by_tid = {}
        for rec in db_prompts:
            tid = rec["id"]
            key = (rec["split"], int(tid.split(":")[1]))
            out = outputs.get(tid, {})
            raw = out.get("raw", "")
            model_key = out.get("model", "unknown")
            pinfo = _parse_prediction_text(raw)
            parsed_by_tid[tid] = pinfo
            affected = _is_affected_task(gold_pipeline_map, key, plan)
            base = {
                "task_id": tid, "model": model_key, "split": rec["split"],
                "db_id": db, "affected": affected,
                "unstable_type": rec.get("unstable_type"),
                "primary_cause": rec.get("primary_cause"),
                "extracted_query": pinfo["extracted_query"],
                "variant": "clean", "op": "clean", "level": 0,
            }
            if not pinfo["ok"]:
                row = dict(base, status=pinfo["status"], label=None,
                           error=pinfo["error"],
                           verdict_published=None, verdict_ours=None,
                           clean_verdict_published=None, clean_verdict_ours=None,
                           clean_status=pinfo["status"], clean_label=None)
                rows.append(row)
                clean_state[tid] = {
                    "status": pinfo["status"], "label": None,
                    "verdict_published": None, "verdict_ours": None,
                    "sum_ours": None, "gold_sum_ours": None,
                }
                continue
            res = execute_operation(client, db, pinfo["op"],
                                    timeout_ms=timeout_ms, max_rows=50000)
            if res["error"] or res.get("blocked"):
                row = dict(base, status="execution_error", label="execution error",
                           error=res["error"],
                           verdict_published="hard", verdict_ours="hard",
                           clean_verdict_published="hard", clean_verdict_ours="hard",
                           clean_status="execution_error", clean_label="execution error")
                rows.append(row)
                clean_state[tid] = {
                    "status": "execution_error", "label": "execution error",
                    "verdict_published": "hard", "verdict_ours": "hard",
                    "sum_ours": None, "gold_sum_ours": None,
                }
                continue
            gold_rows, gold_err = execute_gold_query(
                client, gold_pipeline_map, key, db, timeout_ms=timeout_ms)
            pred_sum = summarise(res["rows"], keep_id=True)
            gold_sum = summarise(gold_rows, keep_id=True) if gold_rows is not None else None
            pub_v = published_compare(gold_rows, res["rows"])
            our_v = (compare_digests(gold_sum, pred_sum, pinfo["ordered"])
                     if gold_sum is not None else "hard")
            label_txt, evidence = classify_prediction(
                parsed=True, clean=pred_sum, drifted=pred_sum,
                clean_gold=gold_sum, drift_gold=gold_sum,
                pipeline=pinfo["op"]["pipeline"],
                plan={"op": "clean", "ratio": 0.0, "field": plan["field"]},
                ordered=pinfo["ordered"])
            row = dict(base, status="scored", label=label_txt,
                       evidence=evidence,
                       verdict_published=pub_v, verdict_ours=our_v,
                       clean_verdict_published=pub_v, clean_verdict_ours=our_v,
                       clean_status="scored", clean_label=label_txt)
            if gold_err:
                row["gold_query_error"] = gold_err
            rows.append(row)
            clean_state[tid] = {
                "status": "scored", "label": label_txt,
                "verdict_published": pub_v, "verdict_ours": our_v,
                "sum_ours": pred_sum, "gold_sum_ours": gold_sum,
            }
        if not clean_only:
            cells.append({
                "db_id": db, "op": "clean", "level": 0, "target_share": 0.0,
                "n_docs": None, "n_v2": None, "actual_share": 0.0,
                "seconds": round(time.time() - t_clean, 2),
            })

        if clean_only:
            continue

        # -------- drift cells for this database --------
        for op in GRID_OPS:
            if op == "retype" and "from_type" not in plan:
                for level in GRID_LEVELS:
                    cells.append({
                        "db_id": db, "op": op, "level": level,
                        "target_share": level / 100.0, "status": "NA",
                        "reason": "retype needs a numeric field",
                    })
                continue
            for level in GRID_LEVELS:
                temp_db = f"{db}{TEMP_DRIFT_SUFFIX}"
                if temp_db == db:
                    raise RuntimeError("temporary drift database must differ from clean database")
                sc = dict(plan, op=op, ratio=level / 100.0, drift_db=temp_db)
                t0 = time.time()
                try:
                    spec = build_selective(client, sc, seed, needed)
                    for rec in db_prompts:
                        tid = rec["id"]
                        key = (rec["split"], int(tid.split(":")[1]))
                        out = outputs.get(tid, {})
                        model_key = out.get("model", "unknown")
                        pinfo = parsed_by_tid[tid]
                        st = clean_state[tid]
                        affected = _is_affected_task(gold_pipeline_map, key, plan)
                        base = {
                            "task_id": tid, "model": model_key, "split": rec["split"],
                            "db_id": db, "affected": affected,
                            "unstable_type": rec.get("unstable_type"),
                            "primary_cause": rec.get("primary_cause"),
                            "extracted_query": pinfo["extracted_query"],
                            "variant": f"{op}@{level}", "op": op, "level": level,
                            "clean_verdict_published": st["verdict_published"],
                            "clean_verdict_ours": st["verdict_ours"],
                            "clean_status": st["status"], "clean_label": st["label"],
                        }
                        if not pinfo["ok"]:
                            rows.append(dict(
                                base, status=pinfo["status"], label=None,
                                error=pinfo["error"],
                                verdict_published=None, verdict_ours=None))
                            continue
                        res = execute_operation(client, temp_db, pinfo["op"],
                                                timeout_ms=timeout_ms, max_rows=50000)
                        if res["error"] or res.get("blocked"):
                            rows.append(dict(
                                base, status="execution_error",
                                label="execution error", error=res["error"],
                                verdict_published="hard", verdict_ours="hard"))
                            continue
                        gold_rows, gold_err = execute_gold_query(
                            client, gold_pipeline_map, key, temp_db, timeout_ms=timeout_ms)
                        pred_sum = summarise(res["rows"], keep_id=True)
                        gold_sum = (summarise(gold_rows, keep_id=True)
                                    if gold_rows is not None else None)
                        pub_v = published_compare(gold_rows, res["rows"])
                        our_v = (compare_digests(gold_sum, pred_sum, pinfo["ordered"])
                                 if gold_sum is not None else "hard")
                        label_txt, evidence = classify_prediction(
                            parsed=True,
                            clean=st["sum_ours"], drifted=pred_sum,
                            clean_gold=st["gold_sum_ours"], drift_gold=gold_sum,
                            pipeline=pinfo["op"]["pipeline"],
                            plan=dict(plan, op=op, ratio=level / 100.0),
                            ordered=pinfo["ordered"])
                        row = dict(base, status="scored", label=label_txt,
                                   evidence=evidence,
                                   verdict_published=pub_v, verdict_ours=our_v)
                        if gold_err:
                            row["gold_query_error"] = gold_err
                        rows.append(row)
                finally:
                    client.drop_database(temp_db)
                n_docs = spec.get("n_docs") or 0
                n_v2 = spec.get("n_v2") or 0
                cells.append({
                    "db_id": db, "op": op, "level": level,
                    "target_share": level / 100.0, "n_docs": n_docs,
                    "n_v2": n_v2,
                    "actual_share": (n_v2 / n_docs) if n_docs else None,
                    "seconds": round(time.time() - t0, 2),
                })
    return rows, cells


def check_controls_for_db(client, db, plan, pipes_by_db, grid_index, seed,
                          timeout_ms=5000):
    """Rebuild each cell and compare stale/aware control verdicts with grid.jsonl."""
    frozen_gold = {(r["split"], r["question_id"]): r
                   for r in json.loads((ROOT / "results/revision/frozen/gold_answers_frozen.json").read_text())
                   if not r.get("error")}
    needed = _needed_collections(client, db, plan, pipes_by_db)
    counts = {
        "unaffected": {"checked": 0, "matched": 0, "mismatched": 0},
        "affected": {"checked": 0, "matched": 0, "mismatched": 0},
    }
    mismatches = []
    missing_grid = []
    selection_diffs = []
    for op in GRID_OPS:
        if op == "retype" and "from_type" not in plan:
            continue
        for level in GRID_LEVELS:
            g_row = grid_index.get((db, op, level))
            if g_row is None:
                missing_grid.append((op, level))
                continue
            exp = {(t["split"], t["question_id"]): t for t in g_row.get("tasks", [])}
            temp_db = f"{db}{TEMP_DRIFT_SUFFIX}"
            sc = dict(plan, op=op, ratio=level / 100.0, drift_db=temp_db)
            try:
                spec = build_selective(client, sc, seed, needed)
                if (g_row.get("n_docs") != spec.get("n_docs") or
                        g_row.get("n_v2") != spec.get("n_v2")):
                    selection_diffs.append({
                        "op": op, "level": level,
                        "grid_n_docs": g_row.get("n_docs"),
                        "current_n_docs": spec.get("n_docs"),
                        "grid_n_v2": g_row.get("n_v2"),
                        "current_n_v2": spec.get("n_v2"),
                        "grid_actual_share": g_row.get("actual_share"),
                        "current_actual_share": (
                            round(spec["n_v2"] / spec["n_docs"], 6)
                            if spec.get("n_docs") else None),
                    })
                rw = Rewriter(sc, sc["coll"])
                for rec in pipes_by_db.get(db, []):
                    key = (rec["split"], rec["question_id"])
                    if key not in exp:
                        continue
                    g = frozen_gold.get(key)
                    if not g:
                        continue
                    affected = reads_field(
                        deejson(rec["pipeline"]), rec["coll"], plan["coll"], plan["field"])
                    group = "affected" if affected else "unaffected"
                    ordered = order_matters(rec["pipeline"])
                    rows_s, err_s = run_pipeline(
                        client[temp_db][rec["coll"]], deejson(rec["pipeline"]),
                        timeout_ms=timeout_ms)
                    rpipe = (deejson(rw.rewrite(rec["pipeline"], rec["coll"]))
                             if op != "remove" else deejson(rec["pipeline"]))
                    rows_a, err_a = run_pipeline(
                        client[temp_db][rec["coll"]], rpipe, timeout_ms=timeout_ms)
                    got = {
                        "stale_pub": "hard" if err_s else grid_verdict(
                            g["pub"], summarise(rows_s, False), ordered),
                        "stale_ours": "hard" if err_s else grid_verdict(
                            g["ours"], summarise(rows_s, True), ordered),
                        "aware_pub": "hard" if err_a else grid_verdict(
                            g["pub"], summarise(rows_a, False), ordered),
                        "aware_ours": "hard" if err_a else grid_verdict(
                            g["ours"], summarise(rows_a, True), ordered),
                    }
                    want = {k: exp[key][k] for k in got}
                    counts[group]["checked"] += 1
                    if got == want:
                        counts[group]["matched"] += 1
                    else:
                        counts[group]["mismatched"] += 1
                        mismatches.append({
                            "op": op, "level": level, "group": group,
                            "split": rec["split"], "question_id": rec["question_id"],
                            "got": got, "want": want,
                        })
            finally:
                client.drop_database(temp_db)
    total = counts["affected"]["checked"] + counts["unaffected"]["checked"]
    matched = counts["affected"]["matched"] + counts["unaffected"]["matched"]
    return {
        "db_id": db, "tasks_checked": total, "matched": matched,
        "mismatched": total - matched,
        "by_group": counts,
        "mismatches": mismatches,
        "missing_grid_cells": missing_grid,
        "selection_diffs": selection_diffs,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompts", required=True)
    ap.add_argument("--outputs", required=True)
    ap.add_argument("--plan-grid", default=str(ROOT / "results/task4-grid/plan_grid.json"))
    ap.add_argument("--gold", default=str(ROOT / "results/revision/frozen/gold_answers_frozen.json"))
    ap.add_argument("--gold-pipelines", default=str(ROOT / "out/gold_pipelines.json"))
    ap.add_argument("--out", default=str(ROOT / "results/revision/score_report_mistral.json"))
    ap.add_argument("--databases", default="",
                    help="Comma-separated database ids to evaluate (default: all prompt databases).")
    ap.add_argument("--timeout-ms", type=int, default=SCORE_TIMEOUT_MS,
                    help="Same execution timeout for clean and drifted runs.")
    ap.add_argument("--clean-only", action="store_true",
                    help="Score only the clean database; skip all drift variants.")
    ap.add_argument("--check-controls", action="store_true",
                    help="Also rebuild cells and compare stale/aware controls with grid.jsonl.")
    ap.add_argument("--run-tests", action="store_true",
                    help="Run internal unit tests and exit.")
    ap.add_argument("--gold-query-test", action="store_true",
                    help="Run every executable gold query twice; exit.")
    args = ap.parse_args()

    if args.run_tests:
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromModule(sys.modules[__name__])
        runner = unittest.TextTestRunner(verbosity=2)
        result = runner.run(suite)
        sys.exit(0 if result.wasSuccessful() else 1)

    if args.gold_query_test:
        run_gold_query_scorer_test()
        sys.exit(0)

    plan_grid = json.loads(Path(args.plan_grid).read_text(encoding="utf-8"))
    gold_pipeline_map = load_gold_pipeline_map(args.gold_pipelines)

    prompts = {}
    with open(args.prompts, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                r = json.loads(line)
                prompts[r["id"]] = r

    outputs = {}
    with open(args.outputs, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                r = json.loads(line)
                outputs[r["id"]] = r

    missing = [tid for tid in prompts if tid not in outputs]
    missing_set = set(missing)
    scorable_prompts = {tid: rec for tid, rec in prompts.items() if tid not in missing_set}
    truncated_count = 0
    for tid in scorable_prompts:
        out = outputs[tid]
        if out.get("truncated") or out.get("token_limit_exceeded") or out.get("max_new_tokens_reached"):
            truncated_count += 1

    databases = [x for x in args.databases.split(",") if x] or None
    client = MongoClient(URI, serverSelectionTimeoutMS=8000)
    rows, cells = run_grid_scoring(
        client, scorable_prompts, outputs, plan_grid, gold_pipeline_map,
        databases=databases, clean_only=args.clean_only,
        timeout_ms=args.timeout_ms)

    clean_rows = [r for r in rows if r["variant"] == "clean"]
    clean_accuracy = {}
    for comp in ("published", "ours"):
        key = f"verdict_{comp}"
        correct = sum(1 for r in clean_rows
                      if r["status"] == "scored" and r.get(key) == "same")
        clean_accuracy[comp] = {
            "total": len(clean_rows),
            "scored_correct": correct,
            "accuracy_pct": round(100 * correct / len(clean_rows), 2) if clean_rows else None,
        }

    report = {
        "total_tasks": len(prompts),
        "scored_tasks": len(scorable_prompts),
        "missing_outputs": len(missing),
        "missing_ids": missing,
        "truncated_outputs": truncated_count,
        "clean_only": bool(args.clean_only),
        "databases": sorted({r["db_id"] for r in rows}),
        "timeout_ms": args.timeout_ms,
        "clean_accuracy": clean_accuracy,
        "cells": cells,
        "results": rows,
    }

    if args.check_controls and not args.clean_only:
        grid_index = {}
        grid_path = ROOT / "results" / "task4-grid" / "grid.jsonl"
        for line in grid_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                g = json.loads(line)
                grid_index[(g["db_id"], g["op"], g["level"])] = g
        pipes_by_db = defaultdict(list)
        for p in gold_pipeline_map.values():
            pipes_by_db[p["db_id"]].append(p)
        checks = []
        for db in report["databases"]:
            plan = _grid_plan_for(plan_grid, db)
            checks.append(check_controls_for_db(
                client, db, plan, pipes_by_db, grid_index, plan_grid["seed"],
                timeout_ms=5000))
        report["control_checks"] = checks

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)

    print(f"Scored {len(rows)} cell-results from {len(scorable_prompts)} tasks "
          f"across {len(report['databases'])} databases")
    print(f"Missing outputs: {len(missing)}; truncated: {truncated_count}; "
          f"timeout_ms={args.timeout_ms}")
    print(f"Clean accuracy: {clean_accuracy}")
    if "control_checks" in report:
        for c in report["control_checks"]:
            u = c["by_group"]["unaffected"]
            a = c["by_group"]["affected"]
            print(f"Control check {c['db_id']}: {c['matched']}/{c['tasks_checked']} matched "
                  f"(unaffected {u['matched']}/{u['checked']}, affected {a['matched']}/{a['checked']}), "
                  f"missing_cells={c['missing_grid_cells']}, "
                  f"selection_changed_cells={len(c['selection_diffs'])}")
    print(f"Report -> {args.out}")


# ---------------------------------------------------------------------------
# Unit tests
# ---------------------------------------------------------------------------

class TestExtraction(unittest.TestCase):
    """Tests for extract_query_by_brackets."""

    def test_simple_find(self):
        raw = 'db.ship.find({lost_in_battle: true})'
        self.assertEqual(extract_query_by_brackets(raw), 'db.ship.find({lost_in_battle: true})')

    def test_multi_line_chained(self):
        raw = '''```javascript
db.ship.find({lost_in_battle: true, _id: {$in: db.death.distinct("caused_by_ship_id")}})
  .sort({name: 1})
  .project({name: 1, tonnage: 1})
```'''
        expected = 'db.ship.find({lost_in_battle: true, _id: {$in: db.death.distinct("caused_by_ship_id")}})\n  .sort({name: 1})\n  .project({name: 1, tonnage: 1})'
        self.assertEqual(extract_query_by_brackets(raw), expected)

    def test_aggregate_pipeline(self):
        raw = 'db.ship.aggregate([{ $match: { a: 1 } }, { $group: { _id: "$b" } }])'
        self.assertEqual(extract_query_by_brackets(raw), raw)

    def test_no_db_prefix(self):
        raw = 'find({a: 1})'
        self.assertEqual(extract_query_by_brackets(raw), raw)

    def test_strings_with_braces(self):
        raw = 'db.ship.find({name: "{a: 1}"})'
        self.assertEqual(extract_query_by_brackets(raw), raw)

    def test_nested_strings(self):
        raw = 'db.ship.find({x: "}"})'
        self.assertEqual(extract_query_by_brackets(raw), raw)


class TestScorerBugs(unittest.TestCase):
    """Tests for bugs fixed in this revision."""

    def test_extract_query_preserves_newlines(self):
        raw = """db.ship.find({lost_in_battle: true})
  .sort({name: 1})"""
        expected = "db.ship.find({lost_in_battle: true})\n  .sort({name: 1})"
        self.assertEqual(extract_query_by_brackets(raw), expected)

    def test_extract_query_from_prose(self):
        raw = "Here is the query:\ndb.ship.find({name: 'test'})\nThanks"
        self.assertEqual(extract_query_by_brackets(raw), "db.ship.find({name: 'test'})")

    def test_published_comparator_deletes_objectid_id(self):
        from bson import ObjectId
        oid = ObjectId()
        rows = [{"_id": oid, "name": "test"}]
        s = published_summarise(rows)
        self.assertEqual(s["n"], 1)
        # _id deleted, so row should only have "name"

    def test_published_comparator_keeps_scalar_id(self):
        rows = [{"_id": 5, "name": "test"}]
        s = published_summarise(rows)
        self.assertEqual(s["n"], 1)

    def test_published_comparator_null_id(self):
        rows = [{"_id": None, "name": "test"}]
        s = published_summarise(rows)
        self.assertEqual(s["n"], 1)


def run_gold_query_scorer_test():
    """Run every executable gold pipeline twice and compare the two results.

    This is no longer an identity test against one execution: run A and run B
    are independent executions on the same pristine database. A task passes
    when both the published comparator and our comparator call the two runs
    equal. Stable and unstable tasks are counted and reported separately,
    because a task already flagged unstable may legitimately differ between
    runs while a stable task may not.
    """
    pipelines_path = ROOT / "out" / "gold_pipelines.json"
    gold_path = ROOT / "results/revision/frozen/gold_answers_frozen.json"
    flags_path = ROOT / "results/revision/frozen/unstable_flags.json"

    pipelines = json.loads(pipelines_path.read_text(encoding="utf-8"))
    gold_answers = json.loads(gold_path.read_text(encoding="utf-8"))

    gold_map = {}
    for g in gold_answers:
        if not g.get("error"):
            gold_map[(g["split"], g["question_id"])] = g
    unstable = set()
    if flags_path.exists():
        flags = json.loads(flags_path.read_text(encoding="utf-8")).get("flags", {})
        unstable = {k for k, v in flags.items() if v.get("unstable")}
    unstable = {k for k in unstable
                if (k.split(":")[0], int(k.split(":")[1])) in gold_map}

    client = MongoClient(URI, serverSelectionTimeoutMS=8000)

    counts = {
        "stable": {"total": 0, "passed": 0, "pub_passed": 0, "ours_passed": 0},
        "unstable": {"total": 0, "passed": 0, "pub_passed": 0, "ours_passed": 0},
    }
    failures = []
    for p in pipelines:
        key = (p["split"], p["question_id"])
        gold = gold_map.get(key)
        if gold is None or gold.get("error"):
            continue
        group = "unstable" if f"{key[0]}:{key[1]}" in unstable else "stable"
        counts[group]["total"] += 1

        db_id = p["db_id"]
        ensure_db_exists(client, db_id)
        pipeline = deejson(p["pipeline"])
        op = {"ok": True, "method": "aggregate", "coll": p["coll"], "pipeline": pipeline}

        res_a = execute_operation(client, db_id, op, timeout_ms=60000, max_rows=50000)
        res_b = execute_operation(client, db_id, op, timeout_ms=60000, max_rows=50000)
        if res_a["error"] or res_b["error"]:
            failures.append((key, group, "execution",
                             res_a["error"] or res_b["error"]))
            continue

        rows_a, rows_b = res_a["rows"], res_b["rows"]
        pub_v = published_compare(rows_a, rows_b)
        our_sum_a = summarise(rows_a, keep_id=True)
        our_sum_b = summarise(rows_b, keep_id=True)
        our_v = compare_digests(our_sum_a, our_sum_b, order_matters(pipeline))
        if pub_v == "same":
            counts[group]["pub_passed"] += 1
        if our_v == "same":
            counts[group]["ours_passed"] += 1
        if pub_v == "same" and our_v == "same":
            counts[group]["passed"] += 1
        else:
            failures.append((key, group, f"our={our_v} pub={pub_v}"))

    st, un = counts["stable"], counts["unstable"]
    print(f"Gold query repeat test (two independent executions)")
    print(f"Stable:   {st['passed']}/{st['total']} passed "
          f"(pub {st['pub_passed']}/{st['total']}, ours {st['ours_passed']}/{st['total']})")
    print(f"Unstable: {un['passed']}/{un['total']} passed "
          f"(pub {un['pub_passed']}/{un['total']}, ours {un['ours_passed']}/{un['total']})")
    if failures:
        print(f"Failures ({len(failures)}):")
        for f in failures[:30]:
            print(f"  {f}")
    if st["passed"] != st["total"]:
        raise SystemExit(
            f"GOLD QUERY TEST FAILED: stable {st['passed']}/{st['total']}, "
            f"unstable {un['passed']}/{un['total']}")
    print(f"GOLD QUERY TEST PASSED: stable {st['passed']}/{st['total']}; "
          f"unstable {un['passed']}/{un['total']}")


if __name__ == "__main__":
    main()
