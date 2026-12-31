import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "revision"))
import rules as R  # noqa: E402
import stats as S  # noqa: E402


def test_exact_five_labels_and_precedence():
    assert R.LABELS == [
        "wrong or old field path", "type mismatch", "missing-value handling",
        "execution error", "wrong even on clean data",
    ]
    g = {"n": 1, "ordered": "x", "unordered": "x"}
    # execution error beats everything
    lbl, _ = R.classify_prediction(parsed=True, clean=None, drifted=None,
                                   clean_gold=g, drift_gold=g, pipeline=[],
                                   plan={"op": "remove"})
    assert lbl == "execution error"
    # wrong on clean beats drift-specific labels
    clean_wrong = {"n": 2, "ordered": "y", "unordered": "y"}
    drifted = {"n": 2, "ordered": "y", "unordered": "y"}
    lbl, _ = R.classify_prediction(parsed=True, clean=clean_wrong, drifted=drifted,
                                   clean_gold=g, drift_gold=g, pipeline=[],
                                   plan={"op": "rename", "field": "f"})
    assert lbl == "wrong even on clean data"
    # correct clean, wrong drift -> path
    lbl, _ = R.classify_prediction(parsed=True, clean=g, drifted={"n": 0, "ordered": "e", "unordered": "e"},
                                   clean_gold=g, drift_gold=g, pipeline=[{"$match": {"f": 1}}],
                                   plan={"op": "rename", "field": "f"})
    assert lbl == "wrong or old field path"
    # type mismatch
    lbl, _ = R.classify_prediction(parsed=True, clean=g, drifted={"n": 0, "ordered": "e", "unordered": "e"},
                                   clean_gold=g, drift_gold=g, pipeline=[{"$match": {"f": {"$gt": 1}}}],
                                   plan={"op": "retype", "field": "f", "ratio": 1.0})
    assert lbl == "type mismatch"
    # missing value
    lbl, _ = R.classify_prediction(parsed=True, clean=g, drifted={"n": 0, "ordered": "e", "unordered": "e"},
                                   clean_gold=g, drift_gold=g, pipeline=[{"$group": {"_id": "$f"}}],
                                   plan={"op": "remove", "field": "f", "ratio": 1.0})
    assert lbl == "missing-value handling"
    # parse failure never gets a taxonomy label
    lbl, _ = R.classify_prediction(parsed=False, clean=g, drifted=g, clean_gold=g,
                                   drift_gold=g, pipeline=[], plan={"op": "rename", "field": "f"})
    assert lbl is None


def test_digest_normalisation_strips_harness_fields():
    rows = [{"_id": 1, "a": 2, "__drift_f": 9}, {"_id": 2, "a": 3}]
    s0 = R.summarise(rows, keep_id=False)
    s1 = R.summarise([{"_id": 99, "a": 2}, {"_id": 5, "a": 3}], keep_id=False)
    assert s0["ordered"] == s1["ordered"]
    assert s0["n"] == 2
    assert R.summarise(rows, keep_id=True)["ordered"] != s0["ordered"]


def test_cluster_bootstrap_and_paired_and_holm():
    rows = [{"db_id": "a", "correct": 1}, {"db_id": "a", "correct": 1},
            {"db_id": "b", "correct": 0}, {"db_id": "b", "correct": 1}]
    ci = S.bootstrap_ci(rows, replicates=500, seed=7)
    assert ci["n_clusters"] == 2 and ci["n_observations"] == 4
    assert ci["ci_low"] <= ci["estimate"] <= ci["ci_high"]
    b = [{"db_id": "a", "split": "dev", "question_id": 1, "correct": 0},
         {"db_id": "b", "split": "dev", "question_id": 2, "correct": 0}]
    a = [{"db_id": "a", "split": "dev", "question_id": 1, "correct": 1},
         {"db_id": "b", "split": "dev", "question_id": 2, "correct": 1}]
    p = S.paired_bootstrap_p(a, b, replicates=500, seed=7)
    assert p["diff"] == 1.0 and p["n_pairs"] == 2 and 0 < p["p_value"] <= 1
    adj = S.holm_bonferroni({"x": 0.01, "y": 0.04, "z": 0.5})
    assert adj["x"]["p_adjusted"] == 0.03
    assert adj["y"]["p_adjusted"] == 0.08
    assert adj["x"]["significant"] and not adj["y"]["significant"]
