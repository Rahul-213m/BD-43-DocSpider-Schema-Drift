"""Unit tests for the rewrite, against the same resolver the scoring uses.

The three things Task 2 asks for, each pinned by a test:

* a read through a $lookup alias is rebuilt inside that lookup, even when the
  join is on a different field;
* `alias.field` in the outer pipeline is repointed at the rebuilt field;
* a same-named field on another collection is left alone, and a pipeline that
  never touches the drifted collection comes back unchanged.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from rewrite import Rewriter  # noqa: E402

RENEST = {"field": "Rank", "op": "renest", "new_path": "meta.Rank"}
RENAME = {"field": "Rank", "op": "rename", "new_field": "Rank_c"}
CANON = "__drift_Rank"

# activity_1 q3911: head Student, drift Faculty.Rank, read through the alias.
ACTIVITY_1_3911 = [
    {"$lookup": {"from": "Faculty", "localField": "Advisor",
                 "foreignField": "FacID", "as": "advisor_details"}},
    {"$match": {"advisor_details.Rank": "Professor"}},
    {"$project": {"StuID": 1}},
]


class AliasRebuild(unittest.TestCase):
    def setUp(self):
        self.out = Rewriter(RENEST, "Faculty").rewrite(ACTIVITY_1_3911, "Student")

    def test_lookup_becomes_a_pipeline_that_rebuilds_the_field(self):
        lk = self.out[0]["$lookup"]
        self.assertIn("pipeline", lk)
        self.assertEqual(lk["pipeline"][0], {"$addFields": {CANON: {"$ifNull": ["$Rank", "$meta.Rank"]}}})
        self.assertNotIn("foreignField", lk)
        self.assertEqual(lk["let"], {"drift_lv": "$Advisor"})

    def test_join_is_on_the_original_key_when_the_join_field_did_not_drift(self):
        lk = self.out[0]["$lookup"]
        self.assertEqual(lk["pipeline"][1],
                         {"$match": {"$expr": {"$eq": ["$FacID", "$$drift_lv"]}}})

    def test_alias_reference_is_repointed(self):
        self.assertEqual(self.out[1], {"$match": {"advisor_details." + CANON: "Professor"}})

    def test_no_head_add_fields_when_the_head_collection_did_not_drift(self):
        self.assertNotEqual(list(self.out[0]), ["$addFields"])

    def test_join_on_the_drifted_field_uses_the_rebuilt_key(self):
        plan = {"field": "FacID", "op": "renest", "new_path": "meta.FacID"}
        out = Rewriter(plan, "Faculty").rewrite(ACTIVITY_1_3911, "Student")
        lk = out[0]["$lookup"]
        self.assertEqual(lk["pipeline"][1],
                         {"$match": {"$expr": {"$eq": ["$__drift_FacID", "$$drift_lv"]}}})


class HeadScope(unittest.TestCase):
    def test_head_pipeline_gets_the_rebuild_and_repoints(self):
        p = [{"$match": {"Rank": "Professor"}}, {"$sort": {"Rank": 1}}]
        out = Rewriter(RENEST, "Faculty").rewrite(p, "Faculty")
        self.assertEqual(out[0], {"$addFields": {CANON: {"$ifNull": ["$Rank", "$meta.Rank"]}}})
        self.assertEqual(out[1], {"$match": {CANON: "Professor"}})
        self.assertEqual(out[2], {"$sort": {CANON: 1}})

    def test_pipeline_that_never_touches_the_drifted_collection_is_unchanged(self):
        p = [{"$match": {"Name": "Physics"}}, {"$sort": {"Name": 1}}]
        self.assertEqual(Rewriter(RENEST, "Faculty").rewrite(p, "Faculty"), p)


class OtherCollections(unittest.TestCase):
    def test_same_name_from_another_collection_is_left_alone(self):
        # Faculty.Rank drifts; this reads Student.Rank through an alias.
        p = [
            {"$lookup": {"from": "Student", "localField": "FacID",
                         "foreignField": "Advisor", "as": "advisees"}},
            {"$match": {"advisees.Rank": "Senior"}},
        ]
        self.assertEqual(Rewriter(RENEST, "Faculty").rewrite(p, "Faculty"), p)

    def test_head_and_foreign_reads_are_rewritten_in_their_own_scopes(self):
        # Head Faculty reads Rank; the lookup reads Department.Rank, untouched.
        p = [
            {"$lookup": {"from": "Department", "localField": "DeptID",
                         "foreignField": "DeptID", "as": "d"}},
            {"$match": {"Rank": "Professor", "d.Rank": "Chair"}},
        ]
        out = Rewriter(RENEST, "Faculty").rewrite(p, "Faculty")
        self.assertEqual(out[0], {"$addFields": {CANON: {"$ifNull": ["$Rank", "$meta.Rank"]}}})
        self.assertEqual(out[1]["$lookup"], p[0]["$lookup"])          # untouched
        self.assertEqual(out[2], {"$match": {CANON: "Professor", "d.Rank": "Chair"}})

    def test_nested_lookup_rebuilds_in_the_inner_scope_only(self):
        p = [
            {"$lookup": {"from": "Faculty", "localField": "Advisor",
                         "foreignField": "FacID", "as": "ad",
                         "pipeline": [
                             {"$lookup": {"from": "Department", "localField": "DeptID",
                                          "foreignField": "DeptID", "as": "dept"}},
                             {"$match": {"dept.Rank": "x", "Rank": "Professor"}},
                         ]}},
        ]
        out = Rewriter(RENEST, "Faculty").rewrite(p, "Student")
        inner = out[0]["$lookup"]["pipeline"]
        self.assertEqual(inner[0], {"$addFields": {CANON: {"$ifNull": ["$Rank", "$meta.Rank"]}}})
        self.assertEqual(inner[2], {"$match": {"dept.Rank": "x", CANON: "Professor"}})


class Stages(unittest.TestCase):
    def test_group_and_unwind_and_expressions_are_repointed(self):
        p = [
            {"$unwind": "$Rank"},
            {"$group": {"_id": "$Rank", "n": {"$sum": 1}}},
            {"$match": {"$expr": {"$eq": ["$Rank", "Professor"]}}},
        ]
        out = Rewriter(RENAME, "Faculty").rewrite(p, "Faculty")
        self.assertEqual(out[1], {"$unwind": "$" + CANON})
        self.assertEqual(out[2], {"$group": {"_id": "$" + CANON, "n": {"$sum": 1}}})
        self.assertEqual(out[3], {"$match": {"$expr": {"$eq": ["$" + CANON, "Professor"]}}})

    def test_lossy_operation_returns_the_pipeline_unchanged(self):
        p = [{"$match": {"Rank": "Professor"}}]
        self.assertEqual(Rewriter({"field": "Rank", "op": "remove"}, "Faculty").rewrite(p, "Faculty"), p)


if __name__ == "__main__":
    unittest.main()
