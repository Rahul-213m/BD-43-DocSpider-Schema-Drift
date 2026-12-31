import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "revision"))
import parser as P  # noqa: E402
import sandbox as S  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATASET = "/home/rahul/Documents/curr_sem/BIGDATAANALYTICS/case_study/project/docspider-main/docspider_ground_truth_dataset"


def _all_queries():
    if not os.path.isdir(DATASET):
        pytest.skip("external DocSpider dataset not included in this submission")
    out = []
    for split in ("dev", "train"):
        for q in json.load(open(os.path.join(DATASET, split + ".json"))):
            out.append((split, q["question_id"], q["query"]))
    return out


def test_parser_covers_all_gold_queries_without_js():
    qs = _all_queries()
    assert len(qs) == 4663
    strict = recovered = 0
    for split, qid, query in qs:
        r = P.parse_query(query)
        if r["ok"]:
            strict += 1
            continue
        r2 = P.parse_query(query, lenient=True)
        assert r2["ok"], (split, qid, r["error"])
        assert r2["recovered"] is True
        recovered += 1
    assert strict + recovered == 4663
    assert recovered == 4
    # source must not shell out to node or evaluate JS
    src = open(os.path.join(ROOT, "scripts", "revision", "parser.py")).read()
    assert "subprocess" not in src and "vm.run" not in src and "eval(" not in src


def test_gold_pipeline_parity():
    qs = _all_queries()
    gp = {(r["split"], r["question_id"]): r
          for r in json.load(open(os.path.join(ROOT, "out", "gold_pipelines.json")))}
    match = 0
    for split, qid, query in qs:
        ref = gp.get((split, qid))
        if not ref:
            continue
        r = P.parse_query(query, lenient=True)
        op = P.to_operation(r["ast"], lenient=True)
        if op["ok"] and op["coll"] == ref["coll"] and op["pipeline"] == ref["pipeline"]:
            match += 1
    # 4605 gold pipelines; 11 use inline subqueries/shell-only forms that are
    # intentionally rejected on the safe execution path.
    assert match >= 4594


def test_inline_distinct_and_chained_forms():
    q = 'db.museum.find( { Museum_ID: { $nin: db.visit.distinct("Museum_ID") } }, { Name: 1 })'
    r = P.parse_query(q)
    assert r["ok"]
    assert any(c["method"] == "distinct" for c in r["calls"])
    op = P.to_operation(r["ast"])
    assert not op["ok"]  # inline distinct is not executable as one safe op
    q2 = 'db.singer.find({}, {Name: 1}).sort({Age: -1}).limit(2)'
    op2 = P.to_operation(P.parse_query(q2)["ast"])
    assert op2["ok"]
    assert op2["pipeline"] == [{"$match": {}}, {"$sort": {"Age": -1}}, {"$limit": 2},
                               {"$project": {"Name": 1}}]


def test_regex_and_unicode_and_comments_absent():
    r = P.parse_query('db.c.find({name: /^a\\//i, "x": {"$regex": /b/i}})')
    assert r["ok"]
    op = P.to_operation(r["ast"])
    assert op["pipeline"][0]["$match"]["name"] == {"$regularExpression": {"pattern": "^a\\/", "options": "i"}}
    assert op["pipeline"][0]["$match"]["x"] == {"$regex": "b", "$options": "i"}
    assert P.parse_query('db.c.aggregate([{$project: {öax: 1}}])', lenient=True)["ok"]


def test_static_guard_blocks_writes_and_js():
    for pipe in ([{"$out": "evil"}], [{"$merge": {"into": "evil"}}],
                 [{"$match": {"$where": "sleep(1000)"}}],
                 [{"$addFields": {"x": {"$function": {"body": "function(){return 1}",
                                                        "args": [], "lang": "js"}}}}]):
        op = {"ok": True, "coll": "c", "method": "aggregate", "pipeline": pipe}
        assert S.static_check(op), pipe
    op = {"ok": True, "coll": "c", "method": "aggregate",
          "pipeline": [{"$match": {"age": {"$gt": 1}}}]}
    assert S.static_check(op) == []


def test_static_guard_rejects_forbidden_method():
    op = {"ok": True, "coll": "c", "method": "deleteMany", "pipeline": []}
    assert S.static_check(op)
