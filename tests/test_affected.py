"""Unit tests for affected-task detection.

Each test is a pipeline and a drift, and the answer the detection must give.
The two cases from the brief are `test_alias_read_is_affected` (activity_1's
real pipeline, where a read of Faculty.Rank through the `advisor_details` alias
was missed) and `test_same_name_on_another_collection_is_not_affected`.
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from affected import field_reads, reads_field  # noqa: E402

# The real query from activity_1, question 3911: head collection Student, drift
# on Faculty.Rank, read through the $lookup alias.
ACTIVITY_1_3911 = [
    {"$lookup": {"from": "Faculty", "localField": "Advisor",
                 "foreignField": "FacID", "as": "advisor_details"}},
    {"$match": {"advisor_details.Rank": "Professor"}},
    {"$project": {"StuID": 1}},
]


class AliasReads(unittest.TestCase):
    def test_alias_read_is_affected(self):
        self.assertTrue(reads_field(ACTIVITY_1_3911, "Student", "Faculty", "Rank"))

    def test_unreferenced_field_of_the_aliased_collection_is_not_affected(self):
        # Lname is a Faculty field the query never touches. (FacID would be a
        # read: the lookup joins on it, and test_join_fields_resolve_to_their_own_side
        # pins that down.)
        self.assertFalse(reads_field(ACTIVITY_1_3911, "Student", "Faculty", "Lname"))

    def test_head_collection_with_the_same_field_name_is_not_affected(self):
        # Student also has a Rank column; the query does not read it.
        self.assertFalse(reads_field(ACTIVITY_1_3911, "Student", "Student", "Rank"))

    def test_alias_read_after_unwind(self):
        p = [
            {"$lookup": {"from": "Faculty", "localField": "Advisor",
                         "foreignField": "FacID", "as": "ad"}},
            {"$unwind": "$ad"},
            {"$match": {"ad.Rank": "Professor"}},
        ]
        self.assertTrue(reads_field(p, "Student", "Faculty", "Rank"))

    def test_alias_read_in_group_key(self):
        p = [
            {"$lookup": {"from": "Faculty", "localField": "Advisor",
                         "foreignField": "FacID", "as": "ad"}},
            {"$group": {"_id": "$ad.Rank", "n": {"$sum": 1}}},
        ]
        self.assertTrue(reads_field(p, "Student", "Faculty", "Rank"))

    def test_alias_read_in_group_accumulator(self):
        p = [
            {"$lookup": {"from": "Faculty", "localField": "Advisor",
                         "foreignField": "FacID", "as": "ad"}},
            {"$group": {"_id": "$StuID", "top": {"$max": "$ad.Rank"}}},
        ]
        self.assertTrue(reads_field(p, "Student", "Faculty", "Rank"))


class OtherCollections(unittest.TestCase):
    def test_same_name_on_another_collection_is_not_affected(self):
        # Faculty.Rank drifts; the query reads Student.Rank, a different column
        # that happens to share the name.
        p = [
            {"$lookup": {"from": "Student", "localField": "FacID",
                         "foreignField": "Advisor", "as": "advisees"}},
            {"$match": {"advisees.Rank": "Senior"}},
        ]
        self.assertFalse(reads_field(p, "Faculty", "Faculty", "Rank"))

    def test_bare_name_inside_a_lookup_pipeline_belongs_to_that_lookup(self):
        p = [
            {"$lookup": {"from": "Department", "localField": "DeptID",
                         "foreignField": "DeptID", "as": "d",
                         "pipeline": [{"$match": {"Name": "Physics"}}]}},
        ]
        self.assertTrue(reads_field(p, "Faculty", "Department", "Name"))
        self.assertFalse(reads_field(p, "Faculty", "Faculty", "Name"))

    def test_nested_lookup_resolves_to_its_own_collection(self):
        p = [
            {"$lookup": {"from": "Faculty", "localField": "Advisor",
                         "foreignField": "FacID", "as": "ad",
                         "pipeline": [
                             {"$lookup": {"from": "Department",
                                          "localField": "DeptID",
                                          "foreignField": "DeptID",
                                          "as": "dept"}},
                             {"$match": {"dept.Name": "Physics"}},
                         ]}},
        ]
        self.assertTrue(reads_field(p, "Student", "Department", "Name"))
        self.assertFalse(reads_field(p, "Student", "Faculty", "Name"))

    def test_join_fields_resolve_to_their_own_side(self):
        p = [{"$lookup": {"from": "Faculty", "localField": "Advisor",
                          "foreignField": "FacID", "as": "ad"}}]
        self.assertTrue(reads_field(p, "Student", "Faculty", "FacID"))
        self.assertTrue(reads_field(p, "Student", "Student", "Advisor"))
        self.assertFalse(reads_field(p, "Student", "Faculty", "Advisor"))


class OutputNames(unittest.TestCase):
    def test_computed_output_name_is_not_a_stored_read(self):
        # Rank here is computed from Building; the collection's Rank is untouched.
        p = [
            {"$group": {"_id": "$FacID", "Rank": {"$first": "$Building"}}},
            {"$match": {"Rank": "Physics"}},
        ]
        self.assertFalse(reads_field(p, "Faculty", "Faculty", "Rank"))

    def test_projected_output_name_is_not_a_stored_read(self):
        p = [
            {"$group": {"_id": "$FacID", "Building": {"$first": "$Building"}}},
            {"$project": {"Rank": "$Building"}},
        ]
        self.assertFalse(reads_field(p, "Faculty", "Faculty", "Rank"))

    def test_plain_head_read_is_affected(self):
        self.assertTrue(reads_field([{"$match": {"Rank": "Professor"}}],
                                    "Faculty", "Faculty", "Rank"))

    def test_reads_are_reported_with_their_collection(self):
        reads = field_reads(ACTIVITY_1_3911, "Student")
        self.assertIn(("Faculty", "Rank"), reads)
        self.assertIn(("Student", "Advisor"), reads)


if __name__ == "__main__":
    unittest.main()
