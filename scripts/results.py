"""Answer execution, normalisation and comparison, shared by every stage.

Two comparators run side by side and are never mixed:

  published  DocSpider's own rule: delete `_id` from every document, then
             require the same rows in the same order (their strictest level,
             `same`).
  ours       the same rule with `_id` kept.

`_id` is the only difference, and it is the difference that matters for
group-by questions: when the answer is a set of ids with counts, deleting the
ids leaves the counts, and a wrong set of ids with the right counts scores as
correct. Both numbers are reported for every table so the published figure is
always visible next to ours.

`__drift_*` keys are harness bookkeeping (the reconstructed canonical field the
rewriter adds). They are stripped from both sides of both comparators; nothing
else is.
"""
from __future__ import annotations

import hashlib
import json

import bson
from bson import Decimal128, Int64, ObjectId, Regex

CAP_SAMPLE = 3


def deejson(v):
    if isinstance(v, dict):
        if set(v) == {"$regularExpression"}:
            body = v["$regularExpression"]
            return Regex(body["pattern"], body.get("options") or 0)
        return {k: deejson(x) for k, x in v.items()}
    if isinstance(v, list):
        return [deejson(x) for x in v]
    return v


def _val(v):
    if isinstance(v, Int64):
        return int(v)
    if isinstance(v, Decimal128):
        return str(v)
    if isinstance(v, ObjectId):
        return str(v)
    if isinstance(v, bytes):
        return v.hex()
    if isinstance(v, dict):
        return {k: _val(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_val(x) for x in v]
    return v


def canonical_row(row, keep_id):
    if isinstance(row, dict):
        clean = {k: v for k, v in row.items()
                 if not k.startswith("__drift") and (keep_id or k != "_id")}
        return _val(clean)
    return _val(row)


def summarise(rows, keep_id):
    """n rows, ordered digest, unordered digest, and a small sample."""
    ordered = hashlib.sha256()
    row_hashes = []
    sample = []
    for row in rows:
        s = json.dumps(canonical_row(row, keep_id), sort_keys=True, default=str)
        h = hashlib.sha256(s.encode()).digest()
        row_hashes.append(h)
        ordered.update(h)
        if len(sample) < CAP_SAMPLE:
            sample.append(s[:300])
    unordered = hashlib.sha256(b"".join(sorted(row_hashes))).hexdigest()
    return {"n": len(row_hashes), "ordered": ordered.hexdigest(),
            "unordered": unordered, "sample": sample}


def run_pipeline(coll, pipeline, timeout_ms=30000):
    try:
        rows = list(coll.aggregate(pipeline, maxTimeMS=timeout_ms,
                                   allowDiskUse=True, batchSize=5000))
        return rows, None
    except Exception as exc:  # noqa: BLE001 - the failure kind is the datum
        return None, f"{type(exc).__name__}: {str(exc)[:200]}"


def compare(gold, pred):
    """Exact answer equality at DocSpider's strictest level, on one comparator."""
    if pred is None:
        return "error"
    if gold["n"] != pred["n"]:
        return "diff"
    if gold["ordered"] == pred["ordered"]:
        return "same"
    if gold["unordered"] == pred["unordered"]:
        # same rows, different order: their `unordered` level, not `same`
        return "reordered"
    return "diff"


def verdict(gold, pred):
    """Collapse compare() to what the taxonomy needs."""
    v = compare(gold, pred)
    return {"same": "same", "reordered": "diff", "diff": "diff", "error": "hard"}[v]
