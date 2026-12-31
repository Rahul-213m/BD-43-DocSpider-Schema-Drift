import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "revision"))
import fixture  # noqa: E402


def test_fixture_end_to_end_all_labels(tmp_path):
    rep = fixture.run_fixture(str(tmp_path))
    assert rep["grid"]["applicable_cells"] == 13
    assert rep["grid"]["na_cells"] == 3
    assert rep["counts"]["parse_rejections"] > 0
    for label in ("wrong or old field path", "type mismatch", "missing-value handling",
                  "execution error", "wrong even on clean data"):
        assert rep["counts"]["labels"][label] > 0, label
    assert rep["fixture"]["documents"] == 60
    assert os.path.exists(os.path.join(str(tmp_path), "dummy_end_to_end.json"))
    assert os.path.exists(os.path.join(str(tmp_path), "fixture_matrix.json"))
