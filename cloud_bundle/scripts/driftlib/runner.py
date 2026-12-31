"""Evaluation runner: score a prediction on clean and drifted databases.

This is the safe replacement path for model evaluation: parsing never uses JS,
prediction execution goes through sandbox.execute_operation, and taxonomy
labels come only from rules.classify_prediction.
"""
from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Optional

from .parser import parse_query, to_operation
from .rules import classify_prediction, order_matters, summarise, verdict
from .sandbox import execute_operation


def ref_from_rows(rows: List[Any]) -> dict:
    return {"pub": summarise(rows, keep_id=False), "ours": summarise(rows, keep_id=True)}


def ref_from_frozen_answer(rec: dict) -> dict:
    return {"pub": rec["pub"], "ours": rec["ours"]}


class EvalRunner:
    def __init__(self, client, *, timeout_ms: int = 10000, max_rows: int = 50000):
        self.client = client
        self.timeout_ms = timeout_ms
        self.max_rows = max_rows
        self.parse_rejections: List[dict] = []

    def run_prediction(self, pred_text: str, *, task_id: str, clean_db: str, drift_db: str,
                       coll: str, plan: dict, clean_ref: dict, drift_ref: dict,
                       drift_gold_ref: Optional[dict] = None) -> dict:
        t0 = time.time()
        parsed = parse_query(pred_text) if isinstance(pred_text, str) else {
            "ok": False, "calls": [], "ast": None, "error": "prediction is not a string"}
        if not parsed["ok"]:
            rec = {"task_id": task_id, "status": "parse_rejection", "reason": "parse_error",
                   "error": parsed.get("error"), "prediction": pred_text if isinstance(pred_text, str) else str(pred_text)}
            self.parse_rejections.append(rec)
            return {"task_id": task_id, "status": "parse_rejection", "label": None,
                    "rejection": rec, "ms": round((time.time() - t0) * 1000, 2)}
        op = to_operation(parsed["ast"])
        if not op["ok"]:
            rec = {"task_id": task_id, "status": "parse_rejection",
                   "reason": "non_executable_form", "error": op["error"],
                   "prediction": pred_text}
            self.parse_rejections.append(rec)
            return {"task_id": task_id, "status": "parse_rejection", "label": None,
                    "rejection": rec, "ms": round((time.time() - t0) * 1000, 2)}
        clean_res = execute_operation(self.client, clean_db, op, timeout_ms=self.timeout_ms,
                                      max_rows=self.max_rows)
        drift_res = execute_operation(self.client, drift_db, op, timeout_ms=self.timeout_ms,
                                      max_rows=self.max_rows)
        clean_sum = summarise(clean_res["rows"], keep_id=True) if clean_res["error"] is None else None
        drift_sum = summarise(drift_res["rows"], keep_id=True) if drift_res["error"] is None else None
        ordered = order_matters(op["pipeline"])
        label, evidence = classify_prediction(
            parsed=True, clean=clean_sum, drifted=drift_sum,
            clean_gold=clean_ref["ours"], drift_gold=drift_ref["ours"],
            pipeline=op["pipeline"], plan=plan, ordered=ordered)
        clean_v = ("hard" if clean_sum is None else verdict(clean_ref["ours"], clean_sum, ordered))
        drift_v = ("hard" if drift_sum is None else verdict(drift_ref["ours"], drift_sum, ordered))
        clean_v_pub = ("hard" if clean_sum is None else verdict(clean_ref["pub"], summarise(clean_res["rows"], False), ordered))
        drift_v_pub = ("hard" if drift_sum is None else verdict(drift_ref["pub"], summarise(drift_res["rows"], False), ordered))
        drift_gold_v = None
        if drift_gold_ref is not None:
            drift_gold_v = ("hard" if drift_sum is None else verdict(drift_gold_ref["ours"], drift_sum, ordered))
        return {
            "task_id": task_id, "status": "scored", "method": op["method"],
            "coll": op["coll"], "label": label, "evidence": evidence,
            "clean_error": clean_res["error"], "drift_error": drift_res["error"],
            "clean_verdict": clean_v, "drift_verdict": drift_v,
            "clean_verdict_pub": clean_v_pub, "drift_verdict_pub": drift_v_pub,
            "drift_gold_query_verdict": drift_gold_v,
            "clean_ms": clean_res["ms"], "drift_ms": drift_res["ms"],
            "blocked": bool(clean_res.get("blocked") or drift_res.get("blocked")),
            "ms": round((time.time() - t0) * 1000, 2),
        }
