"""Cluster bootstrap, paired tests and multiple-comparison correction.

Resampling unit is the database (cluster), never the individual task, because
tasks from one database share the same drift seed and are correlated.
"""
from __future__ import annotations

import math
from typing import Dict, Iterable, List, Sequence, Tuple

import numpy as np

DEFAULT_REPLICATES = 10000
DEFAULT_SEED = 20261229


def _cluster_values(rows: Sequence[dict], value_key: str) -> Dict[str, List[float]]:
    out: Dict[str, List[float]] = {}
    for r in rows:
        v = r.get(value_key)
        if v is None:
            continue
        out.setdefault(str(r["db_id"]), []).append(float(v))
    return out


def bootstrap_ci(rows: Sequence[dict], value_key: str = "correct", *,
                 replicates: int = DEFAULT_REPLICATES, seed: int = DEFAULT_SEED,
                 alpha: float = 0.05) -> dict:
    clusters = _cluster_values(rows, value_key)
    dbs = sorted(clusters)
    if not dbs:
        return {"estimate": None, "ci_low": None, "ci_high": None, "n_clusters": 0,
                "n_observations": 0, "replicates": replicates}
    all_vals = [x for d in dbs for x in clusters[d]]
    est = sum(all_vals) / len(all_vals)
    rng = np.random.default_rng(seed)
    k = len(dbs)
    draws = np.empty(replicates, dtype=float)
    # Precompute per-cluster sums/counts; weighted cluster bootstrap is exact
    # for a ratio-of-sums metric (accuracy) and fast.
    sums = np.array([sum(clusters[d]) for d in dbs], dtype=float)
    counts = np.array([len(clusters[d]) for d in dbs], dtype=float)
    for i in range(replicates):
        idx = rng.integers(0, k, size=k)
        draws[i] = sums[idx].sum() / counts[idx].sum()
    lo, hi = np.quantile(draws, [alpha / 2, 1 - alpha / 2])
    return {"estimate": float(est), "ci_low": float(lo), "ci_high": float(hi),
            "n_clusters": k, "n_observations": len(all_vals), "replicates": replicates,
            "seed": seed}


def paired_bootstrap_p(a_rows: Sequence[dict], b_rows: Sequence[dict], value_key: str = "correct", *,
                       replicates: int = DEFAULT_REPLICATES, seed: int = DEFAULT_SEED) -> dict:
    """Two-sided paired cluster-bootstrap p-value for mean(A)-mean(B).

    Rows are expected to have one row per (db_id, task) per system; unpaired
    rows are compared on the intersection of cluster ids, and each task is
    paired by (db_id, question_id, split) when present.
    """
    def key(r):
        return (str(r["db_id"]), r.get("split"), r.get("question_id"))

    amap = {key(r): float(r[value_key]) for r in a_rows if r.get(value_key) is not None}
    bmap = {key(r): float(r[value_key]) for r in b_rows if r.get(value_key) is not None}
    common = sorted(set(amap) & set(bmap))
    if not common:
        return {"diff": None, "p_value": None, "n_pairs": 0, "n_clusters": 0}
    by_db: Dict[str, List[Tuple[float, float]]] = {}
    for k in common:
        by_db.setdefault(k[0], []).append((amap[k], bmap[k]))
    dbs = sorted(by_db)
    diffs = [a - b for d in dbs for a, b in by_db[d]]
    est = sum(diffs) / len(diffs)
    rng = np.random.default_rng(seed)
    k = len(dbs)
    sums = np.array([sum(a - b for a, b in by_db[d]) for d in dbs], dtype=float)
    counts = np.array([len(by_db[d]) for d in dbs], dtype=float)
    draws = np.empty(replicates, dtype=float)
    for i in range(replicates):
        idx = rng.integers(0, k, size=k)
        draws[i] = sums[idx].sum() / counts[idx].sum()
    # Two-sided bootstrap p-value: twice the smaller tail, capped at 1.
    p_lo = (np.sum(draws <= 0) + 1) / (replicates + 1)
    p_hi = (np.sum(draws >= 0) + 1) / (replicates + 1)
    p = min(1.0, 2 * min(p_lo, p_hi))
    lo, hi = np.quantile(draws, [0.025, 0.975])
    return {"diff": float(est), "ci_low": float(lo), "ci_high": float(hi),
            "p_value": float(p), "n_pairs": len(diffs), "n_clusters": k,
            "replicates": replicates, "seed": seed}


def holm_bonferroni(pvalues: Dict[str, float], alpha: float = 0.05) -> Dict[str, dict]:
    """Holm-Bonferroni step-down adjusted p-values for a family of contrasts."""
    items = sorted(pvalues.items(), key=lambda kv: kv[1])
    m = len(items)
    adjusted = {}
    running = 0.0
    for i, (name, p) in enumerate(items):
        adj = min(1.0, (m - i) * p)
        running = max(running, adj)
        adjusted[name] = {"p_value": p, "p_adjusted": running,
                          "significant": running < alpha}
    return adjusted


def accuracy_metric(rows: Sequence[dict], value_key: str = "correct") -> float:
    vals = [float(r[value_key]) for r in rows if r.get(value_key) is not None]
    return sum(vals) / len(vals) if vals else float("nan")
