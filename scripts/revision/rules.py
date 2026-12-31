"""Drift rules and the exact five-label taxonomy used by the evaluation runner.

No JavaScript and no model-specific logic lives here.  All decisions are pure
functions of a parsed prediction, the drift plan, and execution outcomes.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

LABELS = [
    "wrong or old field path",
    "type mismatch",
    "missing-value handling",
    "execution error",
    "wrong even on clean data",
]
PARSE_REJECTION = "parse_rejection"


def canonical_row(row: Any, keep_id: bool) -> Any:
    if isinstance(row, dict):
        clean = {k: _canonical_value(v) for k, v in row.items()
                 if not str(k).startswith("__drift") and (keep_id or k != "_id")}
        return clean
    return _canonical_value(row)


def _canonical_value(v: Any) -> Any:
    try:
        from bson import Decimal128, Int64, ObjectId, Regex
        if isinstance(v, Int64):
            return int(v)
        if isinstance(v, Decimal128):
            return str(v)
        if isinstance(v, ObjectId):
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
        return {k: _canonical_value(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_canonical_value(x) for x in v]
    if isinstance(v, tuple):
        return [_canonical_value(x) for x in v]
    if isinstance(v, (int, float, bool, str)) or v is None:
        return v
    return str(v)


def summarise(rows: List[Any], keep_id: bool) -> dict:
    ordered = hashlib.sha256()
    row_hashes = []
    sample = []
    for row in rows:
        s = json.dumps(canonical_row(row, keep_id), sort_keys=True, default=str)
        h = hashlib.sha256(s.encode()).digest()
        row_hashes.append(h)
        ordered.update(h)
        if len(sample) < 3:
            sample.append(s[:300])
    return {"n": len(row_hashes), "ordered": ordered.hexdigest(),
            "unordered": hashlib.sha256(b"".join(sorted(row_hashes))).hexdigest(),
            "sample": sample}


def verdict(gold: dict, pred: Optional[dict], ordered: bool = False) -> str:
    if pred is None:
        return "hard"
    if gold["n"] != pred["n"]:
        return "diff"
    if gold["ordered"] == pred["ordered"]:
        return "same"
    if not ordered and gold["unordered"] == pred["unordered"]:
        return "same"
    return "diff"


def order_matters(pipeline: list) -> bool:
    return any(isinstance(st, dict) and any(k in ("$sort", "$limit", "$skip") for k in st)
               for st in pipeline or [])


def _walk_values(v: Any) -> Iterable[Any]:
    yield v
    if isinstance(v, dict):
        for x in v.values():
            yield from _walk_values(x)
    elif isinstance(v, list):
        for x in v:
            yield from _walk_values(x)


def pipeline_ops(pipeline: list) -> Set[str]:
    ops = set()
    for st in pipeline or []:
        if isinstance(st, dict):
            for k in st:
                if isinstance(k, str) and k.startswith("$"):
                    ops.add(k)
    ops |= {x for x in _walk_values(pipeline) if isinstance(x, str) and x.startswith("$") and len(x) > 1 and not x.startswith("$$")}
    return ops


def referenced_paths(pipeline: list) -> Set[str]:
    """All field paths read anywhere in a pipeline (including lookup aliases)."""
    out: Set[str] = set()

    def scan(v: Any) -> None:
        if isinstance(v, str):
            if v.startswith("$") and not v.startswith("$$") and len(v) > 1:
                out.add(v[1:])
        elif isinstance(v, dict):
            for k, x in v.items():
                if isinstance(k, str) and not k.startswith("$"):
                    out.add(k)
                scan(x)
        elif isinstance(v, list):
            for x in v:
                scan(x)

    scan(pipeline or [])
    return out


def has_missing_guard(pipeline: list) -> bool:
    txt = json.dumps(pipeline, default=str)
    return any(x in txt for x in ("$exists", "$ifNull", "$type", "$isNumber"))


def has_conversion(pipeline: list) -> bool:
    txt = json.dumps(pipeline, default=str)
    return any(x in txt for x in ("$convert", "$toInt", "$toLong", "$toDouble", "$toDecimal", "$toString", "$toBool"))


def uses_old_path(pipeline: list, plan: dict) -> bool:
    old = plan.get("field")
    if not old:
        return False
    if plan.get("op") not in ("rename", "renest"):
        return False
    # A reference to the old field or a path starting with it is stale unless
    # guarded by $ifNull-style reconstruction (which is not a wrong path).
    pats = referenced_paths(pipeline)
    return any(p == old or p.startswith(old + ".") for p in pats)


def type_mismatch(pipeline: list, plan: dict) -> bool:
    return plan.get("op") == "retype" and not has_conversion(pipeline)


def missing_value_problem(pipeline: list, plan: dict) -> bool:
    if plan.get("op") == "remove":
        return not has_missing_guard(pipeline)
    # Partial drift leaves v1 documents with the old shape and v2 without the
    # drifted field; a query without an explicit missing-value guard cannot
    # cover both versions.
    return float(plan.get("ratio", 1.0)) < 1.0 and not has_missing_guard(pipeline)


def classify_prediction(*, parsed: bool, clean: Optional[dict], drifted: Optional[dict],
                        clean_gold: Optional[dict], drift_gold: Optional[dict],
                        pipeline: list, plan: dict, ordered: bool = False) -> Tuple[Optional[str], dict]:
    """Return (label, evidence) with exact precedence.

    parse failures are never given a taxonomy label; they belong in
    parse_rejections.jsonl.  execution error on the drifted database takes
    precedence over every quality label.
    """
    evidence: Dict[str, Any] = {"parsed": parsed}
    if not parsed:
        return None, evidence
    if drifted is None:
        evidence["reason"] = "prediction execution error on drifted database"
        return "execution error", evidence
    clean_ok = clean is not None and clean_gold is not None and \
        verdict(clean_gold, clean, ordered) == "same"
    drift_ok = drift_gold is not None and verdict(drift_gold, drifted, ordered) == "same"
    evidence.update({"clean_correct": clean_ok, "drift_correct": drift_ok})
    if not clean_ok:
        evidence["reason"] = "not correct on the clean/pristine reference"
        return "wrong even on clean data", evidence
    if drift_ok:
        return None, evidence
    # Correct on clean but wrong after drift: drift-specific cause.
    if uses_old_path(pipeline, plan):
        evidence["reason"] = f"references pre-drift path {plan.get('field')!r}"
        return "wrong or old field path", evidence
    if type_mismatch(pipeline, plan):
        evidence["reason"] = "retyped field read with old-type operations/no conversion"
        return "type mismatch", evidence
    if missing_value_problem(pipeline, plan):
        evidence["reason"] = "drifted/removed values not guarded with missing-value handling"
        return "missing-value handling", evidence
    # Fallback: drift-specific but no specific feature matched.  Use the
    # operation as the most defensible path/type/missing category.
    op = plan.get("op")
    if op in ("rename", "renest"):
        evidence["reason"] = f"{op} changes the field path"
        return "wrong or old field path", evidence
    if op == "retype":
        evidence["reason"] = "retype changes the field type"
        return "type mismatch", evidence
    evidence["reason"] = "removed/missing values"
    return "missing-value handling", evidence
