"""Static and runtime guards for executing model predictions against MongoDB.

Only parsed, whitelisted MongoDB operations are executed.  Writes and
JavaScript-bearing aggregation operators are rejected before the server sees
them; the runtime role check (in tests) proves a read-only user cannot write.
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from pymongo.errors import ExecutionTimeout, OperationFailure

FORBIDDEN_OPS = {
    "$out", "$merge", "$function", "$accumulate", "$where",
}
FORBIDDEN_STAGE_KEYS = {
    "$out", "$merge",
}
FORBIDDEN_METHODS = {
    "insert", "insertOne", "insertMany", "update", "updateOne", "updateMany",
    "replaceOne", "deleteOne", "deleteMany", "replace", "save", "bulkWrite",
    "mapReduce", "drop", "dropDatabase", "dropIndex", "dropIndexes",
    "createIndex", "createIndexes", "createCollection", "collMod",
    "renameCollection", "aggregateWrite",
}
ALLOWED_METHODS = {
    "aggregate", "find", "findOne", "count", "distinct", "sort", "limit",
    "skip", "toArray", "pretty", "next", "projection", "project",
}


def static_check(op: Dict[str, Any], pipeline: Optional[List[Any]] = None) -> List[str]:
    """Return violation strings; empty means the operation may be sent."""
    violations: List[str] = []
    if not isinstance(op, dict) or not op.get("ok"):
        return ["operation is not a successful parsed operation"]
    method = op.get("method")
    if method in FORBIDDEN_METHODS or (method not in ALLOWED_METHODS and method is not None):
        violations.append(f"method not allowed: {method}")
    if not isinstance(op.get("coll"), str) or not op["coll"].startswith("__drift"):
        pass
    pipe = op.get("pipeline") if pipeline is None else pipeline
    if not isinstance(pipe, list):
        violations.append("pipeline is not a list")
        return violations

    def walk(v: Any, path: str) -> None:
        if isinstance(v, dict):
            for k, x in v.items():
                if isinstance(k, str):
                    if k in FORBIDDEN_OPS:
                        violations.append(f"forbidden operator {k} at {path}")
                walk(x, f"{path}.{k}")
        elif isinstance(v, list):
            for i, x in enumerate(v):
                walk(x, f"{path}[{i}]")
        elif isinstance(v, str):
            # Do not treat field names as code; only a literal $where/$function
            # key is dangerous (checked above).  This catches a raw JS string
            # under a non-$ key only when passed to $expr-like execution; the
            # server still rejects strings that are not valid expressions.
            pass

    for i, st in enumerate(pipe):
        if not isinstance(st, dict) or not st:
            violations.append(f"stage {i} is not a non-empty object")
            continue
        if any(k in FORBIDDEN_STAGE_KEYS for k in st):
            violations.append(f"forbidden write stage at {i}")
        walk(st, f"stage{i}")
    # Duplicate violation strings are noise.
    return sorted(set(violations))


def _timeout_error(exc: Exception) -> Optional[str]:
    s = str(exc)
    if isinstance(exc, ExecutionTimeout) or "exceeded time limit" in s or "timed out" in s.lower():
        return "ExecutionTimeout: " + s[:180]
    return None


def execute_operation(client, db_name: str, op: Dict[str, Any], *, timeout_ms: int = 30000,
                      max_rows: int = 50000) -> Dict[str, Any]:
    """Execute a whitelisted operation and return rows/error/timing.

    Never emits writes: static_check rejects them before any server call.
    """
    t0 = time.time()
    violations = static_check(op)
    if violations:
        return {"rows": None, "error": "BlockedOperation: " + "; ".join(violations),
                "ms": round((time.time() - t0) * 1000, 2), "blocked": True}
    coll = client[db_name][op["coll"]]
    try:
        method = op["method"]
        if method in ("aggregate", "find", "findOne"):
            rows = []
            cursor = coll.aggregate(op["pipeline"], maxTimeMS=timeout_ms,
                                    allowDiskUse=True, batchSize=min(5000, max_rows))
            for i, row in enumerate(cursor):
                if i >= max_rows:
                    return {"rows": None, "error": f"ResultCapExceeded: >{max_rows} rows",
                            "ms": round((time.time() - t0) * 1000, 2), "blocked": False}
                rows.append(row)
        elif method == "count":
            flt = op["pipeline"][0].get("$match", {}) if op["pipeline"] else {}
            n = coll.count_documents(flt, maxTimeMS=timeout_ms)
            rows = [{"count": n}]
        elif method == "distinct":
            field = None
            # reconstruct from calls when available
            calls = op.get("calls") or []
            if calls and calls[0].get("args"):
                field = calls[0]["args"][0]
            if not isinstance(field, str):
                return {"rows": None, "error": "BlockedOperation: distinct missing field",
                        "ms": round((time.time() - t0) * 1000, 2), "blocked": True}
            vals = coll.distinct(field, op["pipeline"][0].get("$match", {}) if op["pipeline"] else {},
                                 maxTimeMS=timeout_ms)
            if len(vals) > max_rows:
                return {"rows": None, "error": f"ResultCapExceeded: >{max_rows} values",
                        "ms": round((time.time() - t0) * 1000, 2), "blocked": False}
            rows = [{"value": v} for v in vals]
        else:
            return {"rows": None, "error": f"BlockedOperation: method {method} not supported",
                    "ms": round((time.time() - t0) * 1000, 2), "blocked": True}
        return {"rows": rows, "error": None, "ms": round((time.time() - t0) * 1000, 2),
                "blocked": False}
    except Exception as exc:  # failure kind is data
        te = _timeout_error(exc)
        if te:
            err = te
        elif isinstance(exc, OperationFailure):
            code = getattr(exc, "code", None)
            if code == 13:
                err = "Unauthorized: " + str(exc)[:180]
            else:
                err = f"OperationFailure({code}): " + str(exc)[:180]
        else:
            err = f"{type(exc).__name__}: " + str(exc)[:180]
        return {"rows": None, "error": err, "ms": round((time.time() - t0) * 1000, 2),
                "blocked": False}
